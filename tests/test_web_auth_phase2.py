"""Tests for Phase 2 persistent Web Authentication (email login, RBAC, revocation, config)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.auth import (
    SESSION_COOKIE_NAME,
    AuthenticatedUser,
    create_session_token,
    hash_password,
    verify_session_token,
)
from app.core.config import Settings, get_settings
from app.main import app


@pytest.fixture
def auth_client(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("DEMO_MODE", "false")
    monkeypatch.setenv("AUTH_SECRET_KEY", "phase2_test_secret_key_at_least_32_characters_long")
    monkeypatch.setenv("POSTGRES_PORT", "59999")  # Force unit-test fallback without live DB
    get_settings.cache_clear()
    with TestClient(app) as client:
        yield client
    get_settings.cache_clear()


def test_email_login_and_me_and_logout_lifecycle(auth_client: TestClient) -> None:
    # Unauthenticated -> 401 when DEMO_MODE=false
    assert auth_client.get("/api/me").status_code == 401

    # Unknown email -> 401
    bad_email = auth_client.post(
        "/api/login",
        json={"email": "unknown@maintidoc.local", "password": "demo_tech_2026"},
    )
    assert bad_email.status_code == 401

    # Wrong password -> 401
    bad_pwd = auth_client.post(
        "/api/login",
        json={"email": "tech_demo@maintidoc.local", "password": "wrong_password"},
    )
    assert bad_pwd.status_code == 401

    # Valid email login -> 200 + cookies
    ok = auth_client.post(
        "/api/login",
        json={"email": "tech_demo@maintidoc.local", "password": "demo_tech_2026"},
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["user_id"] == "tech_demo"
    assert body["email"] == "tech_demo@maintidoc.local"
    assert body["user_groups"] == ["techniciens_stockage"]
    csrf = body["csrf_token"]

    me = auth_client.get("/api/me")
    assert me.status_code == 200
    assert me.json()["email"] == "tech_demo@maintidoc.local"

    # RBAC: techniciens_stockage cannot access /api/feedback/dashboard
    assert auth_client.get("/api/feedback/dashboard").status_code == 403

    # Invalid CSRF on logout -> 403
    bad_logout = auth_client.post("/api/logout", headers={"X-CSRF-Token": "invalid"})
    assert bad_logout.status_code == 403

    # Valid logout -> 200 and session revoked
    saved_cookie = auth_client.cookies.get(SESSION_COOKIE_NAME)
    good_logout = auth_client.post("/api/logout", headers={"X-CSRF-Token": csrf})
    assert good_logout.status_code == 200
    assert auth_client.get("/api/me").status_code == 401

    # Reusing revoked cookie -> 401
    auth_client.cookies.set(SESSION_COOKIE_NAME, saved_cookie or "")
    assert auth_client.get("/api/me").status_code == 401


def test_disabled_account_and_expired_token(monkeypatch) -> None:
    import json

    users_json = json.dumps(
        [
            {
                "user_id": "disabled_user",
                "email": "disabled@maintidoc.local",
                "password_hash": hash_password("Secret123!", iterations=10_000),
                "groups": ["lecteurs"],
                "is_active": False,
            }
        ]
    )
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("DEMO_MODE", "false")
    monkeypatch.setenv("AUTH_SECRET_KEY", "phase2_test_secret_key_at_least_32_characters_long")
    monkeypatch.setenv("AUTH_USERS_JSON", users_json)
    monkeypatch.setenv("POSTGRES_PORT", "59999")
    get_settings.cache_clear()

    with TestClient(app) as client:
        resp = client.post(
            "/api/login",
            json={"email": "disabled@maintidoc.local", "password": "Secret123!"},
        )
        assert resp.status_code == 401

    # Expired JWT -> rejected
    cfg = get_settings()
    token, _ = create_session_token(
        AuthenticatedUser(user_id="lecteur_demo", user_groups=["lecteurs"]),
        settings=cfg,
        ttl_seconds=-10,
    )
    assert verify_session_token(token, settings=cfg) is None
    get_settings.cache_clear()


def test_responsables_dashboard_access_and_lecteurs_denied(monkeypatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("DEMO_MODE", "false")
    monkeypatch.setenv("AUTH_SECRET_KEY", "phase2_test_secret_key_at_least_32_characters_long")
    monkeypatch.setenv("POSTGRES_PORT", "59999")
    get_settings.cache_clear()

    with TestClient(app) as client:
        login_resp = client.post(
            "/api/login",
            json={"email": "resp_demo@maintidoc.local", "password": "demo_resp_2026"},
        )
        assert login_resp.status_code == 200
        dash = client.get("/api/feedback/dashboard")
        assert dash.status_code == 200

        # Lecteurs denied
        client.post("/api/logout", headers={"X-CSRF-Token": login_resp.json()["csrf_token"]})
        client.post(
            "/api/login",
            json={"email": "lecteur_demo@maintidoc.local", "password": "demo_reader_2026"},
        )
        assert client.get("/api/feedback/dashboard").status_code == 403
    get_settings.cache_clear()


def test_secret_required_in_production_and_staging() -> None:
    for env in ("production", "staging"):
        cfg = Settings(ENVIRONMENT=env, DEMO_MODE=False, AUTH_SECRET_KEY=None)
        with pytest.raises(ValueError, match="AUTH_SECRET_KEY"):
            cfg.validate_security_config()
        with pytest.raises(RuntimeError, match="AUTH_SECRET_KEY"):
            cfg.get_auth_secret()


def test_ui_login_and_rbac_elements_present() -> None:
    html = Path("app/templates/index.html").read_text(encoding="utf-8")
    js = Path("app/static/auth.js").read_text(encoding="utf-8")
    assert "Email ou nom d'utilisateur" in html
    assert 'id="loginSubmitBtn"' in html
    assert "dashboardBtn" in js
    assert "Connexion en cours" in js
