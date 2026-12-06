
from flask import Flask, render_template, request, redirect, session, flash
from models import db, User, PatientProfile, DoctorProfile
from dotenv import load_dotenv
from werkzeug.security import generate_password_hash, check_password_hash
import os

app = Flask(__name__)


app.secret_key = os.getenv("SECRET_KEY")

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
        name = request.form["name"]
        email = request.form["email"]
        password = request.form["password"]
        role = request.form["role"]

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
            specialization = request.form["specialization"]
            license_number = request.form["license_number"]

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

        email = request.form["email"]
        password = request.form["password"]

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
@app.route("/patient-dashboard")
def patient_dashboard():

    if "user_id" not in session or session["role"] != "patient":
        return redirect("/login")

    return render_template("patient_dashboard.html")


# Doctor dashboard
@app.route("/doctor-dashboard")
def doctor_dashboard():

    if "user_id" not in session or session["role"] != "doctor":
        return redirect("/login")

    return render_template("doctor_dashboard.html")


# Logout
@app.route("/logout")
def logout():

    session.clear()

    return redirect("/login")


if __name__ == "__main__":
    app.run(debug=True)
