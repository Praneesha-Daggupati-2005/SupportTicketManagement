import os
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().with_name(".env"))

from fastapi import FastAPI, Depends, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.sessions import SessionMiddleware
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from database import engine, Base, get_db
from models import User, SupportTicket
import schemas
import crud
from auth import get_current_user, require_user, require_admin, verify_password
from logging_config import configure_logging
import cache


logger = configure_logging()
app = FastAPI(title="Online Support Ticket Management System", version="1.0.0")


def get_session_secret() -> str:
    secret = os.getenv("SESSION_SECRET")
    if not secret or not secret.strip():
        raise RuntimeError("SESSION_SECRET must be configured in the environment")
    return secret


app.add_middleware(
    SessionMiddleware,
    secret_key=get_session_secret(),
)

Base.metadata.create_all(bind=engine)

FORBIDDEN_DETAIL = "You do not have permission to access this resource"
AUTH_DETAIL = "Authentication required"
NOT_FOUND_DETAIL = "Ticket not found"
SAFE_ERROR_DETAIL = "An unexpected error occurred"


def cache_key(user_id: int) -> str:
    return f"tickets:user:{user_id}"


def ticket_response(ticket: SupportTicket) -> dict:
    return {
        "id": ticket.id, "title": ticket.title, "description": ticket.description,
        "category": ticket.category, "priority": ticket.priority, "status": ticket.status,
        "user_id": ticket.user_id, "created_at": ticket.created_at,
        "updated_at": ticket.updated_at,
    }


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    raw_errors = exc.errors()
    sensitive_names = {"password", "password_hash", "session_secret", "secret"}
    locations = [
        str(error["loc"][-1])
        for error in raw_errors
        if str(error["loc"][-1]).lower() not in sensitive_names
    ]
    logger.warning("Request validation failure; fields=%s", ",".join(locations))
    safe_errors = [
        {"type": error["type"], "loc": list(error["loc"]), "msg": error["msg"]}
        for error in raw_errors
    ]
    return JSONResponse(status_code=422, content={"detail": safe_errors})


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    if exc.status_code == 401:
        logger.warning("Unauthorized access: %s %s", request.method, request.url.path)
    elif exc.status_code == 403:
        logger.warning("Forbidden access: %s %s", request.method, request.url.path)
    elif exc.status_code == 404:
        logger.warning("Ticket not found: %s %s", request.method, request.url.path)
    elif exc.status_code >= 500:
        logger.error("HTTP error %s: %s", exc.status_code, request.url.path)
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})


@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception):
    logger.error("Unexpected exception", exc_info=True)
    return JSONResponse(status_code=500, content={"detail": SAFE_ERROR_DETAIL})


@app.post("/register", response_model=schemas.UserResponse, status_code=201, tags=["Authentication"], summary="Register normal user")
def register(payload: schemas.UserRegister, db: Session = Depends(get_db)):
    try:
        if crud.get_user_by_email(db, str(payload.email)):
            logger.warning("Duplicate email registration attempt")
            raise HTTPException(status_code=409, detail="Email already registered")
        user = crud.create_user(db, payload.name, str(payload.email), payload.password)
        logger.info("User registered: user_id=%s", user.id)
        return user
    except HTTPException:
        raise
    except SQLAlchemyError:
        db.rollback()
        logger.error("Database failure during registration")
        raise HTTPException(status_code=500, detail=SAFE_ERROR_DETAIL)
    except Exception:
        db.rollback()
        logger.error("Unexpected exception during registration", exc_info=True)
        raise HTTPException(status_code=500, detail=SAFE_ERROR_DETAIL)


@app.post("/login", response_model=schemas.MessageResponse, tags=["Authentication"], summary="Login and create session")
def login(payload: schemas.UserLogin, request: Request, db: Session = Depends(get_db)):
    user = crud.get_user_by_email(db, str(payload.email))
    if not user or not verify_password(payload.password, user.password):
        logger.warning("Failed login attempt")
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if not user.is_active:
        logger.warning("Failed login attempt for inactive account")
        raise HTTPException(status_code=401, detail="Invalid email or password")
    request.session.clear()
    request.session["user_id"] = user.id
    request.session["role"] = user.role
    logger.info("Login success: user_id=%s role=%s", user.id, user.role)
    return {"message": "Login successful"}


