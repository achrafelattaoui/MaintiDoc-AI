"""Unit and integration tests for hybrid search, reranker, citations, and evaluation metrics."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import pytest

from app.rag.citations import (
    CitationReference,
    CitationStatus,
    LexicalOverlapEvaluator,
    validate_citations,
)
from app.rag.reranker import BgeReranker, MockReranker, get_reranker
from app.rag.search import compute_rrf, compute_rrf_weighted
from eval.run_retrieval_eval import (
    compute_mrr_at_k,
    compute_ndcg_at_k,
    compute_recall_at_k,
    load_and_validate_gold,
)

# ---------------------------------------------------------------------------
# 1. Tests for Weighted RRF Multi-Channel Fusion
# ---------------------------------------------------------------------------


def test_compute_rrf_weighted_channel_fusion() -> None:
    """Test weighted RRF computation across dense, lexical, and visual channels."""
    dense_hits = [
        {"page": 2, "rank": 1},
        {"page": 3, "rank": 2},
    ]
    lexical_hits = [
        {"page": 3, "rank": 1},
        {"page": 4, "rank": 2},
    ]
    visual_hits = [
        {"page": 3, "rank": 1},
    ]

    channels = [
        ("dense", dense_hits, 1.0),
        ("lexical", lexical_hits, 0.8),
        ("visual", visual_hits, 0.6),
    ]

    # Theoretical scores with k=60:
    # Page 2: dense(rank 1) = 1.0 / (60 + 1) = 1/61 ~= 0.016393
    # Page 3: dense(rank 2) = 1.0 / 62 ~= 0.016129
    #         lexical(rank 1) = 0.8 / 61 ~= 0.013115
    #         visual(rank 1) = 0.6 / 61 ~= 0.009836
    #         total ~= 0.039080
    # Page 4: lexical(rank 2) = 0.8 / 62 ~= 0.012903

    ranked = compute_rrf_weighted(channels=channels, k=60, id_key="page")
    assert len(ranked) == 3
    assert ranked[0]["page"] == 3  # Page 3 cumulates 3 channels
    assert ranked[1]["page"] == 2
    assert ranked[2]["page"] == 4

    assert "dense" in ranked[0]["sources"]
    assert "lexical" in ranked[0]["sources"]
    assert "visual" in ranked[0]["sources"]
    assert ranked[0]["rrf_score"] == pytest.approx(0.039080, abs=1e-5)


def test_compute_rrf_backward_compatibility() -> None:
    """Ensure standard 2-channel compute_rrf remains backward compatible."""
    t_hits = [{"page": 1, "rank": 1}]
    v_hits = [{"page": 1, "rank": 1}]
    res = compute_rrf(t_hits, v_hits, k=60)
    assert len(res) == 1
    assert res[0]["page"] == 1
    assert res[0]["rrf_score"] == pytest.approx((1 / 61) + (1 / 61), abs=1e-5)


# ---------------------------------------------------------------------------
# 2. Tests for Mock and BGE Rerankers
# ---------------------------------------------------------------------------


def test_mock_reranker_token_overlap_and_acronyms() -> None:
    """Test MockReranker determinism and acronym matching priority."""
    reranker = MockReranker()
    assert reranker.model_name == "MockReranker"
    assert reranker.model_version == "mock-1.0"

    candidates = [
        {
            "id": "c1",
            "content": "Description générale des serveurs informatiques et réseaux.",
        },
        {
            "id": "c2",
            "content": "Configuration avancée du multipathing MPIO et des adaptateurs HBA.",
        },
        {
            "id": "c3",
            "content": "Procédure de remplacement de disque dur mécanique standard.",
        },
    ]

    reranked = reranker.rerank(
        query="architecture MPIO multipathing",
        candidates=candidates,
        top_n=2,
    )
    assert len(reranked) == 2
    assert reranked[0]["id"] == "c2"  # Exact acronym MPIO + term multipathing
    assert reranked[0]["rank"] == 1
    assert reranked[0]["rerank_score"] > reranked[1]["rerank_score"]


def test_bge_reranker_raises_error_without_silent_mock(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test that BgeReranker refuses silent fallback outside explicit force_mock."""
    import sentence_transformers

    def fake_cross_encoder_fail(*args: Any, **kwargs: Any) -> Any:
        raise OSError("Simulated model loading error: repo not found")

    monkeypatch.setattr(sentence_transformers, "CrossEncoder", fake_cross_encoder_fail)

    # When CrossEncoder fails to load, it must raise RuntimeError explicitly.
    with pytest.raises(RuntimeError) as exc_info:
        BgeReranker(model_name="non_existent/fake-bge-model-404")
    assert "Silent mock fallback is strictly forbidden" in str(exc_info.value)

    # Factory without force_mock should also fail explicitly
    with pytest.raises(RuntimeError):
        get_reranker(force_mock=False, model_name="non_existent/fake-bge-model-404")

    # Factory with force_mock=True succeeds and returns MockReranker
    mock = get_reranker(force_mock=True)
    assert isinstance(mock, MockReranker)


