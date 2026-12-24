"""Tests Phase 12.1 : sonde /ready, fermeture connexion DB, DEMO_MODE RBAC et PDF packaging."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import app


def test_ready_endpoint_postgres_available_and_connection_closed(monkeypatch) -> None:
    events: list[str] = []

    class _FakeCursor:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            events.append("cursor_closed")

        def execute(self, sql: str) -> None:
            events.append(f"exec:{sql}")

    class _FakeConn:
        def __enter__(self):
            events.append("conn_opened")
            return self

        def __exit__(self, *args):
            events.append("conn_closed")

        def cursor(self):
            return _FakeCursor()

    class _FakeStore:
        def get_connection(self, register_vec: bool = True):
            assert register_vec is False
            return _FakeConn()

    monkeypatch.setattr("app.main.PgVectorStore", _FakeStore)
    with TestClient(app) as client:
        res = client.get("/ready")
        assert res.status_code == 200
        assert res.json() == {"status": "ready", "postgres": "connected"}
        assert "conn_closed" in events
        assert "cursor_closed" in events
        assert client.get("/health").status_code == 200


def test_ready_endpoint_postgres_unavailable_returns_503(monkeypatch) -> None:
    class _FailingStore:
        def get_connection(self, register_vec: bool = True):
            raise RuntimeError("connection refused postgresql://user:secret@127.0.0.1:5433/maintidoc")

    monkeypatch.setattr("app.main.PgVectorStore", _FailingStore)
    with TestClient(app) as client:
        res = client.get("/ready")
        assert res.status_code == 503
        body = res.json()
        assert body["status"] == "not_ready"
        assert "connection refused" in body["postgres"]


def test_demo_mode_default_groups_aligned_and_rbac_preserved(monkeypatch) -> None:
    cfg = Settings(ENVIRONMENT="development", DEMO_MODE=True)
    monkeypatch.setattr("app.core.auth.get_settings", lambda: cfg)
    monkeypatch.setattr("app.main.get_settings", lambda: cfg)

    with TestClient(app) as client:
        html = client.get("/").text
        assert 'id="userGroups" value="techniciens_stockage"' in html

        # Authorized demo group succeeds
        ok = client.post(
            "/api/ask",
            json={
                "question": "Quel est le sens de AL-01 ?",
                "user_groups": ["techniciens_stockage"],
                "use_precomputed": True,
            },
        )
        assert ok.status_code == 200

        # Privilege escalation to responsables still rejected (403)
        denied = client.post(
            "/api/ask",
            json={
                "question": "Quel est le sens de AL-01 ?",
                "user_groups": ["techniciens_stockage", "responsables"],
                "use_precomputed": True,
            },
        )
        assert denied.status_code == 403


def test_san_man_001_pdf_packaged_in_data_raw() -> None:
    pdf_path = Path("data/raw/san/SAN-MAN-001.pdf")
    assert pdf_path.is_file()
    assert pdf_path.stat().st_size > 1000
