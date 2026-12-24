"""FastAPI web application and interactive frontend for MaintiDoc."""

from __future__ import annotations

import re
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
    status,
)
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.agent.graph import MaintiDocAgent
from app.agent.llm import OllamaClient
from app.agent.state import AgentOutput
from app.agent.tools import MockHistoryTool
from app.audio.asr import (
    ASREngine,
    ASREngineError,
    AudioValidationError,
    FasterWhisperEngine,
    TranscriptionResult,
    transcribe_audio_bytes,
)
from app.core.audit import (
    UserQuotaLimiter,
    enforce_audit_retention,
    log_audit_event,
    pseudonymize_user_id,
    redact_sensitive_text,
)
from app.core.auth import (
    AuthenticatedUser,
    authenticate_user,
    check_login_rate_limit,
    clear_auth_cookies,
    clear_failed_logins,
    create_session_token,
    get_current_user,
    record_failed_login,
    revoke_session,
    set_auth_cookies,
)
from app.core.config import get_settings
from app.core.feedback import FeedbackStore, FeedbackSubmitRequest
from app.core.observability import METRICS, trace_agent_run
from app.core.uploads import UploadValidationError, sanitize_filename
from app.integrations.telegram_bot import (
    TelegramUpdate,
    handle_telegram_update,
    verify_telegram_webhook_secret,
)
from app.rag.embeddings import get_text_embedder, get_visual_embedder
from app.rag.reranker import get_reranker
from app.rag.search import HybridRrfSearcher
from app.rag.store import PgVectorStore
from mcp_server.security import compute_content_hash


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Validate security configuration and enforce audit log retention on startup."""
    settings = get_settings()
    settings.validate_security_config()
    enforce_audit_retention()
    yield


app = FastAPI(
    title="MaintiDoc API",
    description="Assistant documentaire multimodal et agentique pour la maintenance SAN",
    version="0.1.0",
    lifespan=lifespan,
)

_cors_origins = [
    o.strip() for o in get_settings().CORS_ALLOWED_ORIGINS.split(",") if o.strip()
]
if _cors_origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
    )


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    """Attach defensive HTTP security headers to every response."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "SAMEORIGIN"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; "
        "script-src 'self'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob:; "
        "media-src 'self' blob:; "
        "connect-src 'self'; "
        "object-src 'self'; "
        "frame-ancestors 'self'; "
        "base-uri 'self'; "
        "form-action 'self'"
    )
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response

_quota_limiter = UserQuotaLimiter(max_requests_per_minute=get_settings().USER_QUOTA_PER_MINUTE)
_feedback_store = FeedbackStore()
# Maps thread_id -> {"user_id": str, "content_hash": str, "equipment_id": str}
_pending_approvals: dict[str, dict[str, str]] = {}
_AUTHORIZED_TICKET_GROUPS = {"techniciens_stockage", "responsables"}

_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_DOC_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_ELEM_ID_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,128}$")
_DOCUMENT_REGISTRY: dict[str, dict[str, object]] = {
    "SAN-MAN-001": {
        "pdf_path": (
            _PROJECT_ROOT / "data" / "raw" / "san" / "SAN-MAN-001.pdf"
            if (_PROJECT_ROOT / "data" / "raw" / "san" / "SAN-MAN-001.pdf").is_file()
            else _PROJECT_ROOT / "legacy" / "Manuel_Maintenance_SAN_Projet_Integrateur.pdf"
        ),
        "title": "Manuel de Maintenance SAN — SAN-LAB-2000",
        "version": "1.1",
        "equipment_family": "SAN",
        "license": "CC-BY-4.0",
        "access_groups": ["techniciens_stockage", "responsables"],
    },
    "COMP-SCREW-002": {
        "pdf_path": _PROJECT_ROOT / "data" / "raw" / "compresseurs" / "COMP-SCREW-002.pdf",
        "title": "Manuel Compresseur à Vis COMP-SCREW-002",
        "version": "1.0",
        "equipment_family": "compresseurs",
        "license": "CC-BY-4.0",
        "access_groups": ["techniciens_compresseurs", "responsables"],
    },
    "PUMP-CENTRIF-001": {
        "pdf_path": _PROJECT_ROOT / "data" / "raw" / "pompes" / "PUMP-CENTRIF-001.pdf",
        "title": "Manuel Pompe Centrifuge PUMP-CENTRIF-001",
        "version": "1.0",
        "equipment_family": "pompes",
        "license": "CC-BY-4.0",
        "access_groups": ["techniciens_pompes", "responsables"],
    },
}

