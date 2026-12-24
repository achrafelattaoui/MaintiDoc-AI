"""Cryptographic security utilities for Human-in-the-Loop approval tokens.

Enforces HMAC-SHA256 tokens bound strictly to user, equipment, exact content hash,
and expiration timestamp. The LLM NEVER has access to secret keys.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
import uuid
import warnings
from typing import Any

_EPHEMERAL_APPROVAL_SECRET: str | None = None


def get_approval_secret() -> str:
    """Resolve HMAC approval secret from environment without hardcoded privileged defaults.

    In production/staging, MCP_APPROVAL_SECRET is mandatory.
    In development/test, generates a per-process ephemeral CSPRNG secret with warning.
    """
    global _EPHEMERAL_APPROVAL_SECRET
    env_secret = os.getenv("MCP_APPROVAL_SECRET", "").strip()
    if env_secret:
        return env_secret

    environment = os.getenv("ENVIRONMENT", "development").strip().lower()
    if environment in ("production", "staging"):
        raise RuntimeError(
            "MCP_APPROVAL_SECRET environment variable is required in production/staging."
        )

    if _EPHEMERAL_APPROVAL_SECRET is None:
        _EPHEMERAL_APPROVAL_SECRET = secrets.token_hex(32)
        warnings.warn(
            "MCP_APPROVAL_SECRET not set; using ephemeral per-process secret (development only).",
            RuntimeWarning,
            stacklevel=2,
        )
    return _EPHEMERAL_APPROVAL_SECRET


def compute_content_hash(title: str, description: str) -> str:
    """Compute deterministic SHA-256 hash of ticket title and description."""
    norm_content = f"{title.strip()}\n{description.strip()}".encode("utf-8")
    return hashlib.sha256(norm_content).hexdigest()


def compute_idempotency_key(user_id: str, equipment_id: str, title: str) -> uuid.UUID:
    """Generate deterministic UUIDv5 idempotency key from user, equipment and title.

    The title is built deterministically by code (never raw LLM output), so
    two requests for the same user + equipment + synthetic title always
    collapse to the same key, even if the LLM description varies.
    """
    namespace = uuid.NAMESPACE_DNS
    name = f"maintidoc:{user_id.strip().lower()}:{equipment_id.strip().lower()}:{title.strip().lower()}"
    return uuid.uuid5(namespace, name)


def generate_approval_token(
    user_id: str,
    equipment_id: str,
    title: str,
    description: str,
    secret_key: str | None = None,
    ttl_seconds: int = 300,
) -> str:
    """Generate a signed HMAC-SHA256 approval token.

    MUST ONLY be called by human validation handler code, NEVER by the LLM.
    """
    effective_secret = secret_key if secret_key is not None else get_approval_secret()
    content_hash = compute_content_hash(title, description)
    now = int(time.time())
    expires_at = now + ttl_seconds

    payload = {
        "user_id": user_id,
        "equipment_id": equipment_id,
        "content_hash": content_hash,
        "expires_at": expires_at,
        "issued_at": now,
        "nonce": os.urandom(8).hex(),
    }
    payload_json = json.dumps(payload, sort_keys=True)
    payload_b64 = base64.urlsafe_b64encode(payload_json.encode("utf-8")).decode("ascii")

    sig = hmac.new(
        effective_secret.encode("utf-8"),
        payload_b64.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()

    return f"{payload_b64}.{sig}"


def verify_approval_token(
    token: str,
    user_id: str,
    equipment_id: str,
    title: str,
    description: str,
    secret_key: str | None = None,
) -> tuple[bool, str, dict[str, Any] | None]:
    """Verify approval token validity, cryptographic signature, expiration, and content binding.

    Returns:
        (is_valid, reason, payload_dict)
    """
    effective_secret = secret_key if secret_key is not None else get_approval_secret()
    if not token or "." not in token:
        return False, "Format de jeton d'approbation invalide (séparateur manquant).", None

    parts = token.split(".", 1)
    if len(parts) != 2:
        return False, "Format de jeton d'approbation invalide.", None

    payload_b64, signature = parts

    # 1. Verify HMAC-SHA256 signature
    expected_sig = hmac.new(
        effective_secret.encode("utf-8"),
        payload_b64.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()

    if not hmac.compare_digest(signature, expected_sig):
        return False, "Signature cryptographique du jeton d'approbation invalide ou corrompue.", None

    # 2. Decode payload
    try:
        payload_json = base64.urlsafe_b64decode(payload_b64.encode("ascii")).decode("utf-8")
        payload = json.loads(payload_json)
    except Exception as exc:
        return False, f"Impossible de décoder le contenu du jeton : {exc}", None

    # 3. Check expiration
    now = int(time.time())
    expires_at = payload.get("expires_at", 0)
    if now > expires_at:
        return False, f"Le jeton d'approbation a expiré (délai dépassé de {now - expires_at}s).", payload

    # 4. Check user binding
    if payload.get("user_id") != user_id:
        return False, (
            f"Jeton invalide pour cet utilisateur (attendu: '{payload.get('user_id')}', "
            f"reçu: '{user_id}')."
        ), payload

    # 5. Check equipment binding
    if payload.get("equipment_id") != equipment_id:
        return False, (
            f"Jeton invalide pour cet équipement (attendu: '{payload.get('equipment_id')}', "
            f"reçu: '{equipment_id}')."
        ), payload

    # 6. Check exact content hash binding
    expected_content_hash = compute_content_hash(title, description)
    if payload.get("content_hash") != expected_content_hash:
        return False, (
            "Le contenu du ticket a été altéré : le hash du brouillon soumis ne correspond pas "
            "au contenu approuvé par l'opérateur humain."
        ), payload

    return True, "Jeton d'approbation valide.", payload


def hash_token_identifier(token: str) -> str:
    """Hash token for safe logging and database storage without storing secret signature."""
    return hashlib.sha256(token.encode("ascii")).hexdigest()
