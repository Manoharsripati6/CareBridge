
from flask import Flask, render_template, request, redirect, session, flash
from models import db, User, PatientProfile, DoctorProfile, SymptomLog
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, date, timedelta
import os

load_dotenv()

app = Flask(__name__)


app.secret_key = os.getenv("SECRET_KEY")

if not app.secret_key:
    raise ValueError("SECRET_KEY is missing from your .env file")


# Database configuration
app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///carebridge.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db.init_app(app)

with app.app_context():
    db.create_all()
    print("Database initialized!")


# Landing page
@app.route("/")
def index():
    return render_template("index.html")


# Register
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        role = request.form.get("role", "")

        if not name or not email or not password:
            flash("Please fill in all required fields!")
            return redirect("/register")

        if role not in ["patient", "doctor"]:
            flash("Please select a valid role!")
            return redirect("/register")

        if User.query.filter_by(email=email).first():
            flash("Email already exists!")
            return redirect("/register")

        if len(password) < 8:
            flash("Password must have at least 8 characters!")
            return redirect("/register")

        hashed_password = generate_password_hash(password)

        user = User(
            name=name,
            email=email,
            password_hash=hashed_password,
            role=role
        )

        db.session.add(user)
        db.session.flush()

        if role == "patient":
            profile = PatientProfile(user_id=user.id)

        else:
            specialization = request.form.get("specialization", "").strip()
            license_number = request.form.get("license_number", "").strip()

            if not specialization or not license_number:
                db.session.rollback()
                flash("Please enter your specialization and license number!")
                return redirect("/register")

            profile = DoctorProfile(
                user_id=user.id,
                specialization=specialization,
                license_number=license_number
            )

        db.session.add(profile)
        db.session.commit()

        flash("Registration successful!")
        return redirect("/login")

    return render_template("register.html")


# Login
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":

        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        user = User.query.filter_by(email=email).first()

        if user and check_password_hash(user.password_hash, password):

            session["user_id"] = user.id
            session["role"] = user.role

            if user.role == "patient":
                return redirect("/patient-dashboard")

            else:
                return redirect("/doctor-dashboard")

        flash("Invalid email or password!")

    return render_template("login.html")


# Patient dashboard
@app.route("/patient-dashboard", methods=["GET", "POST"])
def patient_dashboard():
    # Checking whether patient is logged in
    if "user_id" not in session or session.get("role") != "patient":
        return redirect("/login")

    # Getting logged-in user
    user = db.session.get(User, session["user_id"])

    if not user:
        session.clear()
        return redirect("/login")

    # Getting patient profile
    patient = PatientProfile.query.filter_by(user_id=user.id).first()

    if not patient:
        flash("Patient profile not found.")
        return redirect("/login")


    # SAVE SYMPTOM
    if request.method == "POST":

        description = request.form.get("description", "").strip()
        severity_value = request.form.get("severity", "")
        timestamp_value = request.form.get("timestamp", "")

        # Validate input
        try:
            severity = int(severity_value)
            timestamp = datetime.fromisoformat(timestamp_value)

        except (ValueError, TypeError):
            flash("Please enter valid symptom details.")
            return redirect("/patient-dashboard")

        if not description:
            flash("Please enter a symptom description.")
            return redirect("/patient-dashboard")

        if severity < 1 or severity > 10:
            flash("Severity must be between 1 and 10.")
            return redirect("/patient-dashboard")

        # Create symptom record
        symptom = SymptomLog(
            patient_id=patient.id,
            description=description,
            severity=severity,
            timestamp=timestamp
        )

        db.session.add(symptom)
        db.session.commit()

        flash("Symptom recorded successfully!")

        return redirect("/patient-dashboard")



    # GET ALL SYMPTOMS
    symptoms = SymptomLog.query.filter_by(
        patient_id=patient.id
    ).order_by(
        SymptomLog.timestamp.asc()
    ).all()


    # Total symptom entries
    total_entries = len(symptoms)


    # Last recorded symptom
    if total_entries > 0:
        last_record = symptoms[-1]
    else:
        last_record = None


 
    # LAST 30 DAYS DATA
    today = date.today()

    start_date = today - timedelta(days=29)
    end_date = today + timedelta(days=1)

    start_datetime = datetime.combine(
        start_date,
        datetime.min.time()
    )

    end_datetime = datetime.combine(
        end_date,
        datetime.min.time()
    )


    # Get symptoms recorded in the last 30 days
    recent_symptoms = SymptomLog.query.filter(
        SymptomLog.patient_id == patient.id,
        SymptomLog.timestamp >= start_datetime,
        SymptomLog.timestamp < end_datetime
    ).order_by(
        SymptomLog.timestamp.asc()
    ).all()


 
    # CALCULATE DAILY AVERAGES
    daily_totals = {}
    daily_counts = {}

    for symptom in recent_symptoms:
        day = symptom.timestamp.date().isoformat()

        if day not in daily_totals:
            daily_totals[day] = 0
            daily_counts[day] = 0

        daily_totals[day] += symptom.severity
        daily_counts[day] += 1


    # Prepare chart data
    chart_dates = []
    chart_averages = []

    for i in range(30):
        current_day = start_date + timedelta(days=i)
        day_string = current_day.isoformat()
        chart_dates.append(current_day.strftime("%d %b"))

        if day_string in daily_totals:
            average = daily_totals[day_string] / daily_counts[day_string]
            chart_averages.append(round(average, 1))

        else:

            chart_averages.append(None)


    # OVERALL AVERAGE SEVERITY
    if len(recent_symptoms) > 0:

        average_severity = round(
            sum(s.severity for s in recent_symptoms) / len(recent_symptoms),
            1
        )

    else:

        average_severity = 0


    # DISPLAY DASHBOARD
    return render_template(
        "patient_dashboard.html",
        user=user,
        symptoms=symptoms,
        total_entries=total_entries,
        average_severity=average_severity,
        last_record=last_record,
        chart_dates=chart_dates,
        chart_averages=chart_averages
    )


# Doctor dashboard
@app.route("/doctor-dashboard")
def doctor_dashboard():
    if "user_id" not in session or session.get("role") != "doctor":
        return redirect("/login")

    return render_template("doctor_dashboard.html")


# Logout
@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")


if __name__ == "__main__":
    app.run(debug=True)
