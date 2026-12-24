"""Phase 17 tests: Login/Logout UI, /api/me, CSRF enforcement, and session revocation."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.auth import hash_password
from app.core.config import Settings
from app.main import app


def _auth_settings() -> Settings:
    users = [
        {
            "user_id": "tech_san",
            "password_hash": hash_password("SanPass123!"),
            "user_groups": ["techniciens_stockage"],
        },
        {
            "user_id": "resp_san",
            "password_hash": hash_password("RespPass123!"),
            "user_groups": ["techniciens_stockage", "responsables"],
        },
    ]
    return Settings(
        ENVIRONMENT="development",
        DEMO_MODE=False,
        AUTH_SECRET_KEY="phase17_test_auth_secret_at_least_32_chars",
        MCP_APPROVAL_SECRET="phase17_test_mcp_secret_at_least_32_chars",
        AUTH_USERS_JSON=json.dumps(users),
        COOKIE_SECURE=False,
    )


def test_frontend_contains_login_logout_and_csrf_wiring() -> None:
    html = Path("app/templates/index.html").read_text(encoding="utf-8")
    js = Path("app/static/auth.js").read_text(encoding="utf-8")
    app_js = Path("app/static/app.js").read_text(encoding="utf-8")
    assert "/static/auth.js" in html
    assert "/static/app.js" in html
    assert "loginModal" in html
    assert "authLoginBtn" in html
    assert "authLogoutBtn" in html
    assert "csrfHeaders" in app_js
    assert "onclick=" not in html
    assert "/api/login" in js
    assert "/api/logout" in js
    assert "/api/me" in js
    assert "X-CSRF-Token" in js


def test_login_me_csrf_logout_lifecycle(monkeypatch) -> None:
    cfg = _auth_settings()
    monkeypatch.setattr("app.main.get_settings", lambda: cfg)
    monkeypatch.setattr("app.core.auth.get_settings", lambda: cfg)

    with TestClient(app) as client:
        # 1. Unauthenticated /api/me rejected when DEMO_MODE=False
        assert client.get("/api/me").status_code == 401

        # 2. Invalid credentials rejected
        bad = client.post("/api/login", json={"username": "tech_san", "password": "wrong"})
        assert bad.status_code == 401

        # 3. Valid login sets session + CSRF cookies
        ok = client.post("/api/login", json={"username": "tech_san", "password": "SanPass123!"})
        assert ok.status_code == 200
        body = ok.json()
        assert body["status"] == "authenticated"
        assert body["user_id"] == "tech_san"
        csrf_token = body["csrf_token"]

        # 4. /api/me returns verified identity
        me_res = client.get("/api/me")
        assert me_res.status_code == 200
        assert me_res.json()["user_id"] == "tech_san"
        assert me_res.json()["demo_mode"] is False

        # 5. Logout without CSRF rejected (403)
        no_csrf = client.post("/api/logout")
        assert no_csrf.status_code == 403

        # 6. Logout with valid CSRF succeeds and revokes session
        out = client.post("/api/logout", headers={"X-CSRF-Token": csrf_token})
        assert out.status_code == 200
        assert out.json()["status"] == "logged_out"

        # 7. After logout, /api/me is 401 again
        assert client.get("/api/me").status_code == 401
