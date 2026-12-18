import os
from dotenv import load_dotenv
from sqlalchemy import text
from database import engine, SessionLocal, Base
from models import User
from auth import hash_password


load_dotenv()


def seed_admin():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        name = os.getenv("ADMIN_NAME")
        email = os.getenv("ADMIN_EMAIL")
        password = os.getenv("ADMIN_PASSWORD")
        if not all([name, email, password]):
            raise RuntimeError("ADMIN_NAME, ADMIN_EMAIL and ADMIN_PASSWORD are required")
        existing = db.query(User).filter(User.email == email).first()
        if existing:
            existing.name = name
            existing.password = hash_password(password)
            existing.role = "admin"
            existing.is_active = True
        else:
            db.add(User(name=name, email=email, password=hash_password(password),
                        role="admin", is_active=True))
        db.commit()
        print("Admin account seeded successfully")
    finally:
        db.close()


if __name__ == "__main__":
    seed_admin()
