"""Multilingual cross-encoder reranker module for MaintiDoc.

Provides a unified interface (RerankerProtocol), a production-grade
BGE-Reranker-v2-m3 cross-encoder, and a deterministic MockReranker for testing.
"""

from __future__ import annotations

import re
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class RerankerProtocol(Protocol):
    """Protocol defining the interface for document passage rerankers."""

    @property
    def model_name(self) -> str:
        """Name of the underlying cross-encoder model."""
        ...

    @property
    def model_version(self) -> str:
        """Version identifier of the model."""
        ...

    def rerank(
        self,
        query: str,
        candidates: list[dict[str, Any]],
        top_n: int = 5,
    ) -> list[dict[str, Any]]:
        """Rerank a list of candidate chunks/figures based on relevance to query.

        Args:
            query: The natural language search query.
            candidates: List of candidate dicts, each must contain 'content' or 'ocr_text'.
            top_n: Maximum number of reranked candidates to return.

        Returns:
            List of candidates sorted by descending rerank_score, annotated with
            'rerank_score' and 'rank'.
        """
        ...


class MockReranker:
    """Deterministic lexical-overlap reranker for offline tests.

    Computes token-level Jaccard similarity and acronym exact-match bonuses.
    Never downloads external model weights.
    """

    def __init__(self, model_version: str = "mock-1.0") -> None:
        self._model_name = "MockReranker"
        self._model_version = model_version

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def model_version(self) -> str:
        return self._model_version

    def _tokenize(self, text: str) -> set[str]:
        words = re.findall(r"\w+", text.lower())
        return {w for w in words if len(w) > 1}

    def rerank(
        self,
        query: str,
        candidates: list[dict[str, Any]],
        top_n: int = 5,
    ) -> list[dict[str, Any]]:
        """Rerank candidates deterministically using token overlap and acronym boost."""
        if not candidates:
            return []

        q_tokens = self._tokenize(query)
        q_acronyms = {w.upper() for w in re.findall(r"\b[A-Z0-9-]{2,}\b", query)}

        scored_candidates: list[tuple[float, dict[str, Any]]] = []
        for cand in candidates:
            text = cand.get("content") or cand.get("ocr_text") or ""
            c_tokens = self._tokenize(text)

            # Jaccard overlap
            overlap = len(q_tokens & c_tokens)
            union = len(q_tokens | c_tokens) or 1
            jaccard = overlap / union

            # Exact acronym matching bonus
            acronym_hits = sum(1 for acr in q_acronyms if acr in text.upper())
            score = jaccard * 0.7 + (0.15 * min(acronym_hits, 2))

            # Preserve slight stability tie-breaker based on initial score if available
            orig_score = float(cand.get("score", 0.0) or 0.0)
            final_score = score + (orig_score * 0.001)

            scored_candidates.append((final_score, cand))

        scored_candidates.sort(key=lambda x: x[0], reverse=True)

        results: list[dict[str, Any]] = []
        for rank, (score, cand) in enumerate(scored_candidates[:top_n], 1):
            item = dict(cand)
            item["rerank_score"] = round(float(score), 6)
            item["rank"] = rank
            results.append(item)

        return results


class BgeReranker:
    """Production cross-encoder reranker wrapping BAAI/bge-reranker-v2-m3.

    Raises explicit RuntimeError on import/loading failure.
    No silent mock fallback allowed outside of tests.
    """

    def __init__(
        self,
        model_name: str = "BAAI/bge-reranker-v2-m3",
        use_fp16: bool = False,
    ) -> None:
        self._model_name = model_name
        self._model_version = "v2-m3"
        self._model = None

        try:
            from sentence_transformers import CrossEncoder

            from app.rag.embeddings import resolve_huggingface_revision

            self._model = CrossEncoder(model_name, max_length=512)
            inner_model = getattr(self._model, "model", self._model)
            self._model_version = resolve_huggingface_revision(inner_model, self._model_name)
        except Exception as exc:
            # Check alternative: FlagEmbedding
            try:
                from FlagEmbedding import FlagReranker

                self._model = FlagReranker(model_name, use_fp16=use_fp16)
            except Exception as inner_exc:
                raise RuntimeError(
                    f"BgeReranker failed to initialize '{model_name}'. "
                    f"CrossEncoder error: {exc}; FlagReranker error: {inner_exc}. "
                    "Ensure 'sentence-transformers' or 'FlagEmbedding' and torch are installed. "
                    "Silent mock fallback is strictly forbidden in production and evaluation."
                ) from inner_exc

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def model_version(self) -> str:
        return self._model_version

    def rerank(
        self,
        query: str,
        candidates: list[dict[str, Any]],
        top_n: int = 5,
    ) -> list[dict[str, Any]]:
        """Rerank candidates using cross-encoder score."""
        if not candidates:
            return []

        pairs = []
        for cand in candidates:
            text = cand.get("content") or cand.get("ocr_text") or ""
            pairs.append((query, text))

        try:
            # CrossEncoder produces numpy float scores
            scores = self._model.predict(pairs)
        except Exception as exc:
            raise RuntimeError(f"Cross-encoder prediction failed: {exc}") from exc

        scored = list(zip(scores, candidates, strict=False))
        scored.sort(key=lambda x: float(x[0]), reverse=True)

        results: list[dict[str, Any]] = []
        for rank, (score, cand) in enumerate(scored[:top_n], 1):
            item = dict(cand)
            item["rerank_score"] = round(float(score), 6)
            item["rank"] = rank
            results.append(item)

        return results


def get_reranker(
    force_mock: bool = False,
    model_name: str = "BAAI/bge-reranker-v2-m3",
) -> RerankerProtocol:
    """Factory returning the configured reranker.

    Args:
        force_mock: When True, explicitly instantiates MockReranker (for testing).
        model_name: Name of the huggingface cross-encoder model.

    Raises:
        RuntimeError: If force_mock is False and BGE model cannot be loaded.
    """
    if force_mock:
        return MockReranker()
    return BgeReranker(model_name=model_name)

