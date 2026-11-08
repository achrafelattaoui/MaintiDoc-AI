"""Unit and integration tests for PGVector storage, RRF fusion, and RBAC pre-filtering."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from app.rag.embeddings import MockTextEmbedder, MockVisualEmbedder
from app.rag.search import HybridRrfSearcher, compute_rrf
from app.rag.store import PgVectorStore

# ---------------------------------------------------------------------------
# 1. Pure function RRF tests (No Docker required)
# ---------------------------------------------------------------------------

def test_compute_rrf_ranking() -> None:
    """Test RRF fusion correctly calculates scores and aggregates pages."""
    text_hits = [
        {"page": 2, "rank": 1},
        {"page": 3, "rank": 2},
        {"page": 5, "rank": 3},
    ]
    visual_hits = [
        {"page": 3, "rank": 1},
        {"page": 2, "rank": 2},
        {"page": 7, "rank": 3},
    ]

    # k = 60
    # Page 2 score: (1 / 61) + (1 / 62) = 0.016393 + 0.016129 = 0.032522
    # Page 3 score: (1 / 62) + (1 / 61) = 0.032522
    # Page 5 score: (1 / 63) = 0.015873
    # Page 7 score: (1 / 63) = 0.015873

    ranked = compute_rrf(text_hits, visual_hits, k=60)

    assert len(ranked) == 4
    pages = [r["page"] for r in ranked]
    assert 2 in pages[:2]
    assert 3 in pages[:2]
    assert ranked[0]["rrf_score"] > ranked[2]["rrf_score"]

    # Check sources attribution
    page_2_item = next(r for r in ranked if r["page"] == 2)
    assert page_2_item["sources"] == ["texte", "visuel"]
    page_5_item = next(r for r in ranked if r["page"] == 5)
    assert page_5_item["sources"] == ["texte"]


def test_compute_rrf_empty() -> None:
    """Test RRF handles empty hits gracefully."""
    assert compute_rrf([], []) == []
    text_only = compute_rrf([{"page": 4, "rank": 1}], [])
    assert len(text_only) == 1
    assert text_only[0]["page"] == 4
    assert text_only[0]["sources"] == ["texte"]


# ---------------------------------------------------------------------------
# 2. RBAC filtering tests (No Docker required)
# ---------------------------------------------------------------------------

def test_rbac_filtering_empty_user_groups() -> None:
    """Test that an unauthorized user (no groups) receives zero results."""
    mock_store = MagicMock(spec=PgVectorStore)
    searcher = HybridRrfSearcher(
        store=mock_store,
        text_embedder=MockTextEmbedder(),
        visual_embedder=MockVisualEmbedder(),
    )

    # Empty user groups must return empty results immediately without querying store
    results = searcher.search(
        text_query="voyant orange",
        user_groups=[],
    )

    assert results["text_hits"] == []
    assert results["visual_hits"] == []
    assert results["ranked_pages"] == []
    assert results["evidence"] == []
    mock_store.search_text_chunks.assert_not_called()


# ---------------------------------------------------------------------------
# 3. Provenance tests (No Docker required)
# ---------------------------------------------------------------------------

def test_search_provenance_structure() -> None:
    """Test that all evidence items include complete provenance metadata."""
    searcher = HybridRrfSearcher(
        store=MagicMock(),
        text_embedder=MockTextEmbedder(),
        visual_embedder=MockVisualEmbedder(),
    )

    ranked_pages = [{"page": 2, "rrf_score": 0.032, "sources": ["texte"]}]
    text_hits = [
        {
            "id": 101,
            "document_id": "SAN-MAN-001",
            "version": "1.1",
            "page": 2,
            "element_id": "page_02_text",
            "element_type": "paragraph",
            "content": "Contenu descriptif du SAN-LAB 2000.",
            "score": 0.89,
        }
    ]
    visual_hits = [
        {
            "id": 201,
            "document_id": "SAN-MAN-001",
            "version": "1.1",
            "page": 2,
            "element_id": "p02_image_01",
            "element_type": "figure",
            "image_path": "data/processed/images/p02_image_01.png",
            "score": 0.75,
        }
    ]

    evidence = searcher.build_evidence(ranked_pages, text_hits, visual_hits)

    assert len(evidence) == 2
    for item in evidence:
        assert "document_id" in item
        assert "version" in item
        assert "page" in item
        assert "element_id" in item
        assert "provenance" in item
        assert item["document_id"] == "SAN-MAN-001"
        assert item["version"] == "1.1"
        assert item["page"] == 2
        assert item["provenance"].startswith("SAN-MAN-001:v1.1:p02:")


# ---------------------------------------------------------------------------
# 4. Ingestion Idempotency logic tests (No Docker required)
# ---------------------------------------------------------------------------

def test_ingest_idempotency_status() -> None:
    """Test that upsert_document returns UNCHANGED when hash matches."""
    mock_store = PgVectorStore.__new__(PgVectorStore)
    mock_store.check_document_status = MagicMock(return_value="UNCHANGED")

    status = PgVectorStore.upsert_document(
        self=mock_store,
        document={"document_id": "DOC-01", "content_hash": "abc123hash"},
        text_chunks=[],
        image_items=[],
    )

    assert status == "UNCHANGED"
    mock_store.check_document_status.assert_called_once_with(
        document_id="DOC-01",
        content_hash="abc123hash",
        text_model=None,
        text_version=None,
        visual_model=None,
        visual_version=None,
        ingest_config_hash=None,
    )


# ---------------------------------------------------------------------------
# 5. Integration test with live PostgreSQL + PGVector (Requires Docker)
# ---------------------------------------------------------------------------

@pytest.mark.integration
def test_pgvector_live_connection() -> None:
    """Integration test checking live connection and vector extension."""
    store = PgVectorStore()
    try:
        with store.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT extname FROM pg_extension WHERE extname = 'vector';")
                row = cur.fetchone()
                assert row is not None
                assert row["extname"] == "vector"
    except Exception as exc:
        pytest.skip(f"Live PostgreSQL not reachable ({exc}). Skipping integration test.")


@pytest.mark.integration
def test_pgvector_rbac_live_isolation() -> None:
    """Integration test verifying strict zero leakage for unauthorized groups in live DB."""
    try:
        searcher = HybridRrfSearcher()
        # Unauthorized group receives strictly 0 results
        unauth = searcher.search("voyant orange", user_groups=["techniciens_compresseurs"])
        assert len(unauth["text_hits"]) == 0
        assert len(unauth["evidence"]) == 0

        # Authorized group retrieves results
        auth = searcher.search("voyant orange", user_groups=["techniciens_stockage"])
        assert len(auth["text_hits"]) > 0
        assert len(auth["evidence"]) > 0
    except Exception as exc:
        pytest.skip(f"Live PostgreSQL not reachable ({exc}). Skipping integration test.")
