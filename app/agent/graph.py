"""LangGraph orchestration graph for MaintiDoc technical assistant."""

from __future__ import annotations

from typing import Any, Literal

from langgraph.graph import END, START, StateGraph

from app.agent.llm import LLMClient
from app.agent.nodes import AgentNodes
from app.agent.prompts import PromptRegistry
from app.agent.state import AgentOutput, AgentState
from app.agent.tools import HistoryTool
from app.rag.search import HybridRrfSearcher


def route_after_access(state: AgentState | dict[str, Any]) -> Literal["decide", "analyze_request"]:
    """Route directly to decide if access denied or safety violation."""
    abstained = (
        state.get("abstained_reason") if isinstance(state, dict) else state.abstained_reason
    )
    if abstained:
        return "decide"
    return "analyze_request"


def route_after_analysis(state: AgentState | dict[str, Any]) -> Literal["decide", "retrieve"]:
    """Route directly to decide if clarification requested (e.g. unreadable image)."""
    clarif = (
        state.get("clarification_question")
        if isinstance(state, dict)
        else state.clarification_question
    )
    abstained = (
        state.get("abstained_reason") if isinstance(state, dict) else state.abstained_reason
    )
    if clarif or abstained:
        return "decide"
    return "retrieve"


def route_after_verification(state: AgentState | dict[str, Any]) -> Literal["decide", "retrieve"]:
    """Evaluate if one controlled reformulation is necessary and within budget."""
    abstained = (
        state.get("abstained_reason") if isinstance(state, dict) else state.abstained_reason
    )
    clarif = (
        state.get("clarification_question")
        if isinstance(state, dict)
        else state.clarification_question
    )
    ev_pool = (
        state.get("evidence_pool") if isinstance(state, dict) else state.evidence_pool
    )
    ref_count = (
        state.get("reformulation_count", 0)
        if isinstance(state, dict)
        else state.reformulation_count
    )

    if not abstained and not clarif and not ev_pool and ref_count < 1:
        if isinstance(state, dict):
            state["reformulation_count"] = ref_count + 1
        else:
            state.reformulation_count += 1
        return "retrieve"
    return "decide"


def build_maintidoc_graph(
    llm: LLMClient,
    searcher: HybridRrfSearcher,
    history_tool: HistoryTool,
    prompt_registry: PromptRegistry | None = None,
) -> StateGraph:
    """Build and compile the 7-node LangGraph workflow."""
    nodes = AgentNodes(
        llm=llm,
        searcher=searcher,
        history_tool=history_tool,
        prompt_registry=prompt_registry,
    )

    workflow = StateGraph(AgentState)

    # 1. Register the 7 nodes
    workflow.add_node("check_access", nodes.check_access)
    workflow.add_node("analyze_request", nodes.analyze_request)
    workflow.add_node("retrieve", nodes.retrieve)
    workflow.add_node("consult_history", nodes.consult_history)
    workflow.add_node("build_answer", nodes.build_answer)
    workflow.add_node("verify_evidence", nodes.verify_evidence)
    workflow.add_node("decide", nodes.decide)

    # 2. Define workflow flow and conditional edges
    workflow.add_edge(START, "check_access")

    workflow.add_conditional_edges(
        "check_access",
        route_after_access,
        {
            "decide": "decide",
            "analyze_request": "analyze_request",
        },
    )

    workflow.add_conditional_edges(
        "analyze_request",
        route_after_analysis,
        {
            "decide": "decide",
            "retrieve": "retrieve",
        },
    )

    workflow.add_edge("retrieve", "consult_history")
    workflow.add_edge("consult_history", "build_answer")
    workflow.add_edge("build_answer", "verify_evidence")

    workflow.add_conditional_edges(
        "verify_evidence",
        route_after_verification,
        {
            "retrieve": "retrieve",
            "decide": "decide",
        },
    )

    workflow.add_edge("decide", END)

    return workflow


class MaintiDocAgent:
    """High-level runner wrapping the compiled LangGraph workflow."""

    def __init__(
        self,
        llm: LLMClient,
        searcher: HybridRrfSearcher,
        history_tool: HistoryTool,
        prompt_registry: PromptRegistry | None = None,
    ) -> None:
        self.workflow = build_maintidoc_graph(
            llm=llm,
            searcher=searcher,
            history_tool=history_tool,
            prompt_registry=prompt_registry,
        )
        self.app = self.workflow.compile()

    def run(
        self,
        question: str,
        user_groups: list[str],
        user_id: str = "technicien",
        image_path: str | None = None,
    ) -> AgentOutput:
        """Execute the agent workflow and return structured AgentOutput."""
        initial_state = AgentState(
            question=question,
            image_path=image_path,
            user_id=user_id,
            user_groups=user_groups,
        )
        result = self.app.invoke(initial_state)

        final_out = (
            result.get("final_output") if isinstance(result, dict) else result.final_output
        )
        if isinstance(final_out, dict):
            return AgentOutput(**final_out)
        if isinstance(final_out, AgentOutput):
            return final_out

        raise RuntimeError("Agent workflow ended without producing final AgentOutput.")
