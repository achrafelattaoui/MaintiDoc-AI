"""Tests Phase 11 : feedback utilisateur, isolation RBAC, validation, dashboard qualité et UI."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.core.auth import AuthenticatedUser, create_session_token
from app.core.config import Settings
from app.core.feedback import FeedbackStore
from app.main import app


def _auth_settings(**overrides) -> Settings:
    defaults = {
        "ENVIRONMENT": "development",
        "DEMO_MODE": False,
        "AUTH_SECRET_KEY": "phase11_test_jwt_secret_key_at_least_32_chars",
        "MCP_APPROVAL_SECRET": "phase11_test_mcp_secret_key_at_least_32_chars",
    }
    defaults.update(overrides)
    return Settings(**defaults)


def test_unauthenticated_feedback_and_dashboard_rejected(monkeypatch) -> None:
    cfg = _auth_settings()
    monkeypatch.setattr("app.core.auth.get_settings", lambda: cfg)
    with TestClient(app) as client:
        assert client.post("/api/feedback", json={"response_id": "resp_12345678", "rating": "positive"}).status_code == 401
        assert client.get("/api/feedback/me/resp_12345678").status_code == 401
        assert client.delete("/api/feedback/resp_12345678").status_code == 401
        assert client.get("/api/feedback/dashboard").status_code == 401


def test_feedback_lifecycle_isolation_and_validation(monkeypatch) -> None:
    cfg = _auth_settings()
    monkeypatch.setattr("app.core.auth.get_settings", lambda: cfg)
    store = FeedbackStore(use_db=False)
    monkeypatch.setattr("app.main._feedback_store", store)

    user_a_jwt, _ = create_session_token(
        AuthenticatedUser(user_id="tech_a", user_groups=["techniciens_stockage"]),
        settings=cfg,
    )
    user_b_jwt, _ = create_session_token(
        AuthenticatedUser(user_id="tech_b", user_groups=["techniciens_stockage"]),
        settings=cfg,
    )
    h_a = {"Authorization": f"Bearer {user_a_jwt}"}
    h_b = {"Authorization": f"Bearer {user_b_jwt}"}

    with TestClient(app) as client:
        # 1. Negative feedback without category -> 422
        r_bad_cat = client.post(
            "/api/feedback",
            headers=h_a,
            json={"response_id": "resp_00000001", "rating": "negative"},
        )
        assert r_bad_cat.status_code == 422

        # 2. Invalid category -> 422
        r_inv_cat = client.post(
            "/api/feedback",
            headers=h_a,
            json={"response_id": "resp_00000001", "rating": "negative", "category": "invalide"},
        )
        assert r_inv_cat.status_code == 422

        # 3. Overlong comment (> 500 chars) -> 422
        r_long = client.post(
            "/api/feedback",
            headers=h_a,
            json={
                "response_id": "resp_00000001",
                "rating": "negative",
                "category": "autre",
                "comment": "x" * 501,
            },
        )
        assert r_long.status_code == 422

        # 4. Valid negative feedback
        r_neg = client.post(
            "/api/feedback",
            headers=h_a,
            json={
                "response_id": "resp_00000001",
                "rating": "negative",
                "category": "reponse_incomplete",
                "comment": "Il manque la procédure DIAG-FC-01.",
            },
        )
        assert r_neg.status_code == 200
        assert r_neg.json()["feedback"]["rating"] == "negative"
        assert r_neg.json()["feedback"]["category"] == "reponse_incomplete"

        # 5. User B cannot see User A's private feedback and cannot delete it -> 403
        r_b_me = client.get("/api/feedback/me/resp_00000001", headers=h_b)
        assert r_b_me.status_code == 200
        assert r_b_me.json()["feedback"] is None

        r_b_del = client.delete("/api/feedback/resp_00000001", headers=h_b)
        assert r_b_del.status_code == 403

        # 6. User A updates same response to positive (single active feedback preserved)
        r_up = client.post(
            "/api/feedback",
            headers=h_a,
            json={"response_id": "resp_00000001", "rating": "positive"},
        )
        assert r_up.status_code == 200
        assert r_up.json()["feedback"]["rating"] == "positive"
        assert r_up.json()["feedback"]["category"] is None

        # 7. User A withdraws feedback -> 200
        r_del = client.delete("/api/feedback/resp_00000001", headers=h_a)
        assert r_del.status_code == 200
        assert client.get("/api/feedback/me/resp_00000001", headers=h_a).json()["feedback"] is None


def test_dashboard_rbac_and_statistical_aggregation(monkeypatch) -> None:
    cfg = _auth_settings()
    monkeypatch.setattr("app.core.auth.get_settings", lambda: cfg)
    store = FeedbackStore(use_db=False)
    monkeypatch.setattr("app.main._feedback_store", store)

    tech_jwt, _ = create_session_token(
        AuthenticatedUser(user_id="tech_1", user_groups=["techniciens_stockage"]),
        settings=cfg,
    )
    resp_jwt, _ = create_session_token(
        AuthenticatedUser(user_id="resp_1", user_groups=["techniciens_stockage", "responsables"]),
        settings=cfg,
    )

    with TestClient(app) as client:
        client.post(
            "/api/feedback",
            headers={"Authorization": f"Bearer {tech_jwt}"},
            json={"response_id": "resp_11111111", "rating": "positive"},
        )
        client.post(
            "/api/feedback",
            headers={"Authorization": f"Bearer {resp_jwt}"},
            json={
                "response_id": "resp_22222222",
                "rating": "negative",
                "category": "sources_non_pertinentes",
            },
        )

        # Technician cannot view dashboard -> 403
        assert (
            client.get("/api/feedback/dashboard", headers={"Authorization": f"Bearer {tech_jwt}"}).status_code
            == 403
        )

        # Responsable can view aggregated dashboard -> 200
        r_dash = client.get(
            "/api/feedback/dashboard",
            headers={"Authorization": f"Bearer {resp_jwt}"},
        )
        assert r_dash.status_code == 200
        body = r_dash.json()
        assert body["total_feedbacks"] == 2
        assert body["positive_count"] == 1
        assert body["negative_count"] == 1
        assert body["positive_ratio"] == 0.5
        assert body["sample_sufficient"] is False
        assert body["sample_warning"] is not None
        assert body["auto_retraining_enabled"] is False
        assert body["negative_categories"][0]["category"] == "sources_non_pertinentes"
        assert body["most_reported_responses"][0]["response_id"] == "resp_22222222"


def test_feedback_ui_assets_served() -> None:
    with TestClient(app) as client:
        assert client.get("/static/feedback.js").status_code == 200
        html = client.get("/").text
        for token in ["feedbackBar", "btnThumbUp", "btnThumbDown", "qualityDashboardModal", "/static/feedback.js"]:
            assert token in html
