"""Benchmarking script comparing models on Q05 and Q06."""

import time
import httpx
from pathlib import Path
from app.agent.graph import MaintiDocAgent
from app.agent.llm import OllamaClient
from app.agent.tools import MockHistoryTool
from app.rag.embeddings import get_text_embedder, get_visual_embedder
from app.rag.search import HybridRrfSearcher
from app.rag.store import PgVectorStore


def run_test(model_name: str, question: str, image_path: str = None, is_warmup: bool = False):
    llm = OllamaClient(model_name=model_name)
    if is_warmup:
        llm.warmup()
    
    store = PgVectorStore()
    searcher = HybridRrfSearcher(
        store=store,
        text_embedder=get_text_embedder(),
        visual_embedder=get_visual_embedder(),
    )
    agent = MaintiDocAgent(
        llm=llm,
        searcher=searcher,
        history_tool=MockHistoryTool(),
    )
    
    t0 = time.perf_counter()
    out = agent.run(
        question=question,
        user_groups=["techniciens_stockage"],
        image_path=image_path,
    )
    elapsed = time.perf_counter() - t0
    
    print(f"=== Model: {model_name} | Warmup: {is_warmup} ===")
    print(f"Status: {out.status}")
    print(f"Total Latency: {elapsed:.2f} s")
    print(f"Node Latencies: {out.metadata.node_latencies}")
    print(f"Answer: {out.answer}")
    cites = [(c.element_id, c.page) for c in out.citations]
    print(f"Citations: {cites}")
    print(f"Uncertainties: {out.uncertainties}")
    return elapsed, out


if __name__ == "__main__":
    import sys
    model = sys.argv[1] if len(sys.argv) > 1 else "qwen2.5:3b"
    q = sys.argv[2] if len(sys.argv) > 2 else "Quel est le sens de AL-01 ?"
    img = sys.argv[3] if len(sys.argv) > 3 else None
    warm = "--warm" in sys.argv
    run_test(model, q, img, is_warmup=warm)
