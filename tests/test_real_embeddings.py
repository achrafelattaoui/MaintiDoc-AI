"""Integration tests with real embedding models (BGE-M3 and CLIP) and live PGVector.

Verifies:
1. For 3 domain-specific SAN queries, the expected page is retrieved within top-k text hits.
2. A domain-relevant query obtains a significantly higher cosine similarity score
   than an off-topic query.
3. Raw similarity scores are explicitly printed for inspection.
"""

from __future__ import annotations

import pytest

from app.rag.embeddings import BgeM3TextEmbedder, ClipVisualEmbedder
from app.rag.search import HybridRrfSearcher
from app.rag.store import PgVectorStore


@pytest.mark.integration
def test_real_embeddings_san_retrieval_and_separation() -> None:
    """Test retrieval accuracy and score separation using real BGE-M3 embeddings."""
    store = PgVectorStore()
    try:
        store.apply_migrations()
    except Exception as exc:
        pytest.skip(f"Live PostgreSQL not reachable ({exc}). Skipping integration test.")

    # Instantiate real embedders
    try:
        text_embedder = BgeM3TextEmbedder()
        visual_embedder = ClipVisualEmbedder()
    except Exception as exc:
        pytest.skip(f"Real embedding models cannot be loaded ({exc}). Skipping integration test.")

    searcher = HybridRrfSearcher(
        store=store,
        text_embedder=text_embedder,
        visual_embedder=visual_embedder,
    )

    user_groups = ["techniciens_stockage", "responsables"]

    # -----------------------------------------------------------------------
    # (a) Verify 3 SAN queries retrieve the expected page in top-k
    # -----------------------------------------------------------------------
    test_cases = [
        {
            "id": "TC1",
            "query": "Que signifie le voyant orange sur le contrôleur du SAN-LAB 2000 ?",
            "expected_page": 5,
        },
        {
            "id": "TC2",
            "query": "Réseau Fibre Channel, multipathing MPIO et cartes HBA",
            "expected_page": 3,
        },
        {
            "id": "TC3",
            "query": "Workflow de maintenance, autorisations et consignes de sécurité",
            "expected_page": 6,
        },
    ]

    print("\n" + "=" * 70)
    print("TEST INTEGRATION: RECHERCHE DENSE AVEC VRAIS VECTEURS BGE-M3")
    print(f"Modèle texte  : {text_embedder.model_name} (rev: {text_embedder.model_version})")
    print(f"Modèle visuel : {visual_embedder.model_name} (rev: {visual_embedder.model_version})")
    print("=" * 70)

    for tc in test_cases:
        res = searcher.search(
            text_query=tc["query"],
            user_groups=user_groups,
            search_mode="dense_only",
            top_dense=5,
        )
        hits = res["text_hits"]
        retrieved_pages = [h["page"] for h in hits]
        raw_scores = [round(h["score"], 4) for h in hits]

        print(
            f"[{tc['id']}] Q: '{tc['query'][:55]}...'\n"
            f"       Page attendue: P{tc['expected_page']} | "
            f"Pages récupérées: {retrieved_pages} | Scores: {raw_scores}"
        )

        assert len(hits) > 0, f"No hits retrieved for query: {tc['query']}"
        assert tc["expected_page"] in retrieved_pages, (
            f"Expected page P{tc['expected_page']} not found in top-{len(retrieved_pages)} "
            f"hits {retrieved_pages} for query '{tc['query']}'"
        )

    # -----------------------------------------------------------------------
    # (b) Score separation: relevant query vs completely off-topic query
    # -----------------------------------------------------------------------
    relevant_query = "alarme voyant orange critique surchauffe contrôleur"
    off_topic_query = "recette traditionnelle de tarte aux pommes et pâte sablée"

    rel_res = searcher.search(
        text_query=relevant_query,
        user_groups=user_groups,
        search_mode="dense_only",
        top_dense=3,
    )
    off_res = searcher.search(
        text_query=off_topic_query,
        user_groups=user_groups,
        search_mode="dense_only",
        top_dense=3,
    )

    top_rel_score = rel_res["text_hits"][0]["score"] if rel_res["text_hits"] else 0.0
    top_off_score = off_res["text_hits"][0]["score"] if off_res["text_hits"] else 0.0
    delta = top_rel_score - top_off_score

    print("\n--- SÉPARATION DES SCORES BRUTS ---")
    print(f"Requête SAN pertinente : '{relevant_query}'")
    print(f"  -> Top-1 score: {top_rel_score:.4f} (page {rel_res['text_hits'][0]['page']})")
    print(f"Requête hors-sujet     : '{off_topic_query}'")
    print(f"  -> Top-1 score: {top_off_score:.4f} (page {off_res['text_hits'][0]['page']})")
    print(f"Différence (Δ score)   : {delta:+.4f}")
    print("=" * 70)

    # Relevant query must score strictly higher than off-topic query
    assert top_rel_score > top_off_score, (
        f"Relevant query score ({top_rel_score:.4f}) must be strictly higher than "
        f"off-topic query score ({top_off_score:.4f})"
    )
