"""Durable SQLite message queue for WhatsApp webhook deduplication and crash-safe recovery."""

from __future__ import annotations

import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class QueuedMessage:
    """Represents a persisted WhatsApp message job."""

    msg_id: str
    sender: str
    question: str
    status: str
    reply_text: str | None
    attempts: int
    last_error: str | None


class WhatsAppQueueStore:
    """SQLite-backed durable queue preventing duplicate RAG calls and double replies."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=10.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=FULL;")
        return conn

    def _init_schema(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS whatsapp_messages (
                    msg_id TEXT PRIMARY KEY,
                    sender TEXT NOT NULL,
                    question TEXT NOT NULL,
                    status TEXT NOT NULL,
                    reply_text TEXT,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    last_error TEXT,
                    next_retry_at REAL NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL
                );
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_wa_status_retry "
                "ON whatsapp_messages (status, next_retry_at);"
            )
            conn.commit()

    def enqueue(
        self,
        msg_id: str,
        sender: str,
        question: str,
        initial_status: str = "pending",
        reply_text: str | None = None,
    ) -> bool:
        """Persist a new message atomically; return False if msg_id already exists."""
        now = time.time()
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT OR IGNORE INTO whatsapp_messages
                    (msg_id, sender, question, status, reply_text, attempts, next_retry_at,
                     created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 0, 0, ?, ?);
                """,
                (msg_id, sender, question, initial_status, reply_text, now, now),
            )
            conn.commit()
            return (cur.rowcount or 0) > 0

    def recover_on_startup(self) -> tuple[int, int]:
        """Recover interrupted jobs safely after restart.

        - 'processing' (interrupted during RAG before reply_text was saved) -> 'pending'
        - 'sending' (interrupted during Meta HTTP send; delivery unknown) -> 'delivery_uncertain'
          to avoid blind retries and prevent double replies.
        """
        now = time.time()
        with self._lock, self._connect() as conn:
            c1 = conn.execute(
                "UPDATE whatsapp_messages SET status = 'pending', updated_at = ? "
                "WHERE status = 'processing';",
                (now,),
            ).rowcount or 0
            c2 = conn.execute(
                "UPDATE whatsapp_messages SET status = 'delivery_uncertain', "
                "last_error = 'interrupted_during_meta_send', updated_at = ? "
                "WHERE status = 'sending';",
                (now,),
            ).rowcount or 0
            conn.commit()
            return c1, c2

    def claim_next_job(self) -> QueuedMessage | None:
        """Claim the oldest ready job ('pending' or 'rag_done') atomically."""
        now = time.time()
        with self._lock, self._connect() as conn:
            row = conn.execute(
                """
                SELECT msg_id, sender, question, status, reply_text, attempts, last_error
                FROM whatsapp_messages
                WHERE status IN ('pending', 'rag_done') AND next_retry_at <= ?
                ORDER BY created_at ASC
                LIMIT 1;
                """,
                (now,),
            ).fetchone()
            if row is None:
                return None

            next_status = "processing" if row["status"] == "pending" else "sending"
            conn.execute(
                "UPDATE whatsapp_messages SET status = ?, updated_at = ? WHERE msg_id = ?;",
                (next_status, now, row["msg_id"]),
            )
            conn.commit()
            return QueuedMessage(
                msg_id=str(row["msg_id"]),
                sender=str(row["sender"]),
                question=str(row["question"]),
                status=next_status,
                reply_text=row["reply_text"],
                attempts=int(row["attempts"]),
                last_error=row["last_error"],
            )

    def mark_rag_done_and_sending(self, msg_id: str, reply_text: str) -> None:
        """Persist generated RAG reply and transition directly to 'sending'."""
        now = time.time()
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                UPDATE whatsapp_messages
                SET status = 'sending', reply_text = ?, updated_at = ?
                WHERE msg_id = ?;
                """,
                (reply_text, now, msg_id),
            )
            conn.commit()

    def mark_sent(self, msg_id: str) -> None:
        """Mark message as definitively delivered."""
        now = time.time()
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE whatsapp_messages SET status = 'sent', last_error = NULL, updated_at = ? "
                "WHERE msg_id = ?;",
                (now, msg_id),
            )
            conn.commit()

    def mark_delivery_uncertain(self, msg_id: str, reason: str) -> None:
        """Mark a send with uncertain outcome so it is never blindly retried."""
        now = time.time()
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE whatsapp_messages SET status = 'delivery_uncertain', "
                "last_error = ?, updated_at = ? WHERE msg_id = ?;",
                (reason[:300], now, msg_id),
            )
            conn.commit()

    def mark_retry_or_failed(
        self,
        msg_id: str,
        retry_status: str,
        attempts: int,
        max_attempts: int,
        error: str,
        backoff_seconds: float = 0.5,
    ) -> str:
        """Schedule retry or mark permanently failed if attempts >= max_attempts."""
        now = time.time()
        new_attempts = attempts + 1
        final_status = "failed" if new_attempts >= max_attempts else retry_status
        next_retry = now + backoff_seconds if final_status != "failed" else now
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                UPDATE whatsapp_messages
                SET status = ?, attempts = ?, last_error = ?, next_retry_at = ?, updated_at = ?
                WHERE msg_id = ?;
                """,
                (final_status, new_attempts, error[:300], next_retry, now, msg_id),
            )
            conn.commit()
        return final_status

    def get_message(self, msg_id: str) -> QueuedMessage | None:
        """Fetch a persisted message record by msg_id."""
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT msg_id, sender, question, status, reply_text, attempts, last_error "
                "FROM whatsapp_messages WHERE msg_id = ?;",
                (msg_id,),
            ).fetchone()
            if row is None:
                return None
            return QueuedMessage(
                msg_id=str(row["msg_id"]),
                sender=str(row["sender"]),
                question=str(row["question"]),
                status=str(row["status"]),
                reply_text=row["reply_text"],
                attempts=int(row["attempts"]),
                last_error=row["last_error"],
            )
