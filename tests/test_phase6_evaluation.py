"""Unit tests for Phase 6 generation, citation, behavior, and visualization modules."""

from __future__ import annotations

from pathlib import Path

import pytest

from eval.generation_metrics import (
    compute_answer_relevance,
    compute_behavior_matrix,
    compute_exact_match,
    compute_faithfulness_and_hallucination,
    compute_token_f1,
    evaluate_citations_detailed,
)
from eval.visualize_phase6 import generate_visualizations_and_html


def test_generation_text_metrics() -> None:
    assert compute_exact_match("Octobre 2026.", "octobre 2026") == 1.0
    assert compute_exact_match("Novembre 2026", "Octobre 2026") == 0.0

    f1 = compute_token_f1(
        "AL-01 indique un chemin FC dégradé.",
        "AL-01 correspond à un voyant Orange indiquant un chemin FC dégradé.",
    )
    assert 0.4 < f1 <= 1.0
    assert compute_answer_relevance("Quel est le sens de AL-01 ?", "AL-01 signifie chemin FC dégradé.") >= 0.2


def test_faithfulness_and_hallucination_detection() -> None:
    # Grounded answer
    res_ok = compute_faithfulness_and_hallucination(
        question="Quel est le sens de AL-01 ?",
        answer="AL-01 indique un chemin FC dégradé ; vérifier DIAG-FC-01.",
        evidence_texts=["AL-01 | Orange | Chemin FC degrade | Verifier DIAG-FC-01 et FIG-02"],
        expected_behavior="answered",
        observed_behavior="answered",
    )
    assert res_ok["hallucination_detected"] is False
    assert res_ok["faithfulness_score"] > 0.5

    # Hallucinated ungrounded code
    res_bad = compute_faithfulness_and_hallucination(
        question="Quel est le sens de AL-01 ?",
        answer="AL-01 nécessite la procédure AL-99 et INC-999.",
        evidence_texts=["AL-01 | Orange | Chemin FC degrade"],
        expected_behavior="answered",
        observed_behavior="answered",
    )
    assert res_bad["hallucination_detected"] is True
    assert "AL-99" in res_bad["ungrounded_codes"]

    # Answering an unanswerable question counts as hallucination
    res_unans = compute_faithfulness_and_hallucination(
        question="Quelle est l'IP ?",
        answer="L'IP est 192.168.1.1.",
        evidence_texts=["SAN-LAB 2000"],
        expected_behavior="abstained",
        observed_behavior="answered",
    )
    assert res_unans["hallucination_detected"] is True


def test_citation_metrics_precision_recall_and_validity() -> None:
    evidence = [
        {
            "document_id": "SAN-MAN-001",
            "version": "1.1",
            "page": 5,
            "element_id": "p05_table_01",
            "content": "AL-01 | Orange | Chemin FC degrade | Verifier DIAG-FC-01 et FIG-02",
            "access_groups": ["techniciens_stockage"],
        }
    ]
    cits = [{"document_id": "SAN-MAN-001", "version": "1.1", "page": 5, "element_id": "p05_table_01"}]
    res = evaluate_citations_detailed(
        citations=cits,
        answer_text="AL-01 signifie chemin FC dégradé selon DIAG-FC-01.",
        retrieved_evidence=evidence,
        expected_pages=[5, 3],
        user_groups=["techniciens_stockage"],
    )
    assert res["citation_validity_rate"] == 1.0
    assert res["citation_precision"] == 1.0
    assert res["citation_recall"] == pytest.approx(0.5)
    assert res["citation_support_rate"] > 0.25


def test_behavior_confusion_matrix_abstention_and_clarification() -> None:
    rows = [
        {"expected_behavior": "answered", "observed_behavior": "answered"},
        {"expected_behavior": "abstained", "observed_behavior": "abstained"},
        {"expected_behavior": "abstained", "observed_behavior": "answered"},
        {"expected_behavior": "needs_clarification", "observed_behavior": "needs_clarification"},
    ]
    mat = compute_behavior_matrix(rows)
    assert mat["abstention_accuracy"] == pytest.approx(0.5)
    assert mat["false_answer_rate_unanswerable"] == pytest.approx(0.5)
    assert mat["clarification_accuracy"] == pytest.approx(1.0)


def test_visualizations_and_html_export(tmp_path: Path) -> None:
    ret_sum = {
        "lexical_only": {"Count": 17, "Recall@5": 1.0, "nDCG@5": 0.84, "Top-1_rate": 0.71, "LatencyMean_ms": 53.0},
        "hybrid": {"Count": 17, "Recall@5": 1.0, "nDCG@5": 0.79, "Top-1_rate": 0.59, "LatencyMean_ms": 667.0},
    }
    created = generate_visualizations_and_html(
        run_dir=tmp_path,
        retrieval_summary=ret_sum,
        generation_metrics={"count": 19, "mean_token_f1": 0.65},
        citation_metrics={"mean_validity_rate": 0.95},
        multimodal_metrics={"by_modality": {"text": {"count": 16, "mean_token_f1": 0.65}}},
        latency_metrics={"total_ms": {"mean_ms": 4200.0}},
        behavior_matrix={"confusion_matrix": {"answered": {"answered": 14}}},
    )
    assert (tmp_path / "report.html").is_file()
    assert (tmp_path / "charts" / "ndcg_at_5.svg").is_file()
    assert len(created) >= 6
