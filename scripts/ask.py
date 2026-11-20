#!/usr/bin/env python3
"""CLI interface executing MaintiDoc LangGraph agent on maintenance queries."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from app.agent.graph import MaintiDocAgent
from app.agent.llm import FakeLLM, LLMClient, OllamaClient
from app.agent.tools import MockHistoryTool
from app.core.config import get_settings
from app.rag.embeddings import get_text_embedder, get_visual_embedder
from app.rag.reranker import get_reranker
from app.rag.search import HybridRrfSearcher
from app.rag.store import PgVectorStore


def build_agent(use_mock_llm: bool = False, use_mock_embedders: bool = False) -> MaintiDocAgent:
    """Instantiate and configure MaintiDocAgent components."""
    settings = get_settings()

    # 1. LLM client instantiation (no silent mock outside explicit flag)
    llm: LLMClient
    if use_mock_llm:
        llm = FakeLLM(model_name="FakeLLM-CLI", model_version="mock-1.0")
    else:
        llm = OllamaClient(
            base_url=settings.OLLAMA_BASE_URL,
            model_name=settings.OLLAMA_MODEL,
            timeout_seconds=settings.OLLAMA_TIMEOUT_SECONDS,
        )

    # 2. RAG components
    text_emb = get_text_embedder(mock=use_mock_embedders)
    vis_emb = get_visual_embedder(mock=use_mock_embedders)
    reranker = get_reranker(force_mock=use_mock_embedders)
    store = PgVectorStore(settings=settings)

    searcher = HybridRrfSearcher(
        store=store,
        text_embedder=text_emb,
        visual_embedder=vis_emb,
        reranker=reranker,
    )

    history_tool = MockHistoryTool()
    return MaintiDocAgent(
        llm=llm,
        searcher=searcher,
        history_tool=history_tool,
    )


def display_agent_output(output, total_elapsed: float, json_only: bool = False) -> None:
    """Print structured AgentOutput formatted for console presentation."""
    if json_only:
        print(output.model_dump_json(indent=2))
        return

    print("=" * 80)
    print("               MAINTIDOC : ASSISTANT TECHNIQUE SAN")
    print("=" * 80)
    print(f"Statut       : {output.status.upper()}")
    print(f"Modèle LLM   : {output.metadata.llm_model} ({output.metadata.llm_version})")
    print(
        f"Latence totale : {total_elapsed:.2f} s "
        f"(Graphe: {output.metadata.total_duration_seconds:.2f} s)"
    )
    print(f"Nœuds visités: {' -> '.join(output.metadata.visited_nodes)}")
    print(f"Appels       : LLM={output.metadata.llm_calls}, Outils={output.metadata.tool_calls}")
    print("-" * 80)
    print("RÉPONSE :")
    print(output.answer)
    print("-" * 80)

    if output.citations:
        print("CITATIONS SOURCE (Vérifiées et autorisées) :")
        for c in output.citations:
            print(
                f"  [{c.evidence_id}] Doc: {c.document_id} v{c.version} | "
                f"Page {c.page} ({c.element_id})"
            )

    if output.visual_observations:
        print("OBSERVATIONS VISUELLES :")
        for obs in output.visual_observations:
            print(f"  * {obs}")

    if output.uncertainties:
        print("INCERTITUDES / LIMITES :")
        for unc in output.uncertainties:
            print(f"  ! {unc}")

    print("=" * 80)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Ask MaintiDoc: interactive technical SAN maintenance assistant."
    )
    parser.add_argument(
        "question",
        nargs="?",
        default=None,
        type=str,
        help="Question text for the technical assistant (interactive mode if omitted)",
    )
    parser.add_argument(
        "--image",
        type=str,
        default=None,
        help="Optional path to an equipment photo, LED panel, or schematic image",
    )
    parser.add_argument(
        "--groups",
        type=str,
        default="techniciens_stockage,responsables",
        help="Comma-separated authorized user clearance groups",
    )
    parser.add_argument(
        "--user-id",
        type=str,
        default="tech_cli",
        help="Identifier of the querying technician",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Run with deterministic FakeLLM and mock embedders (for testing without Ollama)",
    )
    parser.add_argument(
        "--json-only",
        action="store_true",
        help="Output raw structured JSON without human-readable CLI framing",
    )

    args = parser.parse_args()

    # Parse user groups
    user_groups = [g.strip() for g in args.groups.split(",") if g.strip()]

    # Check image path if provided
    image_path = None
    if args.image:
        p = Path(args.image)
        if not p.is_file():
            print(f"[ERROR] Image file not found: {args.image}", file=sys.stderr)
            sys.exit(1)
        image_path = str(p)

    try:
        agent = build_agent(use_mock_llm=args.mock, use_mock_embedders=args.mock)
    except Exception as exc:
        print(f"[FATAL] Failed to initialize agent: {exc}", file=sys.stderr)
        sys.exit(1)

    # 1. Single question mode
    if args.question:
        t_start = time.perf_counter()
        output = agent.run(
            question=args.question,
            user_groups=user_groups,
            user_id=args.user_id,
            image_path=image_path,
        )
        total_elapsed = time.perf_counter() - t_start
        display_agent_output(output, total_elapsed, json_only=args.json_only)
        return

    # 2. Interactive session mode (Application CLI)
    print("=" * 80)
    print("          MAINTIDOC : ASSISTANT TECHNIQUE SAN (MODE INTERACTIF)")
    print("=" * 80)
    print("Entrez vos questions de maintenance SAN.")
    print("Commandes disponibles :")
    print("  - Pour quitter : 'quit', 'exit' ou Ctrl+C")
    print("  - Pour joindre une image : @image <chemin> <votre question>")
    print("-" * 80)

    while True:
        try:
            user_input = input("\nMaintiDoc > ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nFermeture de l'application MaintiDoc.")
            break

        if not user_input:
            continue

        if user_input.lower() in ("quit", "exit", "q"):
            print("Fermeture de l'application MaintiDoc. À bientôt.")
            break

        # Check for inline @image command
        current_img = image_path
        current_q = user_input
        if user_input.startswith("@image"):
            parts = user_input.split(maxsplit=2)
            if len(parts) >= 3:
                img_candidate = Path(parts[1])
                if img_candidate.is_file():
                    current_img = str(img_candidate)
                    current_q = parts[2]
                else:
                    print(f"[ATTENTION] Image introuvable : '{parts[1]}'. Traitement texte seul.")
                    current_q = " ".join(parts[2:])
            else:
                print("[ERREUR] Format attendu : @image <chemin_image> <question>")
                continue

        t_start = time.perf_counter()
        output = agent.run(
            question=current_q,
            user_groups=user_groups,
            user_id=args.user_id,
            image_path=current_img,
        )
        total_elapsed = time.perf_counter() - t_start
        display_agent_output(output, total_elapsed, json_only=args.json_only)


if __name__ == "__main__":
    main()
