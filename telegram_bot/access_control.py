"""Strict numeric allowlist and per-user rate limiting for MaintiDoc Telegram Bot."""

from __future__ import annotations

import time
from collections import defaultdict, deque


def parse_allowed_user_ids(raw: str) -> set[int]:
    """Parse comma-separated numeric Telegram user IDs."""
    ids: set[int] = set()
    for part in (raw or "").split(","):
        cleaned = part.strip()
        if cleaned.isdigit():
            ids.add(int(cleaned))
    return ids


def is_authorized(user_id: int | None, allowed_user_ids: set[int] | frozenset[int]) -> bool:
    """Deny-by-default authorization check using numeric Telegram effective_user.id only."""
    if user_id is None or not isinstance(user_id, int):
        return False
    if not allowed_user_ids:
        return False
    return user_id in allowed_user_ids


class UserRateLimiter:
    """Per-user sliding-window rate limiter."""

    def __init__(self, max_requests: int = 5, window_seconds: float = 60.0) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._history: dict[int, deque[float]] = defaultdict(deque)

    def allow(self, user_id: int, now: float | None = None) -> bool:
        """Return True if user_id is within quota, otherwise False."""
        ts = time.monotonic() if now is None else now
        bucket = self._history[user_id]
        cutoff = ts - self.window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= self.max_requests:
            return False
        bucket.append(ts)
        return True

    def reset_user(self, user_id: int) -> None:
        """Clear rate-limit history for a single user only."""
        self._history.pop(user_id, None)
