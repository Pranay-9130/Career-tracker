"""Helper script to create the initial personal user account securely.

Usage:
    python setup_user.py
"""
import getpass
import sys
from app.config import get_settings
from app.database import SessionLocal
from app.models.user import User, UserSettings, ApplicationGoal
from app.utils.security import hash_password


def main():
    settings = get_settings()
    db = SessionLocal()
    try:
        existing = db.query(User).first()
        if existing:
            print(f"A personal account already exists ({existing.email}).")
            print("Public registration is disabled. Use the Settings page to change your password.")
            sys.exit(0)

        print("=== CareerTrack Personal Account Setup ===")
        email = input("Email address: ").strip()
        if not email or "@" not in email:
            print("Invalid email address.")
            sys.exit(1)

        full_name = input("Full name: ").strip() or "CareerTrack User"
        password = getpass.getpass("Password (min 8 chars): ")
        confirm = getpass.getpass("Confirm password: ")

        if len(password) < 8:
            print("Password must be at least 8 characters.")
            sys.exit(1)
        if password != confirm:
            print("Passwords do not match.")
            sys.exit(1)

        user = User(
            email=email.lower(),
            full_name=full_name,
            password_hash=hash_password(password),
            is_active=True,
        )
        db.add(user)
        db.flush()

        db.add(UserSettings(user_id=user.id, timezone=settings.TIMEZONE))
        db.add(ApplicationGoal(user_id=user.id))
        db.commit()
        print(f"Account created successfully for {user.email}.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
