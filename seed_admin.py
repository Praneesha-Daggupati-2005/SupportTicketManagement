import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().with_name(".env"))

from sqlalchemy.orm import Session

from database import DATABASE_URL, engine, SessionLocal, Base
from models import User
from auth import hash_password


def validate_configuration() -> None:
    if not os.getenv("SESSION_SECRET") or not os.getenv("SESSION_SECRET", "").strip():
        raise RuntimeError("SESSION_SECRET must be configured in the environment")
    if not DATABASE_URL or not DATABASE_URL.strip():
        raise RuntimeError("DATABASE_URL must be configured")


def ensure_admin(db: Session, name: str, email: str, password: str) -> User:
    """Create or refresh the single configured administrator account."""
    email_owner = db.query(User).filter(User.email == email).first()
    administrators = db.query(User).filter(User.role == "admin").all()
    if len(administrators) > 1:
        raise RuntimeError("Multiple administrator accounts already exist")

    admin = administrators[0] if administrators else None
    if admin and email_owner and email_owner.id != admin.id:
        raise RuntimeError("ADMIN_EMAIL is already assigned to another account")

    if admin is None:
        admin = email_owner or User(email=email)
        db.add(admin)

    admin.name = name
    admin.email = email
    admin.password = hash_password(password)
    admin.role = "admin"
    admin.is_active = True
    db.commit()
    db.refresh(admin)
    return admin


def seed_admin():
    validate_configuration()
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        name = os.getenv("ADMIN_NAME")
        email = os.getenv("ADMIN_EMAIL")
        password = os.getenv("ADMIN_PASSWORD")
        if not all([name, email, password]):
            raise RuntimeError("ADMIN_NAME, ADMIN_EMAIL and ADMIN_PASSWORD are required")
        ensure_admin(db, name, email, password)
        print("Admin account seeded successfully")
    finally:
        db.close()


if __name__ == "__main__":
    seed_admin()
