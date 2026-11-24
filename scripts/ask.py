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
from app.mcp_client.client import McpStdioClient
from app.rag.embeddings import get_text_embedder, get_visual_embedder
from app.rag.reranker import get_reranker
from app.rag.search import HybridRrfSearcher
from app.rag.store import PgVectorStore
from mcp_server.security import generate_approval_token


def build_agent(
    use_mock_llm: bool = False,
    use_mock_embedders: bool = False,
    has_image: bool = False,
) -> MaintiDocAgent:
    """Instantiate and configure MaintiDocAgent components."""
    settings = get_settings()

    # 1. LLM client instantiation with model routing (Rule 4)
    llm: LLMClient
    if use_mock_llm:
        llm = FakeLLM(model_name="FakeLLM-CLI", model_version="mock-1.0")
    else:
        if settings.PROFILE == "GPU":
            chosen_model = settings.GPU_MODEL
        elif has_image:
            chosen_model = settings.VISION_MODEL
        else:
            chosen_model = settings.TEXT_MODEL

        llm = OllamaClient(
            base_url=settings.OLLAMA_BASE_URL,
            model_name=chosen_model,
            timeout_seconds=settings.effective_agent_timeout,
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

    # 3. History tool: Real Stdio MCP Client in production, MockHistoryTool only if explicit mock
    history_tool = MockHistoryTool() if (use_mock_llm or use_mock_embedders) else McpStdioClient()
    return MaintiDocAgent(
        llm=llm,
        searcher=searcher,
        history_tool=history_tool,
    )


def handle_human_approval(
    output,
    agent: MaintiDocAgent,
    thread_id: str,
    user_id: str,
    user_groups: list[str],
) -> AgentOutput | None:
    """Handle explicit Human-in-the-Loop validation for ticket creation via LangGraph interrupt()."""
    draft = output.proposed_action
    if not draft:
        return None

    print("\n" + "=" * 80)
    print("      VALIDATION HUMAINE REQUISE : CRÉATION DE TICKET (SERVEUR MCP)")
    print("=" * 80)
    print("L'assistant a préparé un brouillon d'intervention technique.")
    print("Règle de sécurité : la création effective exige l'approbation explicite de l'humain.")
    print("-" * 80)
    print(f"Équipement (baie)   : {draft.equipment_id}")
    if draft.component_id:
        print(f"Composant ciblé     : {draft.component_id}")
    print(f"Titre du ticket     : {draft.title}")
    print(f"Gravité             : {draft.severity.upper()}")
    print(f"Description         : {draft.description}")
    if draft.citations:
        print("Preuves rattachées  :")
        for c in draft.citations:
            print(f"  - {c.document_id} v{c.version} p.{c.page} ({c.element_id})")
    print("-" * 80)

    try:
        choice = input("Approuvez-vous la création de ce ticket dans le système MCP ? (o/n) : ").strip().lower()
    except (KeyboardInterrupt, EOFError):
        print("\nCréation de ticket annulée par l'opérateur.")
        return agent.resume_approval(thread_id, approved=False, user_id=user_id, user_groups=user_groups)

    if choice in ("o", "oui", "y", "yes"):
        print("\n[APPROBATION ACCORDÉE] Reprise du graphe LangGraph et appel sécurisé du serveur MCP...")
        # Resume the LangGraph workflow via native checkpointer
        final_output = agent.resume_approval(
            thread_id=thread_id,
            approved=True,
            user_id=user_id,
            user_groups=user_groups,
        )

        res = final_output.created_ticket
        if res:
            print("\n" + "=" * 80)
            print("             RÉSULTAT DE L'OPÉRATION MCP (POST-APPROBATION)")
            print("=" * 80)
            print(f"Statut       : {res.get('status')}")
            print(f"Ticket ID    : {res.get('ticket_id')}")
            print(f"Message      : {res.get('message')}")
            print(f"Horodatage   : {res.get('created_at')}")
            print("=" * 80)
        return final_output
    else:
        print("\n[REFUS HUMAIN] Ticket conservé à l'état de brouillon non créé. Aucune action MCP.")
        return agent.resume_approval(
            thread_id=thread_id,
            approved=False,
            user_id=user_id,
            user_groups=user_groups,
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
        print("CITATIONS SOURCE :")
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

    if output.proposed_action:
        draft = output.proposed_action
        print("BROUILLON D'INTERVENTION PRÉPARÉ :")
        print(f"  * Équipement : {draft.equipment_id}")
        if draft.component_id:
            print(f"  * Composant  : {draft.component_id}")
        print(f"  * Titre      : {draft.title}")
        print(f"  * Gravité    : {draft.severity.upper()}")
        print(f"  * Statut     : Brouillon (création bloquée sans validation humaine)")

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
        "--mock-llm",
        action="store_true",
        help="Run with FakeLLM but real vector store and embeddings",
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
        use_mock_llm = args.mock or args.mock_llm
        use_mock_embedders = args.mock
        agent = build_agent(
            use_mock_llm=use_mock_llm,
            use_mock_embedders=use_mock_embedders,
            has_image=bool(image_path),
        )
    except Exception as exc:
        print(f"[FATAL] Failed to initialize agent: {exc}", file=sys.stderr)
        sys.exit(1)

    # 1. Single question mode
    if args.question:
        session_thread_id = f"cli_{time.time_ns()}"
        t_start = time.perf_counter()
        output = agent.run(
            question=args.question,
            user_groups=user_groups,
            user_id=args.user_id,
            image_path=image_path,
            thread_id=session_thread_id,
        )
        total_elapsed = time.perf_counter() - t_start
        display_agent_output(output, total_elapsed, json_only=args.json_only)
        if not args.json_only and output.proposed_action:
            handle_human_approval(output, agent, session_thread_id, args.user_id, user_groups)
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

        session_thread_id = f"cli_{time.time_ns()}"
        t_start = time.perf_counter()
        output = agent.run(
            question=current_q,
            user_groups=user_groups,
            user_id=args.user_id,
            image_path=current_img,
            thread_id=session_thread_id,
        )
        total_elapsed = time.perf_counter() - t_start
        display_agent_output(output, total_elapsed, json_only=args.json_only)
        if not args.json_only and output.proposed_action:
            handle_human_approval(output, agent, session_thread_id, args.user_id, user_groups)


if __name__ == "__main__":
    main()