_agent: MaintiDocAgent | None = None
_mock_agent: MaintiDocAgent | None = None
_asr_engine: ASREngine | None = None


def get_asr_engine() -> ASREngine:
    """Return singleton ASR engine configured from Settings."""
    global _asr_engine
    if _asr_engine is None:
        cfg = get_settings()
        _asr_engine = FasterWhisperEngine(model_size=cfg.ASR_MODEL_SIZE)
    return _asr_engine
TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
STATIC_DIR = Path(__file__).resolve().parent / "static"

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class WebMockLLM:
    """Fast deterministic test double for interactive web testing and offline validation."""

    def __init__(self, model_name: str = "MockLLM-Instant", model_version: str = "mock-1.1") -> None:
        self._model_name = model_name
        self._model_version = model_version
        self._supports_vision = True

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def model_version(self) -> str:
        return self._model_version

    @property
    def supports_vision(self) -> bool:
        return self._supports_vision

    def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
        images: list | None = None,
        timeout_seconds: float | None = None,
    ):
        import json
        import re

        from app.agent.llm import LLMResponse

        # 1. Visual analysis prompt
        if "visual_analysis" in prompt or "led_states" in prompt or images:
            content = (
                '{"is_readable": true, "unreadable_reason": null, '
                '"identified_equipment": "SAN-LAB-2000", '
                '"led_states": [{"label": "Controller A Alarm", "color": "orange", "state": "fixe"}], '
                '"observed_components": ["Panneau avant", "LED Alarme"], '
                '"visual_summary": "Voyant orange d\'alarme actif sur le contrôleur A du simulateur SAN-LAB 2000."}'
            )
            return LLMResponse(
                content=content,
                model_name=self._model_name,
                model_version=self._model_version,
                supports_vision=True,
                vision_applied=bool(images),
                latency_seconds=0.02,
            )

        # 2. Q05 (AL-01) inquiry: Return exact phrasing from Section 5 page 5
        prompt_lower = prompt.lower()
        if "al-01" in prompt_lower or "al01" in prompt_lower:
            content = (
                '{"answer": "AL-01 signifie que le chemin FC est dégradé et nécessite une vérification de DIAG-FC-01 et FIG-02.", '
                '"evidence_ids": ["E2"], '
                '"uncertainties": []}'
            )
        elif "voyant orange" in prompt_lower or "diagnostic certain" in prompt_lower:
            content = (
                '{"answer": "Le voyant orange indique une alerte sur le contrôleur mais ne permet pas '
                'à lui seul un diagnostic certain sans consulter le code d\'alarme actif.", '
                '"evidence_ids": ["E1"], '
                '"uncertainties": ["Consulter la console de gestion pour confirmation."]}'
            )
        else:
            # Extract first evidence ID from prompt if present
            eids = re.findall(r"\[(E\d+)\]", prompt)
            chosen_eids = [eids[0]] if eids else ["E1"]
            content = (
                '{"answer": "Information technique validée issue de la documentation officielle SAN-MAN-001.", '
                f'"evidence_ids": {json.dumps(chosen_eids)}, '
                '"uncertainties": []}'
            )

        return LLMResponse(
            content=content,
            model_name=self._model_name,
            model_version=self._model_version,
            supports_vision=True,
            vision_applied=False,
            latency_seconds=0.02,
        )


