from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session
from passlib.context import CryptContext
from database import get_db
from models import User


pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return pwd_context.verify(password, password_hash)


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    user_id = request.session.get("user_id")
    role = request.session.get("role")
    if user_id is None or role is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    user = db.query(User).filter(User.id == user_id).first()
    if not user or not user.is_active or user.role != role:
        raise HTTPException(status_code=401, detail="Authentication required")
    return user


def require_user(user: User = Depends(get_current_user)) -> User:
    if user.role != "user":
        raise HTTPException(status_code=403, detail="You do not have permission to access this resource")
    return user


def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise HTTPException(status_code=403, detail="You do not have permission to access this resource")
    return user
