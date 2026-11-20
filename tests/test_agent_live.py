"""Integration tests for MaintiDoc agent with live Ollama instance."""

from __future__ import annotations

import pytest

from app.agent.graph import MaintiDocAgent
from app.agent.llm import OllamaClient
from app.agent.tools import MockHistoryTool
from app.core.config import get_settings
from app.rag.embeddings import get_text_embedder, get_visual_embedder
from app.rag.reranker import get_reranker
from app.rag.search import HybridRrfSearcher
from app.rag.store import PgVectorStore


@pytest.mark.integration
def test_agent_live_ollama_execution() -> None:
    """Live integration test invoking Ollama if running and model installed."""
    settings = get_settings()

    # 1. Check Ollama reachability and model
    try:
        ollama = OllamaClient(
            base_url=settings.OLLAMA_BASE_URL,
            model_name=settings.OLLAMA_MODEL,
        )
    except Exception as exc:
        pytest.skip(f"Ollama server or model '{settings.OLLAMA_MODEL}' not available: {exc}")

    # 2. Check PGVector database connection
    store = PgVectorStore(settings=settings)
    try:
        with store.get_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT 1;")
    except Exception as exc:
        pytest.skip(f"Live PostgreSQL not reachable: {exc}")

    searcher = HybridRrfSearcher(
        store=store,
        text_embedder=get_text_embedder(mock=False),
        visual_embedder=get_visual_embedder(mock=False),
        reranker=get_reranker(force_mock=False),
    )

    agent = MaintiDocAgent(
        llm=ollama,
        searcher=searcher,
        history_tool=MockHistoryTool(),
    )

    output = agent.run(
        question="Que signifie le voyant orange sur le SAN-LAB 2000 ?",
        user_groups=["techniciens_stockage"],
    )

    assert output.status in ("answered", "needs_clarification", "abstained")
    assert output.metadata.llm_calls >= 1
    assert "build_answer" in output.metadata.visited_nodes