def get_agent(use_mock: bool = False) -> MaintiDocAgent:
    """Lazy initialize and return singleton agent instance."""
    global _agent, _mock_agent
    if use_mock:
        if _mock_agent is None:
            settings = get_settings()
            store = PgVectorStore(settings=settings)
            _mock_agent = MaintiDocAgent(
                llm=WebMockLLM(),
                searcher=HybridRrfSearcher(
                    store=store,
                    text_embedder=get_text_embedder(mock=False),
                    visual_embedder=get_visual_embedder(mock=False),
                    reranker=None,
                ),
                history_tool=MockHistoryTool(),
            )
        return _mock_agent

    if _agent is None:
        settings = get_settings()
        llm = OllamaClient(
            base_url=settings.OLLAMA_BASE_URL,
            model_name=settings.OLLAMA_MODEL,
            timeout_seconds=settings.OLLAMA_TIMEOUT_SECONDS,
        )
        text_emb = get_text_embedder(mock=False)
        vis_emb = get_visual_embedder(mock=False)
        reranker = get_reranker(force_mock=not settings.RERANK_ENABLED)
        store = PgVectorStore(settings=settings)
        searcher = HybridRrfSearcher(
            store=store,
            text_embedder=text_emb,
            visual_embedder=vis_emb,
            reranker=reranker,
        )
        history_tool = MockHistoryTool()
        _agent = MaintiDocAgent(llm=llm, searcher=searcher, history_tool=history_tool)
    return _agent


class LoginRequest(BaseModel):
    """Login credentials payload (accepts email or username)."""

    username: str | None = Field(default=None, min_length=1, max_length=255)
    email: str | None = Field(default=None, min_length=1, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)


class AskRequest(BaseModel):
    """Query payload for MaintiDoc assistant."""

    question: str = Field(..., min_length=1, max_length=2000)
    user_groups: list[str] | None = None
    user_id: str | None = None
    image_name: str | None = Field(default=None, max_length=255)
    use_mock: bool = False
    use_precomputed: bool = False


class ApproveRequest(BaseModel):
    """Human approval payload to resume a suspended ticket creation workflow."""

    thread_id: str = Field(..., min_length=1, max_length=128)
    approved: bool
    title: str = Field(..., min_length=1, max_length=256)
    description: str = Field(..., min_length=1, max_length=2000)
    use_mock: bool = False


def _auth_user_dep(request: Request) -> AuthenticatedUser:
    return get_current_user(request, require_csrf=True)


def _auth_user_read_dep(request: Request) -> AuthenticatedUser:
    return get_current_user(request, require_csrf=False)


@app.post("/api/login")
def login(req: LoginRequest, request: Request, response: Response) -> dict[str, object]:
    """Authenticate user with PBKDF2 password verification and issue HS256 JWT + CSRF cookie."""
    req_id = str(uuid.uuid4())
    t0 = time.perf_counter()
    settings = get_settings()
    identifier = (req.email or req.username or "").strip()
    if not identifier:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Email ou nom d'utilisateur requis.",
        )
    client_ip = request.client.host if request.client else "unknown"
    rate_key = f"{client_ip}:{identifier.lower()}"
    if not check_login_rate_limit(rate_key):
        METRICS.record_auth_failure()
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Trop de tentatives de connexion. Réessayez dans quelques instants.",
        )

    user = authenticate_user(identifier, req.password, settings=settings)
    if user is None:
        record_failed_login(rate_key)
        METRICS.record_auth_failure()
        log_audit_event(
            event_type="AUTH_LOGIN",
            request_id=req_id,
            user_id=identifier,
            user_groups=[],
            status="denied",
            duration_ms=(time.perf_counter() - t0) * 1000,
            details={"reason": "invalid_credentials"},
        )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Identifiants invalides.",
        )

    clear_failed_logins(rate_key)
    session_token, csrf_token = create_session_token(user, settings=settings)
    set_auth_cookies(response, session_token, csrf_token, settings=settings)
    log_audit_event(
        event_type="AUTH_LOGIN",
        request_id=req_id,
        user_id=user.user_id,
        user_groups=user.user_groups,
        status="allowed",
        duration_ms=(time.perf_counter() - t0) * 1000,
    )
    return {
        "status": "authenticated",
        "user_id": user.user_id,
        "email": user.email,
        "user_groups": user.user_groups,
        "csrf_token": csrf_token,
    }


@app.post("/api/logout")
def logout(
    response: Response,
    user: AuthenticatedUser = Depends(_auth_user_dep),
) -> dict[str, str]:
    """Revoke current session and clear authentication cookies."""
    req_id = str(uuid.uuid4())
    revoke_session(user.jti, settings=get_settings())
    clear_auth_cookies(response)
    log_audit_event(
        event_type="AUTH_LOGOUT",
        request_id=req_id,
        user_id=user.user_id,
        user_groups=user.user_groups,
        status="success",
    )
    return {"status": "logged_out"}


