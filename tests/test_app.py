r"""
CareBridge tests.

Run from the project folder:
    venv\Scripts\python -m unittest discover tests -v

The tests use a separate in-memory database, so your real data is never touched.
"""

import os

# These must be set before the app is imported
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ.setdefault("SECRET_KEY", "test-secret-key")

import re
import json
import html
import unittest
from datetime import datetime, timedelta

from app import app, db
from models import User, PatientProfile, DoctorProfile, DoctorPatient, SymptomLog


PASSWORD = "password123"


class CareBridgeTests(unittest.TestCase):

    def setUp(self):
        app.config["TESTING"] = True
        app.config["WTF_CSRF_ENABLED"] = False

        with app.app_context():
            db.drop_all()
            db.create_all()

        self.client = app.test_client()
        self.now = datetime.now().replace(second=0, microsecond=0)


    # ---------- Helpers ----------

    def register(self, client, email, role="patient", **extra):
        data = {
            "name": "Test User",
            "email": email,
            "password": PASSWORD,
            "confirm_password": PASSWORD,
            "role": role,
            "specialization": "General Physician",
            "license_number": "LIC-" + email
        }
        data.update(extra)
        return client.post("/register", data=data)

    def login(self, client, email, password=PASSWORD):
        return client.post("/login", data={"email": email, "password": password})

    def new_patient(self, email="patient@test.local"):
        client = app.test_client()
        self.register(client, email)
        self.login(client, email)
        return client

    def patient_id(self, email="patient@test.local"):
        with app.app_context():
            user = User.query.filter_by(email=email).first()
            return PatientProfile.query.filter_by(user_id=user.id).first().id

    def add_symptom(self, client, description, severity, timestamp):
        return client.post("/api/symptoms", json={
            "description": description,
            "severity": severity,
            "timestamp": timestamp.isoformat()
        })


    # ---------- Requirement 1: data model ----------

    def test_model_stores_and_returns_five_logs(self):
        self.new_patient()
        pid = self.patient_id()
        times = [self.now - timedelta(days=day) for day in [4, 1, 3, 0, 2]]

        with app.app_context():
            for i, time in enumerate(times):
                db.session.add(SymptomLog(patient_id=pid, description=f"Log {i}", severity=i + 1, timestamp=time))
            db.session.commit()

            saved = SymptomLog.query.filter_by(patient_id=pid).all()

        self.assertEqual(len(saved), 5)
        self.assertEqual(sorted(log.timestamp for log in saved), sorted(times))
        self.assertEqual(len({log.timestamp for log in saved}), 5)


    # ---------- Requirement 2: submit API ----------

    def test_api_accepts_valid_entry(self):
        client = self.new_patient()
        response = self.add_symptom(client, "Headache", 6, self.now)

        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["message"], "Symptom recorded successfully!")

    def test_api_rejects_empty_description(self):
        client = self.new_patient()

        for description in ["", "   "]:
            response = self.add_symptom(client, description, 5, self.now)
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.get_json()["error"], "Please enter a symptom description.")

    def test_api_rejects_severity_out_of_range(self):
        client = self.new_patient()

        for severity in [0, 11, -1]:
            response = self.add_symptom(client, "Headache", severity, self.now)
            self.assertEqual(response.status_code, 400)
            self.assertEqual(response.get_json()["error"], "Severity must be between 1 and 10.")

    def test_api_rejects_bad_severity_and_future_date(self):
        client = self.new_patient()

        self.assertEqual(self.add_symptom(client, "Headache", "abc", self.now).status_code, 400)
        self.assertEqual(self.add_symptom(client, "Headache", 5.5, self.now).status_code, 400)
        self.assertEqual(self.add_symptom(client, "Headache", 5, self.now + timedelta(days=2)).status_code, 400)

        with app.app_context():
            self.assertEqual(SymptomLog.query.count(), 0)

    def test_api_requires_login(self):
        response = self.add_symptom(self.client, "Headache", 5, self.now)

        self.assertEqual(response.status_code, 401)
        self.assertIn("error", response.get_json())


    # ---------- Requirement 3: get logs, sorted ----------

    def test_api_returns_logs_sorted_by_timestamp(self):
        client = self.new_patient()

        for days_ago in [3, 1, 5, 0, 2]:
            self.add_symptom(client, f"{days_ago} days ago", 5, self.now - timedelta(days=days_ago))

        response = client.get(f"/api/patients/{self.patient_id()}/symptoms")
        times = [log["timestamp"] for log in response.get_json()["symptoms"]]

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(times), 5)
        self.assertEqual(times, sorted(times))

    def test_other_patient_cannot_read_logs(self):
        self.new_patient("first@test.local")
        other = self.new_patient("second@test.local")

        response = other.get(f"/api/patients/{self.patient_id('first@test.local')}/symptoms")

        self.assertEqual(response.status_code, 403)

    def test_connected_doctor_can_read_logs(self):
        patient = self.new_patient()
        self.add_symptom(patient, "Cough", 4, self.now)

        doctor = app.test_client()
        self.register(doctor, "doctor@test.local", role="doctor")
        self.login(doctor, "doctor@test.local")
        url = f"/api/patients/{self.patient_id()}/symptoms"

        self.assertEqual(doctor.get(url).status_code, 403)

        with app.app_context():
            doctor_profile = DoctorProfile.query.first()
            db.session.add(DoctorPatient(patient_id=self.patient_id(), doctor_id=doctor_profile.id, status="accepted"))
            db.session.commit()

        self.assertEqual(doctor.get(url).status_code, 200)


    # ---------- Requirement 4: table, latest at the bottom ----------

    def test_dashboard_table_shows_latest_at_bottom(self):
        client = self.new_patient()

        self.add_symptom(client, "Middle entry", 5, self.now - timedelta(days=2))
        self.add_symptom(client, "Newest entry", 5, self.now)
        self.add_symptom(client, "Oldest entry", 5, self.now - timedelta(days=4))

        page = client.get("/patient-dashboard").get_data(as_text=True)
        order = re.findall(r"<strong>(\w+ entry)</strong>", page)

        self.assertEqual(order, ["Oldest entry", "Middle entry", "Newest entry"])


    # ---------- Requirement 6: 30-day average chart ----------

    def test_chart_shows_daily_average_for_last_30_days(self):
        client = self.new_patient()

        self.add_symptom(client, "Today A", 2, self.now.replace(hour=0, minute=1))
        self.add_symptom(client, "Today B", 7, self.now.replace(hour=0, minute=2))
        self.add_symptom(client, "29 days ago", 9, self.now - timedelta(days=29))
        self.add_symptom(client, "40 days ago", 10, self.now - timedelta(days=40))

        page = client.get("/patient-dashboard").get_data(as_text=True)
        averages = json.loads(html.unescape(re.search(r'data-averages="(.*?)"', page).group(1)))

        self.assertEqual(len(averages), 30)
        self.assertEqual(averages[-1], 4.5)   # (2 + 7) / 2 for today
        self.assertEqual(averages[0], 9)      # 29 days ago is the first point
        self.assertEqual(len([value for value in averages if value is not None]), 2)   # 40 days ago is left out


    # ---------- Fix 1: wrong password shows a message ----------

    def test_wrong_password_shows_message(self):
        self.register(self.client, "patient@test.local")

        response = self.login(self.client, "patient@test.local", "wrong-password")

        self.assertIn("Invalid email or password!", response.get_data(as_text=True))


    # ---------- Fix 2: deactivated users are signed out ----------

    def test_deactivated_user_is_signed_out(self):
        client = self.new_patient()
        self.assertEqual(client.get("/patient-dashboard").status_code, 200)

        with app.app_context():
            user = User.query.filter_by(email="patient@test.local").first()
            user.is_active = False
            db.session.commit()

        response = client.get("/patient-dashboard")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

        api_response = self.add_symptom(client, "Headache", 5, self.now)
        self.assertEqual(api_response.status_code, 401)


    # ---------- Fix 3: register checks passwords and saves phone ----------

    def test_register_rejects_different_passwords(self):
        response = self.register(self.client, "patient@test.local", confirm_password="different123")

        self.assertIn("/register", response.headers["Location"])

        with app.app_context():
            self.assertIsNone(User.query.filter_by(email="patient@test.local").first())

    def test_register_saves_phone(self):
        self.register(self.client, "patient@test.local", phone="9876543210")

        with app.app_context():
            self.assertEqual(User.query.filter_by(email="patient@test.local").first().phone, "9876543210")


    # ---------- Fix 4: pages are protected by role ----------

    def test_pages_need_the_right_role(self):
        patient = self.new_patient()

        for page in ["/doctor-dashboard", "/admin-dashboard"]:
            response = patient.get(page)
            self.assertEqual(response.status_code, 302)
            self.assertIn("/login", response.headers["Location"])

        self.assertEqual(self.client.get("/patient-dashboard").status_code, 302)


    # ---------- Browser caching ----------

    def test_static_files_have_version_and_long_cache(self):
        page = self.client.get("/login").get_data(as_text=True)
        css_link = re.search(r'href="(/static/css/auth\.css\?v=\d+)"', page)

        self.assertIsNotNone(css_link)

        response = self.client.get(css_link.group(1))
        self.assertIn("max-age=31536000", response.headers["Cache-Control"])
        response.close()

    def test_private_pages_are_not_stored(self):
        client = self.new_patient()

        for page in ["/patient-dashboard", f"/api/patients/{self.patient_id()}/symptoms", "/login"]:
            self.assertEqual(client.get(page).headers["Cache-Control"], "no-store")


    # ---------- CSRF ----------

    def test_forms_need_csrf_token_but_api_does_not(self):
        client = self.new_patient()
        app.config["WTF_CSRF_ENABLED"] = True

        form_response = app.test_client().post("/login", data={"email": "x@test.local", "password": "x"})
        api_response = self.add_symptom(client, "Headache", 5, self.now)

        self.assertEqual(form_response.status_code, 400)
        self.assertEqual(api_response.status_code, 201)


if __name__ == "__main__":
    unittest.main()
