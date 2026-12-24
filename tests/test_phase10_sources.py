"""Tests Phase 10 : citations interactives, consultation PDF/images, RBAC, JWT et sécurité."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.agent.nodes import AgentNodes
from app.agent.state import AgentState, CitationItem, EvidenceEntry
from app.agent.tools import MockHistoryTool
from app.core.auth import AuthenticatedUser, create_session_token
from app.core.config import Settings
from app.main import WebMockLLM, app


def _prod_like_settings(**overrides) -> Settings:
    defaults = {
        "ENVIRONMENT": "development",
        "DEMO_MODE": False,
        "AUTH_SECRET_KEY": "phase10_test_jwt_secret_key_at_least_32_chars",
        "MCP_APPROVAL_SECRET": "phase10_test_mcp_secret_key_at_least_32_chars",
    }
    defaults.update(overrides)
    return Settings(**defaults)


def test_unauthenticated_document_access_rejected(monkeypatch) -> None:
    cfg = _prod_like_settings()
    monkeypatch.setattr("app.core.auth.get_settings", lambda: cfg)
    with TestClient(app) as client:
        for url in [
            "/api/documents/SAN-MAN-001",
            "/api/documents/SAN-MAN-001/pdf?page=5",
            "/api/documents/SAN-MAN-001/evidence?element_id=p05_table_01&page=5",
            "/api/images/SAN-MAN-001_p05_image_01.png",
        ]:
            res = client.get(url)
            assert res.status_code == 401


def test_valid_jwt_access_and_rbac_document_isolation(monkeypatch) -> None:
    cfg = _prod_like_settings()
    monkeypatch.setattr("app.core.auth.get_settings", lambda: cfg)

    tech_user = AuthenticatedUser(user_id="tech_san", user_groups=["techniciens_stockage"])
    tech_jwt, _ = create_session_token(tech_user, settings=cfg)
    reader_user = AuthenticatedUser(user_id="reader_01", user_groups=["lecteurs"])
    reader_jwt, _ = create_session_token(reader_user, settings=cfg)

    with TestClient(app) as client:
        # Authorized SAN document metadata + PDF + evidence + image
        r_meta = client.get(
            "/api/documents/SAN-MAN-001",
            headers={"Authorization": f"Bearer {tech_jwt}"},
        )
        assert r_meta.status_code == 200
        assert r_meta.json()["document_id"] == "SAN-MAN-001"
        assert "pdf_available" in r_meta.json()

        r_ev = client.get(
            "/api/documents/SAN-MAN-001/evidence?element_id=p05_table_01&page=5",
            headers={"Authorization": f"Bearer {tech_jwt}"},
        )
        assert r_ev.status_code == 200
        assert r_ev.json()["image_name"] == "SAN-MAN-001_p05_image_01.png"

        r_img = client.get(
            "/api/images/SAN-MAN-001_p05_image_01.png",
            headers={"Authorization": f"Bearer {tech_jwt}"},
        )
        assert r_img.status_code == 200
        assert r_img.headers["content-type"] == "image/png"

        # Unauthorized document for techniciens_stockage -> 403
        r_forbidden_comp = client.get(
            "/api/documents/COMP-SCREW-002",
            headers={"Authorization": f"Bearer {tech_jwt}"},
        )
        assert r_forbidden_comp.status_code == 403

        # Unauthorized reader group for SAN-MAN-001 -> 403
        for url in [
            "/api/documents/SAN-MAN-001",
            "/api/documents/SAN-MAN-001/pdf?page=1",
            "/api/images/SAN-MAN-001_p05_image_01.png",
        ]:
            r_forbidden = client.get(url, headers={"Authorization": f"Bearer {reader_jwt}"})
            assert r_forbidden.status_code == 403


def test_invalid_ids_pages_missing_doc_and_path_traversal(monkeypatch) -> None:
    cfg = _prod_like_settings()
    monkeypatch.setattr("app.core.auth.get_settings", lambda: cfg)
    tech_jwt, _ = create_session_token(
        AuthenticatedUser(user_id="tech_san", user_groups=["techniciens_stockage"]),
        settings=cfg,
    )
    headers = {"Authorization": f"Bearer {tech_jwt}"}

    with TestClient(app) as client:
        assert client.get("/api/documents/NONEXISTENT-999", headers=headers).status_code == 404
        assert client.get("/api/documents/BAD!ID", headers=headers).status_code == 400
        assert client.get("/api/documents/SAN-MAN-001/pdf?page=0", headers=headers).status_code == 422
        assert client.get("/api/documents/SAN-MAN-001/pdf?page=9999", headers=headers).status_code == 422
        assert client.get("/api/images/..%2F..%2Fsecret.png", headers=headers).status_code in (400, 404)


def test_unavailable_pdf_returns_404_cleanly(monkeypatch, tmp_path) -> None:
    cfg = _prod_like_settings()
    monkeypatch.setattr("app.core.auth.get_settings", lambda: cfg)
    tech_jwt, _ = create_session_token(
        AuthenticatedUser(user_id="tech_san", user_groups=["techniciens_stockage"]),
        settings=cfg,
    )
    monkeypatch.setitem(
        app.routes[0].__dict__.get("_", {}), "unused", None
    )  # no-op safety
    from app import main as main_mod

    monkeypatch.setitem(
        main_mod._DOCUMENT_REGISTRY,
        "MISSING-PDF-DOC",
        {
            "pdf_path": tmp_path / "missing.pdf",
            "title": "Doc Sans PDF",
            "version": "1.0",
            "equipment_family": "SAN",
            "license": "CC-BY-4.0",
            "access_groups": ["techniciens_stockage"],
        },
    )
    with TestClient(app) as client:
        r_meta = client.get("/api/documents/MISSING-PDF-DOC", headers={"Authorization": f"Bearer {tech_jwt}"})
        assert r_meta.status_code == 200
        assert r_meta.json()["pdf_available"] is False

        r_pdf = client.get("/api/documents/MISSING-PDF-DOC/pdf?page=1", headers={"Authorization": f"Bearer {tech_jwt}"})
        assert r_pdf.status_code == 404


def test_verify_evidence_propagates_exact_excerpt() -> None:
    nodes = AgentNodes(llm=WebMockLLM(), searcher=None, history_tool=MockHistoryTool())  # type: ignore[arg-type]
    state = AgentState(
        question="Quel est le sens de AL-01 ?",
        user_groups=["techniciens_stockage"],
        raw_answer="Le code AL-01 correspond à une dégradation du chemin FC.",
        cited_evidence_ids=["E1", "E99_PHANTOM"],
        evidence_pool=[
            EvidenceEntry(
                id_label="E1",
                document_id="SAN-MAN-001",
                version="1.1",
                page=5,
                element_id="p05_table_01_row_01",
                element_type="table_row",
                content="AL-01 | Orange | Chemin FC dégradé | Vérifier DIAG-FC-01",
                score=0.95,
                access_groups=["techniciens_stockage"],
                provenance="SAN-MAN-001:v1.1:p05:p05_table_01_row_01",
            )
        ],
    )
    out_state = nodes.verify_evidence(state)
    assert len(out_state.verified_citations) == 1
    cit = out_state.verified_citations[0]
    assert cit.evidence_id == "E1"
    assert cit.excerpt == "AL-01 | Orange | Chemin FC dégradé | Vérifier DIAG-FC-01"
    assert cit.element_type == "table_row"


def test_precomputed_citations_backward_compatible_and_ui_assets_served() -> None:
    pre_path = Path("data/precomputed_demo.json")
    data = json.loads(pre_path.read_text(encoding="utf-8"))
    for cit_raw in data["q05"]["citations"]:
        item = CitationItem(**cit_raw)
        assert item.document_id == "SAN-MAN-001"

    with TestClient(app) as client:
        js_res = client.get("/static/sources.js")
        assert js_res.status_code == 200
        assert "MaintiDocSources" in js_res.text
        assert "Sources utilisées" in js_res.text

        html_res = client.get("/")
        assert html_res.status_code == 200
        assert "/static/sources.js" in html_res.text
        assert 'id="sourceViewerModal"' in html_res.text
        assert 'id="sourcesToggleBtn"' in html_res.text