@app.get("/api/me")
def me(user: AuthenticatedUser = Depends(_auth_user_read_dep)) -> dict[str, object]:
    """Return current server-verified user identity and mode."""
    settings = get_settings()
    return {
        "user_id": user.user_id,
        "email": user.email,
        "user_groups": user.user_groups,
        "auth_method": user.auth_method,
        "demo_mode": settings.DEMO_MODE and settings.ENVIRONMENT != "production",
    }


@app.get("/health")
def health() -> dict[str, str]:
    """Liveness probe for Docker and orchestrators."""
    return {"status": "ok", "service": "maintidoc", "version": "0.1.0"}


@app.get("/ready")
def ready(response: Response) -> dict[str, object]:
    """Readiness probe verifying PostgreSQL connectivity."""
    try:
        store = PgVectorStore()
        with store.get_connection(register_vec=False) as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
        return {"status": "ready", "postgres": "connected"}
    except Exception as exc:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "not_ready", "postgres": redact_sensitive_text(str(exc))[:120]}


@app.get("/metrics", response_class=PlainTextResponse)
def metrics() -> str:
    """Expose Prometheus-compatible operational metrics (no secrets or PII)."""
    return METRICS.render_prometheus()


def _resolve_document_with_rbac(
    document_id: str,
    user: AuthenticatedUser,
) -> tuple[dict[str, object], Path | None]:
    """Validate document_id, enforce RBAC via PgVectorStore or registry, and return (metadata, pdf_path)."""
    if not _DOC_ID_RE.match(document_id):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Identifiant de document invalide.")

    reg_entry = _DOCUMENT_REGISTRY.get(document_id)
    pdf_path: Path | None = reg_entry["pdf_path"] if reg_entry else None  # type: ignore[assignment]

    try:
        store = PgVectorStore()
        db_status, db_meta = store.get_document_metadata(document_id, user.user_groups)
        if db_status == "forbidden":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Accès refusé à ce document.")
        if db_status == "allowed" and db_meta is not None:
            return dict(db_meta), pdf_path
        if db_status == "not_found" and not reg_entry:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document introuvable.")
    except HTTPException:
        raise
    except Exception:
        # DB unreachable: fall back to static registry RBAC check without exposing paths
        pass

    if not reg_entry:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document introuvable.")

    allowed_groups = set(reg_entry["access_groups"])  # type: ignore[arg-type]
    if not (allowed_groups & set(user.user_groups)):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Accès refusé à ce document.")

    meta: dict[str, object] = {
        "document_id": document_id,
        "title": reg_entry["title"],
        "version": reg_entry["version"],
        "equipment_family": reg_entry["equipment_family"],
        "license": reg_entry["license"],
    }
    return meta, pdf_path


@app.get("/api/documents/{document_id}")
def get_document_metadata_endpoint(
    document_id: str,
    user: AuthenticatedUser = Depends(_auth_user_read_dep),
) -> dict[str, object]:
    """Return safe document metadata after verifying RBAC permissions."""
    meta, pdf_path = _resolve_document_with_rbac(document_id, user)
    meta["pdf_available"] = bool(pdf_path and pdf_path.is_file())
    return meta


@app.get("/api/documents/{document_id}/pdf")
def get_document_pdf_endpoint(
    document_id: str,
    page: int = Query(default=1, ge=1, le=500),
    user: AuthenticatedUser = Depends(_auth_user_read_dep),
) -> FileResponse:
    """Serve authorized PDF document inline for embedded browser viewing."""
    _meta, pdf_path = _resolve_document_with_rbac(document_id, user)
    if not pdf_path or not pdf_path.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Fichier PDF source indisponible pour ce document.",
        )
    return FileResponse(
        path=str(pdf_path),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'inline; filename="{document_id}.pdf"',
            "X-Document-Page": str(page),
        },
    )


