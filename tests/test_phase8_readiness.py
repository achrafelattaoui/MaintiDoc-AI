"""Tests de complétude Phase 8 : JWT HS256, rate limit login, uploads, observabilité, MLflow, Telegram et monitoring."""

from __future__ import annotations

import base64
import json

from fastapi.testclient import TestClient

from app.core.auth import (
    _FAILED_LOGINS,
    AuthenticatedUser,
    create_session_token,
    revoke_session,
    verify_session_token,
)
from app.core.config import Settings
from app.core.observability import (
    build_safe_trace_metadata,
    is_langsmith_enabled,
    trace_agent_run,
)
from app.agent.state import AgentOutput, CitationItem
from app.core.uploads import UploadValidationError, validate_uploaded_file
from app.main import app
from app.rag.ingest import clean_table_cell, compute_ingest_config_hash
from eval.mlflow_tracking import (
    export_mlflow_compatible_summary,
    sanitize_mlflow_params,
    track_experiment_run,
)


def _test_settings(**overrides) -> Settings:
    defaults = {
        "ENVIRONMENT": "development",
        "DEMO_MODE": False,
        "AUTH_SECRET_KEY": "unit_test_jwt_secret_key_at_least_32_chars_long",
        "MCP_APPROVAL_SECRET": "unit_test_mcp_secret_key_at_least_32_chars_long",
    }
    defaults.update(overrides)
    return Settings(**defaults)


def test_jwt_hs256_creation_verification_expiry_and_revocation() -> None:
    cfg = _test_settings()
    user = AuthenticatedUser(user_id="tech_01", user_groups=["techniciens_stockage"])
    token, csrf = create_session_token(user, settings=cfg, ttl_seconds=120)
    assert token.count(".") == 2
    assert csrf

    decoded_user = verify_session_token(token, settings=cfg)
    assert decoded_user is not None
    assert decoded_user.user_id == "tech_01"
    assert decoded_user.user_groups == ["techniciens_stockage"]
    assert decoded_user.auth_method == "jwt"

    # Tampered signature rejected
    parts = token.split(".")
    tampered = f"{parts[0]}.{parts[1]}.tamperedSig"
    assert verify_session_token(tampered, settings=cfg) is None

    # alg=none rejected
    none_header = base64.urlsafe_b64encode(b'{"alg":"none","typ":"JWT"}').rstrip(b"=").decode("ascii")
    assert verify_session_token(f"{none_header}.{parts[1]}.{parts[2]}", settings=cfg) is None

    # Expired token rejected
    expired_token, _ = create_session_token(user, settings=cfg, ttl_seconds=-10)
    assert verify_session_token(expired_token, settings=cfg) is None

    # Revoked JTI rejected
    revoke_session(decoded_user.jti)
    assert verify_session_token(token, settings=cfg) is None


def test_login_bruteforce_rate_limit() -> None:
    _FAILED_LOGINS.clear()
    with TestClient(app) as client:
        for _ in range(5):
            r = client.post("/api/login", json={"username": "brute_user", "password": "bad"})
            assert r.status_code == 401
        r_blocked = client.post("/api/login", json={"username": "brute_user", "password": "bad"})
        assert r_blocked.status_code == 429
    _FAILED_LOGINS.clear()


def test_health_metrics_and_security_headers() -> None:
    with TestClient(app) as client:
        r_health = client.get("/health")
        assert r_health.status_code == 200
        assert r_health.json()["status"] == "ok"
        assert r_health.headers["X-Content-Type-Options"] == "nosniff"
        assert r_health.headers["X-Frame-Options"] == "SAMEORIGIN"

        r_metrics = client.get("/metrics")
        assert r_metrics.status_code == 200
        assert "maintidoc_requests_total" in r_metrics.text


def test_upload_validation_security() -> None:
    assert validate_uploaded_file("diagram_01.png", b"\x89PNG\r\n\x1a\nfake_png_body", "image") == "diagram_01.png"
    assert validate_uploaded_file("manual.pdf", b"%PDF-1.4\n...", "pdf") == "manual.pdf"

    for bad_name, data, kind in [
        ("../secret.png", b"\x89PNG\r\n\x1a\n", "image"),
        ("malware.exe", b"MZ...", "image"),
        ("fake.png", b"NOT_A_PNG", "image"),
        ("empty.pdf", b"", "pdf"),
    ]:
        try:
            validate_uploaded_file(bad_name, data, kind)
            raise AssertionError(f"Should have rejected {bad_name}")
        except UploadValidationError:
            pass


