"""Phase 7.6: Stabilization validation run on split=val (never touching split=test)."""

from __future__ import annotations

import json
import os
import platform
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psutil

from app.agent.graph import MaintiDocAgent
from app.agent.llm import OllamaClient
from app.agent.tools import MockHistoryTool
from app.core.config import get_settings
from app.rag.embeddings import get_text_embedder, get_visual_embedder
from app.rag.search import HybridRrfSearcher
from app.rag.store import PgVectorStore
from eval.experiment_reranker import FastCodeAwareReranker
from eval.generation_metrics import (
    compute_answer_relevance,
    compute_behavior_matrix,
    compute_exact_match,
    compute_faithfulness_and_hallucination,
    compute_token_f1,
    evaluate_citations_detailed,
)
from eval.metrics import (
    aggregate_metrics,
    compute_latency_stats,
    evaluate_single_query_metrics,
    filter_evaluable_scenarios,
    generate_run_id,
)
from eval.run_retrieval_eval import evaluate_query
from eval.visualize_phase6 import generate_visualizations_and_html


class SpySearcher(HybridRrfSearcher):
    """Captures retrieved evidence during agent.run() without altering behavior."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.last_evidence: list[dict[str, Any]] = []

    def search(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        res = super().search(*args, **kwargs)
        self.last_evidence = list(res.get("evidence", []))
        return res


def run_phase7_validation() -> Path:
    t_total0 = time.perf_counter()
    settings = get_settings()
    user_groups = ["techniciens_stockage", "responsables"]

    raw_records = [
        json.loads(line)
        for line in Path("eval/gold_v2.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    val_all = [r for r in raw_records if r.get("split") == "val" and r.get("annotation_status", "verified") == "verified"]
    ret_val_records, ret_filter_stats = filter_evaluable_scenarios(
        raw_records, granularity="page", allowed_splits={"val"}, exclude_unverified=True
    )

    run_id = generate_run_id("phase7_validation")
    run_dir = Path("eval/results/runs") / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    store = PgVectorStore()
    text_emb = get_text_embedder()
    vis_emb = get_visual_embedder()

    # 1. Retrieval check on split=val (n=21)
    searcher_base = HybridRrfSearcher(store=store, text_embedder=text_emb, visual_embedder=vis_emb, reranker=None)
    searcher_fast = HybridRrfSearcher(
        store=store,
        text_embedder=text_emb,
        visual_embedder=vis_emb,
        reranker=FastCodeAwareReranker(),
        allow_reranker_override=True,
    )

    ret_configs = [
        {"name": "lexical_only", "mode": "lexical_only", "searcher": searcher_base, "weights": None},
        {"name": "hybrid", "mode": "hybrid", "searcher": searcher_base, "weights": {"dense": 1.0, "lexical": 0.8, "visual": 0.6}},
        {"name": "exp2_fast_code_reranker", "mode": "hybrid", "searcher": searcher_fast, "weights": {"dense": 0.6, "lexical": 1.4, "visual": 0.5}},
    ]
    ret_summary: dict[str, Any] = {}
    ret_details: list[dict[str, Any]] = []
    for cfg in ret_configs:
        rows_c = []
        top1_ok = 0
        for rec in ret_val_records:
            q = rec["question"]
            exp = set(rec["relevant_pages"])
            t0 = time.perf_counter()
            if cfg["mode"] == "lexical_only":
                retrieved = evaluate_query(cfg["searcher"], None, "lexical_only", q, q, user_groups, "page")
            else:
                res = cfg["searcher"].search(
                    text_query=q, user_groups=user_groups, visual_query=q,
                    search_mode="hybrid", top_dense=8, top_lexical=8, top_images=6, top_pages=10, weights=cfg["weights"],
                )
                retrieved = [p["page"] for p in res["ranked_pages"]]
            lat = (time.perf_counter() - t0) * 1000.0
            qm = evaluate_single_query_metrics(retrieved, exp, latency_ms=lat)
            is_top1 = bool(retrieved and retrieved[0] in exp)
            if is_top1:
                top1_ok += 1
            row = {"config": cfg["name"], "qid": rec["question_id"], "split": "val", "question_type": rec["question_type"], "modality": rec["modality"], "top1_match": is_top1, **qm}
            rows_c.append(row)
            ret_details.append(row)
        g = aggregate_metrics(rows_c)["global"]
        ret_summary[cfg["name"]] = {
            "Count": g["count"],
            "Top-1": float(top1_ok),
            "Top-1_rate": round(top1_ok / len(ret_val_records), 4),
            "Recall@5": g["recall@5"],
            "nDCG@5": g["ndcg@5"],
            "MRR@10": g["mrr@10"],
            "LatencyMean_ms": g["mean_ms"],
        }
        print(f"[Val-Retrieval:{cfg['name']}] Top-1={top1_ok}/{len(ret_val_records)} nDCG@5={g['ndcg@5']:.4f} MRR@10={g['mrr@10']:.4f} Mean={g['mean_ms']:.1f}ms", flush=True)

    # 2. Full Agent evaluation on split=val (n=23 verified)
    spy = SpySearcher(store=store, text_embedder=text_emb, visual_embedder=vis_emb, reranker=None)
    llm_text = OllamaClient(base_url=settings.OLLAMA_BASE_URL, model_name=settings.TEXT_MODEL, timeout_seconds=settings.OLLAMA_TIMEOUT_SECONDS)
    llm_vision = OllamaClient(base_url=settings.OLLAMA_BASE_URL, model_name=settings.VISION_MODEL, timeout_seconds=settings.OLLAMA_TIMEOUT_SECONDS)
    agent_text = MaintiDocAgent(llm=llm_text, searcher=spy, history_tool=MockHistoryTool())
    agent_vision = MaintiDocAgent(llm=llm_vision, searcher=spy, history_tool=MockHistoryTool())

    agent_rows: list[dict[str, Any]] = []
    timeouts = 0
    for idx, rec in enumerate(val_all):
        qid = rec["question_id"]
        q = rec["question"]
        mod = rec["modality"]
        img_path = rec.get("image_path")
        active = agent_vision if mod in ("image", "text_image") else agent_text
        spy.last_evidence = []

        t0 = time.perf_counter()
        out = active.run(question=q, user_groups=user_groups, user_id="phase7_val", image_path=img_path)
        total_ms = (time.perf_counter() - t0) * 1000.0
        if "timeout" in out.answer.lower() or "délai maximal" in out.answer.lower():
            timeouts += 1

        cits = [c.model_dump() for c in out.citations]
        ev_texts = [e.get("content", "") for e in spy.last_evidence]
        faith = compute_faithfulness_and_hallucination(q, out.answer, ev_texts, rec["expected_behavior"], out.status)
        cit_eval = evaluate_citations_detailed(cits, out.answer, spy.last_evidence, rec["relevant_pages"], user_groups)
        f1 = compute_token_f1(out.answer, rec["expected_answer"])
        em = compute_exact_match(out.answer, rec["expected_answer"])
        rel = compute_answer_relevance(q, out.answer)

        clip_pages = []
        if mod in ("image", "text_image") and img_path:
            v_hits = store.search_image_items(vis_emb.embed_image(img_path), user_groups=user_groups, top_k=5)
            clip_pages = list(dict.fromkeys(h["page"] for h in v_hits))

        agent_rows.append({
            "question_id": qid,
            "question_type": rec["question_type"],
            "modality": mod,
            "question": q,
            "expected_answer": rec["expected_answer"],
            "generated_answer": out.answer,
            "expected_behavior": rec["expected_behavior"],
            "observed_behavior": out.status,
            "behavior_match": rec["expected_behavior"] == out.status,
            "expected_pages": rec["relevant_pages"],
            "cited_pages": sorted({c.page for c in out.citations}),
            "clip_top5_pages": clip_pages,
            "llm_calls": out.metadata.llm_calls,
            "exact_match": em,
            "token_f1": f1,
            "answer_relevance": rel,
            **faith,
            **cit_eval,
            "latency_total_ms": round(total_ms, 2),
            "latency_retrieval_ms": round(out.metadata.node_latencies.get("retrieve", 0.0) * 1000.0, 2),
            "latency_generation_ms": round(out.metadata.node_latencies.get("build_answer", 0.0) * 1000.0, 2),
            "is_cold_call": idx == 0,
        })
        print(f"[Val-Agent:{qid}] mod={mod} exp={rec['expected_behavior']} obs={out.status} F1={f1:.2f} cit_prec={cit_eval['citation_precision']:.2f} time={total_ms:.0f}ms", flush=True)

    answered_exp = [r for r in agent_rows if r["expected_behavior"] == "answered"]
    behavior_mat = compute_behavior_matrix(agent_rows)

    generation_metrics = {
        "count": len(agent_rows),
        "answered_expected_count": len(answered_exp),
        "mean_token_f1": round(sum(r["token_f1"] for r in answered_exp) / max(len(answered_exp), 1), 4),
        "mean_answer_relevance": round(sum(r["answer_relevance"] for r in answered_exp) / max(len(answered_exp), 1), 4),
        "mean_faithfulness": round(sum(r["faithfulness_score"] for r in agent_rows) / max(len(agent_rows), 1), 4),
        "hallucination_rate": round(sum(1 for r in agent_rows if r["hallucination_detected"]) / max(len(agent_rows), 1), 4),
        "behavior_match_rate": round(sum(1 for r in agent_rows if r["behavior_match"]) / max(len(agent_rows), 1), 4),
        "timeouts": timeouts,
        **behavior_mat,
    }
    citation_metrics = {
        "citation_coverage": round(sum(1 for r in answered_exp if r["has_citation"]) / max(len(answered_exp), 1), 4),
        "mean_validity_rate": round(sum(r["citation_validity_rate"] for r in answered_exp) / max(len(answered_exp), 1), 4),
        "mean_precision": round(sum(r["citation_precision"] for r in answered_exp) / max(len(answered_exp), 1), 4),
        "mean_recall": round(sum(r["citation_recall"] for r in answered_exp) / max(len(answered_exp), 1), 4),
    }

    by_mod: dict[str, Any] = {}
    for mod in ("text", "image", "text_image"):
        sub = [r for r in agent_rows if r["modality"] == mod]
        if sub:
            by_mod[mod] = {
                "count": len(sub),
                "mean_token_f1": round(sum(r["token_f1"] for r in sub) / len(sub), 4),
                "behavior_match_rate": round(sum(1 for r in sub if r["behavior_match"]) / len(sub), 4),
                "clip_top1_rate": round(sum(1 for r in sub if r["clip_top5_pages"] and r["clip_top5_pages"][0] in r["expected_pages"]) / len(sub), 4) if mod in ("image", "text_image") else None,
            }
    multimodal_metrics = {"by_modality": by_mod}

    latency_metrics = {
        "total_ms": compute_latency_stats([r["latency_total_ms"] for r in agent_rows]),
        "retrieval_ms": compute_latency_stats([r["latency_retrieval_ms"] for r in agent_rows]),
        "generation_ms": compute_latency_stats([r["latency_generation_ms"] for r in agent_rows]),
        "timeouts": timeouts,
        "process_rss_mb": round(psutil.Process().memory_info().rss / (1024 * 1024), 1),
        "platform": platform.platform(),
    }

    run_metadata = {
        "run_id": run_id,
        "status": "completed",
        "split": "val",
        "postgres_port": os.getenv("POSTGRES_PORT", str(settings.POSTGRES_PORT)),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "total_duration_seconds": round(time.perf_counter() - t_total0, 2),
        "filter_stats": ret_filter_stats,
    }

    (run_dir / "retrieval_metrics.json").write_text(json.dumps({"summary": ret_summary, "details": ret_details}, indent=2, ensure_ascii=False), encoding="utf-8")
    (run_dir / "generation_metrics.json").write_text(json.dumps(generation_metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    (run_dir / "citation_metrics.json").write_text(json.dumps(citation_metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    (run_dir / "multimodal_metrics.json").write_text(json.dumps(multimodal_metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    (run_dir / "latency_metrics.json").write_text(json.dumps(latency_metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    (run_dir / "per_query_results.json").write_text(json.dumps(agent_rows, indent=2, ensure_ascii=False), encoding="utf-8")
    (run_dir / "run_metadata.json").write_text(json.dumps(run_metadata, indent=2, ensure_ascii=False), encoding="utf-8")

    generate_visualizations_and_html(
        run_dir=run_dir,
        retrieval_summary=ret_summary,
        generation_metrics=generation_metrics,
        citation_metrics=citation_metrics,
        multimodal_metrics=multimodal_metrics,
        latency_metrics=latency_metrics,
        behavior_matrix=behavior_mat,
    )
    print(f"Phase 7 validation run completed! Saved to {run_dir}", flush=True)
    return run_dir


if __name__ == "__main__":
    run_phase7_validation()
