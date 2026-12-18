import os

import pytest
from starlette.middleware.sessions import SessionMiddleware

from database import DATABASE_URL
from main import app, get_session_secret
from seed_admin import (
    DATABASE_URL as SEED_DATABASE_URL,
    ensure_admin,
    validate_configuration,
)
from models import User


def test_session_secret_is_required_and_stable(monkeypatch):
    configured_secret = get_session_secret()
    middleware = next(
        item for item in app.user_middleware if item.cls is SessionMiddleware
    )
    assert middleware.kwargs["secret_key"] == configured_secret

    monkeypatch.delenv("SESSION_SECRET", raising=False)
    with pytest.raises(RuntimeError, match="SESSION_SECRET must be configured"):
        get_session_secret()
    with pytest.raises(RuntimeError, match="SESSION_SECRET must be configured"):
        validate_configuration()

    monkeypatch.setenv("SESSION_SECRET", "stable-test-session-secret")
    assert get_session_secret() == "stable-test-session-secret"
    assert get_session_secret() == "stable-test-session-secret"


def test_seed_and_application_share_database_url():
    assert SEED_DATABASE_URL == DATABASE_URL
    assert DATABASE_URL
    assert os.getenv("SESSION_SECRET")


def test_admin_seeding_is_idempotent(db_session):
    first = ensure_admin(db_session, "Admin", "admin@example.com", "adminpassword")
    first_id = first.id
    second = ensure_admin(db_session, "Admin", "admin@example.com", "adminpassword")

    assert second.id == first_id
    assert db_session.query(User).filter(User.role == "admin").count() == 1
