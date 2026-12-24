"""PostgreSQL and PGVector storage operations for documents, text chunks, and visual items."""

from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path
from typing import Any

import psycopg
from pgvector.psycopg import register_vector
from psycopg.rows import dict_row

from app.core.config import Settings, get_settings


class PgVectorStore:
    """Storage client managing documents, embeddings, and vector similarity search."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def get_connection(self, register_vec: bool = True) -> psycopg.Connection:
        """Create and return a new PostgreSQL connection with vector type registered."""
        conn = psycopg.connect(self.settings.postgres_dsn, row_factory=dict_row)
        if register_vec:
            try:
                register_vector(conn)
            except Exception:
                # Vector type might not yet exist prior to running migrations
                pass
        return conn

    def apply_migrations(self, migrations_dir: Path | str = "db/migrations") -> list[str]:
        """Apply all SQL migration files in alphanumeric order."""
        mig_path = Path(migrations_dir)
        applied: list[str] = []
        if not mig_path.exists():
            return applied

        sql_files = sorted(mig_path.glob("*.sql"))
        with self.get_connection(register_vec=False) as conn:
            with conn.cursor() as cur:
                cur.execute("CREATE EXTENSION IF NOT EXISTS vector;")
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS schema_migrations (
                        version VARCHAR(255) PRIMARY KEY,
                        applied_at TIMESTAMPTZ DEFAULT NOW()
                    );
                    """
                )
                cur.execute("SELECT version FROM schema_migrations;")
                already_applied = {row["version"] for row in cur.fetchall()}

                for sql_file in sql_files:
                    if sql_file.name not in already_applied:
                        sql_content = sql_file.read_text(encoding="utf-8")
                        cur.execute(sql_content)
                        cur.execute(
                            "INSERT INTO schema_migrations (version) VALUES (%s);",
                            (sql_file.name,),
                        )
                        applied.append(sql_file.name)
            conn.commit()
        return applied

    def check_document_status(
        self,
        document_id: str,
        content_hash: str,
        text_model: str | None = None,
        text_version: str | None = None,
        visual_model: str | None = None,
        visual_version: str | None = None,
        ingest_config_hash: str | None = None,
    ) -> str:
        """Check if document already exists and whether its content or embedding models changed.

        Any existing row where embedding_text_model is NULL is treated as OBSOLETE,
        triggering 'UPDATE_REQUIRED'.

        Returns:
            'UNCHANGED' if document exists with identical content, models, and config.
            'UPDATE_REQUIRED' if document exists but is obsolete or models/config changed.
            'NEW' if document does not exist.
        """
        with self.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT content_hash, version,
                           embedding_text_model, embedding_text_version,
                           embedding_visual_model, embedding_visual_version,
                           ingest_config_hash
                    FROM documents
                    WHERE document_id = %s;
                    """,
                    (document_id,),
                )
                row = cur.fetchone()
                if not row:
                    return "NEW"

                # If legacy row with NULL embedding tracking, it is obsolete
                if (
                    row.get("embedding_text_model") is None
                    or row.get("embedding_visual_model") is None
                    or row.get("ingest_config_hash") is None
                ):
                    return "UPDATE_REQUIRED"

                # Check content hash
                if row["content_hash"] != content_hash:
                    return "UPDATE_REQUIRED"

                # Check ingest config hash
                if ingest_config_hash and row.get("ingest_config_hash") != ingest_config_hash:
                    return "UPDATE_REQUIRED"

                # Check models and versions if provided
                if text_model and row.get("embedding_text_model") != text_model:
                    return "UPDATE_REQUIRED"
                if text_version and row.get("embedding_text_version") != text_version:
                    return "UPDATE_REQUIRED"
                if visual_model and row.get("embedding_visual_model") != visual_model:
                    return "UPDATE_REQUIRED"
                if visual_version and row.get("embedding_visual_version") != visual_version:
                    return "UPDATE_REQUIRED"

                return "UNCHANGED"

    def verify_embeddings_compatibility(
        self,
        active_text_model: str,
        active_text_version: str,
        active_visual_model: str | None = None,
        active_visual_version: str | None = None,
    ) -> None:
        """Verify that indexed documents match the active embedder models and versions.

        Raises:
            RuntimeError: If indexed documents use different models or versions,
            or if obsolete documents with NULL embedding tracking are detected.
        """
        with self.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT document_id, embedding_text_model, embedding_text_version,
                           embedding_visual_model, embedding_visual_version
                    FROM documents;
                    """
                )
                rows = cur.fetchall()
                if not rows:
                    return  # No indexed documents yet

                for r in rows:
                    doc_id = r["document_id"]
                    doc_tm = r.get("embedding_text_model")
                    doc_tv = r.get("embedding_text_version")
                    doc_vm = r.get("embedding_visual_model")
                    doc_vv = r.get("embedding_visual_version")

                    if doc_tm is None or doc_vm is None:
                        raise RuntimeError(
                            f"Document '{doc_id}' was indexed with legacy/obsolete embeddings "
                            "(embedding_text_model is NULL). Re-ingestion is required. "
                            "Run 'uv run python scripts/ingest_corpus.py --force'."
                        )

                    if doc_tm != active_text_model or doc_tv != active_text_version:
                        raise RuntimeError(
                            f"Model mismatch for document '{doc_id}': indexed with text model "
                            f"'{doc_tm}' (rev: {doc_tv}), but active searcher is using "
                            f"'{active_text_model}' (rev: {active_text_version}). "
                            "Re-ingestion is required: run "
                            "'uv run python scripts/ingest_corpus.py --force'."
                        )

                    if active_visual_model and (
                        doc_vm != active_visual_model or doc_vv != active_visual_version
                    ):
                        raise RuntimeError(
                            f"Model mismatch for document '{doc_id}': indexed with visual model "
                            f"'{doc_vm}' (rev: {doc_vv}), but active searcher is using "
                            f"'{active_visual_model}' (rev: {active_visual_version}). "
                            "Re-ingestion is required: run "
                            "'uv run python scripts/ingest_corpus.py --force'."
                        )

    def upsert_document(
        self,
        document: dict[str, Any],
        text_chunks: list[dict[str, Any]],
        image_items: list[dict[str, Any]],
        force: bool = False,
    ) -> str:
        """Idempotently insert or update a document and its associated chunks and images.

        Returns:
            Status of the operation: 'UNCHANGED', 'CREATED', or 'UPDATED'.
        """
        doc_id = document["document_id"]
        content_hash = document["content_hash"]
        status = (
            "UPDATE_REQUIRED"
            if force
            else self.check_document_status(
                document_id=doc_id,
                content_hash=content_hash,
                text_model=document.get("embedding_text_model"),
                text_version=document.get("embedding_text_version"),
                visual_model=document.get("embedding_visual_model"),
                visual_version=document.get("embedding_visual_version"),
                ingest_config_hash=document.get("ingest_config_hash"),
            )
        )

        if status == "UNCHANGED":
            return "UNCHANGED"

        with self.get_connection() as conn:
            with conn.cursor() as cur:
                # If updating or forced, clean previous records in cascade
                if status == "UPDATE_REQUIRED":
                    cur.execute("DELETE FROM documents WHERE document_id = %s;", (doc_id,))

                # Insert document record with model and config tracking
                cur.execute(
                    """
                    INSERT INTO documents (
                        document_id, title, version, equipment_family,
                        content_hash, access_groups, license,
                        embedding_text_model, embedding_text_version,
                        embedding_visual_model, embedding_visual_version,
                        ingest_config_hash
                    ) VALUES (
                        %(document_id)s, %(title)s, %(version)s, %(equipment_family)s,
                        %(content_hash)s, %(access_groups)s, %(license)s,
                        %(embedding_text_model)s, %(embedding_text_version)s,
                        %(embedding_visual_model)s, %(embedding_visual_version)s,
                        %(ingest_config_hash)s
                    );
                    """,
                    {
                        "document_id": document["document_id"],
                        "title": document["title"],
                        "version": document["version"],
                        "equipment_family": document["equipment_family"],
                        "content_hash": document["content_hash"],
                        "access_groups": document["access_groups"],
                        "license": document["license"],
                        "embedding_text_model": document.get("embedding_text_model"),
                        "embedding_text_version": document.get("embedding_text_version"),
                        "embedding_visual_model": document.get("embedding_visual_model"),
                        "embedding_visual_version": document.get("embedding_visual_version"),
                        "ingest_config_hash": document.get("ingest_config_hash"),
                    },
                )

                # Insert text chunks with denormalized access_groups
                for chunk in text_chunks:
                    if chunk.get("element_type") == "evaluation_material":
                        continue
                    cur.execute(
                        """
                        INSERT INTO text_chunks (
                            document_id, page, element_id, element_type,
                            content, embedding, access_groups, metadata
                        ) VALUES (
                            %(document_id)s, %(page)s, %(element_id)s, %(element_type)s,
                            %(content)s, %(embedding)s, %(access_groups)s, %(metadata)s
                        );
                        """,
                        {
                            "document_id": doc_id,
                            "page": chunk["page"],
                            "element_id": chunk["element_id"],
                            "element_type": chunk.get("element_type", "paragraph"),
                            "content": chunk["content"],
                            "embedding": chunk.get("embedding"),
                            "access_groups": document.get("access_groups", []),
                            "metadata": json.dumps(chunk.get("metadata", {})),
                        },
                    )

                # Insert image items with denormalized access_groups
                for img in image_items:
                    cur.execute(
                        """
                        INSERT INTO image_items (
                            document_id, page, element_id, element_type,
                            image_path, ocr_text, embedding, access_groups,
                            metadata
                        ) VALUES (
                            %(document_id)s, %(page)s, %(element_id)s, %(element_type)s,
                            %(image_path)s, %(ocr_text)s, %(embedding)s,
                            %(access_groups)s, %(metadata)s
                        );
                        """,
                        {
                            "document_id": doc_id,
                            "page": img["page"],
                            "element_id": img["element_id"],
                            "element_type": img.get("element_type", "figure"),
                            "image_path": str(img["image_path"]),
                            "ocr_text": img.get("ocr_text", ""),
                            "embedding": img.get("embedding"),
                            "access_groups": document.get("access_groups", []),
                            "metadata": json.dumps(img.get("metadata", {})),
                        },
                    )

            conn.commit()

        return "UPDATED" if status == "UPDATE_REQUIRED" else "CREATED"

    def search_text_chunks(
        self,
        query_vector: list[float],
        user_groups: list[str],
        top_k: int = 8,
    ) -> list[dict[str, Any]]:
        """Search text chunks by cosine similarity with denormalized RBAC pre-filtering in SQL."""
        if not user_groups:
            return []

        sql = """
            SELECT
                c.id,
                c.document_id,
                COALESCE(c.metadata->>'version', '1.1') AS version,
                c.page,
                c.element_id,
                c.element_type,
                c.content,
                c.access_groups,
                1 - (c.embedding <=> %(query_vector)s::vector) AS score,
                c.metadata
            FROM text_chunks c
            WHERE c.access_groups && %(user_groups)s::text[]
              AND c.element_type != 'evaluation_material'
            ORDER BY c.embedding <=> %(query_vector)s::vector ASC
            LIMIT %(top_k)s;
        """
        with self.get_connection() as conn:
            with conn.cursor() as cur:
                try:
                    cur.execute("SET LOCAL hnsw.iterative_scan = 'relaxed_order';")
                except Exception:
                    pass
                cur.execute(
                    sql,
                    {
                        "query_vector": query_vector,
                        "user_groups": user_groups,
                        "top_k": top_k,
                    },
                )
                rows = cur.fetchall()
                results = []
                for rank, row in enumerate(rows, 1):
                    res = dict(row)
                    res["rank"] = rank
                    res["score"] = float(res["score"]) if res["score"] is not None else 0.0
                    results.append(res)
                return results

    def search_text_lexical(
        self,
        query_text: str,
        user_groups: list[str],
        top_k: int = 8,
    ) -> list[dict[str, Any]]:
        """Search text chunks by full-text search (french + simple) with RBAC pre-filtering.

        Improvements:
        - Strip diacritics so accented queries match unaccented PDF tokens (e.g. "capacité" → "capacite").
        - Detect technical codes (AL-01, DIAG-FC-01, etc.) and boost them via exact ilike match.
        """
        if not user_groups or not query_text.strip():
            return []

        # --- accent/case normalisation ---
        def _strip_accents(text: str) -> str:
            return "".join(
                c for c in unicodedata.normalize("NFD", text)
                if unicodedata.category(c) != "Mn"
            )

        clean_query = query_text.strip()
        norm_query = _strip_accents(clean_query).lower()

        # Detect technical codes in the original query
        code_pattern = re.compile(
            r"\b([A-Z]{1,6}-[A-Z]{0,6}-?\d{1,3}|[A-Z]{2,6}-\d{2,3}|B\d{2}|VOL-[A-Z]+)\b",
            re.IGNORECASE,
        )
        codes_found = [m.group(0).upper() for m in code_pattern.finditer(clean_query)]

        # Generic natural-language question handling: extract non-stopword tokens for OR fallback
        stop_words = {
            "quel", "quelle", "quels", "quelles", "comment", "pourquoi", "quand", "qui", "que", "quoi", "où", "ou",
            "est", "sont", "le", "la", "les", "un", "une", "des", "du", "de", "d", "l", "en", "a", "au", "aux",
            "par", "pour", "sur", "dans", "avec", "sans", "sous", "ce", "cet", "cette", "ces"
        }
        # Use the accent-stripped version for FTS token building
        norm_tokens = [t.strip("?.,!;:'\"") for t in norm_query.split() if t.strip("?.,!;:'\"")]
        meaningful = [t for t in norm_tokens if t not in stop_words]
        or_query = " OR ".join(meaningful) if meaningful else norm_query

        # Build a combined score: FTS on norm_query + bonus for exact code matches
        code_bonus_sql = ""
        code_params: dict[str, Any] = {}
        if codes_found:
            # Each code adds 5.0 bonus when found verbatim in content (case-insensitive)
            bonus_parts = []
            for idx, code in enumerate(codes_found):
                param_key = f"code_{idx}"
                bonus_parts.append(f"(CASE WHEN c.content ILIKE %({param_key})s THEN 5.0 ELSE 0.0 END)")
                code_params[param_key] = f"%{code}%"
            code_bonus_sql = " + " + " + ".join(bonus_parts)

        sql = f"""
            WITH q AS (
                SELECT
                    websearch_to_tsquery('french', %(query)s) AS q_fr,
                    plainto_tsquery('simple', %(query)s) AS q_simple,
                    websearch_to_tsquery('french', %(or_query)s) AS q_or_fr,
                    websearch_to_tsquery('simple', %(or_query)s) AS q_or_simple
            )
            SELECT
                c.id,
                c.document_id,
                COALESCE(c.metadata->>'version', '1.1') AS version,
                c.page,
                c.element_id,
                c.element_type,
                c.content,
                c.access_groups,
                (
                    COALESCE(ts_rank_cd(c.tsv_fr, q.q_fr, 32), 0.0) * 2.0 +
                    COALESCE(ts_rank_cd(c.tsv_simple, q.q_simple, 32), 0.0) * 1.5 +
                    COALESCE(ts_rank_cd(c.tsv_fr, q.q_or_fr, 32), 0.0) * 1.0 +
                    COALESCE(ts_rank_cd(c.tsv_simple, q.q_or_simple, 32), 0.0) * 0.8
                    {code_bonus_sql}
                ) AS score,
                c.metadata
            FROM text_chunks c, q
            WHERE c.access_groups && %(user_groups)s::text[]
              AND c.element_type != 'evaluation_material'
              AND (
                  (q.q_fr != ''::tsquery AND c.tsv_fr @@ q.q_fr) OR
                  (q.q_simple != ''::tsquery AND c.tsv_simple @@ q.q_simple) OR
                  (q.q_or_fr != ''::tsquery AND c.tsv_fr @@ q.q_or_fr) OR
                  (q.q_or_simple != ''::tsquery AND c.tsv_simple @@ q.q_or_simple)
                  {" OR " + " OR ".join(f"c.content ILIKE %(code_{i})s" for i in range(len(codes_found))) if codes_found else ""}
              )
            ORDER BY score DESC
            LIMIT %(top_k)s;
        """
        params: dict[str, Any] = {
            "query": norm_query,
            "or_query": or_query,
            "user_groups": user_groups,
            "top_k": top_k,
            **code_params,
        }
        with self.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                rows = cur.fetchall()
                results = []
                for rank, row in enumerate(rows, 1):
                    res = dict(row)
                    res["rank"] = rank
                    res["score"] = float(res["score"]) if res["score"] is not None else 0.0
                    results.append(res)
                return results

    def search_image_items(
        self,
        query_vector: list[float],
        user_groups: list[str],
        top_k: int = 6,
    ) -> list[dict[str, Any]]:
        """Search visual items by cosine similarity with denormalized RBAC pre-filtering in SQL.

        Excludes decorative images (e.g. cover page banner) from visual retrieval results.
        """
        if not user_groups:
            return []

        sql = """
            SELECT
                i.id,
                i.document_id,
                COALESCE(i.metadata->>'version', '1.1') AS version,
                i.page,
                i.element_id,
                i.element_type,
                i.image_path,
                i.ocr_text,
                i.access_groups,
                1 - (i.embedding <=> %(query_vector)s::vector) AS score,
                i.metadata
            FROM image_items i
            WHERE i.access_groups && %(user_groups)s::text[]
              AND i.element_type != 'decorative'
            ORDER BY i.embedding <=> %(query_vector)s::vector ASC
            LIMIT %(top_k)s;
        """
        with self.get_connection() as conn:
            with conn.cursor() as cur:
                try:
                    cur.execute("SET LOCAL hnsw.iterative_scan = 'relaxed_order';")
                except Exception:
                    pass
                cur.execute(
                    sql,
                    {
                        "query_vector": query_vector,
                        "user_groups": user_groups,
                        "top_k": top_k,
                    },
                )
                rows = cur.fetchall()
                results = []
                for rank, row in enumerate(rows, 1):
                    res = dict(row)
                    res["rank"] = rank
                    res["score"] = float(res["score"]) if res["score"] is not None else 0.0
                    results.append(res)
                return results

    def check_image_access(self, image_name: str, user_groups: list[str]) -> bool:
        """Verify that at least one user group is authorized to access the given image."""
        if not user_groups or not image_name or "/" in image_name or "\\" in image_name or ".." in image_name:
            return False

        sql = """
            SELECT 1
            FROM image_items i
            WHERE (i.image_path = %(exact)s OR i.image_path LIKE %(suffix)s)
              AND i.access_groups && %(user_groups)s::text[]
            LIMIT 1;
        """
        with self.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    sql,
                    {
                        "exact": image_name,
                        "suffix": f"%/{image_name}",
                        "user_groups": user_groups,
                    },
                )
                return cur.fetchone() is not None

    def get_document_metadata(self, document_id: str, user_groups: list[str]) -> tuple[str, dict[str, Any] | None]:
        """Fetch document metadata with RBAC. Returns ('allowed', meta), ('forbidden', None), or ('not_found', None)."""
        if not document_id:
            return "not_found", None
        with self.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT document_id, title, version, equipment_family, license, access_groups
                    FROM documents
                    WHERE document_id = %(doc_id)s
                    LIMIT 1;
                    """,
                    {"doc_id": document_id},
                )
                row = cur.fetchone()
                if not row:
                    return "not_found", None
                doc_groups = set(row["access_groups"] or [])
                if not (doc_groups & set(user_groups or [])):
                    return "forbidden", None
                return "allowed", {
                    "document_id": row["document_id"],
                    "title": row["title"],
                    "version": row["version"],
                    "equipment_family": row["equipment_family"],
                    "license": row["license"],
                }

    def get_evidence_detail(
        self,
        document_id: str,
        element_id: str,
        user_groups: list[str],
        page: int | None = None,
    ) -> tuple[str, dict[str, Any] | None]:
        """Fetch exact text chunk or image item detail with RBAC check."""
        status, doc_meta = self.get_document_metadata(document_id, user_groups)
        if status != "allowed":
            return status, None

        with self.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT document_id, page, element_id, element_type, content
                    FROM text_chunks
                    WHERE document_id = %(doc_id)s
                      AND element_id = %(elem_id)s
                      AND (%(page)s::int IS NULL OR page = %(page)s::int)
                      AND access_groups && %(user_groups)s::text[]
                    LIMIT 1;
                    """,
                    {
                        "doc_id": document_id,
                        "elem_id": element_id,
                        "page": page,
                        "user_groups": user_groups,
                    },
                )
                row = cur.fetchone()
                if row:
                    return "allowed", {
                        "document_id": row["document_id"],
                        "page": int(row["page"]),
                        "element_id": row["element_id"],
                        "element_type": row["element_type"],
                        "excerpt": row["content"],
                        "image_name": None,
                        "document": doc_meta,
                    }

                cur.execute(
                    """
                    SELECT document_id, page, element_id, element_type, image_path, ocr_text
                    FROM image_items
                    WHERE document_id = %(doc_id)s
                      AND element_id = %(elem_id)s
                      AND (%(page)s::int IS NULL OR page = %(page)s::int)
                      AND access_groups && %(user_groups)s::text[]
                    LIMIT 1;
                    """,
                    {
                        "doc_id": document_id,
                        "elem_id": element_id,
                        "page": page,
                        "user_groups": user_groups,
                    },
                )
                img_row = cur.fetchone()
                if img_row:
                    raw_path = str(img_row["image_path"] or "")
                    safe_img_name = raw_path.replace("\\", "/").split("/")[-1] if raw_path else None
                    return "allowed", {
                        "document_id": img_row["document_id"],
                        "page": int(img_row["page"]),
                        "element_id": img_row["element_id"],
                        "element_type": img_row["element_type"],
                        "excerpt": img_row["ocr_text"] or "",
                        "image_name": safe_img_name,
                        "document": doc_meta,
                    }
        return "not_found", None
