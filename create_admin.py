
import sys
from werkzeug.security import generate_password_hash
from app import app
from models import db, User


def create_admin():

    if len(sys.argv) != 3:
        print("Usage: python create_admin.py <username> <password>")
        return

    username = sys.argv[1]
    password = sys.argv[2]

    if len(password) < 8:
        print("Password must contain at least 8 characters.")
        return

    with app.app_context():

        if User.query.filter_by(email=username.lower()).first():
            print("User already exists.")
            return

        admin = User(
            name=username,
            email=username.lower(),
            password_hash=generate_password_hash(password),
            role="admin",
            is_active=True
        )

        try:
            db.session.add(admin)
            db.session.commit()
            print("Admin created successfully!")

        except Exception as e:
            db.session.rollback()
            print("Error:", e)


if __name__ == "__main__":
    create_admin()
