"""Secure file upload validation for PDFs and images (anti-path-traversal & magic-byte checks)."""

from __future__ import annotations

import re
from pathlib import Path

ALLOWED_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
ALLOWED_PDF_EXTENSIONS = {".pdf"}
MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_PDF_BYTES = 20 * 1024 * 1024  # 20 MB

_SAFE_FILENAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")


class UploadValidationError(ValueError):
    """Raised when an uploaded file fails security or format validation."""


def sanitize_filename(filename: str) -> str:
    """Validate and sanitize a filename against path traversal and control characters."""
    if not filename or "\x00" in filename:
        raise UploadValidationError("Nom de fichier invalide.")
    if "/" in filename or "\\" in filename or ".." in filename:
        raise UploadValidationError("Chemin de fichier non autorisé (path traversal détecté).")
    base = Path(filename).name
    if not _SAFE_FILENAME_RE.match(base) or base.startswith("."):
        raise UploadValidationError("Caractères non autorisés dans le nom de fichier.")
    return base


def _has_valid_magic_bytes(data: bytes, ext: str) -> bool:
    if ext == ".pdf":
        return data.startswith(b"%PDF-")
    if ext == ".png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if ext in {".jpg", ".jpeg"}:
        return data.startswith(b"\xff\xd8\xff")
    if ext == ".webp":
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    return False


def validate_uploaded_file(
    filename: str,
    data: bytes,
    allowed_kind: str = "image",
) -> str:
    """Validate filename, extension, size, and magic bytes for an uploaded file.

    Returns the sanitized filename if valid; raises UploadValidationError otherwise.
    """
    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()

    if allowed_kind == "image":
        allowed_exts = ALLOWED_IMAGE_EXTENSIONS
        max_bytes = MAX_IMAGE_BYTES
    elif allowed_kind == "pdf":
        allowed_exts = ALLOWED_PDF_EXTENSIONS
        max_bytes = MAX_PDF_BYTES
    else:
        raise UploadValidationError(f"Type d'upload non supporté : {allowed_kind}")

    if ext not in allowed_exts:
        raise UploadValidationError(f"Extension non autorisée : {ext}")

    if not data:
        raise UploadValidationError("Fichier vide.")

    if len(data) > max_bytes:
        raise UploadValidationError(f"Fichier trop volumineux (max {max_bytes} octets).")

    if not _has_valid_magic_bytes(data, ext):
        raise UploadValidationError("Signature binaire (magic bytes) invalide pour l'extension déclarée.")

    return safe_name
