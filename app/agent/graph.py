"""LangGraph orchestration graph for MaintiDoc technical assistant."""

from __future__ import annotations

from typing import Any, Literal
import time

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command

from app.agent.llm import LLMClient
from app.agent.nodes import AgentNodes
from app.agent.prompts import PromptRegistry
from app.agent.state import AgentOutput, AgentState, ExecutionMetadata
from app.agent.tools import HistoryTool
from app.rag.search import HybridRrfSearcher


def route_after_access(state: AgentState | dict[str, Any]) -> Literal["decide", "risk_gate"]:
    """Route directly to decide if access denied or safety violation, else risk_gate."""
    abstained = (
        state.get("abstained_reason") if isinstance(state, dict) else state.abstained_reason
    )
    if abstained:
        return "decide"
    return "risk_gate"


def route_after_risk_gate(
    state: AgentState | dict[str, Any]
) -> Literal["decide", "analyze_request"]:
    """Route to decide if deterministic risk gate intercepted active operation."""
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


def route_after_retrieve(state: AgentState | dict[str, Any]) -> Literal["decide", "consult_history"]:
    """Route directly to decide if budget exceeded or abstention triggered in retrieve."""
    abstained = state.get("abstained_reason") if isinstance(state, dict) else state.abstained_reason
    if abstained:
        return "decide"
    return "consult_history"


def route_after_consult_history(state: AgentState | dict[str, Any]) -> Literal["decide", "build_answer"]:
    """Route directly to decide if budget exceeded or abstention triggered in consult_history."""
    abstained = state.get("abstained_reason") if isinstance(state, dict) else state.abstained_reason
    if abstained:
        return "decide"
    return "build_answer"


def route_after_build_answer(state: AgentState | dict[str, Any]) -> Literal["decide", "verify_evidence"]:
    """Route directly to decide if LLM failed, timed out, or budget exceeded in build_answer."""
    abstained = state.get("abstained_reason") if isinstance(state, dict) else state.abstained_reason
    if abstained:
        return "decide"
    return "verify_evidence"


def route_after_verification(state: AgentState | dict[str, Any]) -> Literal["human_approval", "retrieve"]:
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
    return "human_approval"


