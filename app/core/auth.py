"""Local authentication, PBKDF2 password hashing, signed sessions, and CSRF protection."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from typing import Any

from fastapi import HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from app.core.config import Settings, get_settings

SESSION_COOKIE_NAME = "maintidoc_session"
CSRF_COOKIE_NAME = "maintidoc_csrf"
PBKDF2_ITERATIONS = 310_000

# In-memory revocation list of logged-out session JTIs
_REVOKED_JTIS: set[str] = set()
# In-memory login brute-force tracker: key -> list of failed timestamps
_FAILED_LOGINS: dict[str, list[float]] = {}
LOGIN_MAX_ATTEMPTS = 5
LOGIN_WINDOW_SECONDS = 60.0


def _b64url_encode(data: bytes) -> str:
    """Base64url encode without padding per RFC 7515 / RFC 7519."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(segment: str) -> bytes:
    """Base64url decode with automatic padding restoration."""
    padding = "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode((segment + padding).encode("ascii"))


def check_login_rate_limit(identifier: str) -> bool:
    """Return True if login attempt is allowed, False if rate-limited."""
    now = time.time()
    attempts = [ts for ts in _FAILED_LOGINS.get(identifier, []) if now - ts < LOGIN_WINDOW_SECONDS]
    _FAILED_LOGINS[identifier] = attempts
    return len(attempts) < LOGIN_MAX_ATTEMPTS


def record_failed_login(identifier: str) -> None:
    """Record a failed login attempt for brute-force protection."""
    now = time.time()
    attempts = [ts for ts in _FAILED_LOGINS.get(identifier, []) if now - ts < LOGIN_WINDOW_SECONDS]
    attempts.append(now)
    _FAILED_LOGINS[identifier] = attempts


def clear_failed_logins(identifier: str) -> None:
    """Clear failed login counter after a successful authentication."""
    _FAILED_LOGINS.pop(identifier, None)


class AuthenticatedUser(BaseModel):
    """Server-verified identity and authorization groups."""

    user_id: str
    email: str | None = None
    user_groups: list[str] = Field(default_factory=list)
    auth_method: str = "session"  # "session", "bearer", or "demo"
    csrf_token: str | None = None
    jti: str | None = None
    db_id: int | None = None


def hash_password(password: str, salt: bytes | None = None, iterations: int = PBKDF2_ITERATIONS) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a random salt."""
    if not password:
        raise ValueError("Password cannot be empty.")
    effective_salt = salt if salt is not None else os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), effective_salt, iterations)
    return f"pbkdf2_sha256${iterations}${effective_salt.hex()}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash."""
    try:
        scheme, iter_s, salt_hex, expected_hex = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iter_s)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(expected_hex)
    except Exception:
        return False

    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(dk, expected)


def _get_dev_demo_users() -> dict[str, dict[str, Any]]:
    """Build ephemeral dev-only demo accounts (never active in production)."""
    # Passwords in dev mode can be overridden via env or generated per-process
    tech_pwd = os.getenv("DEMO_TECH_PASSWORD", "demo_tech_2026")
    resp_pwd = os.getenv("DEMO_RESP_PASSWORD", "demo_resp_2026")
    readonly_pwd = os.getenv("DEMO_READONLY_PASSWORD", "demo_reader_2026")
    return {
        "tech_demo": {
            "email": "tech_demo@maintidoc.local",
            "password_hash": hash_password(tech_pwd, iterations=100_000),
            "groups": ["techniciens_stockage"],
            "is_active": True,
        },
        "resp_demo": {
            "email": "resp_demo@maintidoc.local",
            "password_hash": hash_password(resp_pwd, iterations=100_000),
            "groups": ["techniciens_stockage", "responsables"],
            "is_active": True,
        },
        "lecteur_demo": {
            "email": "lecteur_demo@maintidoc.local",
            "password_hash": hash_password(readonly_pwd, iterations=100_000),
            "groups": ["lecteurs"],
            "is_active": True,
        },
    }


_CACHED_DEV_USERS: dict[str, dict[str, Any]] | None = None


