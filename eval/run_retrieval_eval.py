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
import csv
import json
import math
import sys
from pathlib import Path
from typing import Any

from app.rag.embeddings import get_text_embedder, get_visual_embedder
from app.rag.reranker import BgeReranker, RerankerProtocol
from app.rag.search import HybridRrfSearcher
from app.rag.store import PgVectorStore
from scripts.compare_with_legacy import LegacyRetriever

# ---------------------------------------------------------------------------
# Metric computation functions (pure, analytical)
# ---------------------------------------------------------------------------


def compute_recall_at_k(retrieved: list[Any], expected: set[Any], k: int = 5) -> float:
    """Compute Recall@K = |retrieved[:k] & expected| / |expected|."""
    if not expected:
        return 0.0
    top_k = set(retrieved[:k])
    hits = len(top_k & expected)
    return hits / len(expected)


def compute_mrr_at_k(retrieved: list[Any], expected: set[Any], k: int = 10) -> float:
    """Compute MRR@K = 1 / first_relevant_rank (or 0.0 if not in top K)."""
    if not expected:
        return 0.0
    for rank, item in enumerate(retrieved[:k], 1):
        if item in expected:
            return 1.0 / rank
    return 0.0


def compute_ndcg_at_k(retrieved: list[Any], expected: set[Any], k: int = 5) -> float:
    """Compute normalized Discounted Cumulative Gain (nDCG@K) with binary relevance."""
    if not expected:
        return 0.0

    dcg = 0.0
    for idx, item in enumerate(retrieved[:k]):
        if item in expected:
            dcg += 1.0 / math.log2(idx + 2)

    # Ideal DCG: all possible relevant items ranked first
    ideal_hits = min(k, len(expected))
    idcg = sum(1.0 / math.log2(idx + 2) for idx in range(ideal_hits))

    if idcg <= 0.0:
        return 0.0
    return dcg / idcg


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

    # Check for empty annotations
    missing: list[str] = []
    for rec in records:
        qid = rec.get("qid", "UNKNOWN")
        pages = rec.get("expected_pages") or []
        elems = rec.get("expected_elements") or []
        if len(pages) == 0 and len(elems) == 0:
            missing.append(qid)

    if missing:
        msg = (
            f"Execution halted: {len(missing)}/{len(records)} questions in '{gold_path}' "
            f"have empty annotations (missing: {', '.join(missing)}).\n"
            "MaintiDoc policy: Evaluation requires human-annotated gold reference data. "
            "Never invent expected answers."
        )
        raise ValueError(msg)

    return records


# ---------------------------------------------------------------------------
# Evaluator runner across 4 configurations
# ---------------------------------------------------------------------------