@app.get("/api/documents/{document_id}/evidence")
def get_document_evidence_endpoint(
    document_id: str,
    element_id: str = Query(..., min_length=1, max_length=128),
    page: int | None = Query(default=None, ge=1, le=500),
    user: AuthenticatedUser = Depends(_auth_user_read_dep),
) -> dict[str, object]:
    """Return verified chunk/image excerpt and metadata for an interactive citation."""
    if not _ELEM_ID_RE.match(element_id):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Identifiant d'élément invalide.")
    meta, pdf_path = _resolve_document_with_rbac(document_id, user)

    try:
        store = PgVectorStore()
        db_status, detail = store.get_evidence_detail(document_id, element_id, user.user_groups, page=page)
        if db_status == "forbidden":
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Accès refusé à cette preuve.")
        if db_status == "allowed" and detail is not None:
            detail["pdf_available"] = bool(pdf_path and pdf_path.is_file())
            return detail
    except HTTPException:
        raise
    except Exception:
        pass

    # Clean fallback when PostgreSQL is offline: check if an extracted page image matches
    images_dir = Path(get_settings().IMAGES_DIR)
    matched_image: str | None = None
    if page is not None:
        candidate = f"{document_id}_p{page:02d}_image_01.png"
        if (images_dir / candidate).is_file():
            matched_image = candidate

    return {
        "document_id": document_id,
        "page": page or 1,
        "element_id": element_id,
        "element_type": "image" if ("image" in element_id or "fig" in element_id.lower()) else "text",
        "excerpt": "",
        "image_name": matched_image,
        "document": meta,
        "pdf_available": bool(pdf_path and pdf_path.is_file()),
    }


@app.get("/api/images/{image_name}")
def get_image_endpoint(
    image_name: str,
    user: AuthenticatedUser = Depends(_auth_user_read_dep),
) -> FileResponse:
    """Serve an authorized extracted technical image without exposing filesystem paths."""
    try:
        safe_name = sanitize_filename(image_name)
    except UploadValidationError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Nom d'image invalide.")

    images_dir = Path(get_settings().IMAGES_DIR).resolve()
    target = (images_dir / safe_name).resolve()
    if target.parent != images_dir or not target.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image introuvable.")

    allowed = False
    try:
        allowed = PgVectorStore().check_image_access(safe_name, user.user_groups)
    except Exception:
        # Fallback RBAC via document prefix in registry when DB is offline
        doc_prefix = safe_name.split("_p")[0] if "_p" in safe_name else ""
        reg = _DOCUMENT_REGISTRY.get(doc_prefix)
        if reg and (set(reg["access_groups"]) & set(user.user_groups)):  # type: ignore[arg-type]
            allowed = True

    if not allowed:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Accès refusé à cette image.")

    media_type = "image/png" if safe_name.lower().endswith(".png") else "image/jpeg"
    return FileResponse(path=str(target), media_type=media_type)


@app.post("/api/telegram/webhook")
def telegram_webhook(
    update: TelegramUpdate,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
    use_mock: bool = False,
) -> dict[str, object]:
    """Receive and process a Telegram Bot webhook update securely."""
    req_id = str(uuid.uuid4())
    settings = get_settings()
    verify_telegram_webhook_secret(x_telegram_bot_api_secret_token, settings=settings)
    agent = get_agent(use_mock=use_mock)
    return handle_telegram_update(update, agent=agent, request_id=req_id, settings=settings)


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    """Serve interactive web frontend."""
    html_file = TEMPLATES_DIR / "index.html"
    if not html_file.is_file():
        raise HTTPException(status_code=404, detail="Template frontend introuvable")
    return html_file.read_text(encoding="utf-8")


