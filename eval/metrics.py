"""Reproducible Information Retrieval (IR) metrics and aggregation for MaintiDoc.

Supports page-level and chunk-level evaluation strictly separately,
graded or binary nDCG@K, latency percentiles (mean, median, P95, P99),
per-category/modality/split aggregation, and immutable run exports.
"""

from __future__ import annotations

import csv
import json
import math
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def deduplicate_ranked(retrieved: list[Any]) -> list[Any]:
    """Preserve rank order while removing duplicate IDs."""
    return list(dict.fromkeys(retrieved))


def compute_recall_at_k(retrieved: list[Any], expected: set[Any], k: int = 5) -> float:
    """Compute Recall@K = |unique(retrieved[:k]) & expected| / |expected|."""
    if not expected or k <= 0:
        return 0.0
    top_k = set(deduplicate_ranked(retrieved)[:k])
    hits = len(top_k & expected)
    return hits / len(expected)


def compute_precision_at_k(retrieved: list[Any], expected: set[Any], k: int = 5) -> float:
    """Compute Precision@K = |unique(retrieved)[:k] & expected| / K.

    Missing positions (when len(unique(retrieved)) < K) count as non-relevant.
    """
    if k <= 0 or not expected:
        return 0.0
    top_k = deduplicate_ranked(retrieved)[:k]
    hits = sum(1 for item in top_k if item in expected)
    return hits / k


def compute_hit_rate_at_k(retrieved: list[Any], expected: set[Any], k: int = 5) -> float:
    """Compute Hit Rate@K = 1.0 if at least one relevant item is in top K, else 0.0."""
    if not expected or k <= 0:
        return 0.0
    top_k = deduplicate_ranked(retrieved)[:k]
    return 1.0 if any(item in expected for item in top_k) else 0.0


def compute_mrr_at_k(retrieved: list[Any], expected: set[Any], k: int = 10) -> float:
    """Compute MRR@K = 1 / rank_of_first_relevant_item (1-indexed), else 0.0."""
    if not expected or k <= 0:
        return 0.0
    for rank, item in enumerate(deduplicate_ranked(retrieved)[:k], 1):
        if item in expected:
            return 1.0 / rank
    return 0.0


def compute_ndcg_at_k(
    retrieved: list[Any],
    expected: set[Any] | dict[Any, float],
    k: int = 5,
    relevance_grades: dict[Any, float] | None = None,
) -> float:
    """Compute nDCG@K supporting both binary and graded relevance.

    When relevance_grades is provided (or expected is a dict), uses:
        DCG@K = sum_{i=0..k-1} (2^{rel_i} - 1) / log2(i + 2)
    which reduces identically to 1 / log2(i + 2) for binary relevance (rel=1).
    """
    if k <= 0:
        return 0.0

    if relevance_grades is not None:
        grades = {item: float(score) for item, score in relevance_grades.items() if float(score) > 0}
    elif isinstance(expected, dict):
        grades = {item: float(score) for item, score in expected.items() if float(score) > 0}
    else:
        grades = {item: 1.0 for item in expected}

    if not grades:
        return 0.0

    top_k = deduplicate_ranked(retrieved)[:k]
    dcg = 0.0
    for idx, item in enumerate(top_k):
        rel = grades.get(item, 0.0)
        if rel > 0.0:
            dcg += ((2.0**rel) - 1.0) / math.log2(idx + 2)

    ideal_rels = sorted(grades.values(), reverse=True)[:k]
    idcg = sum(((2.0**rel) - 1.0) / math.log2(idx + 2) for idx, rel in enumerate(ideal_rels))

    if idcg <= 0.0:
        return 0.0
    return dcg / idcg


def compute_empty_rate(retrieved_lists: list[list[Any]]) -> float:
    """Compute fraction of queries returning zero results (0.0 to 1.0)."""
    if not retrieved_lists:
        return 0.0
    empty_count = sum(1 for r in retrieved_lists if len(r) == 0)
    return empty_count / len(retrieved_lists)


def _percentile(sorted_vals: list[float], p: float) -> float:
    """Compute linear-interpolated percentile (0 <= p <= 100) on a sorted list."""
    if not sorted_vals:
        return 0.0
    if len(sorted_vals) == 1:
        return sorted_vals[0]
    pos = (len(sorted_vals) - 1) * (p / 100.0)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return sorted_vals[lo]
    frac = pos - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def compute_latency_stats(latencies_ms: list[float]) -> dict[str, float]:
    """Compute mean, median, P95, and P99 latencies in milliseconds."""
    if not latencies_ms:
        return {"mean_ms": 0.0, "median_ms": 0.0, "p95_ms": 0.0, "p99_ms": 0.0}
    s = sorted(float(x) for x in latencies_ms)
    return {
        "mean_ms": round(sum(s) / len(s), 3),
        "median_ms": round(_percentile(s, 50.0), 3),
        "p95_ms": round(_percentile(s, 95.0), 3),
        "p99_ms": round(_percentile(s, 99.0), 3),
    }