# ---------------------------------------------------------------------------
# 3. Tests for Citation Validation Module
# ---------------------------------------------------------------------------


@pytest.fixture
def sample_evidence() -> list[dict[str, Any]]:
    return [
        {
            "document_id": "SAN-MAN-001",
            "page": 3,
            "element_id": "p03_table_01",
            "content": "Voyant orange fixe : alarme critique de surchauffe contrôleur A.",
            "access_groups": ["techniciens_stockage", "responsables"],
        },
        {
            "document_id": "SAN-MAN-001",
            "page": 4,
            "element_id": "p04_table_01",
            "content": "Spécifications des ports Fibre Channel : 16 Gb/s auto-sensing.",
            "access_groups": ["techniciens_stockage", "responsables"],
        },
        {
            "document_id": "CONFIDENTIAL-001",
            "page": 1,
            "element_id": "secret_key",
            "content": "Clés de chiffrement master pour la baie SAN.",
            "access_groups": ["responsables"],
        },
    ]


def test_citation_validation_all_valid(sample_evidence: list[dict[str, Any]]) -> None:
    """Test validation succeeds when citation is retrieved, authorized, and supported."""
    citations = [
        CitationReference(
            document_id="SAN-MAN-001",
            version="1.1",
            page=3,
            element_id="p03_table_01",
            claim="Le voyant orange indique une surchauffe du contrôleur A.",
        )
    ]
    report = validate_citations(
        citations=citations,
        retrieved_evidence=sample_evidence,
        user_groups=["techniciens_stockage"],
    )
    assert report.is_valid is True
    assert report.total_citations == 1
    assert len(report.valid_citations) == 1
    assert report.valid_citations[0].status == CitationStatus.VALID
    assert report.grounding_rate == 1.0


def test_citation_validation_not_retrieved(sample_evidence: list[dict[str, Any]]) -> None:
    """Test validation catches phantom citations not present in retrieved context."""
    citations = [
        CitationReference(
            document_id="SAN-MAN-001",
            version="1.1",
            page=9,
            element_id="p09_phantom_01",
            claim="Procédure imaginaire de redémarrage à chaud.",
        )
    ]
    report = validate_citations(
        citations=citations,
        retrieved_evidence=sample_evidence,
        user_groups=["techniciens_stockage"],
    )
    assert report.is_valid is False
    assert len(report.not_retrieved_citations) == 1
    assert report.not_retrieved_citations[0].status == CitationStatus.NOT_RETRIEVED
    assert report.grounding_rate == 0.0


def test_citation_validation_unauthorized_rbac(sample_evidence: list[dict[str, Any]]) -> None:
    """Test validation catches citations referencing elements outside user's clearance."""
    citations = [
        CitationReference(
            document_id="CONFIDENTIAL-001",
            version="1.0",
            page=1,
            element_id="secret_key",
            claim="Clés de chiffrement master de la baie SAN.",
        )
    ]
    report = validate_citations(
        citations=citations,
        retrieved_evidence=sample_evidence,
        user_groups=["techniciens_stockage"],  # Lacks 'responsables'
    )
    assert report.is_valid is False
    assert len(report.unauthorized_citations) == 1
    assert report.unauthorized_citations[0].status == CitationStatus.UNAUTHORIZED


def test_citation_validation_unsupported_claim(sample_evidence: list[dict[str, Any]]) -> None:
    """Test validation flags citation whose text does not support the claim."""
    citations = [
        CitationReference(
            document_id="SAN-MAN-001",
            version="1.1",
            page=4,
            element_id="p04_table_01",
            # Claim talking about oil replacement in compressors, while doc is about Fibre Channel
            claim="Remplacer le filtre à huile et vidanger le compresseur à vis.",
        )
    ]
    evaluator = LexicalOverlapEvaluator(min_token_overlap=0.4)
    report = validate_citations(
        citations=citations,
        retrieved_evidence=sample_evidence,
        user_groups=["techniciens_stockage"],
        evaluator=evaluator,
    )
    assert report.is_valid is False
    assert len(report.unsupported_citations) == 1
    assert report.unsupported_citations[0].status == CitationStatus.UNSUPPORTED


