"""Phase 5 - Phase B: Controlled reranker & RRF optimization experiments on split=val.

All experiments are strictly isolated from production defaults and NEVER touch split=test.
"""

from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import torch

from app.rag.embeddings import get_text_embedder, get_visual_embedder
from app.rag.reranker import BgeReranker
from app.rag.search import HybridRrfSearcher
from app.rag.store import PgVectorStore
from eval.metrics import (
    aggregate_metrics,
    evaluate_single_query_metrics,
    export_run_artifacts,
    filter_evaluable_scenarios,
    generate_run_id,
)


class FastCodeAwareReranker:
    """Experimental lightweight lexical + technical-code reranker (zero neural inference cost)."""

    model_name = "FastCodeAwareReranker"
    model_version = "exp-1.0"

    def _tokenize(self, text: str) -> set[str]:
        return {w for w in re.findall(r"\w+", text.lower()) if len(w) > 2}

    def rerank(
        self,
        query: str,
        candidates: list[dict[str, Any]],
        top_n: int = 5,
    ) -> list[dict[str, Any]]:
        if not candidates:
            return []
        q_tokens = self._tokenize(query)
        q_codes = {m.upper() for m in re.findall(r"\b[A-Z]{2,8}-?\d{0,3}(?:-[A-Z0-9]+)?\b", query.upper()) if any(c.isdigit() for c in m) or "-" in m}

        scored: list[tuple[float, dict[str, Any]]] = []
        for cand in candidates:
            text = cand.get("content") or cand.get("ocr_text") or ""
            c_tokens = self._tokenize(text)
            overlap = len(q_tokens & c_tokens) / max(len(q_tokens), 1)
            code_hits = sum(1 for code in q_codes if code in text.upper())
            orig_score = float(cand.get("score", 0.0) or 0.0)
            final_score = overlap * 0.6 + (0.35 * min(code_hits, 2)) + (orig_score * 0.05)
            scored.append((final_score, cand))

        scored.sort(key=lambda x: x[0], reverse=True)
        return [
            {**cand, "rerank_score": round(float(score), 6), "rank": rank}
            for rank, (score, cand) in enumerate(scored[:top_n], 1)
        ]


class OptimizedBgeReranker:
    """Experimental BGE-Reranker-v2-m3 with candidate pruning (max_candidates) and max_length=256."""

    def __init__(self, bge: BgeReranker, max_candidates: int = 6, max_length: int = 256) -> None:
        self._bge = bge
        self.max_candidates = max_candidates
        self.max_length = max_length
        self.model_name = f"{bge.model_name} (top{max_candidates}, len{max_length})"
        self.model_version = bge.model_version

    def rerank(
        self,
        query: str,
        candidates: list[dict[str, Any]],
        top_n: int = 5,
    ) -> list[dict[str, Any]]:
        if not candidates:
            return []
        pruned = candidates[: self.max_candidates]
        pairs = [(query, c.get("content") or c.get("ocr_text") or "") for c in pruned]

        ce = self._bge._model
        encoded = ce.tokenizer(
            pairs,
            padding=True,
            truncation=True,
            max_length=self.max_length,
            return_tensors="pt",
        )
        with torch.inference_mode():
            logits = ce.model(**encoded).logits.view(-1).float().cpu().tolist()

        scored = list(zip(logits, pruned, strict=False))
        scored.sort(key=lambda x: float(x[0]), reverse=True)
        return [
            {**cand, "rerank_score": round(float(score), 6), "rank": rank}
            for rank, (score, cand) in enumerate(scored[:top_n], 1)
        ]


