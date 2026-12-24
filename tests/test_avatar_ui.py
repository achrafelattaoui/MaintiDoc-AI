"""Tests d'intégration frontend pour l'avatar MaintiDoc AI et ses états visuels."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def test_avatar_svg_asset_served() -> None:
    with TestClient(app) as client:
        res = client.get("/static/maintidoc-avatar.svg")
        assert res.status_code == 200
        assert "<svg" in res.text
        assert "#1f4e79" in res.text
        assert "#4a90d9" in res.text
        assert "#ffffff" in res.text
        assert 'aria-label="MaintiDoc AI' in res.text


def test_avatar_js_component_and_fallback() -> None:
    with TestClient(app) as client:
        res = client.get("/static/avatar.js")
        assert res.status_code == 200
        for token in ["MaintiDocAvatar", "FALLBACK_SVG", "idle", "thinking", "responding", "error", "MaintiDoc AI"]:
            assert token in res.text


def test_avatar_css_states_responsive_and_reduced_motion() -> None:
    with TestClient(app) as client:
        res = client.get("/static/style.css")
        assert res.status_code == 200
        for token in [
            ".maintidoc-avatar",
            ".avatar--idle",
            ".avatar--thinking",
            ".avatar--responding",
            ".avatar--error",
            "@media (max-width: 600px)",
            "prefers-reduced-motion: reduce",
        ]:
            assert token in res.text


def test_index_mounts_avatar_for_assistant_only() -> None:
    with TestClient(app) as client:
        res = client.get("/")
        assert res.status_code == 200
        html = res.text
        assert "/static/avatar.js" in html
        assert "MaintiDoc AI" in html
        assert 'data-maintidoc-avatar data-size="sm" data-state="idle"' in html
        assert 'data-maintidoc-avatar data-size="lg" data-state="thinking"' in html
        assert 'data-maintidoc-avatar data-size="md" data-state="responding"' in html
        assert 'data-maintidoc-avatar data-size="md" data-state="error"' in html

        # Vérifier qu'aucun avatar n'est présent dans la bulle utilisateur
        user_start = html.index('id="userMessageBox"')
        user_end = html.index('class="assistant-response-row"')
        assert "data-maintidoc-avatar" not in html[user_start:user_end]