def load_user_directory(settings: Settings | None = None) -> dict[str, dict[str, Any]]:
    """Load configured users from AUTH_USERS_JSON or dev-only demo users."""
    global _CACHED_DEV_USERS
    cfg = settings or get_settings()
    if cfg.AUTH_USERS_JSON and cfg.AUTH_USERS_JSON.strip():
        raw = json.loads(cfg.AUTH_USERS_JSON)
        users: dict[str, dict[str, Any]] = {}
        if isinstance(raw, list):
            for entry in raw:
                uid = str(entry["user_id"]).strip()
                users[uid] = {
                    "email": str(entry.get("email") or f"{uid}@maintidoc.local").strip().lower(),
                    "password_hash": str(entry["password_hash"]),
                    "groups": [str(g) for g in entry.get("groups", [])],
                    "is_active": bool(entry.get("is_active", True)),
                }
        elif isinstance(raw, dict):
            for uid, entry in raw.items():
                uid_s = str(uid).strip()
                users[uid_s] = {
                    "email": str(entry.get("email") or f"{uid_s}@maintidoc.local").strip().lower(),
                    "password_hash": str(entry["password_hash"]),
                    "groups": [str(g) for g in entry.get("groups", [])],
                    "is_active": bool(entry.get("is_active", True)),
                }
        return users

    if cfg.ENVIRONMENT == "production":
        return {}

    if _CACHED_DEV_USERS is None:
        _CACHED_DEV_USERS = _get_dev_demo_users()
    return _CACHED_DEV_USERS


def _get_auth_store(cfg: Settings):
    from app.core.auth_store import PostgresAuthStore

    store = PostgresAuthStore(cfg)
    if store.ensure_tables_ready():
        return store
    return None


def sync_users_to_db(settings: Settings | None = None) -> int:
    """Idempotently seed configured/demo users into PostgreSQL when available."""
    cfg = settings or get_settings()
    store = _get_auth_store(cfg)
    if store is None:
        return 0
    return store.seed_accounts(load_user_directory(cfg))


def authenticate_user(
    username: str,
    password: str,
    settings: Settings | None = None,
) -> AuthenticatedUser | None:
    """Authenticate a user by email or username with PBKDF2-verified password."""
    cfg = settings or get_settings()
    identifier = (username or "").strip()
    if not identifier or not password:
        return None

    store = _get_auth_store(cfg)
    if store is not None:
        store.seed_accounts(load_user_directory(cfg))
        rec = store.get_user_by_identifier(identifier)
        if not rec or not rec.get("is_active", True):
            return None
        if not verify_password(password, rec["password_hash"]):
            return None
        return AuthenticatedUser(
            user_id=str(rec["username"]),
            email=str(rec["email"]),
            user_groups=list(rec.get("groups") or [rec["role"]]),
            auth_method="session",
            db_id=int(rec["id"]),
        )

    users = load_user_directory(cfg)
    id_lower = identifier.lower()
    matched_uid: str | None = None
    matched_rec: dict[str, Any] | None = None
    if identifier in users:
        matched_uid = identifier
        matched_rec = users[identifier]
    else:
        for uid, rec in users.items():
            if uid.lower() == id_lower or str(rec.get("email", "")).lower() == id_lower:
                matched_uid = uid
                matched_rec = rec
                break

    if not matched_uid or not matched_rec or not matched_rec.get("is_active", True):
        return None
    if not verify_password(password, matched_rec["password_hash"]):
        return None
    return AuthenticatedUser(
        user_id=matched_uid,
        email=matched_rec.get("email"),
        user_groups=list(matched_rec.get("groups", [])),
        auth_method="session",
    )


def create_session_token(
    user: AuthenticatedUser,
    settings: Settings | None = None,
    ttl_seconds: int | None = None,
) -> tuple[str, str]:
    """Create a standard RFC 7519 HS256 JWT session token and matching CSRF token."""
    cfg = settings or get_settings()
    secret = cfg.get_auth_secret()
    ttl = ttl_seconds if ttl_seconds is not None else cfg.SESSION_TTL_SECONDS
    now = int(time.time())
    csrf_token = secrets.token_urlsafe(24)
    jti = secrets.token_hex(16)

    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": user.user_id,
        "user_id": user.user_id,
        "email": user.email,
        "groups": list(user.user_groups),
        "user_groups": list(user.user_groups),
        "csrf": csrf_token,
        "jti": jti,
        "iat": now,
        "exp": now + ttl,
    }
    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    sig_bytes = hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
    sig_b64 = _b64url_encode(sig_bytes)
    if user.db_id is not None:
        store = _get_auth_store(cfg)
        if store is not None:
            store.record_session(user.db_id, jti, now + ttl)
    return f"{header_b64}.{payload_b64}.{sig_b64}", csrf_token


