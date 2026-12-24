"""Phase 5 - Phase A: Detailed audit and latency profiler for BgeReranker on split=val."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import torch

from app.rag.embeddings import get_text_embedder, get_visual_embedder
from app.rag.reranker import BgeReranker
from app.rag.search import HybridRrfSearcher
from app.rag.store import PgVectorStore
from eval.metrics import filter_evaluable_scenarios


def run_reranker_audit(sample_limit: int = 5) -> dict[str, Any]:
    raw_records = [
        json.loads(line)
        for line in Path("eval/gold_v2.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    val_records, _ = filter_evaluable_scenarios(raw_records, granularity="page", allowed_splits={"val"})
    user_groups = ["techniciens_stockage", "responsables"]

    store = PgVectorStore()
    text_emb = get_text_embedder()
    vis_emb = get_visual_embedder()
    searcher = HybridRrfSearcher(
        store=store,
        text_embedder=text_emb,
        visual_embedder=vis_emb,
        reranker=None,
    )

    # 1. Measure candidate counts & character lengths across ALL 21 val queries
    candidate_counts: list[int] = []
    char_lengths: list[int] = []
    retrieval_times_ms: list[float] = []
    per_query_candidates: list[tuple[str, list[dict[str, Any]]]] = []

    for rec in val_records:
        q = rec["question"]
        t0 = time.perf_counter()
        res = searcher.search(
            text_query=q,
            user_groups=user_groups,
            visual_query=q,
            search_mode="hybrid",
            top_dense=8,
            top_lexical=8,
            top_images=6,
            top_pages=10,
        )
        t_ret = (time.perf_counter() - t0) * 1000.0
        retrieval_times_ms.append(t_ret)
        cands = res["evidence"]
        candidate_counts.append(len(cands))
        for c in cands:
            txt = c.get("content") or c.get("ocr_text") or ""
            char_lengths.append(len(txt))
        per_query_candidates.append((q, cands))

    # 2. Load BgeReranker and profile tokenization, inference, post-processing on sample_limit queries
    reranker = BgeReranker(model_name="BAAI/bge-reranker-v2-m3")
    ce = reranker._model
    tokenizer = ce.tokenizer
    model = ce.model
    model.eval()

    token_lengths: list[int] = []
    tok_times_ms: list[float] = []
    inf_times_ms: list[float] = []
    post_times_ms: list[float] = []

    for q, cands in per_query_candidates[:sample_limit]:
        pairs = [(q, c.get("content") or c.get("ocr_text") or "") for c in cands]

        t0 = time.perf_counter()
        encoded = tokenizer(
            pairs,
            padding=True,
            truncation=True,
            max_length=512,
            return_tensors="pt",
        )
        t_tok = (time.perf_counter() - t0) * 1000.0
        tok_times_ms.append(t_tok)

        # Measure real token lengths per pair (excluding padding)
        attn = encoded["attention_mask"]
        for row_mask in attn:
            token_lengths.append(int(row_mask.sum().item()))

        t1 = time.perf_counter()
        with torch.no_grad():
            logits = model(**encoded).logits.view(-1).float().cpu().tolist()
        t_inf = (time.perf_counter() - t1) * 1000.0
        inf_times_ms.append(t_inf)

        t2 = time.perf_counter()
        scored = list(zip(logits, cands, strict=False))
        scored.sort(key=lambda x: float(x[0]), reverse=True)
        _ = [
            {**cand, "rerank_score": round(float(score), 6), "rank": rank}
            for rank, (score, cand) in enumerate(scored[:10], 1)
        ]
        t_post = (time.perf_counter() - t2) * 1000.0
        post_times_ms.append(t_post)

    report = {
        "val_queries_count": len(val_records),
        "profiled_sample_count": sample_limit,
        "reranker_model": reranker.model_name,
        "reranker_max_length_param": 512,
        "candidates_per_query": {
            "min": min(candidate_counts),
            "mean": round(sum(candidate_counts) / len(candidate_counts), 2),
            "max": max(candidate_counts),
        },
        "candidate_char_length": {
            "min": min(char_lengths),
            "mean": round(sum(char_lengths) / len(char_lengths), 1),
            "max": max(char_lengths),
        },
        "pair_token_length": {
            "min": min(token_lengths),
            "mean": round(sum(token_lengths) / len(token_lengths), 1),
            "max": max(token_lengths),
            "truncated_at_512_count": sum(1 for t in token_lengths if t >= 512),
            "total_pairs_profiled": len(token_lengths),
        },
        "latency_breakdown_ms": {
            "retrieval_mean_ms": round(sum(retrieval_times_ms) / len(retrieval_times_ms), 2),
            "tokenization_mean_ms": round(sum(tok_times_ms) / len(tok_times_ms), 2),
            "cross_encoder_inference_mean_ms": round(sum(inf_times_ms) / len(inf_times_ms), 2),
            "post_processing_mean_ms": round(sum(post_times_ms) / len(post_times_ms), 4),
        },
    }
    out_path = Path("eval/results/reranker_audit_phase5.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return report


if __name__ == "__main__":
    run_reranker_audit(sample_limit=5)
