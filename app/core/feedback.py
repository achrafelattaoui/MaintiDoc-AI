"""User feedback storage, validation, and continuous quality dashboard aggregation."""

from __future__ import annotations

import json
import re
import threading
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.rag.store import PgVectorStore

FeedbackRating = Literal["positive", "negative"]
NegativeCategory = Literal[
    "reponse_incorrecte",
    "reponse_incomplete",
    "sources_non_pertinentes",
    "reponse_hors_sujet",
    "autre",
]

NEGATIVE_CATEGORY_LABELS: dict[str, str] = {
    "reponse_incorrecte": "Réponse incorrecte",
    "reponse_incomplete": "Réponse incomplète",
    "sources_non_pertinentes": "Sources non pertinentes",
    "reponse_hors_sujet": "Réponse hors sujet",
    "autre": "Autre",
}

_RESPONSE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_MIN_STATISTICAL_SAMPLE = 20


class FeedbackSubmitRequest(BaseModel):
    """Strict input schema for submitting or updating user feedback."""

    response_id: str = Field(..., min_length=8, max_length=64)
    rating: FeedbackRating
    category: NegativeCategory | None = None
    comment: str | None = Field(default=None, max_length=500)
    response_status: str | None = Field(default=None, max_length=32)
    citation_count: int = Field(default=0, ge=0, le=50)

    @field_validator("response_id")
    @classmethod
    def validate_response_id(cls, value: str) -> str:
        clean = value.strip()
        if not _RESPONSE_ID_RE.match(clean):
            raise ValueError("Identifiant de réponse invalide.")
        return clean

    @field_validator("comment")
    @classmethod
    def sanitize_comment(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = _CONTROL_CHARS_RE.sub("", value).strip()
        if not cleaned:
            return None
        if len(cleaned) > 500:
            raise ValueError("Le commentaire ne peut pas dépasser 500 caractères.")
        return cleaned

    @model_validator(mode="after")
    def check_category_rules(self) -> FeedbackSubmitRequest:
        if self.rating == "negative" and self.category is None:
            raise ValueError("Une catégorie est requise pour un feedback négatif.")
        if self.rating == "positive":
            self.category = None
        return self


class FeedbackStore:
    """Stores user feedbacks in PostgreSQL with safe in-memory fallback when DB is offline."""

    def __init__(self, use_db: bool = True) -> None:
        self.use_db = use_db
        self._lock = threading.Lock()
        # Key: (response_id, user_id) -> dict
        self._memory: dict[tuple[str, str], dict[str, Any]] = {}
        self._next_id = 1

    def reset_memory(self) -> None:
        with self._lock:
            self._memory.clear()
            self._next_id = 1

    def upsert_feedback(
        self,
        user_id: str,
        payload: FeedbackSubmitRequest,
    ) -> dict[str, Any]:
        """Insert or update the single active feedback for (response_id, user_id)."""
        if self.use_db:
            try:
                store = PgVectorStore()
                with store.get_connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            INSERT INTO user_feedback (
                                response_id, user_id, rating, category, comment,
                                response_status, citation_count, created_at, updated_at
                            )
                            VALUES (
                                %(response_id)s, %(user_id)s, %(rating)s, %(category)s, %(comment)s,
                                %(response_status)s, %(citation_count)s, NOW(), NOW()
                            )
                            ON CONFLICT (response_id, user_id) DO UPDATE SET
                                rating = EXCLUDED.rating,
                                category = EXCLUDED.category,
                                comment = EXCLUDED.comment,
                                response_status = EXCLUDED.response_status,
                                citation_count = EXCLUDED.citation_count,
                                updated_at = NOW()
                            RETURNING feedback_id, response_id, rating, category, comment,
                                      response_status, citation_count, created_at, updated_at;
                            """,
                            {
                                "response_id": payload.response_id,
                                "user_id": user_id,
                                "rating": payload.rating,
                                "category": payload.category,
                                "comment": payload.comment,
                                "response_status": payload.response_status,
                                "citation_count": payload.citation_count,
                            },
                        )
                        row = cur.fetchone()
                        conn.commit()
                        if row:
                            return {
                                "feedback_id": int(row["feedback_id"]),
                                "response_id": row["response_id"],
                                "rating": row["rating"],
                                "category": row["category"],
                                "comment": row["comment"],
                                "created_at": row["created_at"].isoformat(),
                                "updated_at": row["updated_at"].isoformat(),
                            }
            except Exception:
                pass

        now_iso = datetime.now(timezone.utc).isoformat()
        with self._lock:
            key = (payload.response_id, user_id)
            existing = self._memory.get(key)
            fid = existing["feedback_id"] if existing else self._next_id
            if not existing:
                self._next_id += 1
            created_at = existing["created_at"] if existing else now_iso
            record = {
                "feedback_id": fid,
                "response_id": payload.response_id,
                "user_id": user_id,
                "rating": payload.rating,
                "category": payload.category,
                "comment": payload.comment,
                "response_status": payload.response_status,
                "citation_count": payload.citation_count,
                "created_at": created_at,
                "updated_at": now_iso,
            }
            self._memory[key] = record
            return {
                "feedback_id": fid,
                "response_id": record["response_id"],
                "rating": record["rating"],
                "category": record["category"],
                "comment": record["comment"],
                "created_at": record["created_at"],
                "updated_at": record["updated_at"],
            }

    def get_user_feedback(self, response_id: str, user_id: str) -> dict[str, Any] | None:
        """Return ONLY the requesting user's feedback for a given response_id."""
        if self.use_db:
            try:
                store = PgVectorStore()
                with store.get_connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            SELECT feedback_id, response_id, rating, category, comment, created_at, updated_at
                            FROM user_feedback
                            WHERE response_id = %(response_id)s AND user_id = %(user_id)s
                            LIMIT 1;
                            """,
                            {"response_id": response_id, "user_id": user_id},
                        )
                        row = cur.fetchone()
                        if row:
                            return {
                                "feedback_id": int(row["feedback_id"]),
                                "response_id": row["response_id"],
                                "rating": row["rating"],
                                "category": row["category"],
                                "comment": row["comment"],
                                "created_at": row["created_at"].isoformat(),
                                "updated_at": row["updated_at"].isoformat(),
                            }
                        return None
            except Exception:
                pass

        with self._lock:
            rec = self._memory.get((response_id, user_id))
            if not rec:
                return None
            return {
                "feedback_id": rec["feedback_id"],
                "response_id": rec["response_id"],
                "rating": rec["rating"],
                "category": rec["category"],
                "comment": rec["comment"],
                "created_at": rec["created_at"],
                "updated_at": rec["updated_at"],
            }

    def delete_user_feedback(self, response_id: str, user_id: str) -> str:
        """Delete user's own feedback. Returns 'deleted', 'forbidden' (if only others exist), or 'not_found'."""
        if self.use_db:
            try:
                store = PgVectorStore()
                with store.get_connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            DELETE FROM user_feedback
                            WHERE response_id = %(response_id)s AND user_id = %(user_id)s
                            RETURNING feedback_id;
                            """,
                            {"response_id": response_id, "user_id": user_id},
                        )
                        deleted = cur.fetchone()
                        if deleted:
                            conn.commit()
                            return "deleted"
                        cur.execute(
                            "SELECT 1 FROM user_feedback WHERE response_id = %(response_id)s LIMIT 1;",
                            {"response_id": response_id},
                        )
                        if cur.fetchone():
                            return "forbidden"
                        return "not_found"
            except Exception:
                pass

        with self._lock:
            key = (response_id, user_id)
            if key in self._memory:
                del self._memory[key]
                return "deleted"
            if any(rid == response_id for (rid, _uid) in self._memory):
                return "forbidden"
            return "not_found"

    def _list_all_records_for_aggregation(self) -> list[dict[str, Any]]:
        """Internal read for authorized role-restricted dashboard aggregation (no user_id exposed)."""
        if self.use_db:
            try:
                store = PgVectorStore()
                with store.get_connection() as conn:
                    with conn.cursor() as cur:
                        cur.execute(
                            """
                            SELECT response_id, rating, category, response_status, citation_count, created_at
                            FROM user_feedback
                            ORDER BY created_at ASC;
                            """
                        )
                        rows = cur.fetchall()
                        return [
                            {
                                "response_id": r["response_id"],
                                "rating": r["rating"],
                                "category": r["category"],
                                "response_status": r["response_status"],
                                "citation_count": int(r["citation_count"] or 0),
                                "created_at": r["created_at"].isoformat(),
                            }
                            for r in rows
                        ]
            except Exception:
                pass

        with self._lock:
            return [
                {
                    "response_id": r["response_id"],
                    "rating": r["rating"],
                    "category": r["category"],
                    "response_status": r["response_status"],
                    "citation_count": int(r.get("citation_count") or 0),
                    "created_at": r["created_at"],
                }
                for r in self._memory.values()
            ]

    def get_dashboard_summary(self) -> dict[str, Any]:
        """Compute quality dashboard statistics and link latest offline RAG evaluation metrics."""
        records = self._list_all_records_for_aggregation()
        total = len(records)
        positive = sum(1 for r in records if r["rating"] == "positive")
        negative = sum(1 for r in records if r["rating"] == "negative")
        positive_ratio = round(positive / total, 4) if total > 0 else 0.0

        # Temporal evolution by day
        daily_buckets: dict[str, dict[str, int]] = defaultdict(lambda: {"positive": 0, "negative": 0})
        for r in records:
            day = str(r["created_at"])[:10]
            daily_buckets[day][r["rating"]] += 1
        timeline = [
            {
                "date": day,
                "positive": counts["positive"],
                "negative": counts["negative"],
                "total": counts["positive"] + counts["negative"],
            }
            for day, counts in sorted(daily_buckets.items())
        ]

        # Negative categories breakdown
        cat_counts = Counter(r["category"] for r in records if r["rating"] == "negative" and r["category"])
        negative_categories = [
            {
                "category": cat,
                "label": NEGATIVE_CATEGORY_LABELS.get(cat, cat),
                "count": cnt,
            }
            for cat, cnt in cat_counts.most_common()
        ]

        # Most reported responses (by negative feedback count)
        neg_by_resp = Counter(r["response_id"] for r in records if r["rating"] == "negative")
        most_reported = [
            {"response_id": rid, "negative_count": cnt}
            for rid, cnt in neg_by_resp.most_common(5)
        ]

        return {
            "total_feedbacks": total,
            "positive_count": positive,
            "negative_count": negative,
            "positive_ratio": positive_ratio,
            "sample_sufficient": total >= _MIN_STATISTICAL_SAMPLE,
            "sample_warning": (
                None
                if total >= _MIN_STATISTICAL_SAMPLE
                else f"Échantillon insuffisant ({total}/{_MIN_STATISTICAL_SAMPLE} observations) : "
                     "le taux de satisfaction ne constitue pas une mesure absolue de la qualité RAG."
            ),
            "distribution": {"positive": positive, "negative": negative},
            "timeline": timeline,
            "negative_categories": negative_categories,
            "most_reported_responses": most_reported,
            "rag_evaluation_reference": load_latest_rag_metrics(),
            "auto_retraining_enabled": False,
        }


def load_latest_rag_metrics() -> dict[str, Any]:
    """Load latest Phase 7 validation (or Phase 6 test) RAG metrics for continuous correlation."""
    runs_dir = Path("eval/results/runs")
    if not runs_dir.is_dir():
        return {}
    candidates = sorted(
        [d for d in runs_dir.iterdir() if d.is_dir() and (d / "generation_metrics.json").is_file()],
        key=lambda p: p.name,
        reverse=True,
    )
    if not candidates:
        return {}
    run_dir = candidates[0]
    try:
        gen = json.loads((run_dir / "generation_metrics.json").read_text(encoding="utf-8"))
        cit = json.loads((run_dir / "citation_metrics.json").read_text(encoding="utf-8"))
        ret = json.loads((run_dir / "retrieval_metrics.json").read_text(encoding="utf-8"))
        return {
            "run_id": run_dir.name,
            "faithfulness": gen.get("mean_faithfulness"),
            "answer_relevance": gen.get("mean_answer_relevance"),
            "hallucination_rate": gen.get("hallucination_rate"),
            "citation_coverage": cit.get("citation_coverage"),
            "citation_validity_rate": cit.get("mean_validity_rate"),
            "retrieval_strategies": {
                k: {"top1_rate": v.get("top1_rate"), "ndcg_at_5": v.get("ndcg_at_5")}
                for k, v in (ret.get("strategies") or {}).items()
            },
        }
    except Exception:
        return {}
