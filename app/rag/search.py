"""Hybrid text, visual, and lexical search engine with RRF fusion and reranking.

Integrates dense BGE-M3 vectors, PostgreSQL full-text search (tsvector),
CLIP visual embeddings, Reciprocal Rank Fusion (RRF), and cross-encoder reranking.
"""

from __future__ import annotations

from typing import Any

from app.rag.embeddings import (
    TextEmbedderProtocol,
    VisualEmbedderProtocol,
    get_text_embedder,
    get_visual_embedder,
)
from app.rag.reranker import RerankerProtocol
from app.rag.store import PgVectorStore


def compute_rrf_weighted(
    channels: list[tuple[str, list[dict[str, Any]], float]],
    k: int = 60,
    id_key: str = "page",
) -> list[dict[str, Any]]:
    """Weighted Reciprocal Rank Fusion (RRF) across arbitrary candidate channels.

    Formula for each entity e:
        RRF(e) = SUM_{channel c} [ weight_c / (k + rank(e, c)) ]

    Args:
        channels: List of tuples (channel_name, list_of_hits, channel_weight).
        k: Smoothing constant (standard default 60).
        id_key: Key used to group hits (typically 'page' or 'element_id').

    Returns:
        Sorted list of dicts with id_key, 'rrf_score', and 'sources'.
    """
    totals: dict[Any, float] = {}
    contributors: dict[Any, list[str]] = {}

    for source_name, hits, weight in channels:
        seen: set[Any] = set()
        for hit in hits:
            entity_id = hit.get(id_key)
            if entity_id is None or entity_id in seen:
                continue
            seen.add(entity_id)
            rank = int(hit.get("rank", 1))
            contribution = float(weight) / (k + rank)
            totals[entity_id] = totals.get(entity_id, 0.0) + contribution
            contributors.setdefault(entity_id, []).append(source_name)

    ranked = [
        {
            id_key: entity_id,
            "rrf_score": round(score, 6),
            "sources": sorted(set(contributors[entity_id])),
        }
        for entity_id, score in sorted(totals.items(), key=lambda item: -item[1])
    ]
    return ranked


def compute_rrf(
    text_hits: list[dict[str, Any]],
    visual_hits: list[dict[str, Any]],
    k: int = 60,
) -> list[dict[str, Any]]:
    """Backward-compatible 2-channel page-level RRF."""
    channels = [
        ("texte", text_hits, 1.0),
        ("visuel", visual_hits, 1.0),
    ]
    return compute_rrf_weighted(channels=channels, k=k, id_key="page")