@app.post("/api/audio/transcribe", response_model=TranscriptionResult)
async def transcribe_audio_endpoint(
    file: UploadFile = File(...),
    language: str | None = Form(default=None),
    user: AuthenticatedUser = Depends(_auth_user_dep),
) -> TranscriptionResult:
    """Transcribe uploaded/recorded speech audio locally without persisting audio or auto-translating."""
    req_id = str(uuid.uuid4())
    t0 = time.perf_counter()
    settings = get_settings()

    allowed, _remaining = _quota_limiter.check_and_consume(
        user.user_id, limit_override=settings.USER_QUOTA_PER_MINUTE
    )
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Quota de requêtes dépassé.",
        )

    clean_lang: str | None = None
    if language and language.strip():
        cand = language.strip().lower()
        if not re.match(r"^[a-z]{2}$", cand):
            raise HTTPException(status_code=400, detail="Code langue invalide (2 lettres attendues).")
        clean_lang = cand

    raw_bytes = await file.read(settings.ASR_MAX_AUDIO_BYTES + 1)
    if len(raw_bytes) > settings.ASR_MAX_AUDIO_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=f"Fichier audio trop volumineux (max {settings.ASR_MAX_AUDIO_BYTES // (1024 * 1024)} Mo).",
        )

    try:
        result = transcribe_audio_bytes(
            filename=file.filename or "recording.webm",
            data=raw_bytes,
            engine=get_asr_engine(),
            content_type=file.content_type,
            language=clean_lang,
            settings=settings,
        )
    except AudioValidationError as exc:
        log_audit_event(
            event_type="AUDIO_TRANSCRIBE",
            request_id=req_id,
            user_id=user.user_id,
            user_groups=user.user_groups,
            status="rejected",
            duration_ms=(time.perf_counter() - t0) * 1000,
            details={"reason": redact_sensitive_text(str(exc))},
        )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except ASREngineError as exc:
        log_audit_event(
            event_type="AUDIO_TRANSCRIBE",
            request_id=req_id,
            user_id=user.user_id,
            user_groups=user.user_groups,
            status="error",
            duration_ms=(time.perf_counter() - t0) * 1000,
            details={"error": redact_sensitive_text(str(exc))},
        )
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Erreur interne lors de la transcription audio.",
        )

    log_audit_event(
        event_type="AUDIO_TRANSCRIBE",
        request_id=req_id,
        user_id=user.user_id,
        user_groups=user.user_groups,
        status="success",
        duration_ms=(time.perf_counter() - t0) * 1000,
        details={
            "detected_language": result.language,
            "confidence_label": result.confidence_label,
            "duration_seconds": result.duration_seconds,
        },
    )
    return result


