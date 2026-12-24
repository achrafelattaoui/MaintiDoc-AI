"""Security helpers for MaintiDoc WhatsApp Cloud API webhook."""

from __future__ import annotations

import hashlib
import hmac
import re
import time
from collections import defaultdict, deque


def normalize_phone(raw: str | None) -> str:
    """Normalize a phone number to digits-only E.164 representation."""
    if not raw:
        return ""
    return re.sub(r"\D+", "", str(raw).strip())


def parse_allowed_numbers(raw: str) -> frozenset[str]:
    """Parse comma-separated phone numbers into normalized digits-only strings."""
    allowed: set[str] = set()
    for part in (raw or "").split(","):
        cleaned = normalize_phone(part)
        if len(cleaned) >= 7:
            allowed.add(cleaned)
    return frozenset(allowed)


def is_number_authorized(sender: str | None, allowed_numbers: frozenset[str] | set[str]) -> bool:
    """Deny-by-default authorization check using normalized WhatsApp sender number."""
    if not allowed_numbers:
        return False
    norm = normalize_phone(sender)
    if not norm:
        return False
    return norm in allowed_numbers


def mask_phone(phone: str | None) -> str:
    """Mask a phone number for safe logging without exposing personal PII."""
    norm = normalize_phone(phone)
    if not norm:
        return "none"
    return f"***{norm[-3:]}" if len(norm) > 3 else "***"


def verify_meta_signature(raw_body: bytes, signature_header: str | None, app_secret: str) -> bool:
    """Verify Meta X-Hub-Signature-256 HMAC-SHA256 over raw request bytes."""
    if not signature_header or not app_secret:
        return False
    if not signature_header.startswith("sha256="):
        return False
    provided_sig = signature_header[7:].strip().lower()
    if len(provided_sig) != 64:
        return False
    expected_sig = hmac.new(
        app_secret.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest().lower()
    return hmac.compare_digest(provided_sig, expected_sig)


class MessageDeduplicator:
    """In-memory bounded TTL deduplicator for incoming WhatsApp message IDs."""

    def __init__(self, ttl_seconds: float = 3600.0, max_entries: int = 5000) -> None:
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self._seen: dict[str, float] = {}

    def seen_before(self, message_id: str, now: float | None = None) -> bool:
        """Return True if message_id was already processed within TTL; otherwise record it."""
        if not message_id:
            return False
        ts = time.monotonic() if now is None else now
        cutoff = ts - self.ttl_seconds
        expired = [k for k, v in self._seen.items() if v <= cutoff]
        for k in expired:
            self._seen.pop(k, None)
        if message_id in self._seen:
            return True
        if len(self._seen) >= self.max_entries:
            oldest_key = min(self._seen, key=lambda k: self._seen[k])
            self._seen.pop(oldest_key, None)
        self._seen[message_id] = ts
        return False


class UserRateLimiter:
    """Per-sender sliding-window rate limiter."""

    def __init__(self, max_requests: int = 5, window_seconds: float = 60.0) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._history: dict[str, deque[float]] = defaultdict(deque)

    def allow(self, sender_key: str, now: float | None = None) -> bool:
        """Return True if sender_key is within quota, otherwise False."""
        ts = time.monotonic() if now is None else now
        bucket = self._history[sender_key]
        cutoff = ts - self.window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= self.max_requests:
            return False
        bucket.append(ts)
        return True
