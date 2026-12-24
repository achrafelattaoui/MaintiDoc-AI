"""Pydantic schemas and typed state for LangGraph agent workflow."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class CitationItem(BaseModel):
    """Document citation reconstructed securely by code from retrieved evidence."""

    evidence_id: str
    document_id: str
    version: str
    page: int
    element_id: str
    provenance: str
    excerpt: str = ""
    element_type: str = "text"


class ExecutionMetadata(BaseModel):
    """Trace metadata containing NO raw questions, images, or passage contents."""

    visited_nodes: list[str] = Field(default_factory=list)
    node_latencies: dict[str, float] = Field(default_factory=dict)
    total_duration_seconds: float = 0.0
    llm_calls: int = 0
    tool_calls: int = 0
    vlm_timed_out: bool = False
    reformulations: int = 0

    # Model and Prompt versions
    prompt_version: str = "unknown"
    llm_model: str = "unknown"
    llm_version: str = "unknown"
    bge_m3_revision: str = "unknown"
    clip_revision: str = "unknown"
    reranker_revision: str = "unknown"
    ingest_config_hash: str = "unknown"


class TicketDraft(BaseModel):
    """Structured maintenance ticket draft prepared for human approval."""

    equipment_id: str = "SAN-LAB-2000"
    component_id: str | None = None
    title: str
    description: str
    severity: str | None = None
    suggested_by: str = "maintidoc_agent"
    draft_id: str = Field(default_factory=lambda: str(__import__('uuid').uuid4()))
    citations: list[CitationItem] = Field(default_factory=list)


class AgentOutput(BaseModel):
    """Structured response conforming strictly to safety and citation requirements."""

    status: Literal["answered", "needs_clarification", "abstained"]
    answer: str
    citations: list[CitationItem] = Field(default_factory=list)
    established_facts: list[str] = Field(default_factory=list)
    visual_observations: list[str] = Field(default_factory=list)
    unconfirmed_hypotheses: list[str] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    clarification_question: str | None = None
    proposed_action: TicketDraft | None = None
    created_ticket: dict[str, Any] | None = None
    thread_id: str | None = None
    response_id: str | None = None
    metadata: ExecutionMetadata = Field(default_factory=ExecutionMetadata)


class EvidenceEntry(BaseModel):
    """Normalized evidence record held in agent state."""

    id_label: str  # e.g. 'E1', 'E2'
    document_id: str
    version: str
    page: int
    element_id: str
    element_type: str
    content: str
    score: float
    access_groups: list[str]
    provenance: str


class AgentState(BaseModel):
    """State graph container passed across all LangGraph nodes."""

    # Inputs
    question: str
    image_path: str | None = None
    user_id: str = "anonymous"
    user_groups: list[str] = Field(default_factory=list)

    # Internal state & evidence
    safety_issue: str | None = None
    analyzed_query: str = ""
    visual_analysis: dict[str, Any] | None = None
    visual_observations: list[str] = Field(default_factory=list)
    evidence_pool: list[EvidenceEntry] = Field(default_factory=list)
    history_records: list[dict[str, Any]] = Field(default_factory=list)

    # Budgets & execution telemetry
    reformulation_count: int = 0
    llm_call_count: int = 0
    tool_call_count: int = 0
    start_time: float = 0.0
    visited_nodes: list[str] = Field(default_factory=list)
    node_latencies: dict[str, float] = Field(default_factory=dict)
    decisions: list[str] = Field(default_factory=list)

    # Interim and final outputs
    raw_answer: str | None = None
    cited_evidence_ids: list[str] = Field(default_factory=list)
    verified_citations: list[CitationItem] = Field(default_factory=list)
    established_facts: list[str] = Field(default_factory=list)
    unconfirmed_hypotheses: list[str] = Field(default_factory=list)
    uncertainties: list[str] = Field(default_factory=list)
    clarification_question: str | None = None
    vlm_timed_out: bool = False
    abstained_reason: str | None = None
    risk_citation: CitationItem | None = None
    ticket_draft: TicketDraft | None = None
    created_ticket: dict[str, Any] | None = None
    final_output: AgentOutput | None = None