def evaluate_query(
    searcher: HybridRrfSearcher,
    legacy: LegacyRetriever,
    config_name: str,
    query: str,
    visual_query: str,
    user_groups: list[str],
    eval_granularity: str = "page",
) -> list[Any]:
    """Execute retrieval for a single query under a given configuration."""
    if config_name == "legacy":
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
    elif config_name == "hybrid":
        res = searcher.search(
            text_query=query,
            user_groups=user_groups,
            visual_query=visual_query,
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
            visual_query=visual_query,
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
) -> dict[str, Any]:
    """Execute evaluation benchmark across the 4 retrieval configurations."""
    gold_records = load_and_validate_gold(gold_path)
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
    )

    legacy = LegacyRetriever(legacy_dir=legacy_dir)

    configs = ["dense_only", "hybrid", "hybrid_reranked", "legacy"]
    summary_results: dict[str, dict[str, float]] = {}
    detailed_rows: list[dict[str, Any]] = []

    for cfg in configs:
        active_searcher = searcher_reranked if cfg == "hybrid_reranked" else searcher_base

        recalls_5 = []
        ndcgs_5 = []
        mrrs_10 = []

        for rec in gold_records:
            qid = rec["qid"]
            query = rec["question"]
            visual_query = rec.get("visual_query", "")

            if granularity == "page":
                expected = set(rec.get("expected_pages", []))
            else:
                expected = set(rec.get("expected_elements", []))

            retrieved = evaluate_query(
                searcher=active_searcher,
                legacy=legacy,
                config_name=cfg,
                query=query,
                visual_query=visual_query,
                user_groups=user_groups,
                eval_granularity=granularity,
            )

            r5 = compute_recall_at_k(retrieved, expected, k=5)
            n5 = compute_ndcg_at_k(retrieved, expected, k=5)
            m10 = compute_mrr_at_k(retrieved, expected, k=10)

            recalls_5.append(r5)
            ndcgs_5.append(n5)
            mrrs_10.append(m10)

            detailed_rows.append(
                {
                    "config": cfg,
                    "qid": qid,
                    "recall@5": round(r5, 4),
                    "ndcg@5": round(n5, 4),
                    "mrr@10": round(m10, 4),
                    "retrieved_top5": str(retrieved[:5]),
                    "expected": str(sorted(expected)),
                }
            )

        mean_r5 = sum(recalls_5) / total_queries if total_queries else 0.0
        mean_n5 = sum(ndcgs_5) / total_queries if total_queries else 0.0
        mean_m10 = sum(mrrs_10) / total_queries if total_queries else 0.0

        summary_results[cfg] = {
            "Recall@5": round(mean_r5, 4),
            "nDCG@5": round(mean_n5, 4),
            "MRR@10": round(mean_m10, 4),
        }

    # Export outputs
    output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = output_dir / "retrieval_benchmark.csv"
    json_path = output_dir / "retrieval_benchmark.json"

    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=[
                "config",
                "qid",
                "recall@5",
                "ndcg@5",
                "mrr@10",
                "retrieved_top5",
                "expected",
            ],
        )
        writer.writeheader()
        writer.writerows(detailed_rows)

    report_payload = {
        "metadata": {
            "total_queries": total_queries,
            "corpus_documents": 1,
            "corpus_chunks": 18,
            "corpus_images": 5,
            "granularity": granularity,
            "reranker": reranker_meta,
            "notice": (
                "Corpus restreint (1 manuel SAN, 18 chunks textes, 5 figures techniques). "
                "Les métriques sont indicatives et destinées à comparer "
                "les configurations à iso-périmètre."
            ),
        },
        "summary": summary_results,
        "details": detailed_rows,
    }

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(report_payload, f, indent=2, ensure_ascii=False)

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
    print("=" * 80)
    print("        MaintiDoc : Rapport d'Évaluation de Recherche d'Information")
    print("=" * 80)
    print(f"Jeu de référence  : {gold_path} ({total_queries} questions)")
    print(
        f"Reranker utilisé  : {reranker_meta['model_name']} ({reranker_meta['model_version']})"
    )
    print("Granularité       : " + ("Pages" if granularity == "page" else "Éléments"))
    print("-" * 80)
    header = f"{'Configuration':<20} | {'Recall@5':<12} | {'nDCG@5':<12} | {'MRR@10':<12}"
    print(header)
    print("-" * 80)
    for cfg, metrics in summary_results.items():
        row = (
            f"{cfg:<20} | {metrics['Recall@5']:<12.4f} | "
            f"{metrics['nDCG@5']:<12.4f} | {metrics['MRR@10']:<12.4f}"
        )
        print(row)
    print("=" * 80)
    print(
        "Avertissement méthodologique :\n"
        "  Le corpus actuel est restreint (1 manuel SAN, 18 chunks textuels, 5 schémas).\n"
        "  Les métriques ci-dessus sont indicatives et reflètent la concordance relative.\n"
        f"  Résultats complets sauvegardés dans : {csv_path} et {json_path}"
    )
    print("=" * 80)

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
        choices=["page", "element"],
        default="page",
        help="Evaluation entity granularity",
    )

    args = parser.parse_args()
    user_groups = [g.strip() for g in args.groups.split(",") if g.strip()]

    try:
        run_evaluation(
            gold_path=args.gold,
            legacy_dir=args.legacy_dir,
            output_dir=args.out_dir,
            user_groups=user_groups,
            use_mock_reranker=args.mock_reranker,
            granularity=args.granularity,
        )
    except ValueError as exc:
        print(f"\n[REFUS D'ÉVALUATION] {exc}", file=sys.stderr)
        sys.exit(2)
    except Exception as exc:
        print(f"\n[ERREUR FATALE] {type(exc).__name__}: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
