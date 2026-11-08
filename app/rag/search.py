"""Hybrid text and visual vector search engine.

Features Reciprocal Rank Fusion (RRF) and RBAC pre-filtering.
"""

from __future__ import annotations

from typing import Any

from app.rag.embeddings import (
    TextEmbedderProtocol,
    VisualEmbedderProtocol,
    get_text_embedder,
    get_visual_embedder,
)
from app.rag.store import PgVectorStore


def compute_rrf(
    text_hits: list[dict[str, Any]],
    visual_hits: list[dict[str, Any]],
    k: int = 60,
) -> list[dict[str, Any]]:
    """Pure function calculating Reciprocal Rank Fusion (RRF) at page granularity.

    Formula for each page p:
        RRF(p) = SUM_{source in (texte, visuel)} [ 1.0 / (k + rank(p, source)) ]

    Args:
        text_hits: List of retrieved text items with keys 'page' and 'rank'.
        visual_hits: List of retrieved visual items with keys 'page' and 'rank'.
        k: Smoothing constant (default 60).

    Returns:
        Sorted list of dicts with 'page', 'rrf_score', and 'sources'.
    """
    totals: dict[int, float] = {}
    contributors: dict[int, list[str]] = {}

    for source_name, hits in [("texte", text_hits), ("visuel", visual_hits)]:
        pages_seen: set[int] = set()
        for hit in hits:
            p = int(hit["page"])
            if p in pages_seen:
                continue
            pages_seen.add(p)
            rank = int(hit.get("rank", 1))
            totals[p] = totals.get(p, 0.0) + (1.0 / (k + rank))
            contributors.setdefault(p, []).append(source_name)

    ranked_pages = [
        {
            "page": p,
            "rrf_score": round(score, 6),
            "sources": sorted(set(contributors[p])),
        }
        for p, score in sorted(totals.items(), key=lambda item: -item[1])
    ]
    return ranked_pages


class HybridRrfSearcher:
    """Orchestrates text search, visual search, and RRF page-level fusion."""

    def __init__(
        self,
        store: PgVectorStore | None = None,
        text_embedder: TextEmbedderProtocol | None = None,
        visual_embedder: VisualEmbedderProtocol | None = None,
    ) -> None:
        self.store = store or PgVectorStore()
        self.text_embedder = text_embedder or get_text_embedder()
        self.visual_embedder = visual_embedder or get_visual_embedder()

    def search(
        self,
        text_query: str,
        user_groups: list[str],
        visual_query: str | None = None,
        top_text: int = 8,
        top_images: int = 6,
        top_pages: int = 4,
        rrf_k: int = 60,
    ) -> dict[str, Any]:
        """Execute hybrid search with SQL pre-filtering by access groups.

        Returns:
            Dictionary containing 'text_hits', 'visual_hits', 'ranked_pages', and 'provenance'.
        """
        if not user_groups:
            return {
                "text_hits": [],
                "visual_hits": [],
                "ranked_pages": [],
                "evidence": [],
            }

        # 1. Text branch (BGE-M3)
        t_vec = self.text_embedder.embed_text(text_query)
        text_hits = self.store.search_text_chunks(
            query_vector=t_vec,
            user_groups=user_groups,
            top_k=top_text,
        )

        # 2. Visual branch (CLIP)
        visual_hits: list[dict[str, Any]] = []
        if visual_query and visual_query.strip():
            v_vec = self.visual_embedder.embed_query(visual_query.strip())
            visual_hits = self.store.search_image_items(
                query_vector=v_vec,
                user_groups=user_groups,
                top_k=top_images,
            )

        # 3. Reciprocal Rank Fusion at page level
        ranked_pages = compute_rrf(text_hits, visual_hits, k=rrf_k)[:top_pages]

        # 4. Context packaging with exact provenance
        evidence = self.build_evidence(ranked_pages, text_hits, visual_hits)

        return {
            "text_hits": text_hits,
            "visual_hits": visual_hits,
            "ranked_pages": ranked_pages,
            "evidence": evidence,
        }

    def build_evidence(
        self,
        ranked_pages: list[dict[str, Any]],
        text_hits: list[dict[str, Any]],
        visual_hits: list[dict[str, Any]],
        max_images: int = 1,
        max_chars: int = 8500,
    ) -> list[dict[str, Any]]:
        """Construct evidence items with complete provenance: (doc, version, page, element)."""
        target_pages = [rp["page"] for rp in ranked_pages]
        evidence: list[dict[str, Any]] = []
        used_chars = 0

        # Collect text and table chunks for the target pages
        for p in target_pages:
            for hit in text_hits:
                if hit["page"] == p and used_chars < max_chars:
                    raw_content = hit["content"]
                    excerpt = raw_content[: min(2700, max_chars - used_chars)]
                    if not excerpt:
                        continue

                    ver = hit.get("version", "1.0")
                    provenance = (
                        f"{hit['document_id']}:v{ver}:"
                        f"p{hit['page']:02d}:{hit['element_id']}"
                    )
                    evidence.append(
                        {
                            "id": hit["element_id"],
                            "element_id": hit["element_id"],
                            "page": hit["page"],
                            "type": hit["element_type"],
                            "document_id": hit["document_id"],
                            "version": ver,
                            "provenance": provenance,
                            "content": excerpt,
                            "score": hit["score"],
                        }
                    )
                    used_chars += len(excerpt)

        # Collect relevant visual schemas for the target pages
        added_images = 0
        for p in target_pages:
            for vhit in visual_hits:
                if vhit["page"] == p and added_images < max_images:
                    vver = vhit.get("version", "1.0")
                    provenance = (
                        f"{vhit['document_id']}:v{vver}:"
                        f"p{vhit['page']:02d}:{vhit['element_id']}"
                    )
                    evidence.append(
                        {
                            "id": vhit["element_id"],
                            "element_id": vhit["element_id"],
                            "page": vhit["page"],
                            "type": vhit["element_type"],
                            "document_id": vhit["document_id"],
                            "version": vver,
                            "provenance": provenance,
                            "image_path": vhit["image_path"],
                            "content": f"Image extraite (chemin: {vhit['image_path']})",
                            "score": vhit["score"],
                        }
                    )
                    added_images += 1

        return evidence