def run_experiments() -> dict[str, Any]:
    raw_records = [
        json.loads(line)
        for line in Path("eval/gold_v2.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    val_records, filter_stats = filter_evaluable_scenarios(
        raw_records, granularity="page", allowed_splits={"val"}, exclude_unverified=True
    )
    user_groups = ["techniciens_stockage", "responsables"]

    store = PgVectorStore()
    text_emb = get_text_embedder()
    vis_emb = get_visual_embedder()
    bge_base = BgeReranker(model_name="BAAI/bge-reranker-v2-m3")

    experiments: list[dict[str, Any]] = [
        {
            "name": "exp1_rrf_lexical_boost",
            "searcher": HybridRrfSearcher(store=store, text_embedder=text_emb, visual_embedder=vis_emb, reranker=None),
            "weights": {"dense": 0.6, "lexical": 1.4, "visual": 0.5},
            "top_pages": 10,
            "rerank_top_n": 10,
        },
        {
            "name": "exp2_fast_code_reranker",
            "searcher": HybridRrfSearcher(
                store=store,
                text_embedder=text_emb,
                visual_embedder=vis_emb,
                reranker=FastCodeAwareReranker(),
                allow_reranker_override=True,
            ),
            "weights": {"dense": 0.6, "lexical": 1.4, "visual": 0.5},
            "top_pages": 10,
            "rerank_top_n": 10,
        },
        {
            "name": "exp3_bge_top6_len256",
            "searcher": HybridRrfSearcher(
                store=store,
                text_embedder=text_emb,
                visual_embedder=vis_emb,
                reranker=OptimizedBgeReranker(bge_base, max_candidates=6, max_length=256),
                allow_reranker_override=True,
            ),
            "weights": {"dense": 1.0, "lexical": 0.8, "visual": 0.6},
            "top_pages": 5,
            "rerank_top_n": 5,
        },
    ]

    summary: dict[str, Any] = {}
    aggregations: dict[str, Any] = {}
    detailed_rows: list[dict[str, Any]] = []

    for exp in experiments:
        name = exp["name"]
        searcher: HybridRrfSearcher = exp["searcher"]
        rows_exp: list[dict[str, Any]] = []
        top1_ok = 0
        t_cfg0 = time.perf_counter()

        for rec in val_records:
            qid = rec["question_id"]
            q = rec["question"]
            expected = set(rec["relevant_pages"])

            t0 = time.perf_counter()
            res = searcher.search(
                text_query=q,
                user_groups=user_groups,
                visual_query=q,
                search_mode="hybrid",
                top_dense=8,
                top_lexical=8,
                top_images=6,
                top_pages=exp["top_pages"],
                weights=exp["weights"],
                rerank_top_n=exp["rerank_top_n"],
            )
            lat_ms = (time.perf_counter() - t0) * 1000.0
            retrieved = [p["page"] for p in res["ranked_pages"]]

            qm = evaluate_single_query_metrics(retrieved, expected, latency_ms=lat_ms)
            is_top1 = bool(retrieved and retrieved[0] in expected)
            if is_top1:
                top1_ok += 1

            row = {
                "config": name,
                "qid": qid,
                "split": rec["split"],
                "question_type": rec["question_type"],
                "modality": rec["modality"],
                "top1_match": is_top1,
                **qm,
                "retrieved_top5": str(retrieved[:5]),
                "expected": str(sorted(expected)),
            }
            rows_exp.append(row)
            detailed_rows.append(row)

        dur_s = round(time.perf_counter() - t_cfg0, 2)
        agg = aggregate_metrics(rows_exp)
        aggregations[name] = agg
        g = agg["global"]
        summary[name] = {
            "Count": g["count"],
            "Top-1": float(top1_ok),
            "Top-1_rate": round(top1_ok / len(val_records), 4),
            "Recall@5": g["recall@5"],
            "Precision@5": g["precision@5"],
            "nDCG@5": g["ndcg@5"],
            "MRR@10": g["mrr@10"],
            "LatencyMean_ms": g["mean_ms"],
            "LatencyMedian_ms": g["median_ms"],
            "LatencyP95_ms": g["p95_ms"],
            "Duration_s": dur_s,
        }
        print(f"[{name}] Top-1: {top1_ok}/{len(val_records)} ({summary[name]['Top-1_rate']*100:.1f}%) | nDCG@5={g['ndcg@5']:.4f} | MRR@10={g['mrr@10']:.4f} | Mean={g['mean_ms']:.1f}ms | Dur={dur_s}s", flush=True)

    run_id = generate_run_id("phase5_reranker_exp")
    metadata = {
        "run_id": run_id,
        "status": "completed",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "dataset": "eval/gold_v2.jsonl",
        "split": "val",
        "filter_stats": filter_stats,
        "experiments": [e["name"] for e in experiments],
    }
    payload = {"metadata": metadata, "summary": summary, "aggregations": aggregations, "details": detailed_rows}
    run_dir = export_run_artifacts(Path("eval/results/runs"), run_id, metadata, payload, detailed_rows)
    print(f"Saved Phase 5 experiment artifacts to {run_dir}")
    return payload


if __name__ == "__main__":
    run_experiments()