class HybridRrfSearcher:
    """Orchestrates dense, lexical, visual retrieval, RRF page-level fusion, and reranking."""

    def __init__(
        self,
        store: PgVectorStore | None = None,
        text_embedder: TextEmbedderProtocol | None = None,
        visual_embedder: VisualEmbedderProtocol | None = None,
        reranker: RerankerProtocol | None = None,
        allow_reranker_override: bool = False,
    ) -> None:
        from app.core.config import get_settings

        self.store = store or PgVectorStore()
        self.text_embedder = text_embedder or get_text_embedder()
        self.visual_embedder = visual_embedder or get_visual_embedder()
        settings = get_settings()
        # Reranker is disabled by default (RERANK_ENABLED=false), unless explicitly overridden by benchmark
        if reranker is not None and (settings.RERANK_ENABLED or allow_reranker_override):
            self.reranker = reranker
        elif reranker is not None and not settings.RERANK_ENABLED:
            self.reranker = None
        else:
            self.reranker = reranker

    def search(
        self,
        text_query: str,
        user_groups: list[str],
        visual_query: str | None = None,
        search_mode: str = "hybrid",
        top_dense: int = 8,
        top_lexical: int = 8,
        top_images: int = 6,
        top_pages: int = 4,
        rrf_k: int = 60,
        weights: dict[str, float] | None = None,
        rerank_top_n: int = 5,
    ) -> dict[str, Any]:
        """Execute search across configured channels with RBAC pre-filtering.

        Args:
            text_query: Search text.
            user_groups: Authorized groups for user session.
            visual_query: Optional visual text query for CLIP.
            search_mode: 'dense_only', 'hybrid', or 'lexical_only'.
            top_dense: Number of candidates from dense vector search.
            top_lexical: Number of candidates from FTS lexical search.
            top_images: Number of candidates from visual search.
            top_pages: Maximum pages returned by page-level RRF.
            rrf_k: RRF constant k.
            weights: Weights for channels {'dense': 1.0, 'lexical': 0.8, 'visual': 0.6}.
            rerank_top_n: Number of final evidence items to keep after reranker.

        Returns:
            Dictionary containing 'text_hits', 'lexical_hits', 'visual_hits',
            'ranked_pages', 'evidence', and 'reranker_info'.
        """
        if not user_groups or not text_query.strip():
            return {
                "text_hits": [],
                "lexical_hits": [],
                "visual_hits": [],
                "ranked_pages": [],
                "evidence": [],
                "reranker_info": None,
            }

        cfg_weights = {"dense": 1.0, "lexical": 0.8, "visual": 0.6}
        if weights:
            cfg_weights.update(weights)

        # Verify active embedders match the database indexed vectors
        if search_mode in ("dense_only", "hybrid"):
            self.store.verify_embeddings_compatibility(
                active_text_model=self.text_embedder.model_name,
                active_text_version=self.text_embedder.model_version,
                active_visual_model=self.visual_embedder.model_name
                if (visual_query and visual_query.strip())
                else None,
                active_visual_version=self.visual_embedder.model_version
                if (visual_query and visual_query.strip())
                else None,
            )

        dense_hits: list[dict[str, Any]] = []
        lexical_hits: list[dict[str, Any]] = []
        visual_hits: list[dict[str, Any]] = []

        # 1. Dense vector channel (BGE-M3)
        if search_mode in ("dense_only", "hybrid"):
            t_vec = self.text_embedder.embed_text(text_query)
            dense_hits = self.store.search_text_chunks(
                query_vector=t_vec,
                user_groups=user_groups,
                top_k=top_dense,
            )

        # 2. Lexical full-text search channel (tsvector french + simple)
        if search_mode in ("lexical_only", "hybrid"):
            lexical_hits = self.store.search_text_lexical(
                query_text=text_query,
                user_groups=user_groups,
                top_k=top_lexical,
            )

        # 3. Visual channel (CLIP ViT-B/32)
        if search_mode == "hybrid" and visual_query and visual_query.strip():
            v_vec = self.visual_embedder.embed_query(visual_query.strip())
            visual_hits = self.store.search_image_items(
                query_vector=v_vec,
                user_groups=user_groups,
                top_k=top_images,
            )

        # 4. Multi-channel RRF at page level
        channels: list[tuple[str, list[dict[str, Any]], float]] = []
        if dense_hits:
            channels.append(("dense", dense_hits, cfg_weights.get("dense", 1.0)))
        if lexical_hits:
            channels.append(("lexical", lexical_hits, cfg_weights.get("lexical", 0.8)))
        if visual_hits:
            channels.append(("visual", visual_hits, cfg_weights.get("visual", 0.6)))

        ranked_pages = compute_rrf_weighted(channels=channels, k=rrf_k, id_key="page")[:top_pages]

        # 5. Build raw evidence passages
        all_text_hits = self._merge_text_hits(dense_hits, lexical_hits)
        evidence = self.build_evidence(
            ranked_pages=ranked_pages,
            text_hits=all_text_hits,
            visual_hits=visual_hits,
        )

        # Defense-in-depth RBAC filter before reranking or returning to agent
        allowed_groups = set(user_groups)
        evidence = [
            ev
            for ev in evidence
            if not ev.get("access_groups") or (set(ev["access_groups"]) & allowed_groups)
        ]

        # 6. Apply cross-encoder reranker if configured
        reranker_info = None
        if self.reranker is not None and evidence:
            reranker_info = {
                "model_name": self.reranker.model_name,
                "model_version": self.reranker.model_version,
            }
            evidence = self.reranker.rerank(
                query=text_query,
                candidates=evidence,
                top_n=rerank_top_n,
            )
            # Reorder ranked_pages based on reranked evidence order
            reranked_pids = list(dict.fromkeys(e["page"] for e in evidence))
            page_map = {p["page"]: p for p in ranked_pages}
            ranked_pages = [page_map[pid] for pid in reranked_pids if pid in page_map] + [
                p for p in ranked_pages if p["page"] not in reranked_pids
            ]

        return {
            "text_hits": dense_hits,
            "lexical_hits": lexical_hits,
            "visual_hits": visual_hits,
            "ranked_pages": ranked_pages,
            "evidence": evidence,
            "reranker_info": reranker_info,
        }

    def _merge_text_hits(
        self,
        dense_hits: list[dict[str, Any]],
        lexical_hits: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """Deduplicate text candidates from dense and lexical channels."""
        by_id: dict[str, dict[str, Any]] = {}
        for h in dense_hits:
            by_id[h["element_id"]] = dict(h)
        for h in lexical_hits:
            eid = h["element_id"]
            if eid not in by_id:
                by_id[eid] = dict(h)
            else:
                # Merge source metadata
                by_id[eid]["lexical_score"] = h.get("score")
        return list(by_id.values())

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

        # Collect text and table chunks for the target pages, sorted by score within each page
        for p in target_pages:
            page_hits = sorted(
                [h for h in text_hits if h["page"] == p],
                key=lambda h: float(h.get("score", 0.0)),
                reverse=True,
            )
            for hit in page_hits:
                if used_chars < max_chars:
                    raw_content = hit["content"]
                    excerpt = raw_content[: min(2700, max_chars - used_chars)]
                    if not excerpt:
                        continue

                    ver = hit.get("version", "1.1")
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
                            "access_groups": hit.get("access_groups", []),
                        }
                    )
                    used_chars += len(excerpt)

        # Collect relevant visual schemas for the target pages
        added_images = 0
        for p in target_pages:
            for vhit in visual_hits:
                if vhit["page"] == p and added_images < max_images:
                    vver = vhit.get("version", "1.1")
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
                            "ocr_text": vhit.get("ocr_text", ""),
                            "content": f"Image extraite (chemin: {vhit['image_path']})",
                            "score": vhit["score"],
                            "access_groups": vhit.get("access_groups", []),
                        }
                    )
                    added_images += 1

        return evidence
