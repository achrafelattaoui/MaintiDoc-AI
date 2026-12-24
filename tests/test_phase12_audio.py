"""Tests Phase 12 : ASR modulaire, validation audio, sécurité JWT, nettoyage temporaire et UI."""

from __future__ import annotations

import glob
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from app.audio.asr import (
    ASREngineError,
    AudioValidationError,
    TranscriptionResult,
    transcribe_audio_bytes,
    validate_audio_upload,
)
from app.core.auth import AuthenticatedUser, create_session_token
from app.core.config import Settings
from app.main import app

VALID_WAV_BYTES = b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00\x01\x00\x01\x00\x40\x1f\x00\x00"
VALID_MP3_BYTES = b"ID3\x03\x00\x00\x00\x00\x00\x00\xff\xfb\x90\x00" + b"\x00" * 32


def _auth_settings(**overrides) -> Settings:
    defaults = {
        "ENVIRONMENT": "development",
        "DEMO_MODE": False,
        "AUTH_SECRET_KEY": "phase12_test_jwt_secret_key_at_least_32_chars",
        "MCP_APPROVAL_SECRET": "phase12_test_mcp_secret_key_at_least_32_chars",
        "ASR_MAX_AUDIO_BYTES": 1024 * 1024,
        "ASR_MAX_AUDIO_SECONDS": 60.0,
    }
    defaults.update(overrides)
    return Settings(**defaults)


class _DummyASREngine:
    def __init__(self, lang: str = "fr", prob: float = 0.96, text: str = "Quel est le sens de AL-01 ?", fail: Exception | None = None) -> None:
        self.lang = lang
        self.prob = prob
        self.text = text
        self.fail = fail
        self.seen_paths: list[Path] = []

    def transcribe_file(self, audio_path: Path, language: str | None = None, max_duration_seconds: float = 60.0) -> TranscriptionResult:
        self.seen_paths.append(audio_path)
        assert audio_path.is_file()
        if self.fail is not None:
            raise self.fail
        return TranscriptionResult(
            text=self.text,
            language=language or self.lang,
            language_probability=self.prob,
            confidence_label="high" if self.prob >= 0.85 else "medium",
            duration_seconds=2.5,
            engine="faster-whisper",
            model_size="small",
        )


def test_audio_upload_validation_and_security() -> None:
    assert validate_audio_upload("q.wav", VALID_WAV_BYTES, "audio/wav") == ("q.wav", ".wav")
    assert validate_audio_upload("q.mp3", VALID_MP3_BYTES, "audio/mpeg") == ("q.mp3", ".mp3")
    assert validate_audio_upload("q.m4a", b"\x00\x00\x00\x20ftypM4A " + b"\x00" * 16, "audio/mp4") == ("q.m4a", ".m4a")
    assert validate_audio_upload("q.webm", b"\x1a\x45\xdf\xa3" + b"\x00" * 20, "audio/webm") == ("q.webm", ".webm")

    for bad_name, data, mime in [
        ("empty.wav", b"", "audio/wav"),
        ("bad.wav", b"NOT_A_WAV_FILE_HEADER_1234", "audio/wav"),
        ("bad.ogg", b"OggS" + b"\x00" * 20, "audio/ogg"),
        ("../evil.wav", VALID_WAV_BYTES, "audio/wav"),
        ("q.wav", VALID_WAV_BYTES, "text/plain"),
    ]:
        try:
            validate_audio_upload(bad_name, data, mime)
            raise AssertionError(f"Should reject {bad_name}")
        except Exception:
            pass


def test_temp_file_cleanup_even_on_asr_error() -> None:
    before = set(glob.glob(str(Path(tempfile.gettempdir()) / "maintidoc_asr_*")))
    err_engine = _DummyASREngine(fail=ASREngineError("boom"))
    try:
        transcribe_audio_bytes("test.wav", VALID_WAV_BYTES, engine=err_engine)
        raise AssertionError("Expected ASREngineError")
    except ASREngineError:
        pass
    after = set(glob.glob(str(Path(tempfile.gettempdir()) / "maintidoc_asr_*")))
    assert before == after
    assert err_engine.seen_paths and not err_engine.seen_paths[0].exists()


