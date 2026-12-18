from datetime import datetime

from auth import hash_password
from models import User, SupportTicket
from main import app
from database import get_db
import cache


def register(client, name="Alice", email="alice@example.com", password="password123", role=None):
    body = {"name": name, "email": email, "password": password}
    if role is not None:
        body["role"] = role
    return client.post("/register", json=body)


def login(client, email="alice@example.com", password="password123"):
    return client.post("/login", json={"email": email, "password": password})


def seed_admin(db_session):
    admin = User(name="Admin", email="admin@example.com",
                 password=hash_password("adminpassword"), role="admin", is_active=True)
    db_session.add(admin)
    db_session.commit()
    db_session.refresh(admin)
    return admin


def create_ticket(client, title="Printer issue", description="Printer is offline",
                  category="Technical", priority="High"):
    return client.post("/tickets", json={
        "title": title, "description": description,
        "category": category, "priority": priority,
    })


def test_register_login_create_list_get_put_patch_delete(client):
    r = register(client)
    assert r.status_code == 201
    assert r.json()["role"] == "user"
    assert "password" not in r.text and "$2" not in r.text

    r = login(client)
    assert r.status_code == 200
    r = create_ticket(client)
    assert r.status_code == 201
    ticket_id = r.json()["id"]

    r = client.get("/tickets")
    assert r.status_code == 200
    assert len(r.json()) == 1
    r = client.get(f"/tickets/{ticket_id}")
    assert r.status_code == 200

    r = client.put(f"/tickets/{ticket_id}", json={
        "title": "Updated", "description": "Updated description",
        "category": "Billing", "priority": "Low",
    })
    assert r.status_code == 200
    assert r.json()["title"] == "Updated"

    r = client.patch(f"/tickets/{ticket_id}", json={"priority": "Medium"})
    assert r.status_code == 200
    assert r.json()["title"] == "Updated"
    assert r.json()["description"] == "Updated description"
    assert r.json()["priority"] == "Medium"

    r = client.delete(f"/tickets/{ticket_id}")
    assert r.status_code == 200
    assert client.get(f"/tickets/{ticket_id}").status_code == 404


def test_failed_login_duplicate_invalid_and_password_validation(client):
    register(client)
    r = client.post("/login", json={"email": "alice@example.com", "password": "wrongpassword"})
    assert r.status_code == 401
    assert r.json() == {"detail": "Invalid email or password"}
    r = client.post("/login", json={"email": "unknown@example.com", "password": "password123"})
    assert r.status_code == 401
    assert r.json() == {"detail": "Invalid email or password"}

    r = register(client)
    assert r.status_code == 409
    assert r.json() == {"detail": "Email already registered"}
    assert register(client, email="not-an-email").status_code == 422
    assert register(client, name="", email="empty@example.com").status_code == 422
    assert register(client, email="short@example.com", password="short").status_code == 422

    r = client.post("/register", json={"name": "Not Admin", "email": "normal@example.com",
                                       "password": "password123", "role": "admin"})
    assert r.status_code == 422


def test_missing_fields_ticket_validation_and_empty_patch(client):
    register(client)
    login(client)
    assert client.post("/tickets", json={}).status_code == 422
    assert client.post("/tickets", json={"title": "", "description": "D",
                                         "category": "Technical", "priority": "Low"}).status_code == 422
    assert client.post("/tickets", json={"title": "T", "description": "",
                                         "category": "Technical", "priority": "Low"}).status_code == 422
    assert client.post("/tickets", json={"title": "T", "description": "D",
                                         "category": "Technical", "priority": "Urgent"}).status_code == 422
    assert client.post("/tickets", json={"title": "T", "description": "D",
                                         "category": "Other", "priority": "Low"}).status_code == 422
    assert client.patch("/tickets/1", json={}).status_code == 422


def test_ticket_patch_rejects_nulls_and_invalid_values(client):
    register(client)
    login(client)
    ticket = create_ticket(client).json()
    ticket_id = ticket["id"]

    invalid_payloads = [
        {"title": None},
        {"description": None},
        {"description": ""},
        {"category": None},
        {"category": "Accounts"},
        {"priority": None},
        {"priority": "Urgent"},
    ]
    for payload in invalid_payloads:
        response = client.patch(f"/tickets/{ticket_id}", json=payload)
        assert response.status_code == 422

    unchanged = client.get(f"/tickets/{ticket_id}").json()
    assert unchanged["title"] == ticket["title"]
    assert unchanged["description"] == ticket["description"]
    assert unchanged["category"] == ticket["category"]
    assert unchanged["priority"] == ticket["priority"]


def test_non_existing_and_no_auth(client):
    assert client.get("/tickets").status_code == 401
    assert client.get("/admin/dashboard").status_code == 401
    assert client.get("/admin/users").status_code == 401
    register(client)
    login(client)
    for method in ("get", "put", "patch", "delete"):
        if method == "get":
            r = getattr(client, method)(" /tickets/999".strip())
        elif method == "delete":
            r = getattr(client, method)(f"/tickets/999")
        else:
            r = getattr(client, method)(f"/tickets/999",
                                        json={"title": "A", "description": "B",
                                              "category": "General", "priority": "Low"} if method == "put"
                                        else {"priority": "High"})
        assert r.status_code == 404
    assert client.get("/tickets/not-a-number").status_code == 422