# ---------------------------------------------------------------------------
# 4. Tests for Analytical IR Metrics
# ---------------------------------------------------------------------------


def test_ir_metrics_analytical() -> None:
    """Verify Recall@K, MRR@K, and nDCG@K against manual analytical calculations."""
    # Scenario: Retrieved items = [10, 20, 30, 40, 50]
    # Relevant ground truth = {20, 40, 60}
    retrieved = [10, 20, 30, 40, 50]
    expected = {20, 40, 60}

    # Recall@5: 2 hits (20, 40) out of 3 expected => 2/3 ~= 0.6667
    r5 = compute_recall_at_k(retrieved, expected, k=5)
    assert r5 == pytest.approx(2 / 3, abs=1e-4)

    # Recall@2: 1 hit (20) out of 3 expected => 1/3 ~= 0.3333
    r2 = compute_recall_at_k(retrieved, expected, k=2)
    assert r2 == pytest.approx(1 / 3, abs=1e-4)

    # MRR@10: First relevant item is 20 at rank 2 => 1/2 = 0.5
    mrr = compute_mrr_at_k(retrieved, expected, k=10)
    assert mrr == pytest.approx(0.5, abs=1e-4)

    # nDCG@5:
    # DCG = 0/log2(2) + 1/log2(3) + 0/log2(4) + 1/log2(5) + 0/log2(6)
    #     = 1/1.58496 + 1/2.32193 = 0.63093 + 0.43068 = 1.06161
    # IDCG = 1/log2(2) + 1/log2(3) + 1/log2(4) = 1.0 + 0.63093 + 0.5 = 2.13093
    # nDCG = 1.06161 / 2.13093 ~= 0.4982
    expected_dcg = (1.0 / math.log2(3)) + (1.0 / math.log2(5))
    expected_idcg = (1.0 / math.log2(2)) + (1.0 / math.log2(3)) + (1.0 / math.log2(4))
    expected_ndcg = expected_dcg / expected_idcg

    ndcg5 = compute_ndcg_at_k(retrieved, expected, k=5)
    assert ndcg5 == pytest.approx(expected_ndcg, abs=1e-4)


def test_gold_dataset_validation_refusal(tmp_path: Path) -> None:
    """Test that evaluator halts and reports missing annotations."""
    dummy_gold = tmp_path / "empty_gold.jsonl"
    dummy_gold.write_text(
        '{"qid": "Q01", "question": "test?", "expected_pages": [], "expected_elements": []}\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError) as exc_info:
        load_and_validate_gold(dummy_gold)
    assert "Execution halted: 1/1 questions" in str(exc_info.value)
    assert "missing: Q01" in str(exc_info.value)


# ---------------------------------------------------------------------------
# 5. Live Integration Test (Requires live PostgreSQL instance)
# ---------------------------------------------------------------------------


@pytest.mark.integration
def test_live_lexical_search_rbac_filtering() -> None:
    """Integration test verifying that the lexical FTS channel strictly enforces RBAC."""
    from app.rag.store import PgVectorStore

    store = PgVectorStore()
    try:
        store.apply_migrations()
    except Exception as exc:
        pytest.skip(f"Live PostgreSQL not reachable ({exc}). Skipping integration test.")

    # 1. Search with authorized group: should return matched chunks
    auth_results = store.search_text_lexical(
        query_text="voyant orange alarme",
        user_groups=["techniciens_stockage"],
        top_k=5,
    )
    assert isinstance(auth_results, list)
    if auth_results:
        assert all("page" in r for r in auth_results)
        assert all("score" in r for r in auth_results)
        # Check that unauthorized groups never leak
        for hit in auth_results:
            groups = hit.get("access_groups", [])
            assert "techniciens_stockage" in groups or "responsables" in groups

    # 2. Search with unauthorized group: must return 0 results
    unauth_results = store.search_text_lexical(
        query_text="voyant orange alarme",
        user_groups=["techniciens_externes_non_autorises"],
        top_k=5,
    )
    assert unauth_results == []

    # 3. Empty user groups: must return empty list immediately
    empty_results = store.search_text_lexical(
        query_text="voyant orange alarme",
        user_groups=[],
        top_k=5,
    )
    assert empty_results == []
