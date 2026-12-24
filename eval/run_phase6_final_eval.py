"""Phase 6: Final independent evaluation on split=test (frozen parameters).

Evaluates:
- Phase A: Test manifest & frozen configuration
- Phase B: Retrieval across all frozen strategies (dense_only, lexical_only, visual_only,
           hybrid, exp2_fast_code_reranker, exp3_bge_top6_len256, hybrid_reranked)
- Phases C-G: Real agent (Qwen2.5:3b / Qwen2.5-VL:3b) generation, citations,
              multimodal, abstention/clarification, and cold vs warm latency profiling
- Phases H-I: Immutable exports under eval/results/runs/<run_id>/ + SVG/HTML charts
"""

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
from app.rag.reranker import BgeReranker
from app.rag.search import HybridRrfSearcher
from app.rag.store import PgVectorStore
from eval.experiment_reranker import FastCodeAwareReranker, OptimizedBgeReranker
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
    """Thin wrapper capturing retrieved evidence from agent.run() without altering behavior."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.last_evidence: list[dict[str, Any]] = []

    def search(self, *args: Any, **kwargs: Any) -> dict[str, Any]:
        res = super().search(*args, **kwargs)
        self.last_evidence = list(res.get("evidence", []))
        return res


def run_phase6() -> Path:
    t_total_start = time.perf_counter()
    settings = get_settings()
    user_groups = ["techniciens_stockage", "responsables"]

    # ------------------------------------------------------------------
    # Phase A: Load gold_v2.jsonl, build test_manifest.json, freeze config
    # ------------------------------------------------------------------
    gold_path = Path("eval/gold_v2.jsonl")
    raw_records = [
        json.loads(line)
        for line in gold_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    all_test = [r for r in raw_records if r.get("split") == "test"]
    verified_test = [r for r in all_test if r.get("annotation_status", "verified") == "verified"]
    review_test = [r for r in all_test if r.get("annotation_status") != "verified"]

    retrieval_page_records, ret_filter_stats = filter_evaluable_scenarios(
        raw_records, granularity="page", allowed_splits={"test"}, exclude_unverified=True
    )
    _, chunk_filter_stats = filter_evaluable_scenarios(
        raw_records, granularity="chunk", allowed_splits={"test"}, exclude_unverified=True
    )

    test_manifest = {
        "dataset_path": str(gold_path),
        "split": "test",
        "total_test_scenarios": len(all_test),
        "verified_test_count": len(verified_test),
        "verified_test_ids": [r["question_id"] for r in verified_test],
        "needs_human_review_count": len(review_test),
        "needs_human_review_ids": [r["question_id"] for r in review_test],
        "retrieval_page_evaluable_count": len(retrieval_page_records),
        "retrieval_page_evaluable_ids": [r["question_id"] for r in retrieval_page_records],
        "retrieval_chunk_evaluable_count": chunk_filter_stats["evaluable_count"],
        "multimodal_verified_ids": [
            r["question_id"] for r in verified_test if r["modality"] in ("image", "text_image")
        ],
        "unanswerable_verified_ids": [
            r["question_id"] for r in verified_test if r["expected_behavior"] == "abstained"
        ],
        "clarification_verified_ids": [
            r["question_id"] for r in verified_test if r["expected_behavior"] == "needs_clarification"
        ],
    }

    frozen_config = {
        "postgres_port": os.getenv("POSTGRES_PORT", str(settings.POSTGRES_PORT)),
        "text_embedder": "BAAI/bge-m3",
        "visual_embedder": "openai/clip-vit-base-patch32",
        "reranker": "BAAI/bge-reranker-v2-m3",
        "llm_text_model": settings.TEXT_MODEL,
        "llm_vision_model": settings.VISION_MODEL,
        "prompt_version": "answer_v1:1.0.0",
        "rrf_k": 60,
        "rrf_weights_prod": {"dense": 1.0, "lexical": 0.8, "visual": 0.6},
        "rrf_weights_exp_lexical_boost": {"dense": 0.6, "lexical": 1.4, "visual": 0.5},
        "production_rerank_enabled": settings.RERANK_ENABLED,
    }

    run_id = generate_run_id("phase6_final_test")
    run_dir = Path("eval/results/runs") / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "test_manifest.json").write_text(
        json.dumps(test_manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    # Load shared models once
    t_load0 = time.perf_counter()
    store = PgVectorStore()
    text_emb = get_text_embedder()
    vis_emb = get_visual_embedder()
    bge_reranker = BgeReranker(model_name="BAAI/bge-reranker-v2-m3")
    model_load_seconds = round(time.perf_counter() - t_load0, 3)

    # ------------------------------------------------------------------
    # Phase B: Final Retrieval Evaluation (page-level on n=17 verified)
    # ------------------------------------------------------------------
    searcher_base = HybridRrfSearcher(
        store=store, text_embedder=text_emb, visual_embedder=vis_emb, reranker=None
    )
    searcher_fast_code = HybridRrfSearcher(
        store=store,
        text_embedder=text_emb,
        visual_embedder=vis_emb,
        reranker=FastCodeAwareReranker(),
        allow_reranker_override=True,
    )
    searcher_bge_opt = HybridRrfSearcher(
        store=store,
        text_embedder=text_emb,
        visual_embedder=vis_emb,
        reranker=OptimizedBgeReranker(bge_reranker, max_candidates=6, max_length=256),
        allow_reranker_override=True,
    )
    searcher_bge_full = HybridRrfSearcher(
        store=store,
        text_embedder=text_emb,
        visual_embedder=vis_emb,
        reranker=bge_reranker,
        allow_reranker_override=True,
    )

    retrieval_strategies: list[dict[str, Any]] = [
        {"name": "dense_only", "mode": "dense_only", "searcher": searcher_base, "weights": None, "top_pages": 10, "rerank_top_n": 10},
        {"name": "lexical_only", "mode": "lexical_only", "searcher": searcher_base, "weights": None, "top_pages": 10, "rerank_top_n": 10},
        {"name": "visual_only", "mode": "visual_only", "searcher": searcher_base, "weights": None, "top_pages": 10, "rerank_top_n": 10},
        {"name": "hybrid", "mode": "hybrid", "searcher": searcher_base, "weights": {"dense": 1.0, "lexical": 0.8, "visual": 0.6}, "top_pages": 10, "rerank_top_n": 10},
        {"name": "exp2_fast_code_reranker", "mode": "hybrid", "searcher": searcher_fast_code, "weights": {"dense": 0.6, "lexical": 1.4, "visual": 0.5}, "top_pages": 10, "rerank_top_n": 10},
        {"name": "exp3_bge_top6_len256", "mode": "hybrid", "searcher": searcher_bge_opt, "weights": {"dense": 1.0, "lexical": 0.8, "visual": 0.6}, "top_pages": 5, "rerank_top_n": 5},
        {"name": "hybrid_reranked", "mode": "hybrid", "searcher": searcher_bge_full, "weights": {"dense": 1.0, "lexical": 0.8, "visual": 0.6}, "top_pages": 10, "rerank_top_n": 10},
    ]

    ret_summary: dict[str, Any] = {}
    ret_aggregations: dict[str, Any] = {}
    ret_details: list[dict[str, Any]] = []

    for strat in retrieval_strategies:
        sname = strat["name"]
        s_obj: HybridRrfSearcher = strat["searcher"]
        rows_s: list[dict[str, Any]] = []
        top1_ok = 0
        t_cfg0 = time.perf_counter()

        for rec in retrieval_page_records:
            qid = rec["question_id"]
            q = rec["question"]
            expected = set(rec["relevant_pages"])
            t0 = time.perf_counter()
            if strat["mode"] in ("dense_only", "lexical_only", "visual_only"):
                retrieved = evaluate_query(
                    searcher=s_obj,
                    legacy=None,
                    config_name=strat["mode"],
                    query=q,
                    visual_query=q,
                    user_groups=user_groups,
                    eval_granularity="page",
                    image_path=rec.get("image_path"),
                )
            else:
                res = s_obj.search(
                    text_query=q,
                    user_groups=user_groups,
                    visual_query=q,
                    search_mode="hybrid",
                    top_dense=8,
                    top_lexical=8,
                    top_images=6,
                    top_pages=strat["top_pages"],
                    weights=strat["weights"],
                    rerank_top_n=strat["rerank_top_n"],
                )
                retrieved = [p["page"] for p in res["ranked_pages"]]
            lat_ms = (time.perf_counter() - t0) * 1000.0

            qm = evaluate_single_query_metrics(retrieved, expected, latency_ms=lat_ms)
            is_top1 = bool(retrieved and retrieved[0] in expected)
            if is_top1:
                top1_ok += 1
            row = {
                "config": sname,
                "qid": qid,
                "split": "test",
                "question_type": rec["question_type"],
                "modality": rec["modality"],
                "top1_match": is_top1,
                **qm,
                "retrieved_top5": retrieved[:5],
                "expected": sorted(expected),
            }
            rows_s.append(row)
            ret_details.append(row)

        dur_s = round(time.perf_counter() - t_cfg0, 2)
        agg = aggregate_metrics(rows_s)
        ret_aggregations[sname] = agg
        g = agg["global"]
        ret_summary[sname] = {
            "Count": g["count"],
            "Top-1": float(top1_ok),
            "Top-1_rate": round(top1_ok / len(retrieval_page_records), 4),
            "Recall@5": g["recall@5"],
            "Recall@10": g["recall@10"],
            "Precision@5": g["precision@5"],
            "HitRate@5": g["hit_rate@5"],
            "nDCG@5": g["ndcg@5"],
            "MRR@10": g["mrr@10"],
            "EmptyRate": g["empty_rate"],
            "LatencyMean_ms": g["mean_ms"],
            "LatencyMedian_ms": g["median_ms"],
            "LatencyP95_ms": g["p95_ms"],
            "LatencyP99_ms": g["p99_ms"],
            "Duration_s": dur_s,
        }
        print(f"[Retrieval:{sname}] Top-1={top1_ok}/{len(retrieval_page_records)} | nDCG@5={g['ndcg@5']:.4f} | MRR@10={g['mrr@10']:.4f} | Mean={g['mean_ms']:.1f}ms", flush=True)

    retrieval_payload = {
        "granularity": "page",
        "chunk_level_status": "not_evaluated (0 verified scenarios with relevant_chunk_ids)",
        "filter_stats": ret_filter_stats,
        "summary": ret_summary,
        "aggregations": ret_aggregations,
        "details": ret_details,
    }
    (run_dir / "retrieval_metrics.json").write_text(
        json.dumps(retrieval_payload, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    # ------------------------------------------------------------------
    # Phases C, D, E, F, G: Full Agent Evaluation (Qwen2.5:3b & Qwen2.5-VL:3b)
    # ------------------------------------------------------------------
    spy_searcher = SpySearcher(
        store=store, text_embedder=text_emb, visual_embedder=vis_emb, reranker=None
    )
    llm_text = OllamaClient(
        base_url=settings.OLLAMA_BASE_URL,
        model_name=settings.TEXT_MODEL,
        timeout_seconds=settings.OLLAMA_TIMEOUT_SECONDS,
    )
    llm_vision = OllamaClient(
        base_url=settings.OLLAMA_BASE_URL,
        model_name=settings.VISION_MODEL,
        timeout_seconds=settings.OLLAMA_TIMEOUT_SECONDS,
    )
    agent_text = MaintiDocAgent(llm=llm_text, searcher=spy_searcher, history_tool=MockHistoryTool())
    agent_vision = MaintiDocAgent(llm=llm_vision, searcher=spy_searcher, history_tool=MockHistoryTool())

    def _eval_agent_list(recs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        results: list[dict[str, Any]] = []
        for idx, rec in enumerate(recs):
            qid = rec["question_id"]
            q = rec["question"]
            mod = rec["modality"]
            img_path = rec.get("image_path")
            active_agent = agent_vision if mod in ("image", "text_image") else agent_text
            spy_searcher.last_evidence = []

            t0 = time.perf_counter()
            out = active_agent.run(
                question=q,
                user_groups=user_groups,
                user_id="phase6_eval",
                image_path=img_path,
            )
            total_ms = (time.perf_counter() - t0) * 1000.0

            ret_ms = out.metadata.node_latencies.get("retrieve", 0.0) * 1000.0
            gen_ms = out.metadata.node_latencies.get("build_answer", 0.0) * 1000.0
            vlm_ms = out.metadata.node_latencies.get("analyze_request", 0.0) * 1000.0

            citations_dicts = [c.model_dump() for c in out.citations]
            ev_texts = [e.get("content", "") for e in spy_searcher.last_evidence]

            faith = compute_faithfulness_and_hallucination(
                question=q,
                answer=out.answer,
                evidence_texts=ev_texts,
                expected_behavior=rec["expected_behavior"],
                observed_behavior=out.status,
            )
            cit_eval = evaluate_citations_detailed(
                citations=citations_dicts,
                answer_text=out.answer,
                retrieved_evidence=spy_searcher.last_evidence,
                expected_pages=rec["relevant_pages"],
                user_groups=user_groups,
            )
            f1 = compute_token_f1(out.answer, rec["expected_answer"])
            em = compute_exact_match(out.answer, rec["expected_answer"])
            rel = compute_answer_relevance(q, out.answer)

            # CLIP visual hit check for multimodal
            clip_pages = []
            if mod in ("image", "text_image") and img_path:
                v_vec = vis_emb.embed_image(img_path)
                v_hits = store.search_image_items(v_vec, user_groups=user_groups, top_k=5)
                clip_pages = list(dict.fromkeys(h["page"] for h in v_hits))

            results.append({
                "question_id": qid,
                "annotation_status": rec["annotation_status"],
                "question_type": rec["question_type"],
                "modality": mod,
                "question": q,
                "expected_answer": rec["expected_answer"],
                "generated_answer": out.answer,
                "expected_behavior": rec["expected_behavior"],
                "observed_behavior": out.status,
                "behavior_match": rec["expected_behavior"] == out.status,
                "expected_pages": rec["relevant_pages"],
                "retrieved_pages": sorted({e.get("page") for e in spy_searcher.last_evidence if e.get("page")}),
                "cited_pages": sorted({c.page for c in out.citations}),
                "citations": citations_dicts,
                "clip_top5_pages": clip_pages,
                "visual_observations": out.visual_observations,
                "uncertainties": out.uncertainties,
                "llm_calls": out.metadata.llm_calls,
                "model_used": out.metadata.llm_model,
                "exact_match": em,
                "token_f1": f1,
                "answer_relevance": rel,
                **faith,
                **cit_eval,
                "latency_total_ms": round(total_ms, 2),
                "latency_retrieval_ms": round(ret_ms, 2),
                "latency_generation_ms": round(gen_ms, 2),
                "latency_vlm_ms": round(vlm_ms, 2),
                "is_cold_call": idx == 0,
            })
            print(f"[Agent:{qid}] mod={mod} exp={rec['expected_behavior']} obs={out.status} F1={f1:.2f} cit_prec={cit_eval['citation_precision']:.2f} time={total_ms:.0f}ms", flush=True)
        return results

    verified_agent_rows = _eval_agent_list(verified_test)
    review_agent_rows = _eval_agent_list(review_test)

    # Aggregate Generation Metrics (on verified_agent_rows)
    answered_expected = [r for r in verified_agent_rows if r["expected_behavior"] == "answered"]
    behavior_mat = compute_behavior_matrix(verified_agent_rows)

    generation_metrics = {
        "count": len(verified_agent_rows),
        "answered_expected_count": len(answered_expected),
        "mean_exact_match": round(sum(r["exact_match"] for r in answered_expected) / max(len(answered_expected), 1), 4),
        "mean_token_f1": round(sum(r["token_f1"] for r in answered_expected) / max(len(answered_expected), 1), 4),
        "mean_answer_relevance": round(sum(r["answer_relevance"] for r in answered_expected) / max(len(answered_expected), 1), 4),
        "mean_faithfulness": round(sum(r["faithfulness_score"] for r in verified_agent_rows) / max(len(verified_agent_rows), 1), 4),
        "hallucination_rate": round(sum(1 for r in verified_agent_rows if r["hallucination_detected"]) / max(len(verified_agent_rows), 1), 4),
        "behavior_match_rate": round(sum(1 for r in verified_agent_rows if r["behavior_match"]) / max(len(verified_agent_rows), 1), 4),
        **behavior_mat,
        "needs_human_review_separate": review_agent_rows,
    }

    citation_metrics = {
        "count_with_expected_pages": len([r for r in verified_agent_rows if r["expected_pages"]]),
        "citation_coverage": round(
            sum(1 for r in answered_expected if r["has_citation"]) / max(len(answered_expected), 1), 4
        ),
        "mean_validity_rate": round(
            sum(r["citation_validity_rate"] for r in answered_expected) / max(len(answered_expected), 1), 4
        ),
        "mean_precision": round(
            sum(r["citation_precision"] for r in answered_expected) / max(len(answered_expected), 1), 4
        ),
        "mean_recall": round(
            sum(r["citation_recall"] for r in answered_expected) / max(len(answered_expected), 1), 4
        ),
        "mean_support_rate": round(
            sum(r["citation_support_rate"] for r in answered_expected) / max(len(answered_expected), 1), 4
        ),
    }

    by_mod: dict[str, Any] = {}
    for mod in ("text", "image", "text_image"):
        sub = [r for r in verified_agent_rows if r["modality"] == mod]
        if sub:
            by_mod[mod] = {
                "count": len(sub),
                "mean_token_f1": round(sum(r["token_f1"] for r in sub) / len(sub), 4),
                "mean_faithfulness": round(sum(r["faithfulness_score"] for r in sub) / len(sub), 4),
                "mean_citation_precision": round(sum(r["citation_precision"] for r in sub) / len(sub), 4),
                "behavior_match_rate": round(sum(1 for r in sub if r["behavior_match"]) / len(sub), 4),
                "clip_top1_rate": round(
                    sum(1 for r in sub if r["clip_top5_pages"] and r["clip_top5_pages"][0] in r["expected_pages"]) / len(sub), 4
                ) if mod in ("image", "text_image") else None,
            }
    multimodal_metrics = {
        "by_modality": by_mod,
        "statistical_notice": "Effectifs image (n=2) et text_image (n=1) insuffisants pour une inférence statistique significative.",
    }

    proc = psutil.Process()
    latency_metrics = {
        "model_load_seconds": model_load_seconds,
        "cold_first_query_ms": verified_agent_rows[0]["latency_total_ms"] if verified_agent_rows else 0.0,
        "warm_queries_total_ms": compute_latency_stats([r["latency_total_ms"] for r in verified_agent_rows[1:]]),
        "total_ms": compute_latency_stats([r["latency_total_ms"] for r in verified_agent_rows]),
        "retrieval_ms": compute_latency_stats([r["latency_retrieval_ms"] for r in verified_agent_rows]),
        "generation_ms": compute_latency_stats([r["latency_generation_ms"] for r in verified_agent_rows]),
        "system_resources": {
            "cpu_physical_cores": psutil.cpu_count(logical=False),
            "process_rss_mb": round(proc.memory_info().rss / (1024 * 1024), 1),
            "platform": platform.platform(),
        },
    }

    run_metadata = {
        "run_id": run_id,
        "status": "completed",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "total_duration_seconds": round(time.perf_counter() - t_total_start, 2),
        "frozen_config": frozen_config,
        "test_manifest_summary": test_manifest,
    }

    (run_dir / "generation_metrics.json").write_text(json.dumps(generation_metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    (run_dir / "citation_metrics.json").write_text(json.dumps(citation_metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    (run_dir / "multimodal_metrics.json").write_text(json.dumps(multimodal_metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    (run_dir / "latency_metrics.json").write_text(json.dumps(latency_metrics, indent=2, ensure_ascii=False), encoding="utf-8")
    (run_dir / "per_query_results.json").write_text(
        json.dumps({"verified": verified_agent_rows, "needs_human_review": review_agent_rows}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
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

    print(f"\nPhase 6 final evaluation completed! Artifacts saved to: {run_dir}", flush=True)
    return run_dir


if __name__ == "__main__":
    run_phase6()