@app.post("/logout", response_model=schemas.MessageResponse, tags=["Authentication"], summary="Clear session")
def logout(request: Request, user: User = Depends(get_current_user)):
    request.session.clear()
    logger.info("Logout success: user_id=%s", user.id)
    return {"message": "Logout successful"}


@app.get("/dashboard", response_model=schemas.UserDashboardResponse, tags=["Users"], summary="Normal user dashboard")
def dashboard(user: User = Depends(require_user), db: Session = Depends(get_db)):
    tickets = db.query(SupportTicket).filter(SupportTicket.user_id == user.id).order_by(SupportTicket.created_at.desc()).all()
    recent = tickets[:5]
    return {
        "user_id": user.id,
        "user_name": user.name,
        "welcome_message": f"Welcome {user.name}! Your user ID is {user.id}.",
        "total_tickets": len(tickets),
        "open_tickets": sum(t.status == "Open" for t in tickets),
        "in_progress_tickets": sum(t.status == "In Progress" for t in tickets),
        "resolved_tickets": sum(t.status == "Resolved" for t in tickets),
        "recent_tickets": recent,
    }


@app.post("/tickets", response_model=schemas.TicketResponse, status_code=201, tags=["Tickets"], summary="Create ticket")
def create_ticket(payload: schemas.TicketCreate, user: User = Depends(require_user), db: Session = Depends(get_db)):
    try:
        ticket = crud.create_ticket(db, user.id, payload)
        cache.invalidate(cache_key(user.id))
        logger.info("Ticket created: ticket_id=%s user_id=%s", ticket.id, user.id)
        return ticket
    except SQLAlchemyError:
        db.rollback()
        logger.error("Database failure on ticket creation")
        raise HTTPException(status_code=500, detail=SAFE_ERROR_DETAIL)
    except HTTPException:
        raise
    except Exception:
        db.rollback()
        logger.error("Unexpected exception on ticket creation", exc_info=True)
        raise HTTPException(status_code=500, detail=SAFE_ERROR_DETAIL)