def filter_evaluable_scenarios(
    records: list[dict[str, Any]],
    granularity: str = "page",
    allowed_splits: set[str] | None = None,
    exclude_unverified: bool = True,
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Filter dataset records for a specific evaluation level without mixing page/chunk.

    Returns:
        (evaluable_records, filter_stats)
    """
    evaluable: list[dict[str, Any]] = []
    skipped_unverified = 0
    skipped_split = 0
    skipped_no_ground_truth = 0

    for rec in records:
        if exclude_unverified and rec.get("annotation_status", "verified") != "verified":
            skipped_unverified += 1
            continue

        if allowed_splits is not None and rec.get("split") not in allowed_splits:
            skipped_split += 1
            continue

        if granularity == "page":
            gt = rec.get("relevant_pages") if "relevant_pages" in rec else rec.get("expected_pages", [])
        elif granularity == "chunk":
            gt = rec.get("relevant_chunk_ids", [])
        else:
            raise ValueError(f"Unsupported granularity '{granularity}'. Expected 'page' or 'chunk'.")

        if not gt:
            skipped_no_ground_truth += 1
            continue

        evaluable.append(rec)

    stats = {
        "total_input": len(records),
        "evaluable_count": len(evaluable),
        "skipped_unverified": skipped_unverified,
        "skipped_split": skipped_split,
        "skipped_no_ground_truth": skipped_no_ground_truth,
    }
    return evaluable, stats


def evaluate_single_query_metrics(
    retrieved: list[Any],
    expected: set[Any] | dict[Any, float],
    latency_ms: float = 0.0,
) -> dict[str, Any]:
    """Compute all IR metrics for a single query."""
    expected_set = set(expected.keys()) if isinstance(expected, dict) else set(expected)
    grades = expected if isinstance(expected, dict) else None

    return {
        "recall@5": round(compute_recall_at_k(retrieved, expected_set, k=5), 4),
        "recall@10": round(compute_recall_at_k(retrieved, expected_set, k=10), 4),
        "precision@5": round(compute_precision_at_k(retrieved, expected_set, k=5), 4),
        "hit_rate@5": round(compute_hit_rate_at_k(retrieved, expected_set, k=5), 4),
        "ndcg@5": round(compute_ndcg_at_k(retrieved, expected_set, k=5, relevance_grades=grades), 4),
        "mrr@10": round(compute_mrr_at_k(retrieved, expected_set, k=10), 4),
        "is_empty": len(retrieved) == 0,
        "latency_ms": round(float(latency_ms), 3),
    }


def summarize_metric_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate a list of per-query metric dicts into summary statistics."""
    n = len(rows)
    if n == 0:
        return {
            "count": 0,
            "recall@5": 0.0,
            "recall@10": 0.0,
            "precision@5": 0.0,
            "hit_rate@5": 0.0,
            "ndcg@5": 0.0,
            "mrr@10": 0.0,
            "empty_rate": 0.0,
            **compute_latency_stats([]),
        }

    latencies = [float(r.get("latency_ms", 0.0)) for r in rows]
    empty_count = sum(1 for r in rows if r.get("is_empty"))
    return {
        "count": n,
        "recall@5": round(sum(r["recall@5"] for r in rows) / n, 4),
        "recall@10": round(sum(r["recall@10"] for r in rows) / n, 4),
        "precision@5": round(sum(r["precision@5"] for r in rows) / n, 4),
        "hit_rate@5": round(sum(r["hit_rate@5"] for r in rows) / n, 4),
        "ndcg@5": round(sum(r["ndcg@5"] for r in rows) / n, 4),
        "mrr@10": round(sum(r["mrr@10"] for r in rows) / n, 4),
        "empty_rate": round(empty_count / n, 4),
        **compute_latency_stats(latencies),
    }


def aggregate_metrics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Produce global, per-question_type, per-modality, and per-split aggregations."""
    by_type: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_modality: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_split: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for r in rows:
        by_type[str(r.get("question_type", "unknown"))].append(r)
        by_modality[str(r.get("modality", "unknown"))].append(r)
        by_split[str(r.get("split", "unknown"))].append(r)

    return {
        "global": summarize_metric_rows(rows),
        "by_question_type": {k: summarize_metric_rows(v) for k, v in sorted(by_type.items())},
        "by_modality": {k: summarize_metric_rows(v) for k, v in sorted(by_modality.items())},
        "by_split": {k: summarize_metric_rows(v) for k, v in sorted(by_split.items())},
    }


def generate_run_id(prefix: str = "eval") -> str:
    """Generate a unique timestamped run identifier."""
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    short_uid = uuid.uuid4().hex[:6]
    return f"{prefix}_{ts}_{short_uid}"


def export_run_artifacts(
    runs_root: Path,
    run_id: str,
    metadata: dict[str, Any],
    summary_payload: dict[str, Any],
    detailed_rows: list[dict[str, Any]],
) -> Path:
    """Write immutable run artifacts under eval/results/runs/<run_id>/."""
    run_dir = runs_root / run_id
    run_dir.mkdir(parents=True, exist_ok=False)

    (run_dir / "run_metadata.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    (run_dir / "metrics.json").write_text(
        json.dumps(summary_payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    csv_path = run_dir / "metrics.csv"
    if detailed_rows:
        fieldnames = list(detailed_rows[0].keys())
        with csv_path.open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(detailed_rows)
    else:
        csv_path.write_text("", encoding="utf-8")

    return run_dir
