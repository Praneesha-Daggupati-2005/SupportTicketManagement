from sqlalchemy.orm import Session
from sqlalchemy import or_
from models import User, SupportTicket
from auth import hash_password


def get_user_by_email(db: Session, email: str):
    return db.query(User).filter(User.email == email).first()


def create_user(db: Session, name: str, email: str, password: str):
    user = User(name=name, email=email, password=hash_password(password), role="user", is_active=True)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def create_ticket(db: Session, user_id: int, data):
    ticket = SupportTicket(**data.model_dump(), user_id=user_id)
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return ticket
