"""FastAPI web application and interactive frontend for MaintiDoc."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from app.agent.graph import MaintiDocAgent
from app.agent.llm import OllamaClient
from app.agent.state import AgentOutput
from app.agent.tools import MockHistoryTool
from app.core.config import get_settings
from app.rag.embeddings import get_text_embedder, get_visual_embedder
from app.rag.reranker import get_reranker
from app.rag.search import HybridRrfSearcher
from app.rag.store import PgVectorStore

app = FastAPI(
    title="MaintiDoc API",
    description="Assistant documentaire multimodal et agentique pour la maintenance SAN",
    version="0.1.0",
)

_agent: MaintiDocAgent | None = None
_mock_agent: MaintiDocAgent | None = None
TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
STATIC_DIR = Path(__file__).resolve().parent / "static"

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class WebMockLLM:
    """Fast deterministic test double for interactive web testing and offline validation."""

    def __init__(self, model_name: str = "MockLLM-Instant", model_version: str = "mock-1.1") -> None:
        self._model_name = model_name
        self._model_version = model_version
        self._supports_vision = True

    @property
    def model_name(self) -> str:
        return self._model_name

    @property
    def model_version(self) -> str:
        return self._model_version

    @property
    def supports_vision(self) -> bool:
        return self._supports_vision

    def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
        images: list | None = None,
        timeout_seconds: float | None = None,
    ):
        import json
        import re
        from app.agent.llm import LLMResponse

        # 1. Visual analysis prompt
        if "visual_analysis" in prompt or "led_states" in prompt or images:
            content = (
                '{"is_readable": true, "unreadable_reason": null, '
                '"identified_equipment": "SAN-LAB-2000", '
                '"led_states": [{"label": "Controller A Alarm", "color": "orange", "state": "fixe"}], '
                '"observed_components": ["Panneau avant", "LED Alarme"], '
                '"visual_summary": "Voyant orange d\'alarme actif sur le contrôleur A du simulateur SAN-LAB 2000."}'
            )
            return LLMResponse(
                content=content,
                model_name=self._model_name,
                model_version=self._model_version,
                supports_vision=True,
                vision_applied=bool(images),
                latency_seconds=0.02,
            )

        # 2. Q05 (AL-01) inquiry: Return exact phrasing from Section 5 page 5
        prompt_lower = prompt.lower()
        if "al-01" in prompt_lower or "al01" in prompt_lower:
            content = (
                '{"answer": "AL-01 signifie que le chemin FC est dégradé et nécessite une vérification de DIAG-FC-01 et FIG-02.", '
                '"evidence_ids": ["E2"], '
                '"uncertainties": []}'
            )
        elif "voyant orange" in prompt_lower or "diagnostic certain" in prompt_lower:
            content = (
                '{"answer": "Le voyant orange indique une alerte sur le contrôleur mais ne permet pas '
                'à lui seul un diagnostic certain sans consulter le code d\'alarme actif.", '
                '"evidence_ids": ["E1"], '
                '"uncertainties": ["Consulter la console de gestion pour confirmation."]}'
            )
        else:
            # Extract first evidence ID from prompt if present
            eids = re.findall(r"\[(E\d+)\]", prompt)
            chosen_eids = [eids[0]] if eids else ["E1"]
            content = (
                '{"answer": "Information technique validée issue de la documentation officielle SAN-MAN-001.", '
                f'"evidence_ids": {json.dumps(chosen_eids)}, '
                '"uncertainties": []}'
            )

        return LLMResponse(
            content=content,
            model_name=self._model_name,
            model_version=self._model_version,
            supports_vision=True,
            vision_applied=False,
            latency_seconds=0.02,
        )


def get_agent(use_mock: bool = False) -> MaintiDocAgent:
    """Lazy initialize and return singleton agent instance."""
    global _agent, _mock_agent
    if use_mock:
        if _mock_agent is None:
            settings = get_settings()
            store = PgVectorStore(settings=settings)
            _mock_agent = MaintiDocAgent(
                llm=WebMockLLM(),
                searcher=HybridRrfSearcher(
                    store=store,
                    text_embedder=get_text_embedder(mock=False),
                    visual_embedder=get_visual_embedder(mock=False),
                    reranker=None,
                ),
                history_tool=MockHistoryTool(),
            )
        return _mock_agent

    if _agent is None:
        settings = get_settings()
        llm = OllamaClient(
            base_url=settings.OLLAMA_BASE_URL,
            model_name=settings.OLLAMA_MODEL,
            timeout_seconds=settings.OLLAMA_TIMEOUT_SECONDS,
        )
        text_emb = get_text_embedder(mock=False)
        vis_emb = get_visual_embedder(mock=False)
        reranker = get_reranker(force_mock=not settings.RERANK_ENABLED)
        store = PgVectorStore(settings=settings)
        searcher = HybridRrfSearcher(
            store=store,
            text_embedder=text_emb,
            visual_embedder=vis_emb,
            reranker=reranker,
        )
        history_tool = MockHistoryTool()
        _agent = MaintiDocAgent(llm=llm, searcher=searcher, history_tool=history_tool)
    return _agent


class AskRequest(BaseModel):
    """Query payload for MaintiDoc assistant."""

    question: str
    user_groups: list[str] = Field(
        default=["techniciens_stockage", "responsables"]
    )
    user_id: str = "tech_web"
    image_name: str | None = None
    use_mock: bool = False
    use_precomputed: bool = False


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    """Serve interactive web frontend."""
    html_file = TEMPLATES_DIR / "index.html"
    if not html_file.is_file():
        raise HTTPException(status_code=404, detail="Template frontend introuvable")
    return html_file.read_text(encoding="utf-8")


@app.post("/api/ask", response_model=AgentOutput)
def ask(req: AskRequest) -> AgentOutput:
    """Execute LangGraph agent on maintenance question."""
    if req.use_precomputed:
        import json
        pre_file = Path("data/precomputed_demo.json")
        if pre_file.is_file():
            data = json.loads(pre_file.read_text(encoding="utf-8"))
            q_lower = req.question.lower()
            key = "q05"
            if "voyant orange" in q_lower or "diagnostic" in q_lower or req.image_name:
                key = "q06"
            elif "failover" in q_lower or "bascul" in q_lower or "supprim" in q_lower or "zoning" in q_lower:
                key = "q10"
            elif "al-01" in q_lower or "al01" in q_lower:
                key = "q05"
            if key in data:
                return AgentOutput.model_validate(data[key])
    agent = get_agent(use_mock=req.use_mock)

    image_path: str | None = None
    if req.image_name:
        p = Path("data/processed/images") / req.image_name
        if not p.is_file():
            raise HTTPException(
                status_code=400,
                detail=f"Image non trouvée sur le serveur : {req.image_name}",
            )
        image_path = str(p)

    output = agent.run(
        question=req.question,
        user_groups=req.user_groups,
        user_id=req.user_id,
        image_path=image_path,
    )
    return output