@app.post("/api/ask", response_model=AgentOutput)
def ask(
    req: AskRequest,
    user: AuthenticatedUser = Depends(_auth_user_dep),
) -> AgentOutput:
    """Execute LangGraph agent on maintenance question with server-enforced RBAC."""
    req_id = str(uuid.uuid4())
    t0 = time.perf_counter()
    settings = get_settings()

    # Reject explicit privilege escalation / identity spoofing from client payload
    if req.user_groups is not None:
        if not set(req.user_groups).issubset(set(user.user_groups)):
            log_audit_event(
                event_type="RBAC_SPOOF_ATTEMPT",
                request_id=req_id,
                user_id=user.user_id,
                user_groups=user.user_groups,
                status="denied",
                details={"attempted_groups": req.user_groups},
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Tentative de modification non autorisée des groupes utilisateur.",
            )

    if req.user_id is not None and user.auth_method != "demo" and req.user_id != user.user_id:
        log_audit_event(
            event_type="IDENTITY_SPOOF_ATTEMPT",
            request_id=req_id,
            user_id=user.user_id,
            user_groups=user.user_groups,
            status="denied",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Usurpation d'identité détectée.",
        )

    # Enforce per-user quota
    allowed, remaining = _quota_limiter.check_and_consume(
        user.user_id, limit_override=settings.USER_QUOTA_PER_MINUTE
    )
    if not allowed:
        log_audit_event(
            event_type="QUOTA_EXCEEDED",
            request_id=req_id,
            user_id=user.user_id,
            user_groups=user.user_groups,
            status="denied",
        )
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Quota de requêtes dépassé. Veuillez patienter avant de réessayer.",
        )

    if req.use_precomputed:
        import json

        pre_file = Path("data/precomputed_demo.json")
        if pre_file.is_file():
            data = json.loads(pre_file.read_text(encoding="utf-8"))
            q_lower = req.question.lower()
            key = "q05"
            if "voyant orange" in q_lower or "diagnostic" in q_lower or req.image_name:
                key = "q06"
            elif "failover" in q_lower or "bascul" in q_lower or "supprim" in q_lower or "zoning" in q_lower:
                key = "q10"
            elif "al-01" in q_lower or "al01" in q_lower:
                key = "q05"
            if key in data:
                pre_out = AgentOutput.model_validate(data[key])
                pre_out.response_id = req_id
                return pre_out

    agent = get_agent(use_mock=req.use_mock)

    image_path: str | None = None
    if req.image_name:
        # Path traversal prevention + strict RBAC check in PostgreSQL
        clean_name = req.image_name.strip()
        if "/" in clean_name or "\\" in clean_name or ".." in clean_name or Path(clean_name).name != clean_name:
            log_audit_event(
                event_type="PATH_TRAVERSAL_ATTEMPT",
                request_id=req_id,
                user_id=user.user_id,
                user_groups=user.user_groups,
                status="denied",
                details={"image_name": clean_name},
            )
            raise HTTPException(status_code=400, detail="Nom d'image invalide.")

        base_dir = Path(settings.IMAGES_DIR).resolve()
        p = (base_dir / clean_name).resolve()
        if not p.is_relative_to(base_dir) or not p.is_file():
            raise HTTPException(
                status_code=400,
                detail=f"Image non trouvée sur le serveur : {clean_name}",
            )

        store = getattr(agent.searcher, "store", None)
        if store is not None and hasattr(store, "check_image_access"):
            if not store.check_image_access(clean_name, user.user_groups):
                log_audit_event(
                    event_type="RBAC_IMAGE_ACCESS",
                    request_id=req_id,
                    user_id=user.user_id,
                    user_groups=user.user_groups,
                    status="denied",
                    details={"image_name": clean_name},
                )
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Accès refusé à cette image technique pour votre profil.",
                )
        image_path = str(p)

    try:
        with trace_agent_run(
            name="maintidoc_ask",
            request_id=req_id,
            user_pseudo=pseudonymize_user_id(user.user_id),
            user_groups=user.user_groups,
            metadata={"use_mock": req.use_mock, "has_image": bool(image_path)},
            settings=settings,
        ):
            output = agent.run(
                question=req.question,
                user_groups=user.user_groups,
                user_id=user.user_id,
                image_path=image_path,
            )
    except Exception as exc:
        elapsed_ms = (time.perf_counter() - t0) * 1000
        METRICS.record_request(elapsed_ms, is_error=True)
        log_audit_event(
            event_type="ASK_ERROR",
            request_id=req_id,
            user_id=user.user_id,
            user_groups=user.user_groups,
            status="error",
            duration_ms=elapsed_ms,
            details={"error": redact_sensitive_text(str(exc))},
        )
        raise HTTPException(status_code=500, detail="Erreur interne lors du traitement de la demande.")

    elapsed_ms = (time.perf_counter() - t0) * 1000
    METRICS.record_request(
        elapsed_ms,
        is_error=False,
        is_timeout=(
            "timeout" in (output.answer or "").lower()
            or any("timeout" in u.lower() for u in output.uncertainties)
        ),
    )
    METRICS.record_llm_calls(output.metadata.llm_calls)

    if output.proposed_action and output.thread_id:
        _pending_approvals[output.thread_id] = {
            "user_id": user.user_id,
            "content_hash": compute_content_hash(
                output.proposed_action.title,
                output.proposed_action.description,
            ),
            "equipment_id": output.proposed_action.equipment_id,
        }

    log_audit_event(
        event_type="ASK_COMPLETED",
        request_id=req_id,
        user_id=user.user_id,
        user_groups=user.user_groups,
        status=output.status,
        duration_ms=(time.perf_counter() - t0) * 1000,
        details={
            "llm_calls": output.metadata.llm_calls,
            "tool_calls": output.metadata.tool_calls,
            "visited_nodes": output.metadata.visited_nodes,
            "has_proposed_action": bool(output.proposed_action),
            "quota_remaining": remaining,
        },
    )
    output.response_id = output.response_id or req_id
    return output


@app.post("/api/feedback")
def submit_feedback_endpoint(
    req: FeedbackSubmitRequest,
    user: AuthenticatedUser = Depends(_auth_user_dep),
) -> dict[str, object]:
    """Create or update the authenticated user's single active feedback for a response."""
    req_id = str(uuid.uuid4())
    saved = _feedback_store.upsert_feedback(user_id=user.user_id, payload=req)
    log_audit_event(
        event_type="USER_FEEDBACK_UPSERT",
        request_id=req_id,
        user_id=user.user_id,
        user_groups=user.user_groups,
        status=req.rating,
        details={"response_id": req.response_id, "category": req.category},
    )
    return {"status": "saved", "feedback": saved}


@app.get("/api/feedback/me/{response_id}")
def get_my_feedback_endpoint(
    response_id: str,
    user: AuthenticatedUser = Depends(_auth_user_read_dep),
) -> dict[str, object]:
    """Return only the current user's feedback for a given response_id."""
    if not _DOC_ID_RE.match(response_id):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Identifiant de réponse invalide.")
    rec = _feedback_store.get_user_feedback(response_id=response_id, user_id=user.user_id)
    return {"feedback": rec}


