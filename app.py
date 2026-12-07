from flask import Flask, render_template, request, redirect, session, flash
from models import db, User, PatientProfile, DoctorProfile, SymptomLog, DoctorPatient, DoctorNote
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, date, timedelta
from sqlalchemy import or_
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
    # Check login
    if "user_id" not in session or session.get("role") != "doctor":
        return redirect("/login")

    # Get logged-in doctor
    user = db.session.get(User, session["user_id"])

    if not user:
        session.clear()
        return redirect("/login")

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
def respond_request(request_id):
    if "user_id" not in session or session.get("role") != "doctor":
        return redirect("/login")

    user = db.session.get(User, session["user_id"])

    if not user:
        session.clear()
        return redirect("/login")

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
def patient_details(patient_id):

    if "user_id" not in session or session.get("role") != "doctor":
        return redirect("/login")

    user = db.session.get(User, session["user_id"])

    if not user:
        session.clear()
        return redirect("/login")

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
def save_doctor_note(patient_id):

    if "user_id" not in session or session.get("role") != "doctor":
        return redirect("/login")

    user = db.session.get(User, session["user_id"])

    if not user:
        session.clear()
        return redirect("/login")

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
def find_doctors():

    if "user_id" not in session or session.get("role") != "patient":
        return redirect("/login")

    user = db.session.get(User, session["user_id"])

    if not user or not user.is_active:
        session.clear()
        return redirect("/login")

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
def request_doctor(doctor_id):

    if "user_id" not in session or session.get("role") != "patient":
        return redirect("/login")

    user = db.session.get(User, session["user_id"])

    if not user:
        session.clear()
        return redirect("/login")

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
def my_connections():

    if "user_id" not in session or session.get("role") != "patient":
        return redirect("/login")

    user = db.session.get(User, session["user_id"])

    if not user:
        session.clear()
        return redirect("/login")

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
def revoke_connection(connection_id):

    if "user_id" not in session or session.get("role") != "patient":
        return redirect("/login")

    user = db.session.get(User, session["user_id"])

    if not user:
        session.clear()
        return redirect("/login")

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
def admin_dashboard():

    if "user_id" not in session or session.get("role") != "admin":
        return redirect("/login")

    admin = db.session.get(User, session["user_id"])

    if not admin or not admin.is_active:
        session.clear()
        return redirect("/login")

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
def admin_doctor_action(doctor_id, action):

    if "user_id" not in session or session.get("role") != "admin":
        return redirect("/login")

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
def admin_user_action(user_id, action):

    if "user_id" not in session or session.get("role") != "admin":
        return redirect("/login")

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
