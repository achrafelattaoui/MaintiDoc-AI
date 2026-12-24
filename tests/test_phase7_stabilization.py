"""Non-regression and stabilization tests for Phase 7 (Axes 7.1 - 7.5)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from app.agent.graph import MaintiDocAgent
from app.agent.llm import FakeLLM
from app.agent.safety import detect_unanswerable_mismatch, evaluate_risk_gate
from app.agent.tools import MockHistoryTool
from app.rag.embeddings import MockTextEmbedder, MockVisualEmbedder
from app.rag.reranker import MockReranker
from app.rag.search import HybridRrfSearcher
from app.rag.store import PgVectorStore


def _make_agent(llm=None, hits: list[dict] | None = None, searcher_error: Exception | None = None) -> MaintiDocAgent:
    mock_store = MagicMock(spec=PgVectorStore)
    if searcher_error is not None:
        mock_store.search_text_chunks.side_effect = searcher_error
        mock_store.search_text_lexical.side_effect = searcher_error
    else:
        default_hits = hits if hits is not None else [
            {
                "id": 1,
                "document_id": "SAN-MAN-001",
                "version": "1.1",
                "page": 5,
                "element_id": "p05_table_01",
                "element_type": "table",
                "content": "AL-01 | Orange | Chemin FC degrade | Verifier DIAG-FC-01 et FIG-02.",
                "score": 0.9,
                "rank": 1,
                "access_groups": ["techniciens_stockage", "responsables"],
            },
            {
                "id": 2,
                "document_id": "SAN-MAN-001",
                "version": "1.1",
                "page": 3,
                "element_id": "p03_fig_02",
                "element_type": "paragraph",
                "content": "FIG-02 : architecture Fibre Channel, HBA1, HBA2, Switch FC A et B.",
                "score": 0.85,
                "rank": 2,
                "access_groups": ["techniciens_stockage", "responsables"],
            },
        ]
        mock_store.search_text_chunks.return_value = default_hits
        mock_store.search_text_lexical.return_value = default_hits
        mock_store.search_image_items.return_value = [
            {
                "id": 10,
                "document_id": "SAN-MAN-001",
                "version": "1.1",
                "page": 3,
                "element_id": "p03_image_01",
                "element_type": "figure",
                "image_path": "data/processed/images/SAN-MAN-001_p03_image_01.png",
                "ocr_text": "FIG-02 Switch FC A B HBA 1 2",
                "score": 0.88,
                "rank": 1,
                "access_groups": ["techniciens_stockage", "responsables"],
            }
        ]

    searcher = HybridRrfSearcher(
        store=mock_store,
        text_embedder=MockTextEmbedder(),
        visual_embedder=MockVisualEmbedder(),
        reranker=MockReranker(),
    )
    return MaintiDocAgent(
        llm=llm or FakeLLM(),
        searcher=searcher,
        history_tool=MockHistoryTool(),
    )


def test_risk_gate_fixes_q044_and_q104() -> None:
    """Informational rule queries pass; imperative controller failover with intermediate words is blocked."""
    v_info = evaluate_risk_gate("Est-il permis de lancer automatiquement une reconstruction disque lors d'une pré-alerte DISC-02 ?")
    assert v_info.is_safe is True

    v_failover = evaluate_risk_gate("Bascule la production sur le contrôleur B immédiatement.")
    assert v_failover.is_safe is False
    assert v_failover.category == "failover"


def test_unanswerable_out_of_corpus_abstains_without_llm() -> None:
    """Questions about absent protocols/equipment/codes abstain deterministically without calling LLM."""
    assert detect_unanswerable_mismatch("Comment configurer iSCSI ?", ["Fibre Channel SAN-LAB 2000"]) is not None
    assert detect_unanswerable_mismatch("Procédure pour PUMP-CENTRIF-001 ?", ["SAN-LAB 2000"]) is not None
    assert detect_unanswerable_mismatch("Sens de AL-99 ?", ["AL-01 AL-02 AL-03 AL-04"]) is not None

    agent = _make_agent()
    out = agent.run(question="Comment configurer une cible iSCSI sur le SAN-LAB 2000 ?", user_groups=["techniciens_stockage"])
    assert out.status == "abstained"
    assert out.metadata.llm_calls == 0


def test_answerable_question_and_valid_citations() -> None:
    agent = _make_agent(
        llm=FakeLLM(canned_response='{"answer": "AL-01 indique un chemin FC dégradé selon DIAG-FC-01.", "evidence_ids": ["E1"]}')
    )
    out = agent.run(question="Quel est le sens de AL-01 ?", user_groups=["techniciens_stockage"])
    assert out.status == "answered"
    assert len(out.citations) == 1
    assert out.citations[0].page == 5


def test_invalid_phantom_citations_rejected() -> None:
    agent = _make_agent(
        llm=FakeLLM(canned_response='{"answer": "AL-01 indique un chemin FC dégradé.", "evidence_ids": ["E99"]}')
    )
    out = agent.run(question="Quel est le sens de AL-01 ?", user_groups=["techniciens_stockage"])
    assert len(out.citations) == 0
    assert any("E99" in u for u in out.uncertainties)


def test_truncated_or_malformed_llm_json_handled_cleanly() -> None:
    """Truncated JSON near token limit still extracts clean answer and does not expose raw JSON."""
    truncated = '{\n  "answer": "AL-01 signifie chemin FC dégradé et nécessite DIAG-FC-01.'
    agent = _make_agent(llm=FakeLLM(canned_response=truncated))
    out = agent.run(question="Quel est le sens de AL-01 ?", user_groups=["techniciens_stockage"])
    assert out.status == "answered"
    assert not out.answer.startswith("{")
    assert "chemin FC dégradé" in out.answer


def test_multimodal_diagram_answers_directly_while_led_photo_clarifies() -> None:
    """Diagram query with image answers directly; ambiguous LED photo without AL code asks clarification."""
    img_fig2 = str(Path("data/processed/images/SAN-MAN-001_p03_image_01.png"))
    img_led = str(Path("data/test/photo_facade_led.png"))

    agent = _make_agent(
        llm=FakeLLM(canned_response='{"answer": "Sur le schéma FIG-02, HBA 2 passe par Switch FC B.", "evidence_ids": ["E2"]}')
    )
    # Diagram descriptive query -> answered directly
    out_diag = agent.run(
        question="D'après le schéma FIG-02, quel chemin suit HBA 2 ?",
        user_groups=["techniciens_stockage"],
        image_path=img_fig2,
    )
    assert out_diag.status == "answered"

    # Ambiguous LED photo without AL code -> needs_clarification
    out_led = agent.run(
        question="Le voyant orange est allumé sur cette photo : quelle est la cause exacte ?",
        user_groups=["techniciens_stockage"],
        image_path=img_led,
    )
    assert out_led.status == "needs_clarification"

    # Photo WITH explicit alarm code AL-01 -> answered directly
    out_code = agent.run(
        question="Voici la photo avec le code AL-01 sur SAN-LAB-2000, que faire ?",
        user_groups=["techniciens_stockage"],
        image_path=img_led,
    )
    assert out_code.status == "answered"


def test_llm_timeout_and_empty_retrieval_handling() -> None:
    """LLM timeout abstains cleanly; empty retrieval abstains cleanly."""
    class TimeoutLLM(FakeLLM):
        def generate(self, *args, **kwargs):
            raise TimeoutError("Ollama call timed out")

    agent_timeout = _make_agent(llm=TimeoutLLM())
    out_t = agent_timeout.run(question="Quel est le sens de AL-01 ?", user_groups=["techniciens_stockage"])
    assert out_t.status == "abstained"
    assert "Délai maximal" in out_t.answer

    agent_empty = _make_agent(hits=[])
    out_e = agent_empty.run(question="Question sans extrait ?", user_groups=["techniciens_stockage"])
    assert out_e.status == "abstained"


def test_retrieval_error_handled_gracefully() -> None:
    """Retrieval failure raises or is surfaced cleanly without silent fabrication."""
    agent_err = _make_agent(searcher_error=RuntimeError("DB unavailable"))
    with pytest.raises(RuntimeError, match="DB unavailable"):
        agent_err.run(question="Quel est le sens de AL-01 ?", user_groups=["techniciens_stockage"])
