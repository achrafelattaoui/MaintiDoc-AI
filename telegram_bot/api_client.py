"""HTTPX client connecting the Telegram bot exclusively to the MaintiDoc FastAPI backend."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import httpx


class MaintiDocApiError(RuntimeError):
    """Controlled error raised when the MaintiDoc backend cannot fulfill a request."""


@dataclass(frozen=True)
class RagQueryResult:
    """Normalized MaintiDoc API response payload."""

    status: str
    answer: str
    citations: list[dict[str, Any]] = field(default_factory=list)
    clarification_question: str | None = None
    uncertainties: list[str] = field(default_factory=list)


class MaintiDocApiClient:
    """Async HTTP client targeting FastAPI /health and /api/ask (no local RAG logic)."""

    def __init__(
        self,
        base_url: str,
        timeout_seconds: float = 120.0,
        bearer_token: str | None = None,
        username: str | None = None,
        password: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.bearer_token = bearer_token
        self.username = username
        self.password = password
        self._transport = transport
        self._session_cookies: httpx.Cookies = httpx.Cookies()
        self._csrf_token: str | None = None

    def _build_client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            base_url=self.base_url,
            timeout=self.timeout_seconds,
            transport=self._transport,
            cookies=self._session_cookies,
        )

    async def _ensure_auth(self, client: httpx.AsyncClient) -> dict[str, str]:
        headers: dict[str, str] = {"Content-Type": "application/json"}
        if self.bearer_token:
            headers["Authorization"] = f"Bearer {self.bearer_token}"
            return headers

        if self.username and self.password and not self._csrf_token:
            resp = await client.post(
                "/api/login",
                json={"username": self.username, "password": self.password},
            )
            if resp.status_code != 200:
                raise MaintiDocApiError("Échec d'authentification technique auprès du backend.")
            data = resp.json()
            self._csrf_token = str(data.get("csrf_token") or "")
            self._session_cookies.update(resp.cookies)

        if self._csrf_token:
            headers["X-CSRF-Token"] = self._csrf_token
        return headers

    async def check_health(self) -> bool:
        """Return True if FastAPI /health responds HTTP 200 with status ok."""
        try:
            async with self._build_client() as client:
                resp = await client.get("/health", timeout=5.0)
                if resp.status_code != 200:
                    return False
                data = resp.json()
                return isinstance(data, dict) and data.get("status") == "ok"
        except Exception:
            return False

    async def ask(self, question: str, telegram_user_id: int) -> RagQueryResult:
        """Forward a question to POST /api/ask with isolated per-user context."""
        cleaned = (question or "").strip()
        if not cleaned:
            raise MaintiDocApiError("La question est vide.")

        payload: dict[str, Any] = {
            "question": cleaned,
            "use_mock": False,
            "use_precomputed": False,
        }
        if not self.username:
            payload["user_id"] = f"tg_{telegram_user_id}"

        try:
            async with self._build_client() as client:
                headers = await self._ensure_auth(client)
                resp = await client.post("/api/ask", json=payload, headers=headers)
        except httpx.TimeoutException as exc:
            raise MaintiDocApiError(
                "Délai d'attente dépassé lors de la recherche documentaire."
            ) from exc
        except httpx.HTTPError as exc:
            raise MaintiDocApiError("Backend MaintiDoc indisponible.") from exc

        if resp.status_code == 401 or resp.status_code == 403:
            self._csrf_token = None
            raise MaintiDocApiError("Accès refusé par le backend MaintiDoc.")
        if resp.status_code == 503:
            raise MaintiDocApiError("Service IA ou base documentaire temporairement indisponible.")
        if resp.status_code >= 400:
            raise MaintiDocApiError(f"Erreur du backend MaintiDoc (HTTP {resp.status_code}).")

        try:
            data = resp.json()
        except ValueError as exc:
            raise MaintiDocApiError("Réponse JSON invalide reçue du backend.") from exc

        if not isinstance(data, dict) or "answer" not in data:
            raise MaintiDocApiError("Réponse incomplète reçue du backend.")

        answer = str(data.get("answer") or "").strip()
        if not answer:
            raise MaintiDocApiError("Le backend n'a retourné aucune réponse exploitable.")

        return RagQueryResult(
            status=str(data.get("status") or "answered"),
            answer=answer,
            citations=list(data.get("citations") or []),
            clarification_question=data.get("clarification_question"),
            uncertainties=list(data.get("uncertainties") or []),
        )