def test_cross_user_and_admin_permissions(client, db_session):
    register(client, name="Alice", email="alice@example.com")
    login(client)
    ticket = create_ticket(client).json()
    client.post("/logout")
    register(client, name="Bob", email="bob@example.com")
    login(client, "bob@example.com")
    assert client.get(f"/tickets/{ticket['id']}").status_code == 403
    assert client.put(f"/tickets/{ticket['id']}", json={
        "title": "X", "description": "Y", "category": "General", "priority": "Low"}).status_code == 403
    assert client.patch(f"/tickets/{ticket['id']}", json={"priority": "High"}).status_code == 403
    assert client.delete(f"/tickets/{ticket['id']}").status_code == 403
    assert client.get("/admin/dashboard").status_code == 403
    assert client.get("/admin/users").status_code == 403
    assert client.get("/admin/tickets").status_code == 403

    seed_admin(db_session)
    client.post("/logout")
    r = client.post("/login", json={"email": "admin@example.com", "password": "adminpassword"})
    assert r.status_code == 200
    assert client.get("/admin/dashboard").status_code == 200
    assert client.get("/admin/users").status_code == 200
    assert client.get("/admin/tickets").status_code == 200
    assert client.patch(f"/admin/tickets/{ticket['id']}", json={"status": "Resolved"}).status_code == 200
    assert client.patch(f"/admin/tickets/{ticket['id']}", json={"priority": "High"}).status_code == 200
    assert client.patch(f"/admin/tickets/{ticket['id']}", json={"status": "Bad"}).status_code == 422
    assert client.patch(f"/admin/tickets/{ticket['id']}", json={}).status_code == 422
    assert client.patch(f"/admin/tickets/{ticket['id']}", json={"status": None}).status_code == 422
    assert client.patch(f"/admin/tickets/{ticket['id']}", json={"priority": None}).status_code == 422

    assert client.get("/dashboard").status_code == 403
    assert client.post("/tickets", json={"title": "T", "description": "D",
                                         "category": "General", "priority": "Low"}).status_code == 403


def test_admin_delete_and_logout(client, db_session):
    register(client)
    login(client)
    ticket_id = create_ticket(client).json()["id"]
    seed_admin(db_session)
    client.post("/logout")
    login(client, "admin@example.com", "adminpassword")
    r = client.delete(f"/admin/tickets/{ticket_id}")
    assert r.status_code == 200
    r = client.post("/logout")
    assert r.status_code == 200
    assert client.get("/tickets").status_code == 401


def test_cache_hit_miss_expiry_invalidation_and_isolation(client):
    register(client)
    login(client)
    r1 = client.get("/tickets")
    assert r1.status_code == 200
    r2 = client.get("/tickets")
    assert r2.status_code == 200

    key = "tickets:user:1"
    assert cache.get(key) is not None
    cache._cache[key] = (0, [{"old": True}])
    assert cache.get(key) is None
    create_ticket(client)
    client.get("/tickets")
    assert cache.get(key) is not None
    cache.invalidate(key)
    assert cache.get(key) is None

    cache.set("tickets:user:1", [{"ticket": "one"}])
    cache.set("tickets:user:2", [{"ticket": "two"}])
    assert cache.get("tickets:user:1") != cache.get("tickets:user:2")


def test_ticket_mutations_invalidate_cached_owner_list(client):
    register(client)
    login(client)
    key = "tickets:user:1"

    assert client.get("/tickets").json() == []
    assert cache.get(key) == []

    created = create_ticket(client).json()
    assert cache.get(key) is None
    assert [t["id"] for t in client.get("/tickets").json()] == [created["id"]]

    updated = client.patch(f"/tickets/{created['id']}", json={"priority": "Low"})
    assert updated.status_code == 200
    assert cache.get(key) is None
    assert client.get("/tickets").json()[0]["priority"] == "Low"

    deleted = client.delete(f"/tickets/{created['id']}")
    assert deleted.status_code == 200
    assert cache.get(key) is None
    assert client.get("/tickets").json() == []


def test_admin_ticket_list_is_owner_filtered_but_admin_list_is_global(client, db_session):
    register(client, name="Owner", email="owner@example.com")
    login(client, "owner@example.com")
    owner_ticket = create_ticket(client, title="Owner ticket").json()
    client.post("/logout")

    admin = seed_admin(db_session)
    db_session.add(SupportTicket(
        title="Admin ticket", description="Owned by the administrator",
        category="General", priority="Low", user_id=admin.id,
    ))
    db_session.commit()
    admin_ticket_id = (
        db_session.query(SupportTicket)
        .filter(SupportTicket.user_id == admin.id)
        .one()
        .id
    )

    response = login(client, "admin@example.com", "adminpassword")
    assert response.status_code == 200
    own_tickets = client.get("/tickets")
    assert own_tickets.status_code == 200
    assert [ticket["id"] for ticket in own_tickets.json()] == [admin_ticket_id]

    all_tickets = client.get("/admin/tickets")
    assert all_tickets.status_code == 200
    assert {ticket["id"] for ticket in all_tickets.json()} == {
        owner_ticket["id"], admin_ticket_id
    }

    cache_key = f"tickets:user:{admin.id}"
    assert cache.get(cache_key) is not None
    update = client.patch(
        f"/admin/tickets/{admin_ticket_id}", json={"status": "Resolved"}
    )
    assert update.status_code == 200
    assert cache.get(cache_key) is None

    assert client.get("/tickets").status_code == 200
    delete = client.delete(f"/admin/tickets/{admin_ticket_id}")
    assert delete.status_code == 200
    assert cache.get(cache_key) is None


def test_inactive_account_login(client, inactive_user):
    r = client.post("/login", json={"email": "inactive@example.com", "password": "password123"})
    assert r.status_code == 401
