
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime, timezone

db = SQLAlchemy()


# Common user table
class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(150), unique=True, nullable=False)
    phone = db.Column(db.String(15))
    password_hash = db.Column(db.String(255), nullable=False)

    role = db.Column(
        db.String(10),
        nullable=False
    )

    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    patient_profile = db.relationship(
        "PatientProfile",
        backref="user",
        uselist=False,
        cascade="all, delete-orphan"
    )

    doctor_profile = db.relationship(
        "DoctorProfile",
        backref="user",
        uselist=False,
        cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<User {self.email}>"


# Patient profile
class PatientProfile(db.Model):
    __tablename__ = "patient_profiles"

    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False
    )

    date_of_birth = db.Column(db.Date)
    gender = db.Column(db.String(20))

    symptoms = db.relationship(
        "SymptomLog",
        backref="patient",
        cascade="all, delete-orphan"
    )


# Doctor profile
class DoctorProfile(db.Model):
    __tablename__ = "doctor_profiles"

    id = db.Column(db.Integer, primary_key=True)

    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False
    )

    specialization = db.Column(db.String(100))
    license_number = db.Column(db.String(100), unique=True)
    is_verified = db.Column(db.Boolean, default=False, nullable=False)


# Doctor-patient connection
class DoctorPatient(db.Model):
    __tablename__ = "doctor_patient"

    id = db.Column(db.Integer, primary_key=True)

    patient_id = db.Column(
        db.Integer,
        db.ForeignKey("patient_profiles.id", ondelete="CASCADE"),
        nullable=False
    )

    doctor_id = db.Column(
        db.Integer,
        db.ForeignKey("doctor_profiles.id", ondelete="CASCADE"),
        nullable=False
    )

    status = db.Column(
        db.String(10),
        default="pending",
        nullable=False
    )

    requested_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    responded_at = db.Column(db.DateTime)

    __table_args__ = (
        db.UniqueConstraint(
            "patient_id",
            "doctor_id",
            name="unique_doctor_patient"
        ),
        db.CheckConstraint(
            "status IN ('pending', 'accepted', 'rejected', 'revoked')"
        )
    )


# Patient symptom logs
class SymptomLog(db.Model):
    __tablename__ = "symptom_logs"

    id = db.Column(db.Integer, primary_key=True)

    patient_id = db.Column(
        db.Integer,
        db.ForeignKey("patient_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True
    )

    description = db.Column(db.Text, nullable=False)

    severity = db.Column(
        db.Integer,
        nullable=False
    )

    timestamp = db.Column(db.DateTime, nullable=False)

    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )

    __table_args__ = (
        db.CheckConstraint(
            "severity BETWEEN 1 AND 10",
            name="valid_symptom_severity"
        ),
        db.Index(
            "idx_patient_timestamp",
            "patient_id",
            "timestamp"
        )
    )


# Doctor clinical notes
class DoctorNote(db.Model):
    __tablename__ = "doctor_notes"

    id = db.Column(db.Integer, primary_key=True)

    doctor_id = db.Column(
        db.Integer,
        db.ForeignKey("doctor_profiles.id", ondelete="CASCADE"),
        nullable=False
    )

    patient_id = db.Column(
        db.Integer,
        db.ForeignKey("patient_profiles.id", ondelete="CASCADE"),
        nullable=False
    )

    note = db.Column(db.Text, nullable=False)

    created_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False
    )
