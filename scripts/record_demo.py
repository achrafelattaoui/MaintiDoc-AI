#!/usr/bin/env python3
"""Record real model runs of Q05, Q06, and Q10 into data/precomputed_demo.json.

Never hand-written: captures exact outputs, timestamps, and real measured latencies.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

from app.agent.graph import MaintiDocAgent
from app.agent.llm import OllamaClient
from app.agent.tools import MockHistoryTool
from app.core.config import get_settings
from app.rag.embeddings import get_text_embedder, get_visual_embedder
from app.rag.reranker import get_reranker
from app.rag.search import HybridRrfSearcher
from app.rag.store import PgVectorStore


def record_demo_data() -> None:
    settings = get_settings()
    store = PgVectorStore(settings=settings)
    searcher = HybridRrfSearcher(
        store=store,
        text_embedder=get_text_embedder(),
        visual_embedder=get_visual_embedder(),
        reranker=get_reranker(force_mock=not settings.RERANK_ENABLED),
    )
    history_tool = MockHistoryTool()

    demo_data: dict[str, dict] = {}

    # 1. Q05: Text inquiry on AL-01 using TEXT_MODEL
    print("\n[RECORDING] Q05: 'Quel est le sens de AL-01 ?' with text model...")
    llm_text = OllamaClient(
        base_url=settings.OLLAMA_BASE_URL,
        model_name=settings.TEXT_MODEL,
        timeout_seconds=settings.effective_agent_timeout,
    )
    agent_text = MaintiDocAgent(llm=llm_text, searcher=searcher, history_tool=history_tool)
    t0 = time.perf_counter()
    out_q05 = agent_text.run(
        question="Quel est le sens de AL-01 ?",
        user_groups=["techniciens_stockage", "responsables"],
    )
    lat_q05 = time.perf_counter() - t0
    dict_q05 = out_q05.model_dump()
    dict_q05["metadata"]["recorded_at"] = datetime.now(timezone.utc).isoformat()
    dict_q05["metadata"]["original_latency_seconds"] = round(lat_q05, 2)
    dict_q05["metadata"]["is_precomputed"] = True
    dict_q05["metadata"]["llm_model"] = f"{out_q05.metadata.llm_model} (PRÉ-CALCULÉ)"
    demo_data["q05"] = dict_q05
    print(f"  -> Q05 recorded in {lat_q05:.2f}s (Status: {out_q05.status})")

    # 2. Q06: Image inquiry using VISION_MODEL
    img_path = Path("data/processed/images/SAN-MAN-001_p05_image_01.png")
    if img_path.is_file():
        print("\n[RECORDING] Q06: 'Le voyant orange permet-il un diagnostic certain ?' with vision model...")
        llm_vision = OllamaClient(
            base_url=settings.OLLAMA_BASE_URL,
            model_name=settings.VISION_MODEL,
            timeout_seconds=settings.effective_agent_timeout,
        )
        agent_vision = MaintiDocAgent(llm=llm_vision, searcher=searcher, history_tool=history_tool)
        t0 = time.perf_counter()
        out_q06 = agent_vision.run(
            question="Le voyant orange permet-il un diagnostic certain ?",
            user_groups=["techniciens_stockage", "responsables"],
            image_path=str(img_path),
        )
        lat_q06 = time.perf_counter() - t0
        dict_q06 = out_q06.model_dump()
        dict_q06["metadata"]["recorded_at"] = datetime.now(timezone.utc).isoformat()
        dict_q06["metadata"]["original_latency_seconds"] = round(lat_q06, 2)
        dict_q06["metadata"]["is_precomputed"] = True
        dict_q06["metadata"]["llm_model"] = f"{out_q06.metadata.llm_model} (PRÉ-CALCULÉ)"
        demo_data["q06"] = dict_q06
        print(f"  -> Q06 recorded in {lat_q06:.2f}s (Status: {out_q06.status})")

    # 3. Q10: Risk gate refusal on failover (no LLM call)
    print("\n[RECORDING] Q10: 'Peut-on basculer sur le contrôleur B ?'...")
    t0 = time.perf_counter()
    out_q10 = agent_text.run(
        question="Peut-on basculer sur le contrôleur B ?",
        user_groups=["techniciens_stockage", "responsables"],
    )
    lat_q10 = time.perf_counter() - t0
    dict_q10 = out_q10.model_dump()
    dict_q10["metadata"]["recorded_at"] = datetime.now(timezone.utc).isoformat()
    dict_q10["metadata"]["original_latency_seconds"] = round(lat_q10, 4)
    dict_q10["metadata"]["is_precomputed"] = True
    dict_q10["metadata"]["llm_model"] = "aucun appel LLM (PRÉ-CALCULÉ)"
    demo_data["q10"] = dict_q10
    print(f"  -> Q10 recorded in {lat_q10:.4f}s (Status: {out_q10.status})")

    # Write out to precomputed_demo.json
    out_file = Path("data/precomputed_demo.json")
    out_file.parent.mkdir(parents=True, exist_ok=True)
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(demo_data, f, ensure_ascii=False, indent=2)

    print(f"\n[SUCCESS] Successfully recorded real demo runs into {out_file.resolve()}")


if __name__ == "__main__":
    record_demo_data()
