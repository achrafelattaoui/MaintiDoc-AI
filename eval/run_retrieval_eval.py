"""Retrieval evaluation runner comparing 4 retrieval configurations on a gold dataset.

Configurations evaluated:
1. dense_only: BGE-M3 vector search alone.
2. hybrid: BGE-M3 + PostgreSQL FTS (tsvector) + CLIP visual search with RRF fusion.
3. hybrid_reranked: Hybrid search + BGE-Reranker-v2-m3 cross-encoder.
4. legacy: Legacy prototype retriever (NumPy cosinus + LlamaIndex docstore).

Metrics computed:
- Recall@5
- nDCG@5
- MRR@10

Enforces strict rules:
- Refuses execution if annotations in gold.jsonl are missing.
- Disallows silent mock fallback for cross-encoder in evaluation mode.
- Explicitly reports model names and small corpus limitations.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.rag.embeddings import get_text_embedder, get_visual_embedder
from app.rag.reranker import BgeReranker, RerankerProtocol
from app.rag.search import HybridRrfSearcher
from app.rag.store import PgVectorStore
from eval.metrics import (
    aggregate_metrics,
    compute_mrr_at_k,
    compute_ndcg_at_k,
    compute_recall_at_k,
    evaluate_single_query_metrics,
    export_run_artifacts,
    filter_evaluable_scenarios,
    generate_run_id,
)
from scripts.compare_with_legacy import LegacyRetriever

__all__ = [
    "compute_mrr_at_k",
    "compute_ndcg_at_k",
    "compute_recall_at_k",
    "load_and_validate_gold",
    "run_evaluation",
]


# ---------------------------------------------------------------------------
# Gold dataset loader & validator
# ---------------------------------------------------------------------------


def load_and_validate_gold(gold_path: Path) -> list[dict[str, Any]]:
    """Load gold dataset and verify that annotations are present.

    Raises:
        ValueError: If any question lacks expected annotations.
    """
    if not gold_path.is_file():
        raise FileNotFoundError(f"Gold reference file not found: {gold_path}")

    records: list[dict[str, Any]] = []
    with open(gold_path, encoding="utf-8") as f:
        for line_num, line in enumerate(f, 1):
            line_str = line.strip()
            if not line_str:
                continue
            try:
                rec = json.loads(line_str)
                records.append(rec)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"Invalid JSON at line {line_num} in '{gold_path}': {exc}"
                ) from exc

    if not records:
        raise ValueError(f"Gold reference file is empty: {gold_path}")

    # Check for empty expected_pages / relevant_pages annotations
    missing: list[str] = []
    for rec in records:
        qid = rec.get("question_id") or rec.get("qid", "UNKNOWN")
        pages = rec.get("relevant_pages") if "relevant_pages" in rec else rec.get("expected_pages", [])
        behavior = rec.get("expected_behavior", "answered")
        if behavior == "answered" and len(pages or []) == 0:
            missing.append(qid)

    if missing:
        msg = (
            f"Execution halted: {len(missing)}/{len(records)} questions in '{gold_path}' "
            f"have empty expected_pages annotations (missing: {', '.join(missing)}).\n"
            "MaintiDoc policy: Page-level evaluation requires annotated expected_pages. "
            "Never invent expected answers."
        )
        raise ValueError(msg)

    return records


# ---------------------------------------------------------------------------
# Evaluator runner across 4 configurations
# ---------------------------------------------------------------------------


def evaluate_query(
    searcher: HybridRrfSearcher,
    legacy: LegacyRetriever | None,
    config_name: str,
    query: str,
    visual_query: str,
    user_groups: list[str],
    eval_granularity: str = "page",
    image_path: str | None = None,
) -> list[Any]:
    """Execute retrieval for a single query under a given configuration."""
    if config_name == "legacy":
        assert legacy is not None
        text_emb = searcher.text_embedder
        vis_emb = searcher.visual_embedder
        q_vec = text_emb.embed_text(query)
        v_vec = vis_emb.embed_query(visual_query)
        res = legacy.search(
            question=query,
            visual_query=visual_query,
            query_vec=q_vec,
            visual_vec=v_vec,
            top_text=8,
            top_images=6,
            top_pages=10,
        )
        if eval_granularity == "page":
            return [p["page"] for p in res["ranked_pages"]]
        # element granularity
        return [h["element_id"] for h in res["text_hits"] + res["visual_hits"]]

    if config_name == "dense_only":
        res = searcher.search(
            text_query=query,
            user_groups=user_groups,
            visual_query=None,
            search_mode="dense_only",
            top_dense=10,
            top_pages=10,
        )
    elif config_name == "lexical_only":
        res = searcher.search(
            text_query=query,
            user_groups=user_groups,
            visual_query=None,
            search_mode="lexical_only",
            top_lexical=10,
            top_pages=10,
        )
    elif config_name == "visual_only":
        if image_path and Path(image_path).is_file():
            v_vec = searcher.visual_embedder.embed_image(image_path)
        else:
            v_query = visual_query or query
            v_vec = searcher.visual_embedder.embed_query(v_query)
        vis_hits = searcher.store.search_image_items(
            query_vector=v_vec,
            user_groups=user_groups,
            top_k=10,
        )
        if eval_granularity == "page":
            return list(dict.fromkeys(h["page"] for h in vis_hits))
        return [h["element_id"] for h in vis_hits]
    elif config_name == "hybrid":
        res = searcher.search(
            text_query=query,
            user_groups=user_groups,
            visual_query=visual_query or query,
            search_mode="hybrid",
            top_dense=8,
            top_lexical=8,
            top_images=6,
            top_pages=10,
        )
    elif config_name == "hybrid_reranked":
        res = searcher.search(
            text_query=query,
            user_groups=user_groups,
            visual_query=visual_query or query,
            search_mode="hybrid",
            top_dense=8,
            top_lexical=8,
            top_images=6,
            top_pages=10,
            rerank_top_n=10,
        )
    else:
        raise ValueError(f"Unknown retrieval configuration: {config_name}")

    if eval_granularity == "page":
        return [p["page"] for p in res["ranked_pages"]]

    return [e["element_id"] for e in res["evidence"]]


def run_evaluation(
    gold_path: Path,
    legacy_dir: Path,
    output_dir: Path,
    user_groups: list[str],
    use_mock_reranker: bool = False,
    granularity: str = "page",
    configs: list[str] | None = None,
    allowed_splits: set[str] | None = None,
) -> dict[str, Any]:
    """Execute evaluation benchmark across configured retrieval strategies."""
    raw_records = load_and_validate_gold(gold_path)
    metric_granularity = "chunk" if granularity in ("chunk", "element") else "page"
    gold_records, filter_stats = filter_evaluable_scenarios(
        raw_records,
        granularity=metric_granularity,
        allowed_splits=allowed_splits,
        exclude_unverified=True,
    )
    total_queries = len(gold_records)

    store = PgVectorStore()
    text_emb = get_text_embedder()
    vis_emb = get_visual_embedder()

    # Determine reranker instance
    reranker: RerankerProtocol
    if use_mock_reranker:
        from app.rag.reranker import MockReranker

        reranker = MockReranker()
    else:
        # Strict BGE load: raises RuntimeError on failure
        reranker = BgeReranker(model_name="BAAI/bge-reranker-v2-m3")

    reranker_meta = {
        "model_name": reranker.model_name,
        "model_version": reranker.model_version,
    }

    searcher_base = HybridRrfSearcher(
        store=store,
        text_embedder=text_emb,
        visual_embedder=vis_emb,
        reranker=None,
    )
    searcher_reranked = HybridRrfSearcher(
        store=store,
        text_embedder=text_emb,
        visual_embedder=vis_emb,
        reranker=reranker,
        allow_reranker_override=True,
    )

    configs = configs or ["dense_only", "hybrid", "hybrid_reranked", "legacy"]
    legacy = LegacyRetriever(legacy_dir=legacy_dir) if "legacy" in configs else None
    summary_results: dict[str, dict[str, Any]] = {}
    aggregations_by_config: dict[str, dict[str, Any]] = {}
    detailed_rows: list[dict[str, Any]] = []

    for cfg in configs:
        active_searcher = searcher_reranked if cfg == "hybrid_reranked" else searcher_base

        query_rows_for_cfg: list[dict[str, Any]] = []
        top1_matches = 0
        t_start_cfg = time.perf_counter()

        for rec in gold_records:
            qid = rec.get("question_id") or rec.get("qid", "UNKNOWN")
            query = rec["question"]
            visual_query = rec.get("visual_query", "")

            if metric_granularity == "page":
                expected = set(
                    rec.get("relevant_pages") if "relevant_pages" in rec else rec.get("expected_pages", [])
                )
            else:
                expected = set(rec.get("relevant_chunk_ids") or rec.get("expected_elements", []))

            t_q0 = time.perf_counter()
            retrieved = evaluate_query(
                searcher=active_searcher,
                legacy=legacy,
                config_name=cfg,
                query=query,
                visual_query=visual_query,
                user_groups=user_groups,
                eval_granularity=granularity,
                image_path=rec.get("image_path"),
            )
            latency_ms = (time.perf_counter() - t_q0) * 1000.0

            q_metrics = evaluate_single_query_metrics(
                retrieved=retrieved,
                expected=expected,
                latency_ms=latency_ms,
            )

            is_top1 = bool(retrieved and retrieved[0] in expected)
            if is_top1:
                top1_matches += 1

            row = {
                "config": cfg,
                "qid": qid,
                "split": rec.get("split", "default"),
                "question_type": rec.get("question_type", "unknown"),
                "modality": rec.get("modality", "text"),
                "top1_match": is_top1,
                **q_metrics,
                "retrieved_top5": str(retrieved[:5]),
                "expected": str(sorted(expected)),
            }
            detailed_rows.append(row)
            query_rows_for_cfg.append(row)

        duration_cfg = time.perf_counter() - t_start_cfg
        agg = aggregate_metrics(query_rows_for_cfg)
        aggregations_by_config[cfg] = agg
        g = agg["global"]

        summary_results[cfg] = {
            "Count": g["count"],
            "Top-1": float(top1_matches),
            "Top-1_rate": round(top1_matches / total_queries, 4) if total_queries else 0.0,
            "Recall@5": g["recall@5"],
            "Recall@10": g["recall@10"],
            "Precision@5": g["precision@5"],
            "HitRate@5": g["hit_rate@5"],
            "nDCG@5": g["ndcg@5"],
            "MRR@10": g["mrr@10"],
            "EmptyRate": g["empty_rate"],
            "LatencyMean_ms": g["mean_ms"],
            "LatencyP95_ms": g["p95_ms"],
            "Duration_s": round(duration_cfg, 2),
        }

    # Export immutable run directory under eval/results/runs/<run_id>/
    run_id = generate_run_id("retrieval")
    run_metadata = {
        "run_id": run_id,
        "status": "completed",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "dataset_path": str(gold_path),
        "allowed_splits": sorted(allowed_splits) if allowed_splits else ["all"],
        "filter_stats": filter_stats,
        "granularity": metric_granularity,
        "configs": configs,
        "search_params": {
            "top_dense": 8,
            "top_lexical": 8,
            "top_images": 6,
            "top_pages": 10,
            "rerank_top_n": 10,
        },
        "rrf_params": {"k": 60, "weights": {"dense": 1.0, "lexical": 0.8, "visual": 0.6}},
        "models": {
            "text_embedder": text_emb.model_name,
            "text_embedder_version": text_emb.model_version,
            "visual_embedder": vis_emb.model_name,
            "visual_embedder_version": vis_emb.model_version,
        },
        "reranker": reranker_meta,
    }
    report_payload = {
        "metadata": {
            **run_metadata,
            "total_queries": total_queries,
            "corpus_documents": 1,
            "corpus_chunks": 18,
            "corpus_images": 5,
            "notice": (
                "Corpus restreint (1 manuel SAN, 18 chunks textes, 5 figures techniques). "
                "Les métriques sont indicatives et destinées à comparer "
                "les configurations à iso-périmètre."
            ),
        },
        "summary": summary_results,
        "aggregations": aggregations_by_config,
        "details": detailed_rows,
    }

    run_dir = export_run_artifacts(
        runs_root=output_dir / "runs",
        run_id=run_id,
        metadata=run_metadata,
        summary_payload=report_payload,
        detailed_rows=detailed_rows,
    )

    # Also keep latest pointer files in output_dir for compatibility
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = run_dir / "metrics.csv"
    json_path = run_dir / "metrics.json"

    # Optional MLflow logging
    try:
        import mlflow

        if mlflow.active_run():
            for cfg, metrics in summary_results.items():
                for m_name, val in metrics.items():
                    mlflow.log_metric(f"{cfg}_{m_name.lower().replace('@', '_')}", val)
            mlflow.log_param("reranker_model", reranker_meta["model_name"])
            mlflow.log_artifact(str(csv_path))
    except Exception:
        pass

    # Print summary table
    print("=" * 90)
    print("        MaintiDoc : Rapport d'Évaluation de Recherche d'Information")
    print("=" * 90)
    print(f"Jeu de référence  : {gold_path} ({total_queries} questions)")
    print(
        f"Reranker utilisé  : {reranker_meta['model_name']} (rev: {reranker_meta['model_version']})"
    )
    print("Granularité       : Évaluation au niveau PAGE (1 doc test, métriques indicatives)")
    print("[MÉTHODE D'EXÉCUTION LEGACY]")
    print("  - Index texte   : Cosine similarity NumPy sur vecteurs LlamaIndex (docstore)")
    print("  - Index visuel  : Cosine similarity NumPy sur CLIP 5 figures (clip_schemas.npz)")
    print("  - Fusion        : RRF standard k=60 au niveau page")
    print("-" * 90)
    header = (
        f"{'Configuration':<18} | {'Top-1':<14} | {'Recall@5':<10} | "
        f"{'nDCG@5':<10} | {'MRR@10':<10} | {'Durée (s)':<10}"
    )
    print(header)
    print("-" * 90)
    for cfg, metrics in summary_results.items():
        top1_str = f"{int(metrics['Top-1'])}/{total_queries} ({metrics['Top-1_rate']*100:.1f}%)"
        dur_str = f"{metrics['Duration_s']:.2f}"
        row = (
            f"{cfg:<18} | {top1_str:<14} | {metrics['Recall@5']:<10.4f} | "
            f"{metrics['nDCG@5']:<10.4f} | {metrics['MRR@10']:<10.4f} | {dur_str:<10}"
        )
        print(row)
    print("=" * 90)

    # Print detailed comparison per query for hybrid_reranked and legacy
    print("\nDÉTAIL PAR QUESTION : Pages renvoyées vs attendues (Top-5)")
    print("-" * 90)
    for cfg in configs:
        print(f"\n--- Configuration : {cfg.upper()} ---")
        rows_for_cfg = [r for r in detailed_rows if r["config"] == cfg]
        for r in rows_for_cfg:
            sym = "OK" if r["top1_match"] else "MISS"
            print(
                f"[{r['qid']}] Top-1: {sym:<4} | Attendu: {r['expected']:<12} | "
                f"Renvoyé: {r['retrieved_top5']:<24} | R@5={r['recall@5']:.2f} | "
                f"nDCG@5={r['ndcg@5']:.2f} | MRR={r['mrr@10']:.2f}"
            )
    print("=" * 90)
    print(
        "Avertissement méthodologique :\n"
        "  1 seul document de test (SAN-MAN-001, 9 pages, 18 chunks textuels, 5 schémas).\n"
        "  Les métriques ci-dessus sont indicatives (comportement relatif à iso-périmètre).\n"
        f"  Résultats complets sauvegardés dans : {csv_path} et {json_path}"
    )
    print("=" * 90)

    return report_payload


def main() -> None:
    """CLI entry point for retrieval evaluation."""
    parser = argparse.ArgumentParser(
        description="Run MaintiDoc retrieval evaluation benchmark."
    )
    parser.add_argument(
        "--gold",
        type=Path,
        default=Path("eval/gold.jsonl"),
        help="Path to annotated gold.jsonl",
    )
    parser.add_argument(
        "--legacy-dir",
        type=Path,
        default=Path("legacy"),
        help="Path to legacy files directory",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=Path("eval/results"),
        help="Directory to save eval CSV and JSON results",
    )
    parser.add_argument(
        "--groups",
        default="techniciens_stockage,responsables",
        help="Comma-separated authorized groups",
    )
    parser.add_argument(
        "--mock-reranker",
        action="store_true",
        help="Use deterministic mock reranker (for automated tests only)",
    )
    parser.add_argument(
        "--granularity",
        choices=["page", "element", "chunk"],
        default="page",
        help="Evaluation entity granularity",
    )
    parser.add_argument(
        "--configs",
        default="dense_only,hybrid,hybrid_reranked,legacy",
        help="Comma-separated retrieval configs to evaluate",
    )
    parser.add_argument(
        "--splits",
        default="",
        help="Optional comma-separated dataset splits (e.g. val or train,val)",
    )

    args = parser.parse_args()
    user_groups = [g.strip() for g in args.groups.split(",") if g.strip()]
    cfg_list = [c.strip() for c in args.configs.split(",") if c.strip()]
    split_set = {s.strip() for s in args.splits.split(",") if s.strip()} or None

    try:
        run_evaluation(
            gold_path=args.gold,
            legacy_dir=args.legacy_dir,
            output_dir=args.out_dir,
            user_groups=user_groups,
            use_mock_reranker=args.mock_reranker,
            granularity=args.granularity,
            configs=cfg_list,
            allowed_splits=split_set,
        )
    except ValueError as exc:
        print(f"\n[REFUS D'ÉVALUATION] {exc}", file=sys.stderr)
        sys.exit(2)
    except Exception as exc:
        print(f"\n[ERREUR FATALE] {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
