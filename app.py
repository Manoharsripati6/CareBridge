from flask import Flask, render_template, request, redirect, session, flash, jsonify, g
from functools import wraps
from models import db, User, PatientProfile, DoctorProfile, SymptomLog, DoctorPatient, DoctorNote
from dotenv import load_dotenv
from flask_wtf.csrf import CSRFProtect
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, date, timedelta
from sqlalchemy import or_
import os

load_dotenv()

app = Flask(__name__)


app.secret_key = os.getenv("SECRET_KEY")

if not app.secret_key:
    raise ValueError("SECRET_KEY is missing from your .env file")

# Protect all forms from CSRF attacks
csrf = CSRFProtect(app)


# Browser caching: let browsers keep static files (CSS, JS) for 1 year
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 60 * 60 * 24 * 365


# Add a version number to every static file link, e.g. app.css?v=1765000000.
# The number is the time the file was last changed, so after you edit a file
# its link changes and browsers download the new version.
@app.url_defaults
def add_static_version(endpoint, values):
    if endpoint == "static" and "filename" in values:
        file_path = os.path.join(app.static_folder, values["filename"])

        if os.path.isfile(file_path):
            values["v"] = int(os.path.getmtime(file_path))


# Don't let browsers save copies of pages with personal data.
# Static files are skipped, so they keep their 1-year cache.
@app.after_request
def no_store_for_pages(response):
    if not request.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store"
    return response


