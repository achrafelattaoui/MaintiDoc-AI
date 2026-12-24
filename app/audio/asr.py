"""Modular Automatic Speech Recognition (ASR) and secure audio upload validation.

Supports WAV, MP3, M4A, and WebM inputs with strict magic-byte validation,
size/duration limits, immediate temporary-file cleanup, and no auto-translation.
"""

from __future__ import annotations

import os
import tempfile
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel

from app.core.config import Settings, get_settings
from app.core.uploads import UploadValidationError, sanitize_filename

ALLOWED_AUDIO_EXTENSIONS = {".wav", ".mp3", ".m4a", ".webm"}
ALLOWED_AUDIO_MIME_TYPES = {
    "audio/wav",
    "audio/x-wav",
    "audio/wave",
    "audio/mpeg",
    "audio/mp3",
    "audio/mp4",
    "audio/m4a",
    "audio/x-m4a",
    "audio/webm",
    "video/webm",
    "application/octet-stream",
}


class AudioValidationError(UploadValidationError):
    """Raised when an uploaded audio file fails validation, duration, or decoding."""


class ASREngineError(RuntimeError):
    """Raised when the underlying ASR model fails to transcribe audio."""


class TranscriptionResult(BaseModel):
    """Structured speech-to-text output returned for user review before RAG submission."""

    text: str
    language: str
    language_probability: float
    confidence_label: str  # "high" | "medium" | "low" | "unknown"
    duration_seconds: float
    engine: str
    model_size: str
    requires_user_review: bool = True
    disclaimer: str = (
        "Transcription automatique : relisez et corrigez si besoin avant l'envoi. "
        "Ce module transcrit la parole uniquement (pas de diagnostic acoustique industriel)."
    )


class ASREngine(Protocol):
    """Modular ASR engine interface allowing drop-in replacement."""

    def transcribe_file(
        self,
        audio_path: Path,
        language: str | None = None,
        max_duration_seconds: float = 60.0,
    ) -> TranscriptionResult:
        ...


def _has_valid_audio_magic_bytes(data: bytes, ext: str) -> bool:
    if ext == ".wav":
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WAVE"
    if ext == ".mp3":
        if data.startswith(b"ID3"):
            return True
        return len(data) >= 2 and data[0] == 0xFF and (data[1] & 0xE0) == 0xE0
    if ext == ".m4a":
        return len(data) >= 8 and data[4:8] == b"ftyp"
    if ext == ".webm":
        return len(data) >= 4 and data[:4] == b"\x1a\x45\xdf\xa3"
    return False


def validate_audio_upload(
    filename: str,
    data: bytes,
    content_type: str | None = None,
    max_bytes: int | None = None,
) -> tuple[str, str]:
    """Validate filename, extension, MIME type, size, and magic bytes.

    Returns (sanitized_filename, lowercase_extension).
    """
    cfg = get_settings()
    effective_max = max_bytes if max_bytes is not None else cfg.ASR_MAX_AUDIO_BYTES
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()

    if ext not in ALLOWED_AUDIO_EXTENSIONS:
        raise AudioValidationError(f"Format audio non supporté : {ext}. Formats acceptés : WAV, MP3, M4A, WebM.")

    if content_type:
        mime_base = content_type.split(";", 1)[0].strip().lower()
        if mime_base and mime_base not in ALLOWED_AUDIO_MIME_TYPES:
            raise AudioValidationError(f"Type MIME audio non autorisé : {mime_base}")

    if not data or len(data) < 16:
        raise AudioValidationError("Fichier audio vide ou trop court.")

    if len(data) > effective_max:
        raise AudioValidationError(
            f"Fichier audio trop volumineux (max {effective_max // (1024 * 1024)} Mo)."
        )

    if not _has_valid_audio_magic_bytes(data, ext):
        raise AudioValidationError("Signature binaire (magic bytes) invalide pour ce format audio.")

    return safe_name, ext


def _confidence_from_prob(prob: float) -> str:
    if prob >= 0.85:
        return "high"
    if prob >= 0.60:
        return "medium"
    if prob > 0.0:
        return "low"
    return "unknown"


class FasterWhisperEngine:
    """CPU-optimized INT8 Faster-Whisper ASR engine (PyAV decoding, no external ffmpeg CLI)."""

    def __init__(self, model_size: str = "small", cpu_threads: int = 4) -> None:
        self.model_size = model_size
        self.cpu_threads = cpu_threads
        self._model = None

    def _get_model(self):
        if self._model is None:
            from faster_whisper import WhisperModel

            try:
                self._model = WhisperModel(
                    self.model_size,
                    device="cpu",
                    compute_type="int8",
                    cpu_threads=self.cpu_threads,
                    local_files_only=True,
                )
            except Exception:
                self._model = WhisperModel(
                    self.model_size,
                    device="cpu",
                    compute_type="int8",
                    cpu_threads=self.cpu_threads,
                )
        return self._model

    def transcribe_file(
        self,
        audio_path: Path,
        language: str | None = None,
        max_duration_seconds: float = 60.0,
    ) -> TranscriptionResult:
        try:
            model = self._get_model()
            segments, info = model.transcribe(
                str(audio_path),
                language=language,
                task="transcribe",  # Never auto-translate
                beam_size=5,
                vad_filter=True,
            )
            duration = float(getattr(info, "duration", 0.0) or 0.0)
            if duration > max_duration_seconds:
                raise AudioValidationError(
                    f"Durée audio excessive ({duration:.1f}s > {max_duration_seconds:.0f}s)."
                )
            text = " ".join(seg.text.strip() for seg in segments if seg.text).strip()
        except AudioValidationError:
            raise
        except Exception as exc:
            raise ASREngineError(f"Erreur du moteur ASR : {exc}") from exc

        if not text:
            raise AudioValidationError("Aucune parole intelligible détectée dans l'audio.")

        lang = str(getattr(info, "language", "unknown") or "unknown")
        prob = round(float(getattr(info, "language_probability", 0.0) or 0.0), 4)
        return TranscriptionResult(
            text=text,
            language=lang,
            language_probability=prob,
            confidence_label=_confidence_from_prob(prob),
            duration_seconds=round(duration, 2),
            engine="faster-whisper",
            model_size=self.model_size,
        )


def transcribe_audio_bytes(
    filename: str,
    data: bytes,
    engine: ASREngine,
    content_type: str | None = None,
    language: str | None = None,
    settings: Settings | None = None,
) -> TranscriptionResult:
    """Validate audio bytes, write to an isolated temp file, transcribe, and always delete temp file."""
    cfg = settings or get_settings()
    _safe_name, ext = validate_audio_upload(
        filename=filename,
        data=data,
        content_type=content_type,
        max_bytes=cfg.ASR_MAX_AUDIO_BYTES,
    )

    tmp_path: Path | None = None
    try:
        fd, raw_tmp = tempfile.mkstemp(prefix="maintidoc_asr_", suffix=ext)
        tmp_path = Path(raw_tmp)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        return engine.transcribe_file(
            audio_path=tmp_path,
            language=language,
            max_duration_seconds=cfg.ASR_MAX_AUDIO_SECONDS,
        )
    finally:
        if tmp_path is not None and tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
