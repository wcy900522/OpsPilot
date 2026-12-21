"""HTTP contract for generated, forced-change administrative resets."""
from __future__ import annotations

from app.core.security import verify_password
from app.models.user import User


def _user(db, username: str, role: str) -> User:
    user = User(
        username=username,
        password_hash="unused-original-hash",
        role=role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def test_admin_reset_returns_one_time_password_and_revokes_old_session(
    api_client, auth_header, db
):
    admin = _user(db, "temporary_reset_admin", "admin")
    target = _user(db, "temporary_reset_target", "operator")
    previous_session = auth_header(target)

    response = api_client.post(
        f"/api/users/{target.id}/reset-password",
        json={},
        headers=auth_header(admin),
    )
    assert response.status_code == 200
    temporary_password = response.json()["data"]["temporary_password"]
    db.refresh(target)
    assert verify_password(temporary_password, target.password_hash)
    assert target.must_change_password is True
    assert response.headers["cache-control"] == "no-store, private"
    assert api_client.get("/api/auth/me", headers=previous_session).status_code == 401


def test_admin_reset_rejects_caller_chosen_password_without_mutation(
    api_client, auth_header, db
):
    admin = _user(db, "chosen_reset_admin", "admin")
    target = _user(db, "chosen_reset_target", "operator")
    previous_hash = target.password_hash

    response = api_client.post(
        f"/api/users/{target.id}/reset-password",
        json={"password": "Chosen-Admin-Password-42!"},
        headers=auth_header(admin),
    )
    assert response.status_code == 422
    db.refresh(target)
    assert target.password_hash == previous_hash
    assert target.must_change_password is False