@app.get("/tickets", response_model=list[schemas.TicketResponse], tags=["Tickets"], summary="List own tickets")
def list_tickets(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    key = cache_key(user.id)
    cached = cache.get(key)
    if cached is not None:
        logger.info("Tickets cache hit: user_id=%s", user.id)
        return cached
    logger.info("Tickets cache miss: user_id=%s", user.id)
    try:
        query = db.query(SupportTicket).filter(SupportTicket.user_id == user.id)
        tickets = query.order_by(SupportTicket.created_at.desc()).all()
        result = [ticket_response(ticket) for ticket in tickets]
        cache.set(key, result)
        logger.info("Tickets retrieved: user_id=%s count=%s", user.id, len(result))
        return result
    except SQLAlchemyError:
        db.rollback()
        logger.error("Database failure on ticket retrieval")
        raise HTTPException(status_code=500, detail=SAFE_ERROR_DETAIL)
    except Exception:
        db.rollback()
        logger.error("Unexpected exception on ticket retrieval", exc_info=True)
        raise HTTPException(status_code=500, detail=SAFE_ERROR_DETAIL)


def authorize_ticket(ticket: SupportTicket | None, user: User):
    if ticket is None:
        logger.warning("Ticket not found")
        raise HTTPException(status_code=404, detail=NOT_FOUND_DETAIL)
    if user.role == "user" and ticket.user_id != user.id:
        raise HTTPException(status_code=403, detail=FORBIDDEN_DETAIL)


@app.get("/tickets/{ticket_id}", response_model=schemas.TicketResponse, tags=["Tickets"], summary="Get ticket")
def get_ticket(ticket_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        ticket = db.query(SupportTicket).filter(SupportTicket.id == ticket_id).first()
        authorize_ticket(ticket, user)
        logger.info("Ticket retrieved: ticket_id=%s user_id=%s", ticket_id, user.id)
        return ticket
    except HTTPException:
        raise
    except SQLAlchemyError:
        db.rollback()
        logger.error("Database failure on ticket retrieval")
        raise HTTPException(status_code=500, detail=SAFE_ERROR_DETAIL)
    except Exception:
        db.rollback()
        logger.error("Unexpected exception on ticket retrieval", exc_info=True)
        raise HTTPException(status_code=500, detail=SAFE_ERROR_DETAIL)


@app.put("/tickets/{ticket_id}", response_model=schemas.TicketResponse, tags=["Tickets"], summary="Fully update ticket")
def put_ticket(ticket_id: int, payload: schemas.TicketUpdatePut, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        ticket = db.query(SupportTicket).filter(SupportTicket.id == ticket_id).first()
        authorize_ticket(ticket, user)
        for field, value in payload.model_dump().items():
            setattr(ticket, field, value)
        ticket.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(ticket)
        cache.invalidate(cache_key(ticket.user_id))
        logger.info("Ticket updated: ticket_id=%s user_id=%s", ticket.id, user.id)
        return ticket
    except HTTPException:
        raise
    except SQLAlchemyError:
        db.rollback()
        logger.error("Database failure on ticket update")
        raise HTTPException(status_code=500, detail=SAFE_ERROR_DETAIL)
    except Exception:
        db.rollback()
        logger.error("Unexpected exception on ticket update", exc_info=True)
        raise HTTPException(status_code=500, detail=SAFE_ERROR_DETAIL)


@app.patch("/tickets/{ticket_id}", response_model=schemas.TicketResponse, tags=["Tickets"], summary="Partially update ticket")
def patch_ticket(ticket_id: int, payload: schemas.TicketPatch, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        ticket = db.query(SupportTicket).filter(SupportTicket.id == ticket_id).first()
        authorize_ticket(ticket, user)
        for field, value in payload.model_dump(exclude_unset=True).items():
            setattr(ticket, field, value)
        ticket.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(ticket)
        cache.invalidate(cache_key(ticket.user_id))
        logger.info("Ticket updated: ticket_id=%s user_id=%s", ticket.id, user.id)
        return ticket
    except HTTPException:
        raise
    except SQLAlchemyError:
        db.rollback()
        logger.error("Database failure on ticket update")
        raise HTTPException(status_code=500, detail=SAFE_ERROR_DETAIL)
    except Exception:
        db.rollback()
        logger.error("Unexpected exception on ticket update", exc_info=True)
        raise HTTPException(status_code=500, detail=SAFE_ERROR_DETAIL)


@app.delete("/tickets/{ticket_id}", response_model=schemas.MessageResponse, tags=["Tickets"], summary="Delete ticket")
def delete_ticket(ticket_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    try:
        ticket = db.query(SupportTicket).filter(SupportTicket.id == ticket_id).first()
        authorize_ticket(ticket, user)
        owner_id = ticket.user_id
        db.delete(ticket)
        db.commit()
        cache.invalidate(cache_key(owner_id))
        logger.info("Ticket deleted: ticket_id=%s user_id=%s", ticket_id, user.id)
        return {"message": "Ticket deleted successfully"}
    except HTTPException:
        raise
    except SQLAlchemyError:
        db.rollback()
        logger.error("Database failure on ticket deletion")
        raise HTTPException(status_code=500, detail=SAFE_ERROR_DETAIL)
    except Exception:
        db.rollback()
        logger.error("Unexpected exception on ticket deletion", exc_info=True)
        raise HTTPException(status_code=500, detail=SAFE_ERROR_DETAIL)


@app.get("/admin/dashboard", response_model=schemas.AdminDashboardResponse, tags=["Administration"], summary="Admin dashboard")
def admin_dashboard(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    tickets = db.query(SupportTicket).all()
    logger.info("Admin viewed dashboard: admin_id=%s", admin.id)
    return {
        "total_users": db.query(User).count(),
        "total_tickets": len(tickets),
        "open": sum(t.status == "Open" for t in tickets),
        "in_progress": sum(t.status == "In Progress" for t in tickets),
        "resolved": sum(t.status == "Resolved" for t in tickets),
        "closed": sum(t.status == "Closed" for t in tickets),
    }


@app.get("/admin/users", response_model=list[schemas.UserResponse], tags=["Administration"], summary="List all users")
def admin_users(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    users = db.query(User).all()
    logger.info("Admin viewed users: admin_id=%s count=%s", admin.id, len(users))
    return users


@app.get("/admin/tickets", response_model=list[schemas.AdminTicketResponse], tags=["Administration"], summary="List all tickets")
def admin_tickets(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    tickets = db.query(SupportTicket).all()
    result = [{
        "id": t.id, "title": t.title, "category": t.category, "priority": t.priority,
        "status": t.status, "user_id": t.owner.id, "user_name": t.owner.name, "user_email": t.owner.email,
    } for t in tickets]
    logger.info("Admin viewed tickets: admin_id=%s count=%s", admin.id, len(tickets))
    return result


@app.patch("/admin/tickets/{ticket_id}", response_model=schemas.AdminTicketResponse, tags=["Administration"], summary="Update ticket status or priority")
def admin_patch_ticket(ticket_id: int, payload: schemas.AdminTicketPatch, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    try:
        ticket = db.query(SupportTicket).filter(SupportTicket.id == ticket_id).first()
        if ticket is None:
            logger.warning("Ticket not found")
            raise HTTPException(status_code=404, detail=NOT_FOUND_DETAIL)
        for field, value in payload.model_dump(exclude_unset=True).items():
            setattr(ticket, field, value)
        ticket.updated_at = datetime.utcnow()
        db.commit()
        db.refresh(ticket)
        cache.invalidate(cache_key(ticket.user_id))
        logger.info("Admin updated ticket: admin_id=%s ticket_id=%s status=%s priority=%s",
                    admin.id, ticket.id, ticket.status, ticket.priority)
        return {
            "id": ticket.id, "title": ticket.title, "category": ticket.category,
            "priority": ticket.priority, "status": ticket.status, "user_id": ticket.owner.id,
            "user_name": ticket.owner.name, "user_email": ticket.owner.email,
        }
    except HTTPException:
        raise
    except SQLAlchemyError:
        db.rollback()
        logger.error("Database failure on admin ticket update")
        raise HTTPException(status_code=500, detail=SAFE_ERROR_DETAIL)
    except Exception:
        db.rollback()
        logger.error("Unexpected exception on admin ticket update", exc_info=True)
        raise HTTPException(status_code=500, detail=SAFE_ERROR_DETAIL)


@app.delete("/admin/tickets/{ticket_id}", response_model=schemas.MessageResponse, tags=["Administration"], summary="Admin delete ticket")
def admin_delete_ticket(ticket_id: int, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    try:
        ticket = db.query(SupportTicket).filter(SupportTicket.id == ticket_id).first()
        if ticket is None:
            logger.warning("Ticket not found")
            raise HTTPException(status_code=404, detail=NOT_FOUND_DETAIL)
        owner_id = ticket.user_id
        db.delete(ticket)
        db.commit()
        cache.invalidate(cache_key(owner_id))
        logger.info("Admin deleted ticket: admin_id=%s ticket_id=%s", admin.id, ticket_id)
        return {"message": "Ticket deleted successfully"}
    except HTTPException:
        raise
    except SQLAlchemyError:
        db.rollback()
        logger.error("Database failure on admin ticket deletion")
        raise HTTPException(status_code=500, detail=SAFE_ERROR_DETAIL)
    except Exception:
        db.rollback()
        logger.error("Unexpected exception on admin ticket deletion", exc_info=True)
        raise HTTPException(status_code=500, detail=SAFE_ERROR_DETAIL)
