"""Structured security audit logging and per-user rate quota enforcement.

Never logs passwords, HMAC secrets, approval tokens, raw PDFs, photos,
or full prompt/conversation texts.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from app.core.config import get_settings

FORBIDDEN_AUDIT_KEYS = {
    "password",
    "password_hash",
    "secret",
    "secret_key",
    "token",
    "approval_token",
    "session_token",
    "csrf_token",
    "authorization",
    "cookie",
    "raw_answer",
    "content",
    "ocr_text",
    "image_bytes",
    "prompt",
    "system_prompt",
    "question",
    "pdf",
}

_TOKEN_LIKE_RE = re.compile(r"(?:Bearer\s+[A-Za-z0-9._-]+|pbkdf2_sha256\$[^\s]+|[A-Za-z0-9_-]{20,}\.[a-f0-9]{32,})")
_AUDIT_LOCK = threading.Lock()


def pseudonymize_user_id(user_id: str) -> str:
    """Return a deterministic, non-reversible pseudonym for audit logs."""
    if not user_id:
        return "usr_anonymous"
    try:
        secret = get_settings().get_auth_secret().encode("utf-8")
        digest = hmac.new(secret, user_id.encode("utf-8"), hashlib.sha256).hexdigest()
    except Exception:
        digest = hashlib.sha256(user_id.encode("utf-8")).hexdigest()
    return f"usr_{digest[:16]}"


def redact_sensitive_text(text: str) -> str:
    """Redact token-like or secret-like substrings from error/audit messages."""
    return _TOKEN_LIKE_RE.sub("[REDACTED]", text)


def sanitize_audit_details(details: dict[str, Any] | None) -> dict[str, Any]:
    """Filter forbidden keys and redact secret-looking values from audit details."""
    if not details:
        return {}
    clean: dict[str, Any] = {}
    for k, v in details.items():
        if k.lower() in FORBIDDEN_AUDIT_KEYS or "secret" in k.lower() or "password" in k.lower() or "token" in k.lower():
            continue
        if isinstance(v, str):
            clean[k] = redact_sensitive_text(v)[:200]
        elif isinstance(v, dict):
            clean[k] = sanitize_audit_details(v)
        elif isinstance(v, (int, float, bool)) or v is None:
            clean[k] = v
        elif isinstance(v, list):
            clean[k] = [redact_sensitive_text(str(x))[:100] for x in v[:20]]
        else:
            clean[k] = redact_sensitive_text(str(v))[:200]
    return clean


def log_audit_event(
    event_type: str,
    request_id: str,
    user_id: str,
    user_groups: list[str],
    status: str,
    duration_ms: float | None = None,
    details: dict[str, Any] | None = None,
    log_path: str | Path | None = None,
) -> dict[str, Any]:
    """Append a minimal structured JSON audit record to the audit log file."""
    cfg = get_settings()
    target = Path(log_path or cfg.AUDIT_LOG_PATH)
    record: dict[str, Any] = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "event_type": event_type,
        "request_id": request_id,
        "user_pseudo": pseudonymize_user_id(user_id),
        "user_groups": list(user_groups),
        "status": status,
        "duration_ms": round(duration_ms, 2) if duration_ms is not None else None,
        "details": sanitize_audit_details(details),
    }

    with _AUDIT_LOCK:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    return record


def enforce_audit_retention(
    retention_days: int | None = None,
    log_path: str | Path | None = None,
) -> int:
    """Remove audit records older than retention_days. Returns number of purged lines."""
    cfg = get_settings()
    days = retention_days if retention_days is not None else cfg.AUDIT_RETENTION_DAYS
    target = Path(log_path or cfg.AUDIT_LOG_PATH)
    if not target.is_file() or days <= 0:
        return 0

    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    kept: list[str] = []
    purged = 0
    with _AUDIT_LOCK:
        for line in target.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
                ts = datetime.fromisoformat(rec["timestamp"])
                if ts >= cutoff:
                    kept.append(line)
                else:
                    purged += 1
            except Exception:
                kept.append(line)
        if purged > 0:
            target.write_text("\n".join(kept) + ("\n" if kept else ""), encoding="utf-8")
    return purged


class UserQuotaLimiter:
    """Sliding-window per-user request quota limiter."""

    def __init__(self, max_requests_per_minute: int = 30) -> None:
        self.max_requests_per_minute = max_requests_per_minute
        self._buckets: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check_and_consume(self, user_id: str, limit_override: int | None = None) -> tuple[bool, int]:
        """Record a request if under quota. Returns (allowed, remaining)."""
        limit = limit_override if limit_override is not None else self.max_requests_per_minute
        now = time.monotonic()
        window_start = now - 60.0
        with self._lock:
            q = self._buckets[user_id]
            while q and q[0] < window_start:
                q.popleft()
            if len(q) >= limit:
                return False, 0
            q.append(now)
            return True, limit - len(q)

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()
