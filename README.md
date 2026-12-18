# Online Support Ticket Management System

## Description and objectives
This FastAPI application manages support tickets with session authentication, role-based access control, Pydantic v2 validation, SQLAlchemy persistence, caching, logging, and isolated Pytest coverage.

## Technologies
FastAPI, SQLite, SQLAlchemy 2, Pydantic 2, Starlette `SessionMiddleware`, passlib/bcrypt, python-dotenv, and Pytest/TestClient.

## Folder structure
`main.py` defines the API and handlers; `database.py` configures SQLAlchemy; `models.py` contains exactly two tables; `schemas.py` defines Pydantic models; `auth.py` handles passwords and dependencies; `crud.py` contains database operations; `cache.py` implements TTL caching; `logging_config.py` configures logs; `seed_admin.py` seeds the administrator; `tests/` contains all tests.

## Database relationship
`User.tickets` is one-to-many with `SupportTicket.owner`. Each ticket is owned by one user through `support_tickets.user_id -> users.id`.

## PowerShell setup
```powershell
cd C:\Users\prane\Downloads\FastAPI\SupportTicketManagement
py -m venv venv
.\venv\Scripts\Activate.ps1
py -m pip install -r requirements.txt
copy .env.example .env
```

## Environment variables
Set `SESSION_SECRET`, `ADMIN_NAME`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`, and optionally `DATABASE_URL` in `.env`. `SESSION_SECRET` is required; the application fails at startup if it is missing. Keep the same secret across restarts to preserve existing signed sessions. Relative SQLite database paths resolve from the project directory so the app and seeder use the same file. Never commit `.env`.

## Run and documentation
```powershell
py seed_admin.py
py -m uvicorn main:app --reload --port 8000
```
Open `http://127.0.0.1:8000/docs`.

## Normal users and admin setup
Register normal users through `POST /register`. Public registration always assigns `role=user`; an attempted `role=admin` field is rejected. Seed the only public seed account using `seed_admin.py` with environment variables.

## Sessions and Swagger
Login creates a signed session cookie. Swagger browser actions share a cookie context. Call `POST /logout` to clear it. Cookie data is kept in the session only; the application stores only `user_id` and `role` in the session data.

## Authorization
Normal users may create and manage only their own tickets. Every cross-user ticket request returns `403 {"detail":"You do not have permission to access this resource"}`. Normal users cannot use `/admin/*` or user-only administrator operations. Administrators can view/update/delete any ticket and cannot use normal-user dashboard or ticket creation.

## Features
The API provides registration/login/logout, user and admin dashboards, ticket CRUD and partial updates, strict Pydantic validation, safe 401/403/404/409/422/500 responses, SQLAlchemy error handling, cache isolation, and real application logging.

## Cache
Ticket lists use `tickets:user:{user_id}` with a 60-second TTL. Each owner has an isolated cache entry; create, update, patch, delete, and admin changes invalidate the owner's entry.

## Tests
```powershell
py -m pytest -v
py -m pytest tests/test_mocking.py -v
```
Tests use an isolated in-memory SQLite database and `TestClient`. MagicMock tests replace dependencies and assert status, returned data, and mock calls.

## Scenario-to-evidence map
The tests cover P1-P17-style positive flows, N1-N25-style negative authorization and validation flows, session behavior, and named E01-E06 controlled exception flows.