@app.delete("/api/feedback/{response_id}")
def delete_my_feedback_endpoint(
    response_id: str,
    user: AuthenticatedUser = Depends(_auth_user_dep),
) -> dict[str, str]:
    """Withdraw the authenticated user's own feedback on a response."""
    if not _DOC_ID_RE.match(response_id):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Identifiant de réponse invalide.")
    result = _feedback_store.delete_user_feedback(response_id=response_id, user_id=user.user_id)
    if result == "forbidden":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Impossible de modifier ou supprimer le feedback d'un autre utilisateur.",
        )
    if result == "not_found":
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Aucun feedback actif pour cette réponse.",
        )
    return {"status": "deleted", "response_id": response_id}


@app.get("/api/feedback/dashboard")
def feedback_dashboard_endpoint(
    user: AuthenticatedUser = Depends(_auth_user_read_dep),
) -> dict[str, object]:
    """Return aggregated quality metrics strictly for authorized 'responsables' role."""
    if "responsables" not in set(user.user_groups):
        log_audit_event(
            event_type="RBAC_FEEDBACK_DASHBOARD",
            request_id=str(uuid.uuid4()),
            user_id=user.user_id,
            user_groups=user.user_groups,
            status="denied",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Accès réservé au rôle 'responsables'.",
        )
    return _feedback_store.get_dashboard_summary()


@app.post("/api/approve", response_model=AgentOutput)
def approve_ticket(
    req: ApproveRequest,
    user: AuthenticatedUser = Depends(_auth_user_dep),
) -> AgentOutput:
    """Resume a suspended LangGraph ticket approval ONLY after strict server checks."""
    req_id = str(uuid.uuid4())
    t0 = time.perf_counter()

    if not (set(user.user_groups) & _AUTHORIZED_TICKET_GROUPS):
        log_audit_event(
            event_type="RBAC_APPROVAL",
            request_id=req_id,
            user_id=user.user_id,
            user_groups=user.user_groups,
            status="denied",
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Habilitation insuffisante pour approuver un ticket.",
        )

    pending = _pending_approvals.get(req.thread_id)
    if not pending:
        log_audit_event(
            event_type="APPROVAL_INVALID_THREAD",
            request_id=req_id,
            user_id=user.user_id,
            user_groups=user.user_groups,
            status="denied",
            details={"thread_id": req.thread_id},
        )
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Aucune demande d'approbation active pour ce thread.",
        )

    if pending["user_id"] != user.user_id:
        log_audit_event(
            event_type="APPROVAL_OWNER_MISMATCH",
            request_id=req_id,
            user_id=user.user_id,
            user_groups=user.user_groups,
            status="denied",
            details={"thread_id": req.thread_id},
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Ce brouillon appartient à un autre utilisateur.",
        )

    submitted_hash = compute_content_hash(req.title, req.description)
    if submitted_hash != pending["content_hash"]:
        # Invalidate pending approval on tampering
        _pending_approvals.pop(req.thread_id, None)
        log_audit_event(
            event_type="APPROVAL_CONTENT_TAMPERED",
            request_id=req_id,
            user_id=user.user_id,
            user_groups=user.user_groups,
            status="denied",
            details={"thread_id": req.thread_id},
        )
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Le contenu du ticket a été modifié : approbation invalidée.",
        )

    agent = get_agent(use_mock=req.use_mock)
    output = agent.resume_approval(
        thread_id=req.thread_id,
        approved=req.approved,
        user_id=user.user_id,
        user_groups=user.user_groups,
    )
    _pending_approvals.pop(req.thread_id, None)

    log_audit_event(
        event_type="HUMAN_APPROVAL" if req.approved else "HUMAN_REJECTION",
        request_id=req_id,
        user_id=user.user_id,
        user_groups=user.user_groups,
        status="approved" if req.approved else "rejected",
        duration_ms=(time.perf_counter() - t0) * 1000,
        details={
            "thread_id": req.thread_id,
            "ticket_id": output.created_ticket.get("ticket_id") if output.created_ticket else None,
        },
    )
    output.response_id = output.response_id or req_id
    return output
