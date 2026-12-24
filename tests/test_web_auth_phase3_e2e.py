"""Phase 3 functional tests: unauthenticated API protection, RBAC, and multi-user isolation."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app


@pytest.fixture
def strict_client(monkeypatch):
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("DEMO_MODE", "false")
    monkeypatch.setenv("AUTH_SECRET_KEY", "phase3_test_secret_key_at_least_32_characters_long")
    monkeypatch.setenv("POSTGRES_PORT", "59999")
    get_settings.cache_clear()
    with TestClient(app) as client:
        yield client
    get_settings.cache_clear()


@pytest.mark.parametrize(
    ("method", "path", "payload"),
    [
        ("GET", "/api/me", None),
        ("POST", "/api/logout", None),
        ("GET", "/api/documents/SAN-MAN-001", None),
        ("GET", "/api/documents/SAN-MAN-001/pdf", None),
        ("GET", "/api/documents/SAN-MAN-001/evidence", None),
        ("GET", "/api/images/fig_01.png", None),
        ("POST", "/api/ask", {"question": "AL-01 ?", "use_mock": True}),
        (
            "POST",
            "/api/approve",
            {"thread_id": "t1", "approved": True, "title": "x", "description": "y"},
        ),
        ("POST", "/api/feedback", {"response_id": "r1", "rating": "positive"}),
        ("GET", "/api/feedback/me/r1", None),
        ("DELETE", "/api/feedback/r1", None),
        ("GET", "/api/feedback/dashboard", None),
    ],
)
def test_all_protected_endpoints_require_auth_when_demo_off(
    strict_client: TestClient,
    method: str,
    path: str,
    payload: dict | None,
) -> None:
    if payload is not None:
        resp = strict_client.request(method, path, json=payload)
    else:
        resp = strict_client.request(method, path)
    assert resp.status_code == 401


def test_identity_spoofing_and_group_escalation_blocked(strict_client: TestClient) -> None:
    login = strict_client.post(
        "/api/login",
        json={"email": "tech_demo@maintidoc.local", "password": "demo_tech_2026"},
    )
    assert login.status_code == 200
    csrf = login.json()["csrf_token"]

    # Group escalation -> 403
    esc = strict_client.post(
        "/api/ask",
        headers={"X-CSRF-Token": csrf},
        json={"question": "AL-01 ?", "user_groups": ["responsables"], "use_mock": True},
    )
    assert esc.status_code == 403

    # Identity spoofing -> 403
    spoof = strict_client.post(
        "/api/ask",
        headers={"X-CSRF-Token": csrf},
        json={"question": "AL-01 ?", "user_id": "resp_demo", "use_mock": True},
    )
    assert spoof.status_code == 403
