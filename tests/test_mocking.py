from types import SimpleNamespace
from unittest.mock import MagicMock
from sqlalchemy.exc import SQLAlchemyError

from main import app
from database import get_db
from auth import get_current_user
import main as main_module


def ticket_object():
    now = __import__("datetime").datetime.utcnow()
    return SimpleNamespace(id=1, title="Mock ticket", description="Mock description",
                           category="Technical", priority="High", status="Open",
                           user_id=1, created_at=now, updated_at=now)


def test_mocked_get_success(client):
    mock_db = MagicMock(name="mock_db")
    ticket = ticket_object()
    mock_db.query.return_value.filter.return_value.first.return_value = ticket
    app.dependency_overrides[get_db] = lambda: iter([mock_db]).__next__()
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=1, name="Mock", email="mock@example.com", role="user", is_active=True)
    try:
        response = client.get("/tickets/1")
        assert response.status_code == 200
        assert response.json()["id"] == 1
        assert response.json()["title"] == "Mock ticket"
        mock_db.query.assert_called_once()
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)


def test_mocked_get_not_found(client):
    mock_db = MagicMock(name="mock_db")
    mock_db.query.return_value.filter.return_value.first.return_value = None
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=1, name="Mock", role="user", is_active=True)
    try:
        response = client.get("/tickets/99")
        assert response.status_code == 404
        assert response.json() == {"detail": "Ticket not found"}
        mock_db.query.assert_called_once()
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)


def test_mocked_post_creation(client, monkeypatch):
    mock_db = MagicMock(name="mock_db")
    mock_create = MagicMock(return_value=ticket_object())
    monkeypatch.setattr(main_module.crud, "create_ticket", mock_create)
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=1, name="Mock", role="user", is_active=True)
    try:
        response = client.post("/tickets", json={
            "title": "Mock ticket", "description": "Mock description",
            "category": "Technical", "priority": "High"})
        assert response.status_code == 201
        assert response.json()["title"] == "Mock ticket"
        mock_create.assert_called_once()
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)


def test_mocked_exception(client):
    mock_db = MagicMock(name="mock_db")
    mock_db.query.side_effect = RuntimeError("controlled dependency failure")
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=1, name="Mock", role="user", is_active=True)
    try:
        response = client.get("/tickets/1")
        assert response.status_code == 500
        assert response.json() == {"detail": "An unexpected error occurred"}
        mock_db.query.assert_called_once()
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)


def test_E01_db_failure_on_ticket_creation(client):
    mock_db = MagicMock(name="db")
    mock_db.commit.side_effect = SQLAlchemyError("controlled database failure")
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=1, name="Mock", role="user", is_active=True)
    try:
        response = client.post("/tickets", json={
            "title": "T", "description": "D", "category": "General", "priority": "Low"})
        assert response.status_code == 500
        assert response.json() == {"detail": "An unexpected error occurred"}
        mock_db.commit.assert_called_once()
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)


def test_E02_db_failure_on_ticket_retrieval(client):
    mock_db = MagicMock(name="db")
    mock_db.query.side_effect = SQLAlchemyError("controlled database failure")
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=1, name="Mock", role="user", is_active=True)
    try:
        response = client.get("/tickets/1")
        assert response.status_code == 500
        assert response.json() == {"detail": "An unexpected error occurred"}
        mock_db.query.assert_called_once()
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)


def test_E03_unexpected_exception_on_update(client):
    mock_db = MagicMock(name="db")
    mock_db.query.side_effect = RuntimeError("controlled update failure")
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=1, name="Mock", role="user", is_active=True)
    try:
        response = client.put("/tickets/1", json={
            "title": "T", "description": "D", "category": "General", "priority": "Low"})
        assert response.status_code == 500
        assert response.json() == {"detail": "An unexpected error occurred"}
        mock_db.query.assert_called_once()
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)


def test_E04_unexpected_exception_on_delete(client):
    mock_db = MagicMock(name="db")
    mock_db.query.side_effect = RuntimeError("controlled delete failure")
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=1, name="Mock", role="user", is_active=True)
    try:
        response = client.delete("/tickets/1")
        assert response.status_code == 500
        assert response.json() == {"detail": "An unexpected error occurred"}
        mock_db.query.assert_called_once()
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)


def test_E05_mocked_dependency_raises(client):
    mock_db = MagicMock(name="db")
    mock_db.query.side_effect = RuntimeError("controlled exception")
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=1, name="Mock", role="user", is_active=True)
    try:
        response = client.get("/tickets/1")
        assert response.status_code == 500
        assert response.json() == {"detail": "An unexpected error occurred"}
        mock_db.query.assert_called_once()
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)


def test_E06_db_session_dependency_fails(client):
    def failing_db():
        raise RuntimeError("controlled db session failure")
    app.dependency_overrides[get_db] = failing_db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(
        id=1, name="Mock", role="user", is_active=True)
    try:
        response = client.get("/tickets/1")
        assert response.status_code == 500
        assert response.json() == {"detail": "An unexpected error occurred"}
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(get_current_user, None)