def verify_session_token(
    token: str,
    settings: Settings | None = None,
) -> AuthenticatedUser | None:
    """Verify HS256 JWT signature, algorithm, expiration, and revocation status."""
    if not token or token.count(".") != 2:
        return None
    cfg = settings or get_settings()
    secret = cfg.get_auth_secret()
    try:
        header_b64, payload_b64, sig_b64 = token.split(".", 2)
        header = json.loads(_b64url_decode(header_b64).decode("utf-8"))
        if header.get("alg") != "HS256" or header.get("typ") != "JWT":
            return None

        signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
        expected_sig = _b64url_encode(
            hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()
        )
        if not hmac.compare_digest(sig_b64, expected_sig):
            return None

        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception:
        return None

    now = int(time.time())
    exp = payload.get("exp")
    if exp is None or now > int(exp):
        return None

    jti = payload.get("jti")
    if jti and jti in _REVOKED_JTIS:
        return None
    if jti:
        store = _get_auth_store(cfg)
        if store is not None:
            found_in_db, is_valid = store.validate_session(str(jti))
            if found_in_db and not is_valid:
                return None

    subject = payload.get("sub") or payload.get("user_id")
    if not subject:
        return None
    groups = payload.get("groups") if "groups" in payload else payload.get("user_groups", [])

    return AuthenticatedUser(
        user_id=str(subject),
        email=payload.get("email"),
        user_groups=[str(g) for g in groups],
        auth_method="jwt",
        csrf_token=payload.get("csrf"),
        jti=jti,
    )


def revoke_session(jti: str | None, settings: Settings | None = None) -> None:
    """Revoke a session identifier on logout (memory + PostgreSQL when available)."""
    if jti:
        _REVOKED_JTIS.add(jti)
        cfg = settings or get_settings()
        store = _get_auth_store(cfg)
        if store is not None:
            store.revoke_session(jti)


def set_auth_cookies(
    response: Response,
    session_token: str,
    csrf_token: str,
    settings: Settings | None = None,
) -> None:
    """Attach HttpOnly session cookie and readable CSRF cookie."""
    cfg = settings or get_settings()
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=session_token,
        max_age=cfg.SESSION_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        secure=cfg.is_cookie_secure,
        path="/",
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=csrf_token,
        max_age=cfg.SESSION_TTL_SECONDS,
        httponly=False,
        samesite="lax",
        secure=cfg.is_cookie_secure,
        path="/",
    )


def clear_auth_cookies(response: Response) -> None:
    """Clear authentication and CSRF cookies on logout."""
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(key=CSRF_COOKIE_NAME, path="/")


def get_current_user(
    request: Request,
    require_csrf: bool = True,
    settings: Settings | None = None,
) -> AuthenticatedUser:
    """Resolve authenticated user from session cookie or Bearer token.

    Enforces CSRF double-submit check for cookie-authenticated mutating/API requests.
    In DEMO_MODE (never in production), allows unauthenticated demo fallback with
    fixed server-side demo groups if no session is present.
    """
    cfg = settings or get_settings()

    # 1. Check Bearer token header (API/CLI clients)
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:].strip()
        user = verify_session_token(token, settings=cfg)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Jeton de session invalide ou expiré.",
            )
        user.auth_method = "bearer"
        return user

    # 2. Check signed session cookie
    cookie_token = request.cookies.get(SESSION_COOKIE_NAME)
    if cookie_token:
        user = verify_session_token(cookie_token, settings=cfg)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Session expirée ou invalide. Veuillez vous reconnecter.",
            )
        if require_csrf and request.method in ("POST", "PUT", "PATCH", "DELETE"):
            csrf_cookie = request.cookies.get(CSRF_COOKIE_NAME, "")
            csrf_header = request.headers.get("X-CSRF-Token", "")
            if (
                not csrf_cookie
                or not csrf_header
                or not user.csrf_token
                or not hmac.compare_digest(csrf_cookie, csrf_header)
                or not hmac.compare_digest(csrf_header, user.csrf_token)
            ):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Jeton CSRF manquant ou invalide.",
                )
        return user

    # 3. Unauthenticated request: allow ONLY if DEMO_MODE=True AND not production
    if cfg.DEMO_MODE and cfg.ENVIRONMENT != "production":
        return AuthenticatedUser(
            user_id="demo_operator",
            user_groups=["techniciens_stockage"],
            auth_method="demo",
        )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentification requise pour accéder à MaintiDoc.",
    )