def test_langsmith_observability_and_secret_redaction() -> None:
    cfg = _test_settings(LANGSMITH_TRACING=False, LANGSMITH_API_KEY=None)
    assert is_langsmith_enabled(cfg) is False

    meta = build_safe_trace_metadata(
        request_id="req-1",
        user_pseudo="usr_abc",
        user_groups=["techniciens_stockage"],
        extra={"password": "leak", "token": "secret", "model": "qwen2.5:3b"},
    )
    assert "password" not in meta
    assert "token" not in meta
    assert meta["model"] == "qwen2.5:3b"

    with trace_agent_run("test_run", "req-1", "usr_abc", ["techniciens_stockage"], settings=cfg) as state:
        assert state["langsmith_enabled"] is False
    assert state["duration_ms"] >= 0.0


def test_mlflow_tracking_sanitization_and_offline_export(tmp_path) -> None:
    clean = sanitize_mlflow_params({"auth_secret_key": "abc", "top_k": 5, "reranker": "bge"})
    assert "auth_secret_key" not in clean
    assert clean == {"top_k": 5, "reranker": "bge"}

    with track_experiment_run("exp_test", params={"top_k": 5, "api_key": "secret"}, settings=_test_settings()) as run:
        run["metrics"]["ndcg_at_5"] = 0.889
        assert "api_key" not in run["params"]

    out = export_mlflow_compatible_summary(
        tmp_path / "mlflow_summary.json",
        run_name="exp_test",
        params={"top_k": 5, "password": "secret"},
        metrics={"ndcg_at_5": 0.889},
    )
    loaded = json.loads(out.read_text(encoding="utf-8"))
    assert "password" not in loaded["params"]
    assert loaded["metrics"]["ndcg_at_5"] == 0.889


def test_telegram_webhook_security_and_reply(monkeypatch) -> None:
    cfg = _test_settings(
        TELEGRAM_WEBHOOK_SECRET="tg_secret_123456",
        TELEGRAM_ALLOWED_USER_IDS="1001",
    )
    class _DummyTgAgent:
        def run(self, **_kwargs):
            return AgentOutput(
                status="answered",
                answer="AL-01 : anomalie critique SAN.",
                citations=[
                    CitationItem(
                        evidence_id="E1",
                        document_id="SAN-MAN-001",
                        version="1.1",
                        page=5,
                        element_id="p05_table_01_row_01",
                        excerpt="AL-01 critique",
                        provenance="text_chunk",
                    )
                ],
            )

    monkeypatch.setattr("app.main.get_settings", lambda: cfg)
    monkeypatch.setattr(
        "app.main.get_agent",
        lambda use_mock=False: _DummyTgAgent(),
    )

    with TestClient(app) as client:
        # Invalid webhook secret -> 401
        r_bad_secret = client.post(
            "/api/telegram/webhook",
            headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"},
            json={"update_id": 1, "message": {"message_id": 1, "from": {"id": 1001}, "chat": {"id": 1}, "text": "AL-01"}},
        )
        assert r_bad_secret.status_code == 401

        # Unauthorized Telegram user -> 403
        r_unauth_user = client.post(
            "/api/telegram/webhook",
            headers={"X-Telegram-Bot-Api-Secret-Token": "tg_secret_123456"},
            json={"update_id": 2, "message": {"message_id": 2, "from": {"id": 9999}, "chat": {"id": 2}, "text": "AL-01"}},
        )
        assert r_unauth_user.status_code == 403

        # Authorized Telegram user -> 200
        r_ok = client.post(
            "/api/telegram/webhook",
            headers={"X-Telegram-Bot-Api-Secret-Token": "tg_secret_123456"},
            json={"update_id": 3, "message": {"message_id": 3, "from": {"id": 1001}, "chat": {"id": 1}, "text": "/ask AL-01"}},
        )
        assert r_ok.status_code == 200
        assert r_ok.json()["status"] == "replied"


def test_data_ingestion_helpers() -> None:
    assert "AL-01" in clean_table_cell("AL01\n- Critique")
    assert len(compute_ingest_config_hash()) == 64
