"""Accounts: signing in, sessions instead of the API token, roles, profile and password."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from src.service import accounts
from src.service.api import create_app
from src.service.config import Settings
from src.service.store import Store


@pytest.fixture
def setup(tmp_path):
    store = Store(f"sqlite:///{tmp_path / 'accounts.db'}")
    settings = Settings(database_url="unused", api_token="secret")
    store.create_user("ana", "Ana", accounts.hash_password("correct horse"), "admin", "Europe/London")
    return TestClient(create_app(store, settings, research_root=str(tmp_path), ui_dir=str(tmp_path))), store


def login(http, username, password):
    response = http.post("/api/auth/login", json={"username": username, "password": password})
    return response, {"Authorization": f"Bearer {response.json().get('token')}"}


def test_passwords_are_hashed_with_a_salt():
    first, second = accounts.hash_password("correct horse"), accounts.hash_password("correct horse")
    assert first != second and "correct" not in first
    assert accounts.check_password("correct horse", first) and not accounts.check_password("wrong one!", first)
    with pytest.raises(ValueError, match="Password"):
        accounts.validate(password="short")
    with pytest.raises(ValueError, match="time zone"):
        accounts.validate(tz="Mars/Olympus")


def test_signing_in_gives_a_session_that_can_make_changes_until_signed_out(setup):
    http, store = setup
    assert login(http, "ana", "wrong password")[0].status_code == 401
    assert login(http, "nobody", "correct horse")[0].status_code == 401
    response, auth = login(http, "ana", "correct horse")
    assert response.status_code == 200 and response.json()["user"]["display_name"] == "Ana"
    assert "password_hash" not in response.json()["user"]
    assert store.session_user(accounts.token_hash(response.json()["token"]))["username"] == "ana"

    assert http.get("/api/auth/me", headers=auth).json()["timezone"] == "Europe/London"
    assert http.put("/api/portfolios/none/name", json={"name": "x"}).status_code == 401
    assert http.put("/api/portfolios/none/name", headers=auth, json={"name": "x"}).status_code == 404  # authorised

    assert http.post("/api/auth/logout", headers=auth).status_code == 204
    assert http.get("/api/auth/me", headers=auth).status_code == 401


def test_expired_sessions_are_refused(setup):
    _, store = setup
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat(timespec="seconds")
    store.add_session(accounts.token_hash("old"), "ana", past)
    assert store.session_user(accounts.token_hash("old")) is None


def test_profile_and_password_changes(setup):
    http, _ = setup
    _, auth = login(http, "ana", "correct horse")
    updated = http.put("/api/auth/me", headers=auth, json={"display_name": "Ana B", "timezone": "Asia/Tokyo"})
    assert updated.status_code == 200 and updated.json()["timezone"] == "Asia/Tokyo"
    nowhere = http.put("/api/auth/me", headers=auth, json={"display_name": "Ana", "timezone": "Nowhere"})
    assert nowhere.status_code == 422
    assert http.put("/api/auth/password", headers=auth, json={"current": "nope", "new": "a new password"}
                    ).status_code == 401
    assert http.put("/api/auth/password", headers=auth, json={"current": "correct horse", "new": "a new password"}
                    ).status_code == 204
    assert login(http, "ana", "a new password")[0].status_code == 200


def test_changing_the_password_signs_out_every_other_session_of_that_account(setup):
    http, store = setup
    store.create_user("ben", "Ben", accounts.hash_password("battery staple"), "trader", "UTC")
    here, elsewhere = (login(http, "ana", "correct horse")[1] for _ in range(2))
    ben = login(http, "ben", "battery staple")[1]
    change = {"current": "nope", "new": "a new password"}
    assert http.put("/api/auth/password", headers=here, json=change).status_code == 401
    assert http.get("/api/auth/me", headers=elsewhere).status_code == 200  # a failed change ends nothing

    assert http.put("/api/auth/password", headers=here, json={**change, "current": "correct horse"}).status_code == 204
    assert http.get("/api/auth/me", headers=elsewhere).status_code == 401
    assert http.get("/api/auth/me", headers=here).status_code == 200
    assert http.get("/api/auth/me", headers=ben).status_code == 200


def test_only_admins_manage_accounts_and_the_last_admin_stays(setup):
    http, _ = setup
    _, admin = login(http, "ana", "correct horse")
    added = http.post("/api/users", headers=admin, json={"username": "ben", "display_name": "Ben",
                                                          "password": "ben's password", "role": "trader"})
    assert added.status_code == 201, added.text
    _, trader = login(http, "ben", "ben's password")
    assert http.get("/api/users", headers=trader).status_code == 403
    assert http.put("/api/portfolios/none/name", headers=trader, json={"name": "x"}).status_code == 404  # can trade
    assert http.delete("/api/users/ana", headers=admin).status_code == 422          # yourself
    assert http.delete("/api/users/ana", headers={"Authorization": "Bearer secret"}).status_code == 422  # last admin
    assert http.delete("/api/users/ben", headers=admin).status_code == 204
    assert http.get("/api/auth/me", headers=trader).status_code == 401              # its sessions end too
    # The API token acts as an admin, e.g. to add the first account.
    assert http.get("/api/users", headers={"Authorization": "Bearer secret"}).status_code == 200
