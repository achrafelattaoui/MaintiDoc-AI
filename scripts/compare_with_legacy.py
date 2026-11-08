#!/usr/bin/env python3
"""Comparison script evaluating retrieval outputs between legacy prototype and PGVector."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import numpy as np

from app.rag.embeddings import get_text_embedder, get_visual_embedder
from app.rag.reranker import get_reranker
from app.rag.search import HybridRrfSearcher, compute_rrf
from app.rag.store import PgVectorStore

REFERENCE_QUESTIONS = [
    {
        "id": "Q01",
        "question": "Que signifie le voyant orange sur le SAN-LAB 2000 ?",
        "visual_query": "storage SAN front control panel orange warning indicator status LEDs",
    },
    {
        "id": "Q02",
        "question": "Quelle est la procédure en cas de perte de chemin Fibre Channel ?",
        "visual_query": "Fibre Channel multipathing topology HBA switches controllers",
    },
    {
        "id": "Q03",
        "question": "Comment interpréter les alarmes et voyants du panneau avant ?",
        "visual_query": "SAN array front bezel LED layout power fan disk fault",
    },
    {
        "id": "Q04",
        "question": "Quelles sont les règles de zoning et LUN masking recommandées ?",
        "visual_query": "SAN architecture fabrics zoning LUN masking storage volume",
    },
    {
        "id": "Q05",
        "question": "Que faire lors d'une dégradation de groupe de disques ?",
        "visual_query": "disk drive slot layout carrier amber error LED",
    },
    {
        "id": "Q06",
        "question": "Comment vérifier l'état et la synchronisation des contrôleurs A et B ?",
        "visual_query": "rear controller modules A and B ethernet management ports",
    },
    {
        "id": "Q07",
        "question": "Quelle est la procédure de vérification des alimentations redondantes ?",
        "visual_query": "power supply unit PSU status LED rear panel AC connector",
    },
    {
        "id": "Q08",
        "question": "Quelles sont les spécifications des ports Fibre Channel et adresses WWPN ?",
        "visual_query": "Fibre channel port numbering optical transceiver SFP connector",
    },
    {
        "id": "Q09",
        "question": "Où trouver le schéma d'architecture logique multipathing MPIO ?",
        "visual_query": "FIG-02 multipathing topology diagram host to storage",
    },
    {
        "id": "Q10",
        "question": "Quelles sont les consignes de sécurité et exclusions en production ?",
        "visual_query": "warning notice safety instructions storage array maintenance",
    },
]


class LegacyRetriever:
    """Simulates the legacy prototype retrieval using precomputed local files."""

    def __init__(self, legacy_dir: Path) -> None:
        self.legacy_dir = legacy_dir
        self.texts: list[dict[str, Any]] = []
        self.tables: list[dict[str, Any]] = []
        self.images: list[dict[str, Any]] = []
        self.text_vectors: dict[str, list[float]] = {}
        self.image_matrix: np.ndarray | None = None
        self.image_meta: list[dict[str, Any]] = []

        self._load()

    def _load(self) -> None:
        t_path = self.legacy_dir / "texts.json"
        if t_path.is_file():
            self.texts = json.loads(t_path.read_text(encoding="utf-8"))

        tab_path = self.legacy_dir / "tables.json"
        if tab_path.is_file():
            self.tables = json.loads(tab_path.read_text(encoding="utf-8"))

        im_path = self.legacy_dir / "images.json"
        if im_path.is_file():
            self.images = json.loads(im_path.read_text(encoding="utf-8"))

        vs_path = self.legacy_dir / "indices" / "llamaindex_text" / "default__vector_store.json"
        docstore_path = self.legacy_dir / "indices" / "llamaindex_text" / "docstore.json"
        if vs_path.is_file() and docstore_path.is_file():
            vs_data = json.loads(vs_path.read_text(encoding="utf-8"))
            doc_data = json.loads(docstore_path.read_text(encoding="utf-8"))
            embs = vs_data.get("embedding_dict", {})
            docs = doc_data.get("docstore/data", {})
            for nid, vec in embs.items():
                node_obj = docs.get(nid, {}).get("__data__", {})
                elem_id = node_obj.get("metadata", {}).get("element_id")
                if elem_id:
                    self.text_vectors[elem_id] = vec

        npz_path = self.legacy_dir / "indices" / "clip_schemas.npz"
        meta_path = self.legacy_dir / "indices" / "clip_metadata.json"
        if npz_path.is_file() and meta_path.is_file():
            self.image_matrix = np.load(npz_path)["embeddings"]
            self.image_meta = json.loads(meta_path.read_text(encoding="utf-8"))

    def search(
        self,
        question: str,
        visual_query: str,
        query_vec: list[float],
        visual_vec: list[float],
        top_text: int = 8,
        top_images: int = 6,
        top_pages: int = 4,
    ) -> dict[str, Any]:
        """Perform legacy similarity search and RRF fusion."""
        # 1. Text similarity
        text_hits = []
        q = np.array(query_vec, dtype=np.float32)
        norm_q = np.linalg.norm(q) or 1.0
        q = q / norm_q

        all_text_records = [*self.texts, *self.tables]
        scored_texts = []
        for rec in all_text_records:
            eid = rec.get("element_id")
            if eid in self.text_vectors:
                vec = np.array(self.text_vectors[eid], dtype=np.float32)
                vec = vec / (np.linalg.norm(vec) or 1.0)
                sim = float(np.dot(vec, q))
                scored_texts.append((sim, rec))

        scored_texts.sort(key=lambda x: -x[0])
        for rank, (sim, rec) in enumerate(scored_texts[:top_text], 1):
            text_hits.append(
                {
                    "element_id": rec.get("element_id"),
                    "page": rec.get("page"),
                    "rank": rank,
                    "score": sim,
                }
            )

        # 2. Image similarity
        visual_hits = []
        if self.image_matrix is not None and len(self.image_matrix) > 0:
            vq = np.array(visual_vec, dtype=np.float32)
            vq = vq / (np.linalg.norm(vq) or 1.0)
            scores = self.image_matrix @ vq
            order = np.argsort(-scores)[:top_images]
            for rank, idx in enumerate(order, 1):
                rec = self.image_meta[int(idx)]
                visual_hits.append(
                    {
                        "element_id": rec.get("element_id"),
                        "page": rec.get("page"),
                        "rank": rank,
                        "score": float(scores[idx]),
                    }
                )

        ranked_pages = compute_rrf(text_hits, visual_hits, k=60)[:top_pages]
        return {
            "text_hits": text_hits,
            "visual_hits": visual_hits,
            "ranked_pages": ranked_pages,
        }


def run_comparison(
    legacy_dir: Path,
    user_groups: list[str],
    use_mock: bool = False,
) -> dict[str, Any]:
    """Execute reference queries on both legacy and PGVector backends and compare outputs."""
    legacy = LegacyRetriever(legacy_dir)
    store = PgVectorStore()

    text_emb = get_text_embedder(mock=use_mock)
    vis_emb = get_visual_embedder(mock=use_mock)
    reranker = get_reranker(force_mock=use_mock)

    searcher = HybridRrfSearcher(
        store=store,
        text_embedder=text_emb,
        visual_embedder=vis_emb,
        reranker=None,
    )

    report: list[dict[str, Any]] = []

    print("=" * 80)
    print("        MaintiDoc : Rapport de Comparaison Legacy vs PGVector")
    print("=" * 80)
    print(
        f"[MODELES REELS ACTIFS]\n"
        f"  - Dense Texte : {text_emb.model_name} (rev: {text_emb.model_version})\n"
        f"  - Visuel CLIP : {vis_emb.model_name} (rev: {vis_emb.model_version})\n"
        f"  - Reranker    : {reranker.model_name} (rev: {reranker.model_version})\n"
        f"[SOURCE LEGACY]\n"
        "  - Vecteurs texte  : LUS depuis "
        "'legacy/indices/llamaindex_text/"
        "default__vector_store.json'\n"
        "  - Vecteurs visuel : LUS depuis "
        f"'legacy/indices/clip_schemas.npz' "
        f"({len(legacy.image_meta)} figures)\n"
        f"[SOURCE PGVECTOR]\n"
        f"  - Base PostgreSQL 16 + pgvector (avec vérification de compatibilité des révisions)"
    )
    print("=" * 80)

    for item in REFERENCE_QUESTIONS:
        qid = item["id"]
        q_fr = item["question"]
        q_vis = item["visual_query"]

        q_vec = text_emb.embed_text(q_fr)
        v_vec = vis_emb.embed_query(q_vis)

        # Legacy search
        leg_res = legacy.search(
            question=q_fr,
            visual_query=q_vis,
            query_vec=q_vec,
            visual_vec=v_vec,
        )
        leg_pages = [p["page"] for p in leg_res["ranked_pages"]]
        leg_top1 = leg_pages[0] if leg_pages else None

        # PGVector search
        pg_res = searcher.search(
            text_query=q_fr,
            visual_query=q_vis,
            user_groups=user_groups,
            top_pages=4,
        )
        pg_pages = [p["page"] for p in pg_res["ranked_pages"]]
        pg_top1 = pg_pages[0] if pg_pages else None

        # Compute overlap
        set_leg = set(leg_pages)
        set_pg = set(pg_pages)
        jaccard = len(set_leg & set_pg) / len(set_leg | set_pg) if (set_leg | set_pg) else 1.0
        top1_match = (leg_top1 == pg_top1) if (leg_top1 and pg_top1) else False

        # Extract representative raw scores for display
        pg_top_text = pg_res["text_hits"][0] if pg_res["text_hits"] else {}
        pg_top_vis = pg_res["visual_hits"][0] if pg_res["visual_hits"] else {}
        raw_text_score = pg_top_text.get("score", 0.0)
        raw_vis_score = pg_top_vis.get("score", 0.0)

        discrepancies = []
        if not top1_match:
            discrepancies.append(f"Top-1 différent: Legacy=P{leg_top1} vs PGVector=P{pg_top1}")
        diff_pages = set_leg ^ set_pg
        if diff_pages:
            discrepancies.append(f"Écart pages retenues: {diff_pages}")

        report.append(
            {
                "qid": qid,
                "question": q_fr,
                "legacy_pages": leg_pages,
                "pgvector_pages": pg_pages,
                "top1_match": top1_match,
                "jaccard_overlap": round(jaccard, 3),
                "raw_text_score": round(raw_text_score, 4),
                "raw_vis_score": round(raw_vis_score, 4),
                "discrepancies": discrepancies,
            }
        )

        match_sym = "OK" if top1_match else "ECART"
        print(
            f"[{qid}] {match_sym} | "
            f"Top-1 (Leg: P{leg_top1} / PG: P{pg_top1}) | "
            f"Jaccard: {jaccard:.2f} | "
            f"Scores bruts: txt={raw_text_score:.4f}, "
            f"vis={raw_vis_score:.4f}"
        )
        print(f"     Q: {q_fr[:70]}...")
        if discrepancies:
            for d in discrepancies:
                print(f"     -> {d}")
        print("-" * 80)

    # Global summary
    total = len(report)
    top1_matches = sum(1 for r in report if r["top1_match"])
    mean_jaccard = sum(r["jaccard_overlap"] for r in report) / total if total else 0.0

    print("\n" + "=" * 80)
    print("BILAN DE CONFORMITÉ :")
    print(f"  - Concordance Top-1 : {top1_matches}/{total} ({top1_matches/total*100:.1f}%)")
    print(f"  - Recouvrement Jaccard moyen des pages : {mean_jaccard:.2f}")
    print("=" * 80)

    return {
        "summary": {
            "total_queries": total,
            "top1_concordance": top1_matches,
            "mean_jaccard": mean_jaccard,
        },
        "details": report,
    }


def main() -> None:
    """CLI entry point for running comparison against legacy prototype."""
    parser = argparse.ArgumentParser(description="Compare PGVector results with Legacy prototype.")
    parser.add_argument(
        "--legacy-dir", type=Path, default=Path("legacy"), help="Path to legacy files"
    )
    parser.add_argument(
        "--groups",
        default="techniciens_stockage,responsables",
        help="Access groups for user session",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Use mock embeddings (for testing only)",
    )
    args = parser.parse_args()

    user_groups = [g.strip() for g in args.groups.split(",") if g.strip()]
    try:
        run_comparison(legacy_dir=args.legacy_dir, user_groups=user_groups, use_mock=args.mock)
    except Exception as exc:
        print(f"[ERROR] Comparison failed: {type(exc).__name__}: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
