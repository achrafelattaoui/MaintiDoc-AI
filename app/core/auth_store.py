"""PostgreSQL persistence layer for Web Authentication users and sessions."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

import psycopg
from psycopg.rows import dict_row

from app.core.config import Settings, get_settings

logger = logging.getLogger("maintidoc.auth_store")

_ALLOWED_ROLES = frozenset({"techniciens_stockage", "responsables", "lecteurs"})
MAX_CONCURRENT_SESSIONS_PER_USER = 10


def _resolve_role_and_groups(
    groups: list[str],
    explicit_role: str | None = None,
) -> tuple[str, list[str]]:
    """Normalize primary role and RBAC groups without granting extra permissions."""
    cleaned_groups = [str(g).strip() for g in groups if str(g).strip() in _ALLOWED_ROLES]
    if explicit_role and explicit_role in _ALLOWED_ROLES:
        role = explicit_role
    elif "responsables" in cleaned_groups:
        role = "responsables"
    elif "techniciens_stockage" in cleaned_groups:
        role = "techniciens_stockage"
    else:
        role = "lecteurs"
    if not cleaned_groups:
        cleaned_groups = [role]
    return role, cleaned_groups


class PostgresAuthStore:
    """Manages persistent users and revocable JWT sessions in PostgreSQL."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def _connect(self) -> psycopg.Connection:
        return psycopg.connect(
            self.settings.postgres_dsn,
            row_factory=dict_row,
            connect_timeout=3,
        )

    def ensure_tables_ready(self) -> bool:
        """Apply pending migrations if users/sessions tables do not yet exist."""
        try:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT to_regclass('public.users') AS u, "
                        "to_regclass('public.sessions') AS s;"
                    )
                    row = cur.fetchone()
                    if row and row["u"] and row["s"]:
                        return True
            from app.rag.store import PgVectorStore

            PgVectorStore(self.settings).apply_migrations()
            return True
        except Exception as exc:
            logger.debug("PostgreSQL auth store unavailable: %s", exc)
            return False

    def seed_accounts(self, accounts: dict[str, dict[str, Any]]) -> int:
        """Idempotently migrate accounts into PostgreSQL without overwriting existing rows."""
        if not accounts:
            return 0
        inserted = 0
        with self._connect() as conn:
            with conn.cursor() as cur:
                for username, rec in accounts.items():
                    uname = str(username).strip()
                    email = str(rec.get("email") or f"{uname}@maintidoc.local").strip().lower()
                    role, groups = _resolve_role_and_groups(
                        list(rec.get("groups", [])),
                        rec.get("role"),
                    )
                    cur.execute(
                        """
                        INSERT INTO users (username, email, password_hash, role, groups, is_active)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT (username) DO NOTHING;
                        """,
                        (
                            uname,
                            email,
                            str(rec["password_hash"]),
                            role,
                            groups,
                            bool(rec.get("is_active", True)),
                        ),
                    )
                    inserted += cur.rowcount or 0
            conn.commit()
        return inserted

    def get_user_by_identifier(self, identifier: str) -> dict[str, Any] | None:
        """Fetch a user by email or username (case-insensitive)."""
        cleaned = (identifier or "").strip()
        if not cleaned:
            return None
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, username, email, password_hash, role, groups, is_active
                    FROM users
                    WHERE LOWER(email) = LOWER(%s) OR LOWER(username) = LOWER(%s)
                    LIMIT 1;
                    """,
                    (cleaned, cleaned),
                )
                return cur.fetchone()

    def record_session(
        self,
        user_db_id: int,
        jti: str,
        expires_at_ts: int,
        max_concurrent: int = MAX_CONCURRENT_SESSIONS_PER_USER,
    ) -> None:
        """Persist a new session JTI and cap concurrent active sessions per user."""
        exp_dt = datetime.fromtimestamp(expires_at_ts, tz=UTC)
        with self._connect() as conn:
            with conn.cursor() as cur:
                # Revoke oldest active sessions if user exceeds concurrent session limit
                cur.execute(
                    """
                    WITH active AS (
                        SELECT id
                        FROM sessions
                        WHERE user_id = %s AND revoked_at IS NULL AND expires_at > NOW()
                        ORDER BY created_at DESC, id DESC
                        OFFSET %s
                    )
                    UPDATE sessions
                    SET revoked_at = NOW()
                    WHERE id IN (SELECT id FROM active);
                    """,
                    (user_db_id, max(0, max_concurrent - 1)),
                )
                cur.execute(
                    """
                    INSERT INTO sessions (user_id, jti, expires_at)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (jti) DO NOTHING;
                    """,
                    (user_db_id, jti, exp_dt),
                )
            conn.commit()

    def validate_session(self, jti: str) -> tuple[bool, bool]:
        """Return (found_in_db, is_valid_and_active) for a session JTI."""
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT s.revoked_at, s.expires_at, u.is_active
                    FROM sessions s
                    JOIN users u ON u.id = s.user_id
                    WHERE s.jti = %s
                    LIMIT 1;
                    """,
                    (jti,),
                )
                row = cur.fetchone()
                if row is None:
                    return False, False
                now = datetime.now(UTC)
                is_valid = (
                    row["revoked_at"] is None
                    and row["expires_at"] is not None
                    and row["expires_at"] > now
                    and bool(row["is_active"])
                )
                return True, is_valid

    def revoke_session(self, jti: str) -> bool:
        """Mark a session JTI as revoked in PostgreSQL."""
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    UPDATE sessions
                    SET revoked_at = NOW()
                    WHERE jti = %s AND revoked_at IS NULL;
                    """,
                    (jti,),
                )
                updated = (cur.rowcount or 0) > 0
            conn.commit()
        return updated