def test_transcribe_endpoint_auth_languages_and_errors(monkeypatch) -> None:
    cfg = _auth_settings()
    monkeypatch.setattr("app.core.auth.get_settings", lambda: cfg)
    monkeypatch.setattr("app.main.get_settings", lambda: cfg)

    tech_jwt, _ = create_session_token(
        AuthenticatedUser(user_id="tech_voice", user_groups=["techniciens_stockage"]),
        settings=cfg,
    )
    headers = {"Authorization": f"Bearer {tech_jwt}"}

    with TestClient(app) as client:
        # Unauthenticated -> 401
        r_unauth = client.post(
            "/api/audio/transcribe",
            files={"file": ("q.wav", VALID_WAV_BYTES, "audio/wav")},
        )
        assert r_unauth.status_code == 401

        # French transcription
        monkeypatch.setattr("app.main.get_asr_engine", lambda: _DummyASREngine(lang="fr", prob=0.98, text="Quel est le sens de AL-01 ?"))
        r_fr = client.post(
            "/api/audio/transcribe",
            headers=headers,
            files={"file": ("fr.wav", VALID_WAV_BYTES, "audio/wav")},
        )
        assert r_fr.status_code == 200
        assert r_fr.json()["language"] == "fr"
        assert r_fr.json()["text"] == "Quel est le sens de AL-01 ?"

        # Arabic / Darija transcription preserved without auto-translation
        monkeypatch.setattr(
            "app.main.get_asr_engine",
            lambda: _DummyASREngine(lang="ar", prob=0.81, text="شنو هو المعنى ديال الكود AL-01 ؟"),
        )
        r_ar = client.post(
            "/api/audio/transcribe",
            headers=headers,
            files={"file": ("darija.mp3", VALID_MP3_BYTES, "audio/mpeg")},
        )
        assert r_ar.status_code == 200
        assert r_ar.json()["language"] == "ar"
        assert "AL-01" in r_ar.json()["text"]
        assert r_ar.json()["confidence_label"] == "medium"

        # Oversized upload -> 413
        monkeypatch.setattr("app.main.get_settings", lambda: _auth_settings(ASR_MAX_AUDIO_BYTES=32))
        r_big = client.post(
            "/api/audio/transcribe",
            headers=headers,
            files={"file": ("big.wav", VALID_WAV_BYTES + b"\x00" * 64, "audio/wav")},
        )
        assert r_big.status_code == 413
        monkeypatch.setattr("app.main.get_settings", lambda: cfg)

        # Duration exceeded -> 400
        monkeypatch.setattr(
            "app.main.get_asr_engine",
            lambda: _DummyASREngine(fail=AudioValidationError("Durée audio excessive (90.0s > 60s).")),
        )
        r_dur = client.post(
            "/api/audio/transcribe",
            headers=headers,
            files={"file": ("long.wav", VALID_WAV_BYTES, "audio/wav")},
        )
        assert r_dur.status_code == 400

        # Engine internal error -> 500
        monkeypatch.setattr(
            "app.main.get_asr_engine",
            lambda: _DummyASREngine(fail=ASREngineError("model crash")),
        )
        r_err = client.post(
            "/api/audio/transcribe",
            headers=headers,
            files={"file": ("err.wav", VALID_WAV_BYTES, "audio/wav")},
        )
        assert r_err.status_code == 500


def test_corrected_transcription_handoff_to_existing_rag_and_ui_assets(monkeypatch) -> None:
    cfg = _auth_settings()
    monkeypatch.setattr("app.core.auth.get_settings", lambda: cfg)
    tech_jwt, _ = create_session_token(
        AuthenticatedUser(user_id="tech_voice", user_groups=["techniciens_stockage"]),
        settings=cfg,
    )
    with TestClient(app) as client:
        # Send user-corrected transcript directly to existing /api/ask pipeline
        r_ask = client.post(
            "/api/ask",
            headers={"Authorization": f"Bearer {tech_jwt}"},
            json={
                "question": "Quel est le sens de AL-01 ?",
                "use_precomputed": True,
            },
        )
        assert r_ask.status_code == 200
        body = r_ask.json()
        assert body["status"] == "answered"
        assert body["response_id"]
        assert len(body["citations"]) >= 1

        # UI assets served cleanly
        js = client.get("/static/audio.js")
        assert js.status_code == 200
        assert "NotAllowedError" in js.text
        html = client.get("/").text
        for token in ["micBtn", "audioFileInput", "transcriptionBox", "/static/audio.js"]:
            assert token in html
