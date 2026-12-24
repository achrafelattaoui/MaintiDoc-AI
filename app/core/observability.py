"""LLM observability (optional LangSmith tracing) and in-process operational metrics."""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from app.core.audit import redact_sensitive_text, sanitize_audit_details
from app.core.config import Settings, get_settings


class MetricsCollector:
    """Thread-safe in-memory metrics collector for /metrics (Prometheus text format)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.requests_total: int = 0
        self.requests_errors: int = 0
        self.timeouts_total: int = 0
        self.llm_calls_total: int = 0
        self.auth_failures_total: int = 0
        self.latency_sum_ms: float = 0.0
        self.latency_count: int = 0

    def record_request(self, duration_ms: float, is_error: bool = False, is_timeout: bool = False) -> None:
        with self._lock:
            self.requests_total += 1
            self.latency_sum_ms += max(0.0, duration_ms)
            self.latency_count += 1
            if is_error:
                self.requests_errors += 1
            if is_timeout:
                self.timeouts_total += 1

    def record_llm_calls(self, count: int) -> None:
        with self._lock:
            self.llm_calls_total += max(0, int(count))

    def record_auth_failure(self) -> None:
        with self._lock:
            self.auth_failures_total += 1

    def render_prometheus(self) -> str:
        with self._lock:
            mean_ms = (self.latency_sum_ms / self.latency_count) if self.latency_count else 0.0
            lines = [
                "# HELP maintidoc_requests_total Total API /api/ask requests processed",
                "# TYPE maintidoc_requests_total counter",
                f"maintidoc_requests_total {self.requests_total}",
                "# HELP maintidoc_requests_errors_total Total failed requests",
                "# TYPE maintidoc_requests_errors_total counter",
                f"maintidoc_requests_errors_total {self.requests_errors}",
                "# HELP maintidoc_timeouts_total Total request or LLM timeouts",
                "# TYPE maintidoc_timeouts_total counter",
                f"maintidoc_timeouts_total {self.timeouts_total}",
                "# HELP maintidoc_llm_calls_total Total LLM calls executed",
                "# TYPE maintidoc_llm_calls_total counter",
                f"maintidoc_llm_calls_total {self.llm_calls_total}",
                "# HELP maintidoc_auth_failures_total Total authentication failures",
                "# TYPE maintidoc_auth_failures_total counter",
                f"maintidoc_auth_failures_total {self.auth_failures_total}",
                "# HELP maintidoc_request_latency_mean_ms Mean request latency in milliseconds",
                "# TYPE maintidoc_request_latency_mean_ms gauge",
                f"maintidoc_request_latency_mean_ms {mean_ms:.2f}",
            ]
            return "\n".join(lines) + "\n"


METRICS = MetricsCollector()


def is_langsmith_enabled(settings: Settings | None = None) -> bool:
    """Return True only when LangSmith tracing is explicitly enabled and configured."""
    cfg = settings or get_settings()
    has_key = bool(cfg.LANGSMITH_API_KEY and cfg.LANGSMITH_API_KEY.get_secret_value().strip())
    return bool(cfg.LANGSMITH_TRACING and has_key)


def configure_langsmith_env(settings: Settings | None = None) -> bool:
    """Configure LangSmith environment variables safely when enabled, without exposing secrets."""
    cfg = settings or get_settings()
    if not is_langsmith_enabled(cfg):
        os.environ["LANGCHAIN_TRACING_V2"] = "false"
        return False
    os.environ["LANGCHAIN_TRACING_V2"] = "true"
    os.environ["LANGCHAIN_PROJECT"] = cfg.LANGSMITH_PROJECT
    if cfg.LANGSMITH_API_KEY:
        os.environ["LANGSMITH_API_KEY"] = cfg.LANGSMITH_API_KEY.get_secret_value()
    return True


def build_safe_trace_metadata(
    request_id: str,
    user_pseudo: str,
    user_groups: list[str],
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build sanitized trace metadata free of secrets, tokens, or raw PII."""
    base = {
        "request_id": request_id,
        "user_pseudo": user_pseudo,
        "user_groups": list(user_groups),
    }
    if extra:
        base.update(sanitize_audit_details(extra))
    return base


@contextmanager
def trace_agent_run(
    name: str,
    request_id: str,
    user_pseudo: str,
    user_groups: list[str],
    metadata: dict[str, Any] | None = None,
    settings: Settings | None = None,
) -> Iterator[dict[str, Any]]:
    """Trace an agent run via LangSmith when enabled, or no-op cleanly offline."""
    cfg = settings or get_settings()
    safe_meta = build_safe_trace_metadata(request_id, user_pseudo, user_groups, metadata)
    trace_state: dict[str, Any] = {
        "name": name,
        "langsmith_enabled": is_langsmith_enabled(cfg),
        "metadata": safe_meta,
        "start_time": time.perf_counter(),
        "duration_ms": 0.0,
        "error": None,
    }

    langsmith_ctx = None
    if trace_state["langsmith_enabled"]:
        try:
            from langsmith import trace as ls_trace  # type: ignore[import-not-found]

            configure_langsmith_env(cfg)
            langsmith_ctx = ls_trace(name=name, metadata=safe_meta)
            langsmith_ctx.__enter__()
        except Exception:
            langsmith_ctx = None

    try:
        yield trace_state
    except Exception as exc:
        trace_state["error"] = redact_sensitive_text(str(exc))[:200]
        if langsmith_ctx is not None:
            langsmith_ctx.__exit__(type(exc), exc, exc.__traceback__)
        raise
    else:
        if langsmith_ctx is not None:
            langsmith_ctx.__exit__(None, None, None)
    finally:
        trace_state["duration_ms"] = round((time.perf_counter() - trace_state["start_time"]) * 1000, 2)
