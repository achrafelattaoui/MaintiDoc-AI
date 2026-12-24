"""Unit tests for eval/metrics.py (Stage 6 - Phase 3)."""

from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from eval.metrics import (
    aggregate_metrics,
    compute_empty_rate,
    compute_hit_rate_at_k,
    compute_latency_stats,
    compute_mrr_at_k,
    compute_ndcg_at_k,
    compute_precision_at_k,
    compute_recall_at_k,
    evaluate_single_query_metrics,
    export_run_artifacts,
    filter_evaluable_scenarios,
    generate_run_id,
)


def test_metrics_no_relevant_results() -> None:
    retrieved = [1, 2, 3, 4, 5]
    expected = {8, 9}
    assert compute_recall_at_k(retrieved, expected, k=5) == 0.0
    assert compute_recall_at_k(retrieved, expected, k=10) == 0.0
    assert compute_precision_at_k(retrieved, expected, k=5) == 0.0
    assert compute_hit_rate_at_k(retrieved, expected, k=5) == 0.0
    assert compute_ndcg_at_k(retrieved, expected, k=5) == 0.0
    assert compute_mrr_at_k(retrieved, expected, k=10) == 0.0


def test_metrics_all_relevant_results() -> None:
    retrieved = [3, 5, 7, 1, 2]
    expected = {3, 5, 7}
    assert compute_recall_at_k(retrieved, expected, k=5) == 1.0
    assert compute_precision_at_k(retrieved, expected, k=5) == pytest.approx(3 / 5)
    assert compute_hit_rate_at_k(retrieved, expected, k=5) == 1.0
    assert compute_ndcg_at_k(retrieved, expected, k=5) == pytest.approx(1.0)
    assert compute_mrr_at_k(retrieved, expected, k=10) == 1.0


def test_mrr_first_relevant_at_rank_1_and_rank_5() -> None:
    assert compute_mrr_at_k([5, 1, 2, 3, 4], {5}, k=10) == 1.0
    assert compute_mrr_at_k([1, 2, 3, 4, 5], {5}, k=10) == pytest.approx(1 / 5)
    assert compute_mrr_at_k([1, 2, 3, 4, 5], {5}, k=4) == 0.0


def test_precision_missing_positions_count_as_non_relevant() -> None:
    # Only 2 items returned for K=5, both relevant -> Precision@5 = 2/5 = 0.4
    assert compute_precision_at_k([3, 5], {3, 5}, k=5) == pytest.approx(0.4)


def test_empty_results_and_empty_rate() -> None:
    assert compute_recall_at_k([], {5}, k=5) == 0.0
    assert compute_precision_at_k([], {5}, k=5) == 0.0
    assert compute_hit_rate_at_k([], {5}, k=5) == 0.0
    assert compute_ndcg_at_k([], {5}, k=5) == 0.0
    assert compute_mrr_at_k([], {5}, k=10) == 0.0
    assert compute_empty_rate([[], [1, 2], [], [3]]) == pytest.approx(0.5)


def test_graded_relevance_ndcg() -> None:
    grades = {5: 3.0, 3: 1.0}
    # Retrieved [3, 5]: rank 1 has rel=1, rank 2 has rel=3
    dcg = (2**1 - 1) / math.log2(2) + (2**3 - 1) / math.log2(3)
    idcg = (2**3 - 1) / math.log2(2) + (2**1 - 1) / math.log2(3)
    assert compute_ndcg_at_k([3, 5], grades, k=5) == pytest.approx(dcg / idcg, abs=1e-6)
    assert compute_ndcg_at_k([5, 3], grades, k=5) == pytest.approx(1.0, abs=1e-6)


def test_duplicate_results_do_not_inflate_metrics() -> None:
    # Duplicate page 5 repeated 5 times should count only once!
    retrieved = [5, 5, 5, 5, 5]
    expected = {5, 6}
    assert compute_recall_at_k(retrieved, expected, k=5) == pytest.approx(0.5)
    assert compute_precision_at_k(retrieved, expected, k=5) == pytest.approx(0.2)
    assert compute_ndcg_at_k(retrieved, expected, k=5) < 1.0


def test_latency_mean_median_p95_p99() -> None:
    latencies = [float(i) for i in range(1, 101)]  # 1.0 .. 100.0 ms
    stats = compute_latency_stats(latencies)
    assert stats["mean_ms"] == pytest.approx(50.5)
    assert stats["median_ms"] == pytest.approx(50.5)
    assert stats["p95_ms"] == pytest.approx(95.05)
    assert stats["p99_ms"] == pytest.approx(99.01)


def test_page_chunk_separation_and_unverified_exclusion() -> None:
    records = [
        {
            "question_id": "Q1",
            "split": "val",
            "relevant_pages": [5],
            "relevant_chunk_ids": ["p05_table_01"],
            "annotation_status": "verified",
        },
        {
            "question_id": "Q2",
            "split": "val",
            "relevant_pages": [3],
            "relevant_chunk_ids": [],
            "annotation_status": "verified",
        },
        {
            "question_id": "Q3",
            "split": "val",
            "relevant_pages": [4],
            "relevant_chunk_ids": ["p04_text"],
            "annotation_status": "needs_human_review",
        },
    ]

    page_recs, page_stats = filter_evaluable_scenarios(records, granularity="page")
    assert [r["question_id"] for r in page_recs] == ["Q1", "Q2"]
    assert page_stats["skipped_unverified"] == 1

    chunk_recs, chunk_stats = filter_evaluable_scenarios(records, granularity="chunk")
    assert [r["question_id"] for r in chunk_recs] == ["Q1"]
    assert chunk_stats["skipped_no_ground_truth"] == 1
    assert chunk_stats["skipped_unverified"] == 1


def test_aggregation_by_category_modality_and_split() -> None:
    rows = [
        {
            "question_type": "alarm_diagnosis",
            "modality": "text",
            "split": "val",
            **evaluate_single_query_metrics([5, 2], {5}, latency_ms=10.0),
        },
        {
            "question_type": "visual_diagram",
            "modality": "image",
            "split": "test",
            **evaluate_single_query_metrics([1, 3], {3}, latency_ms=30.0),
        },
    ]
    agg = aggregate_metrics(rows)
    assert agg["global"]["count"] == 2
    assert agg["by_question_type"]["alarm_diagnosis"]["count"] == 1
    assert agg["by_question_type"]["alarm_diagnosis"]["mrr@10"] == 1.0
    assert agg["by_modality"]["image"]["mrr@10"] == 0.5
    assert agg["by_split"]["val"]["count"] == 1


def test_reproducible_run_exports_never_overwrite(tmp_path: Path) -> None:
    runs_root = tmp_path / "runs"
    run1 = generate_run_id("test")
    run2 = generate_run_id("test")
    assert run1 != run2

    d1 = export_run_artifacts(runs_root, run1, {"run_id": run1}, {"ok": 1}, [{"qid": "Q1", "val": 1}])
    d2 = export_run_artifacts(runs_root, run2, {"run_id": run2}, {"ok": 2}, [{"qid": "Q2", "val": 2}])
    assert (d1 / "metrics.json").is_file()
    assert (d1 / "metrics.csv").is_file()
    assert (d1 / "run_metadata.json").is_file()
    assert json.loads((d1 / "metrics.json").read_text(encoding="utf-8"))["ok"] == 1
    assert json.loads((d2 / "metrics.json").read_text(encoding="utf-8"))["ok"] == 2