def build_maintidoc_graph(
    llm: LLMClient,
    searcher: HybridRrfSearcher,
    history_tool: HistoryTool,
    prompt_registry: PromptRegistry | None = None,
) -> StateGraph:
    """Build and compile the 9-node LangGraph workflow."""
    nodes = AgentNodes(
        llm=llm,
        searcher=searcher,
        history_tool=history_tool,
        prompt_registry=prompt_registry,
    )

    workflow = StateGraph(AgentState)

    # 1. Register the 9 nodes
    workflow.add_node("check_access", nodes.check_access)
    workflow.add_node("risk_gate", nodes.risk_gate)
    workflow.add_node("analyze_request", nodes.analyze_request)
    workflow.add_node("retrieve", nodes.retrieve)
    workflow.add_node("consult_history", nodes.consult_history)
    workflow.add_node("build_answer", nodes.build_answer)
    workflow.add_node("verify_evidence", nodes.verify_evidence)
    workflow.add_node("human_approval", nodes.human_approval)
    workflow.add_node("decide", nodes.decide)

    # 2. Define workflow flow and conditional edges
    workflow.add_edge(START, "check_access")

    workflow.add_conditional_edges(
        "check_access",
        route_after_access,
        {
            "decide": "decide",
            "risk_gate": "risk_gate",
        },
    )

    workflow.add_conditional_edges(
        "risk_gate",
        route_after_risk_gate,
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

    workflow.add_conditional_edges(
        "retrieve",
        route_after_retrieve,
        {
            "decide": "decide",
            "consult_history": "consult_history",
        },
    )

    workflow.add_conditional_edges(
        "consult_history",
        route_after_consult_history,
        {
            "decide": "decide",
            "build_answer": "build_answer",
        },
    )

    workflow.add_conditional_edges(
        "build_answer",
        route_after_build_answer,
        {
            "decide": "decide",
            "verify_evidence": "verify_evidence",
        },
    )

    workflow.add_conditional_edges(
        "verify_evidence",
        route_after_verification,
        {
            "retrieve": "retrieve",
            "human_approval": "human_approval",
        },
    )

    workflow.add_edge("human_approval", "decide")
    workflow.add_edge("decide", END)

    return workflow


class MaintiDocAgent:
    """High-level runner wrapping the compiled LangGraph workflow with Human-in-the-Loop checkpointer."""

    def __init__(
        self,
        llm: LLMClient,
        searcher: HybridRrfSearcher,
        history_tool: HistoryTool,
        prompt_registry: PromptRegistry | None = None,
    ) -> None:
        self.llm = llm
        self.searcher = searcher
        self.history_tool = history_tool
        self.prompt_registry = prompt_registry or PromptRegistry()
        self.workflow = build_maintidoc_graph(
            llm=llm,
            searcher=searcher,
            history_tool=history_tool,
            prompt_registry=self.prompt_registry,
        )
        self.checkpointer = MemorySaver()
        self.app = self.workflow.compile(checkpointer=self.checkpointer)

    def run(
        self,
        question: str,
        user_groups: list[str],
        user_id: str = "technicien",
        image_path: str | None = None,
        thread_id: str | None = None,
    ) -> AgentOutput:
        """Execute the agent workflow and return structured AgentOutput.

        If an interrupt is encountered (e.g. human approval required for ticket draft),
        the agent state holds proposed_action and wait for resume.
        """
        active_thread = thread_id or f"thread_{time.time_ns()}"
        config = {"configurable": {"thread_id": active_thread}}

        initial_state = AgentState(
            question=question,
            image_path=image_path,
            user_id=user_id,
            user_groups=user_groups,
        )
        result = self.app.invoke(initial_state, config=config)

        # Check if execution was interrupted by LangGraph interrupt()
        state_snapshot = self.app.get_state(config)
        if state_snapshot and state_snapshot.tasks:
            for task in state_snapshot.tasks:
                if getattr(task, "interrupts", None):
                    # Interrupted for human validation: return state with ticket_draft
                    inter_state = state_snapshot.values
                    # If inter_state is dict or AgentState
                    draft = inter_state.get("ticket_draft") if isinstance(inter_state, dict) else inter_state.ticket_draft
                    raw_ans = inter_state.get("raw_answer") if isinstance(inter_state, dict) else inter_state.raw_answer
                    vis_nodes = inter_state.get("visited_nodes", []) if isinstance(inter_state, dict) else inter_state.visited_nodes
                    node_lats = inter_state.get("node_latencies", {}) if isinstance(inter_state, dict) else inter_state.node_latencies
                    vis_obs = inter_state.get("visual_observations", []) if isinstance(inter_state, dict) else inter_state.visual_observations
                    uncs = inter_state.get("uncertainties", []) if isinstance(inter_state, dict) else inter_state.uncertainties

                    meta = ExecutionMetadata(
                        visited_nodes=list(vis_nodes),
                        node_latencies=dict(node_lats),
                        total_duration_seconds=round(time.perf_counter() - (inter_state.get("start_time", time.perf_counter()) if isinstance(inter_state, dict) else inter_state.start_time), 4),
                        llm_calls=inter_state.get("llm_call_count", 0) if isinstance(inter_state, dict) else inter_state.llm_call_count,
                        tool_calls=inter_state.get("tool_call_count", 0) if isinstance(inter_state, dict) else inter_state.tool_call_count,
                        prompt_version=self.prompt_registry.get_prompt_version("answer_v1"),
                        llm_model=self.llm.model_name,
                        llm_version=self.llm.model_version,
                    )
                    cits = draft.citations if draft else []
                    return AgentOutput(
                        status="answered",
                        answer=raw_ans or "Brouillon d'intervention préparé en attente de validation humaine.",
                        citations=cits,
                        established_facts=[c.provenance for c in cits if c.provenance],
                        visual_observations=vis_obs,
                        unconfirmed_hypotheses=[],
                        uncertainties=uncs,
                        clarification_question=None,
                        proposed_action=draft,
                        created_ticket=None,
                        thread_id=active_thread,
                        metadata=meta,
                    )

        final_out = (
            result.get("final_output") if isinstance(result, dict) else getattr(result, "final_output", None)
        )
        if isinstance(final_out, dict):
            return AgentOutput(**final_out)
        if isinstance(final_out, AgentOutput):
            return final_out

        raise RuntimeError("Agent workflow ended without producing final AgentOutput.")

    def resume_approval(
        self,
        thread_id: str,
        approved: bool,
        user_id: str = "technicien",
        user_groups: list[str] | None = None,
    ) -> AgentOutput:
        """Resume graph execution after explicit human approval decision."""
        config = {"configurable": {"thread_id": thread_id}}
        resume_payload = {
            "approved": approved,
            "user_id": user_id,
            "user_groups": list(user_groups) if user_groups is not None else [],
        }
        result = self.app.invoke(Command(resume=resume_payload), config=config)

        final_out = (
            result.get("final_output") if isinstance(result, dict) else getattr(result, "final_output", None)
        )
        if isinstance(final_out, dict):
            return AgentOutput(**final_out)
        if isinstance(final_out, AgentOutput):
            return final_out

        # Fallback to get_state values if final_output is in values dict
        state_snap = self.app.get_state(config)
        if state_snap and state_snap.values:
            val = state_snap.values
            if isinstance(val, dict) and "final_output" in val and val["final_output"]:
                fo = val["final_output"]
                return AgentOutput(**fo) if isinstance(fo, dict) else fo

        raise RuntimeError("Agent workflow resume ended without producing final AgentOutput.")