# Database configuration (tests set DATABASE_URL to use a separate database)
app.config["SQLALCHEMY_DATABASE_URI"] = os.getenv("DATABASE_URL", "sqlite:///carebridge.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False

db.init_app(app)

with app.app_context():
    db.create_all()
    print("Database initialized!")


# Only let signed-in, active users with one of the given roles open a page.
# The logged-in user is saved in g.user for the page to use.
def login_required(*roles):
    def decorator(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            user = None

            if "user_id" in session:
                user = db.session.get(User, session["user_id"])

            if not user or not user.is_active or user.role not in roles:
                if user and not user.is_active:
                    session.clear()
                    flash("Your account is inactive. Contact administrator.")

                if request.path.startswith("/api/"):
                    return jsonify({"error": "Please log in first."}), 401

                return redirect("/login")

            g.user = user
            return view(*args, **kwargs)

        return wrapper
    return decorator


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
        phone = request.form.get("phone", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")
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

        if password != confirm_password:
            flash("Passwords do not match!")
            return redirect("/register")

        if len(phone) > 15:
            flash("Phone number cannot be longer than 15 characters!")
            return redirect("/register")

        hashed_password = generate_password_hash(password)

        user = User(
            name=name,
            email=email,
            phone=phone or None,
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

            if not user.is_active:
                flash("Your account is inactive. Contact administrator.")
                return redirect("/login")

            session["user_id"] = user.id
            session["role"] = user.role

            if user.role == "patient":
                return redirect("/patient-dashboard")

            elif user.role == "doctor":
                return redirect("/doctor-dashboard")

            elif user.role == "admin":
                return redirect("/admin-dashboard")

            else:
                flash("Invalid email or password!")

        else:
            flash("Invalid email or password!")

    return render_template("login.html")


# Patient dashboard
@app.route("/patient-dashboard", methods=["GET", "POST"])
@login_required("patient")
def patient_dashboard():
    # Getting logged-in user
    user = g.user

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

        if timestamp > datetime.now() + timedelta(minutes=5):
            flash("Date and time cannot be in the future.")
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


# API: submit a new symptom entry
# Exempt from CSRF so API clients (Postman, curl) can call it.
# It only accepts JSON, which other websites' forms cannot send.
@app.route("/api/symptoms", methods=["POST"])
@csrf.exempt
@login_required("patient")
def api_add_symptom():

    patient = PatientProfile.query.filter_by(user_id=g.user.id).first()

    if not patient:
        return jsonify({"error": "Patient profile not found."}), 404

    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Please send the symptom details as JSON."}), 400

    description = str(data.get("description") or "").strip()

    if not description:
        return jsonify({"error": "Please enter a symptom description."}), 400

    try:
        severity = int(str(data.get("severity")))
    except ValueError:
        return jsonify({"error": "Severity must be a whole number from 1 to 10."}), 400

    if severity < 1 or severity > 10:
        return jsonify({"error": "Severity must be between 1 and 10."}), 400

    try:
        timestamp = datetime.fromisoformat(str(data.get("timestamp")))
    except ValueError:
        return jsonify({"error": "Please enter a valid date and time."}), 400

    if timestamp.tzinfo is not None:
        return jsonify({"error": "Please send the date and time without a timezone."}), 400

    if timestamp > datetime.now() + timedelta(minutes=5):
        return jsonify({"error": "Date and time cannot be in the future."}), 400

    symptom = SymptomLog(
        patient_id=patient.id,
        description=description,
        severity=severity,
        timestamp=timestamp
    )

    db.session.add(symptom)
    db.session.commit()

    return jsonify({"message": "Symptom recorded successfully!", "id": symptom.id}), 201


# API: get all symptom logs for a patient, oldest first
@app.route("/api/patients/<int:patient_id>/symptoms")
@login_required("patient", "doctor")
def api_get_symptoms(patient_id):

    allowed = False

    # A patient can only see their own records
    if g.user.role == "patient":
        patient = PatientProfile.query.filter_by(user_id=g.user.id).first()

        if patient and patient.id == patient_id:
            allowed = True

    # A doctor can see records of connected patients
    elif g.user.role == "doctor":
        doctor = DoctorProfile.query.filter_by(user_id=g.user.id).first()

        if doctor:
            connection = DoctorPatient.query.filter_by(
                doctor_id=doctor.id,
                patient_id=patient_id,
                status="accepted"
            ).first()

            if connection:
                allowed = True

    if not allowed:
        return jsonify({"error": "You do not have access to these records."}), 403

    symptoms = SymptomLog.query.filter_by(
        patient_id=patient_id
    ).order_by(
        SymptomLog.timestamp.asc(),
        SymptomLog.id.asc()
    ).all()

    results = []

    for symptom in symptoms:
        results.append({
            "id": symptom.id,
            "patient_id": symptom.patient_id,
            "description": symptom.description,
            "severity": symptom.severity,
            "timestamp": symptom.timestamp.isoformat()
        })

    return jsonify({"patient_id": patient_id, "symptoms": results})


# Doctor dashboard

@app.route("/doctor-dashboard")
@login_required("doctor")
def doctor_dashboard():
    # Get logged-in doctor
    user = g.user

    doctor = DoctorProfile.query.filter_by(user_id=user.id).first()

    if not doctor:
        flash("Doctor profile not found!")
        return redirect("/logout")

    # Get accepted patient connections
    accepted_connections = DoctorPatient.query.filter_by(
        doctor_id=doctor.id,
        status="accepted"
    ).all()

    patients = []

    for connection in accepted_connections:

        patient = db.session.get(PatientProfile, connection.patient_id)

        if not patient:
            continue

        patient_user = db.session.get(User, patient.user_id)

        if not patient_user:
            continue

        # Get total symptom entries
        total_entries = SymptomLog.query.filter_by(
            patient_id=patient.id
        ).count()

        # Get latest symptom entry
        last_activity = SymptomLog.query.filter_by(
            patient_id=patient.id
        ).order_by(SymptomLog.timestamp.desc()).first()

        patients.append({
            "id": patient.id,
            "user": patient_user,
            "total_entries": total_entries,
            "last_activity": last_activity.timestamp if last_activity else None
        })

    # Get pending connection requests
    pending_requests = DoctorPatient.query.filter_by(
        doctor_id=doctor.id,
        status="pending"
    ).order_by(DoctorPatient.requested_at.desc()).all()

    connection_requests = []

    for request_item in pending_requests:

        patient = db.session.get(
            PatientProfile,
            request_item.patient_id
        )

        if not patient:
            continue

        patient_user = db.session.get(User, patient.user_id)

        if not patient_user:
            continue

        connection_requests.append({
            "id": request_item.id,
            "patient": {"user": patient_user},
            "requested_at": request_item.requested_at
        })

    # Get recent symptom activity from connected patients
    patient_ids = [p["id"] for p in patients]

    recent_activities = []

    if patient_ids:

        recent_logs = SymptomLog.query.filter(
            SymptomLog.patient_id.in_(patient_ids)
        ).order_by(
            SymptomLog.timestamp.desc()
        ).limit(10).all()

        for log in recent_logs:

            patient = db.session.get(
                PatientProfile,
                log.patient_id
            )

            patient_user = db.session.get(User, patient.user_id)

            recent_activities.append({
                "patient": {"user": patient_user},
                "description": log.description,
                "severity": log.severity,
                "timestamp": log.timestamp
            })

    # Count symptom entries from the last 7 days
    seven_days_ago = datetime.now() - timedelta(days=7)

    recent_entries = 0

    if patient_ids:
        recent_entries = SymptomLog.query.filter(
            SymptomLog.patient_id.in_(patient_ids),
            SymptomLog.timestamp >= seven_days_ago
        ).count()

    return render_template(
        "doctor_dashboard.html",
        user=user,
        doctor=doctor,
        total_patients=len(patients),
        pending_requests=len(pending_requests),
        recent_entries=recent_entries,
        patients=patients,
        connection_requests=connection_requests,
        recent_activities=recent_activities
    )


@app.route("/respond-request/<int:request_id>", methods=["POST"])
@login_required("doctor")
def respond_request(request_id):
    user = g.user

    doctor = DoctorProfile.query.filter_by(user_id=user.id).first()

    if not doctor:
        flash("Doctor profile not found!")
        return redirect("/login")

    request_item = db.session.get(DoctorPatient, request_id)

    if not request_item:
        flash("Connection request not found!")
        return redirect("/doctor-dashboard")

    if request_item.doctor_id != doctor.id:
        flash("You are not allowed to respond to this request!")
        return redirect("/doctor-dashboard")

    if request_item.status != "pending":
        flash("This request has already been processed!")
        return redirect("/doctor-dashboard")

    action = request.form.get("action")

    if action == "accept":
        request_item.status = "accepted"

    elif action == "reject":
        request_item.status = "rejected"

    else:
        flash("Invalid action!")
        return redirect("/doctor-dashboard")

    request_item.responded_at = datetime.now()

    db.session.commit()

    flash("Connection request updated successfully!")

    return redirect("/doctor-dashboard")


@app.route("/patient-details/<int:patient_id>")
@login_required("doctor")
def patient_details(patient_id):
    user = g.user

    doctor = DoctorProfile.query.filter_by(user_id=user.id).first()

    if not doctor:
        flash("Doctor profile not found!")
        return redirect("/login")

    # Check whether the doctor has an accepted connection with this patient
    connection = DoctorPatient.query.filter_by(
        doctor_id=doctor.id,
        patient_id=patient_id,
        status="accepted"
    ).first()

    if not connection:
        flash("You do not have access to this patient's records!")
        return redirect("/doctor-dashboard")

    patient = db.session.get(PatientProfile, patient_id)

    if not patient:
        flash("Patient not found!")
        return redirect("/doctor-dashboard")

    patient_user = db.session.get(User, patient.user_id)

    # Get symptom records
    symptoms = SymptomLog.query.filter_by(
        patient_id=patient.id
    ).order_by(
        SymptomLog.timestamp.asc()
    ).all()

    # Get notes written by this doctor for this patient
    notes = DoctorNote.query.filter_by(
        doctor_id=doctor.id,
        patient_id=patient.id
    ).order_by(
        DoctorNote.created_at.desc()
    ).all()

    return render_template(
        "patient_details.html",
        user=user,
        doctor=doctor,
        patient=patient,
        patient_user=patient_user,
        symptoms=symptoms,
        notes=notes
    )


# Save doctor's clinical note
@app.route("/save-doctor-note/<int:patient_id>", methods=["POST"])
@login_required("doctor")
def save_doctor_note(patient_id):
    user = g.user

    doctor = DoctorProfile.query.filter_by(user_id=user.id).first()

    if not doctor:
        flash("Doctor profile not found!")
        return redirect("/login")

    # Verify that the doctor has an accepted connection with this patient
    connection = DoctorPatient.query.filter_by(
        doctor_id=doctor.id,
        patient_id=patient_id,
        status="accepted"
    ).first()

    if not connection:
        flash("You are not allowed to add notes for this patient!")
        return redirect("/doctor-dashboard")

    note_text = request.form.get("note", "").strip()

    if not note_text:
        flash("Please enter a clinical note!")
        return redirect(f"/patient-details/{patient_id}")

    if len(note_text) > 5000:
        flash("Note cannot exceed 5000 characters!")
        return redirect(f"/patient-details/{patient_id}")

    # Save the note
    new_note = DoctorNote(
        doctor_id=doctor.id,
        patient_id=patient_id,
        note=note_text
    )

    db.session.add(new_note)
    db.session.commit()

    flash("Clinical note saved successfully!")
    return redirect(f"/patient-details/{patient_id}")


# Patient: search for doctors

@app.route("/find-doctors")
@login_required("patient")
def find_doctors():
    user = g.user

    patient = PatientProfile.query.filter_by(user_id=user.id).first()

    if not patient:
        flash("Patient profile not found!")
        return redirect("/login")

    search_text = request.args.get("search", "").strip()

    doctors_query = DoctorProfile.query.join(
        User,
        DoctorProfile.user_id == User.id
    ).filter(
        DoctorProfile.is_verified == True,
        User.is_active == True
    )

    if search_text:
        doctors_query = doctors_query.filter(
            or_(
                User.name.ilike(f"%{search_text}%"),
                DoctorProfile.specialization.ilike(f"%{search_text}%")
            )
        )

    doctors = doctors_query.order_by(User.name.asc()).all()

    doctor_results = []

    for doctor in doctors:

        doctor_user = db.session.get(User, doctor.user_id)

        if not doctor_user or doctor_user.id == user.id:
            continue

        connection = DoctorPatient.query.filter_by(
            patient_id=patient.id,
            doctor_id=doctor.id
        ).first()

        doctor_results.append({
            "doctor": doctor,
            "user": doctor_user,
            "connection": connection
        })

    return render_template(
        "find_doctors.html",
        user=user,
        doctors=doctor_results,
        search_text=search_text
    )
# Patient: send a connection request
@app.route("/request-doctor/<int:doctor_id>", methods=["POST"])
@login_required("patient")
def request_doctor(doctor_id):
    user = g.user

    patient = PatientProfile.query.filter_by(user_id=user.id).first()
    doctor = db.session.get(DoctorProfile, doctor_id)

    if not patient or not doctor:
        flash("Patient or doctor profile not found!")
        return redirect("/find-doctors")

    if doctor.user_id == user.id:
        flash("You cannot send a request to yourself!")
        return redirect("/find-doctors")

    connection = DoctorPatient.query.filter_by(
        patient_id=patient.id,
        doctor_id=doctor.id
    ).first()

    if connection:

        if connection.status == "pending":
            flash("Your request is already pending!")

        elif connection.status == "accepted":
            flash("You are already connected to this doctor!")

        else:
            # Allow the patient to send a new request after rejection or revocation
            connection.status = "pending"
            connection.requested_at = datetime.now()
            connection.responded_at = None
            db.session.commit()
            flash("Connection request sent successfully!")

    else:

        new_connection = DoctorPatient(
            patient_id=patient.id,
            doctor_id=doctor.id,
            status="pending"
        )

        db.session.add(new_connection)
        db.session.commit()
        flash("Connection request sent successfully!")

    return redirect("/find-doctors")


# Patient: view connection statuses
@app.route("/my-connections")
@login_required("patient")
def my_connections():
    user = g.user

    patient = PatientProfile.query.filter_by(user_id=user.id).first()

    if not patient:
        flash("Patient profile not found!")
        return redirect("/login")

    connections = DoctorPatient.query.filter_by(
        patient_id=patient.id
    ).order_by(
        DoctorPatient.requested_at.desc()
    ).all()

    connection_results = []

    for connection in connections:

        doctor = db.session.get(DoctorProfile, connection.doctor_id)

        if not doctor:
            continue

        doctor_user = db.session.get(User, doctor.user_id)

        if not doctor_user:
            continue

        connection_results.append({
            "connection": connection,
            "doctor": doctor,
            "user": doctor_user
        })

    return render_template(
        "my_connections.html",
        user=user,
        connections=connection_results
    )


# Patient: revoke an accepted connection
@app.route("/revoke-connection/<int:connection_id>", methods=["POST"])
@login_required("patient")
def revoke_connection(connection_id):
    user = g.user

    patient = PatientProfile.query.filter_by(user_id=user.id).first()

    if not patient:
        flash("Patient profile not found!")
        return redirect("/login")

    connection = db.session.get(DoctorPatient, connection_id)

    if not connection or connection.patient_id != patient.id:
        flash("Connection not found or you are not allowed to change it!")
        return redirect("/my-connections")

    if connection.status != "accepted":
        flash("Only accepted connections can be revoked!")
        return redirect("/my-connections")

    connection.status = "revoked"
    connection.responded_at = datetime.now()

    db.session.commit()

    flash("Doctor access has been revoked.")
    return redirect("/my-connections")

# Admin Dashboard
@app.route("/admin-dashboard")
@login_required("admin")
def admin_dashboard():
    admin = g.user

    # Dashboard statistics
    total_users = User.query.count()

    total_patients = User.query.filter_by(
        role="patient"
    ).count()

    total_doctors = User.query.filter_by(
        role="doctor"
    ).count()

    active_users = User.query.filter_by(
        is_active=True
    ).count()

    # Doctors waiting for verification
    pending_doctors = DoctorProfile.query.filter_by(
        is_verified=False
    ).all()

    # Recent users
    recent_users = User.query.filter(
        User.role.in_(["patient", "doctor"])
    ).order_by(
        User.created_at.desc()
    ).limit(10).all()

    # Recent connections
    connections = DoctorPatient.query.order_by(
        DoctorPatient.requested_at.desc()
    ).limit(15).all()

    connection_results = []

    for connection in connections:

        patient = db.session.get(
            PatientProfile,
            connection.patient_id
        )

        doctor = db.session.get(
            DoctorProfile,
            connection.doctor_id
        )

        patient_user = db.session.get(
            User, patient.user_id
        ) if patient else None

        doctor_user = db.session.get(
            User, doctor.user_id
        ) if doctor else None

        if patient_user and doctor_user:
            connection_results.append({
                "connection": connection,
                "patient_name": patient_user.name,
                "doctor_name": doctor_user.name
            })

    return render_template(
        "admin_dashboard.html",
        admin=admin,
        total_users=total_users,
        total_patients=total_patients,
        total_doctors=total_doctors,
        active_users=active_users,
        pending_doctors=pending_doctors,
        recent_users=recent_users,
        connections=connection_results
    )


# Verify or reject a doctor
@app.route("/admin/doctor/<int:doctor_id>/<action>", methods=["POST"])
@login_required("admin")
def admin_doctor_action(doctor_id, action):

    doctor = db.session.get(DoctorProfile, doctor_id)

    if not doctor:
        flash("Doctor not found!")
        return redirect("/admin-dashboard")

    if action == "verify":

        doctor.is_verified = True
        flash("Doctor verified successfully!")

    elif action == "unverify":

        doctor.is_verified = False
        flash("Doctor verification removed!")

    else:
        flash("Invalid action!")
        return redirect("/admin-dashboard")

    db.session.commit()

    return redirect("/admin-dashboard")


# Activate or deactivate user accounts
@app.route("/admin/user/<int:user_id>/<action>", methods=["POST"])
@login_required("admin")
def admin_user_action(user_id, action):

    target_user = db.session.get(User, user_id)

    if not target_user:
        flash("User not found!")
        return redirect("/admin-dashboard")

    # Admin cannot modify another admin account here
    if target_user.role not in ["patient", "doctor"]:
        flash("Cannot modify this account!")
        return redirect("/admin-dashboard")

    if action == "deactivate":

        target_user.is_active = False
        flash("Account deactivated!")

    elif action == "activate":

        target_user.is_active = True
        flash("Account activated!")

    else:
        flash("Invalid action!")
        return redirect("/admin-dashboard")

    db.session.commit()

    return redirect("/admin-dashboard")

# Logout
@app.route("/logout")
def logout():
    session.clear()
    return redirect("/login")


if __name__ == "__main__":
    app.run(debug=True)
