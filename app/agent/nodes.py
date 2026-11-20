"""LangGraph node functions for MaintiDoc agent workflow."""

from __future__ import annotations

import json
import re
import time

from app.agent.llm import LLMClient
from app.agent.prompts import PromptRegistry
from app.agent.safety import (
    evaluate_post_generation_safety,
    evaluate_pre_retrieval_safety,
)
from app.agent.state import (
    AgentOutput,
    AgentState,
    CitationItem,
    EvidenceEntry,
    ExecutionMetadata,
)
from app.agent.tools import HistoryTool
from app.core.config import get_settings
from app.rag.citations import CitationReference, CitationStatus, validate_citations
from app.rag.search import HybridRrfSearcher


class AgentNodes:
    """Encapsulates node logic with injected dependencies for testability and safety."""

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
        self.settings = get_settings()

    def _record_node(self, state: AgentState, node_name: str, start_time: float) -> None:
        """Record node traversal and latency without logging raw query/document contents."""
        elapsed = time.perf_counter() - start_time
        state.visited_nodes.append(node_name)
        state.node_latencies[node_name] = round(elapsed, 4)

    def _check_budget(self, state: AgentState) -> str | None:
        """Check execution budgets (calls, tools, elapsed time)."""
        elapsed = time.perf_counter() - state.start_time
        if state.llm_call_count >= self.settings.AGENT_MAX_LLM_CALLS:
            return (
                f"Budget d'appels LLM dépassé ({state.llm_call_count}/"
                f"{self.settings.AGENT_MAX_LLM_CALLS})."
            )
        if state.tool_call_count >= self.settings.AGENT_MAX_TOOL_CALLS:
            return (
                f"Budget d'outils dépassé ({state.tool_call_count}/"
                f"{self.settings.AGENT_MAX_TOOL_CALLS})."
            )
        if elapsed > self.settings.AGENT_TOTAL_TIMEOUT_SECONDS:
            return (
                f"Délai d'exécution maximal dépassé ({elapsed:.1f}s/"
                f"{self.settings.AGENT_TOTAL_TIMEOUT_SECONDS:.1f}s)."
            )
        return None

    # -----------------------------------------------------------------------
    # Node 1: check_access
    # -----------------------------------------------------------------------
    def check_access(self, state: AgentState) -> AgentState:
        """Verify user authorization groups and deterministic pre-LLM safety."""
        t0 = time.perf_counter()
        if state.start_time == 0.0:
            state.start_time = t0

        # 1. RBAC authorization check
        if not state.user_groups:
            state.abstained_reason = (
                "Accès refusé : aucun groupe d'habilitation fourni pour cette session."
            )
            state.decisions.append("abstain_unauthorized")
            self._record_node(state, "check_access", t0)
            return state

        # 2. Deterministic pre-LLM safety check
        safety = evaluate_pre_retrieval_safety(state.question)
        if not safety.is_safe:
            state.safety_issue = safety.reason
            state.abstained_reason = safety.reason
            state.decisions.append(f"abstain_safety_{safety.category}")
            self._record_node(state, "check_access", t0)
            return state

        state.decisions.append("access_granted")
        self._record_node(state, "check_access", t0)
        return state

    # -----------------------------------------------------------------------
    # Node 2: analyze_request
    # -----------------------------------------------------------------------
    def analyze_request(self, state: AgentState) -> AgentState:
        """Analyze query text and inspect optional image input."""
        t0 = time.perf_counter()
        budget_err = self._check_budget(state)
        if budget_err:
            state.abstained_reason = budget_err
            state.decisions.append("abstain_budget_exceeded")
            self._record_node(state, "analyze_request", t0)
            return state

        state.analyzed_query = state.question.strip()

        # Handle image input if provided
        if state.image_path:
            if not self.llm.supports_vision:
                # Rule 5: State explicitly in uncertainties and proceed text-only
                msg = (
                    f"Le modèle configuré ('{self.llm.model_name}') ne dispose pas de capacités "
                    "vision d'après l'inspection système : l'image fournie n'a pas pu être "
                    "analysée visuellement."
                )
                state.uncertainties.append(msg)
                state.decisions.append("vision_unsupported_text_only")
            else:
                prompt_tpl = self.prompt_registry.get_prompt("visual_analysis_v1")
                user_msg = prompt_tpl.format_user_prompt(question=state.question)
                try:
                    state.llm_call_count += 1
                    resp = self.llm.generate(
                        prompt=user_msg,
                        system_prompt=prompt_tpl.system_prompt,
                        images=[state.image_path],
                    )
                    parsed = json.loads(re.search(r"\{.*\}", resp.content, re.DOTALL).group(0))
                    state.visual_analysis = parsed

                    # Check image readability
                    if not parsed.get("is_readable", True):
                        reason = parsed.get("unreadable_reason") or "Image illisible ou floue"
                        state.clarification_question = (
                            f"L'image fournie n'est pas exploitable ({reason}). "
                            "Pourriez-vous fournir une photo plus nette de la façade ou du voyant ?"
                        )
                        state.decisions.append("needs_clarification_unreadable_image")
                    elif any(
                        "orange" in str(led.get("color", "")).lower()
                        or "orange" in str(led.get("label", "")).lower()
                        for led in parsed.get("led_states", [])
                    ) or "orange" in str(parsed.get("visual_summary", "")).lower():
                        state.clarification_question = (
                            "Le voyant orange visible sur l'équipement indique un état d'alerte "
                            "mais ne permet pas un diagnostic certain à lui seul (Section 4). "
                            "Pour préciser le diagnostic, veuillez fournir : "
                            "1) le code d'alarme (ex: AL-01 à AL-04), "
                            "2) le modèle exact de la baie SAN ou du contrôleur, "
                            "3) le contexte du panneau (autres voyants ou alimentation)."
                        )
                        state.decisions.append("needs_clarification_orange_led")
                except TimeoutError as exc:
                    state.abstained_reason = f"Délai maximal par appel vision dépassé ({exc})."
                    state.decisions.append("abstain_vision_timeout")
                except Exception as exc:
                    state.uncertainties.append(
                        f"Échec de l'analyse visuelle par le modèle : {exc}"
                    )
                    state.decisions.append("vision_analysis_failed")

        self._record_node(state, "analyze_request", t0)
        return state

    # -----------------------------------------------------------------------
    # Node 3: retrieve
    # -----------------------------------------------------------------------
    def retrieve(self, state: AgentState) -> AgentState:
        """Retrieve technical evidence using hybrid search and RBAC pre-filtering."""
        t0 = time.perf_counter()
        if state.abstained_reason or state.clarification_question:
            self._record_node(state, "retrieve", t0)
            return state

        res = self.searcher.search(
            text_query=state.analyzed_query,
            user_groups=state.user_groups,
            search_mode="hybrid",
            top_dense=6,
            top_lexical=6,
            top_images=2,
            top_pages=3,
            rerank_top_n=4,
        )

        evidence_items = res.get("evidence", [])[:4]
        state.evidence_pool = []
        for idx, item in enumerate(evidence_items, 1):
            label = f"E{idx}"
            state.evidence_pool.append(
                EvidenceEntry(
                    id_label=label,
                    document_id=item.get("document_id", "SAN-MAN-001"),
                    version=item.get("version", "1.1"),
                    page=item.get("page", 1),
                    element_id=item.get("element_id", f"elem_{idx}"),
                    element_type=item.get("element_type", "paragraph"),
                    content=item.get("content", ""),
                    score=float(item.get("score", 0.0)),
                    access_groups=item.get("access_groups", state.user_groups),
                    provenance=item.get("provenance", ""),
                )
            )

        state.decisions.append(f"retrieved_{len(state.evidence_pool)}_items")
        self._record_node(state, "retrieve", t0)
        return state

    def consult_history(self, state: AgentState) -> AgentState:
        """Optionally consult maintenance history if relevant to problem diagnosis."""
        t0 = time.perf_counter()
        if state.abstained_reason or state.clarification_question:
            self._record_node(state, "consult_history", t0)
            return state

        # Look for symptoms, alarms, or incident context
        trigger_keywords = ["voyant", "alarme", "panne", "perte", "dégradation", "incident", "inc"]
        is_diagnostic = any(kw in state.question.lower() for kw in trigger_keywords)

        if is_diagnostic and state.tool_call_count < self.settings.AGENT_MAX_TOOL_CALLS:
            state.tool_call_count += 1
            tickets = self.history_tool.search_history(query=state.question, limit=2)
            state.history_records = [t.model_dump() for t in tickets]
            state.decisions.append(f"consulted_history_{len(tickets)}_tickets")

        self._record_node(state, "consult_history", t0)
        return state

    # -----------------------------------------------------------------------
    # Node 5: build_answer
    # -----------------------------------------------------------------------
    def build_answer(self, state: AgentState) -> AgentState:
        """Synthesize technical answer constrained strictly to retrieved evidence."""
        t0 = time.perf_counter()
        if state.abstained_reason or state.clarification_question:
            self._record_node(state, "build_answer", t0)
            return state

        budget_err = self._check_budget(state)
        if budget_err:
            state.abstained_reason = budget_err
            state.decisions.append("abstain_budget_exceeded")
            self._record_node(state, "build_answer", t0)
            return state

        # If no evidence retrieved under user groups and no visual analysis
        if not state.evidence_pool and not state.visual_analysis:
            state.abstained_reason = (
                "Aucune documentation technique n'a été trouvée pour répondre à cette demande "
                "dans les documents autorisés pour votre profil."
            )
            state.decisions.append("abstain_no_evidence")
            self._record_node(state, "build_answer", t0)
            return state

        # Format evidence list for prompt with strict XML delimiters
        evidence_lines = []
        for e in state.evidence_pool:
            content_snippet = e.content[:700].strip()
            evidence_lines.append(
                f"[{e.id_label}] (Document: {e.document_id}, Page: {e.page}, "
                f"Élément: {e.element_id}):\n{content_snippet}"
            )
        evidence_text = (
            "\n\n".join(evidence_lines) if evidence_lines else "Aucun passage textuel disponible."
        )

        # Format history records
        history_lines = []
        for h in state.history_records:
            history_lines.append(
                f"- Ticket {h.get('ticket_id')} ({h.get('date')}): {h.get('summary')} "
                f"-> Actions: {h.get('actions_taken')}"
            )
        history_text = "\n".join(history_lines) if history_lines else "Aucun historique pertinent."

        # Format visual observations
        vis_text = "Aucune observation visuelle."
        if state.visual_analysis:
            vis_text = state.visual_analysis.get(
                "visual_summary", str(state.visual_analysis)
            )

        prompt_tpl = self.prompt_registry.get_prompt("answer_v1")
        user_msg = prompt_tpl.format_user_prompt(
            question=state.question,
            visual_observations=vis_text,
            evidence_list=evidence_text,
            history_records=history_text,
        )

        state.llm_call_count += 1
        try:
            resp = self.llm.generate(prompt=user_msg, system_prompt=prompt_tpl.system_prompt)
        except TimeoutError as exc:
            state.abstained_reason = f"Délai maximal par appel LLM dépassé ({exc})."
            state.decisions.append("abstain_llm_timeout")
            self._record_node(state, "build_answer", t0)
            return state
        except Exception as exc:
            state.abstained_reason = f"Erreur critique lors de la génération LLM : {exc}"
            state.decisions.append("abstain_llm_error")
            self._record_node(state, "build_answer", t0)
            return state

        # Parse LLM JSON output
        try:
            match = re.search(r"\{.*\}", resp.content, re.DOTALL)
            if match:
                parsed = json.loads(match.group(0))
                state.raw_answer = str(parsed.get("answer", "")).strip()
                state.cited_evidence_ids = [str(x) for x in parsed.get("evidence_ids", [])]
                state.unconfirmed_hypotheses.extend(parsed.get("unconfirmed_hypotheses", []))
                state.uncertainties.extend(parsed.get("uncertainties", []))
            else:
                state.raw_answer = resp.content.strip()
        except Exception:
            state.raw_answer = resp.content.strip()

        # If answer is empty or LLM indicated abstention
        if not state.raw_answer:
            state.abstained_reason = "Le modèle n'a pas pu formuler de réponse concluante."

        self._record_node(state, "build_answer", t0)
        return state

    def verify_evidence(self, state: AgentState) -> AgentState:
        """Validate citations and execute post-generation safety check."""
        t0 = time.perf_counter()
        if state.abstained_reason or state.clarification_question:
            self._record_node(state, "verify_evidence", t0)
            return state

        # 1. Post-generation safety check
        if state.raw_answer:
            safety = evaluate_post_generation_safety(state.raw_answer)
            if not safety.is_safe:
                state.safety_issue = safety.reason
                state.abstained_reason = safety.reason
                state.decisions.append(f"abstain_post_safety_{safety.category}")
                self._record_node(state, "verify_evidence", t0)
                return state

        # 2. Rule 1: Reconstruct citations STRICTLY from evidence_pool matching LLM IDs
        valid_citations: list[CitationItem] = []
        pool_by_label = {e.id_label: e for e in state.evidence_pool}

        for eid in state.cited_evidence_ids:
            # Reject phantom citations not present in the provided list
            if eid not in pool_by_label:
                state.uncertainties.append(
                    f"Référence rejetée : l'identifiant '{eid}' cité par le modèle "
                    "n'appartient pas aux passages autorisés fournis."
                )
                continue

            entry = pool_by_label[eid]
            valid_citations.append(
                CitationItem(
                    evidence_id=entry.id_label,
                    document_id=entry.document_id,
                    version=entry.version,
                    page=entry.page,
                    element_id=entry.element_id,
                    provenance=entry.provenance,
                )
            )

        # 3. Grounding validation with app/rag/citations.py
        if valid_citations and state.raw_answer:
            evidence_dicts = [e.model_dump() for e in state.evidence_pool]
            refs = [
                CitationReference(
                    document_id=c.document_id,
                    version=c.version,
                    page=c.page,
                    element_id=c.element_id,
                    claim=state.raw_answer,
                )
                for c in valid_citations
            ]
            report = validate_citations(
                citations=refs,
                retrieved_evidence=evidence_dicts,
                user_groups=state.user_groups,
            )

            # Keep only references verified as valid or supported
            supported_element_ids = {
                vc.citation.element_id
                for vc in report.valid_citations
                if vc.status == CitationStatus.VALID
            }
            if supported_element_ids:
                valid_citations = [
                    c for c in valid_citations if c.element_id in supported_element_ids
                ]
            elif report.unsupported_citations:
                state.uncertainties.append(
                    "Une ou plusieurs citations n'ont pas satisfait le critère de soutien lexical."
                )

        state.decisions.append(f"verified_{len(valid_citations)}_citations")
        state.final_output = self._construct_output(state, valid_citations)
        self._record_node(state, "verify_evidence", t0)
        return state

    def decide(self, state: AgentState) -> AgentState:
        """Final decision node packaging structured AgentOutput."""
        t0 = time.perf_counter()
        if state.final_output is None:
            state.final_output = self._construct_output(state, citations=[])

        self._record_node(state, "decide", t0)
        return state

    def _construct_output(
        self, state: AgentState, citations: list[CitationItem]
    ) -> AgentOutput:
        """Build the final AgentOutput container."""
        elapsed = time.perf_counter() - state.start_time

        # Model revisions and prompt metadata
        bge_rev = getattr(self.searcher.text_embedder, "model_version", "unknown")
        clip_rev = getattr(self.searcher.visual_embedder, "model_version", "unknown")
        reranker_rev = (
            getattr(self.searcher.reranker, "model_version", "none")
            if self.searcher.reranker
            else "none"
        )
        prompt_ver = self.prompt_registry.get_prompt_version("answer_v1")

        # Ingest config hash from database if accessible
        config_hash = "unknown"
        try:
            with self.searcher.store.get_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT ingest_config_hash FROM documents "
                        "ORDER BY ingested_at DESC LIMIT 1;"
                    )
                    row = cur.fetchone()
                    if row and row.get("ingest_config_hash"):
                        config_hash = str(row["ingest_config_hash"])
        except Exception:
            pass

        meta = ExecutionMetadata(
            visited_nodes=list(state.visited_nodes),
            node_latencies=dict(state.node_latencies),
            total_duration_seconds=round(elapsed, 4),
            llm_calls=state.llm_call_count,
            tool_calls=state.tool_call_count,
            reformulations=state.reformulation_count,
            prompt_version=prompt_ver,
            llm_model=self.llm.model_name,
            llm_version=self.llm.model_version,
            bge_m3_revision=bge_rev,
            clip_revision=clip_rev,
            reranker_revision=reranker_rev,
            ingest_config_hash=config_hash,
        )

        # Status resolution
        if state.abstained_reason:
            status = "abstained"
            answer = f"Abstention opérationnelle : {state.abstained_reason}"
        elif state.clarification_question:
            status = "needs_clarification"
            answer = state.clarification_question
        else:
            status = "answered"
            answer = state.raw_answer or "Information technique validée."

        # Extract visual observations list
        vis_obs: list[str] = []
        if state.visual_analysis:
            if "visual_summary" in state.visual_analysis:
                vis_obs.append(str(state.visual_analysis["visual_summary"]))
            for comp in state.visual_analysis.get("observed_components", []):
                vis_obs.append(str(comp))

        return AgentOutput(
            status=status,
            answer=answer,
            citations=citations,
            established_facts=[c.provenance for c in citations if c.provenance],
            visual_observations=vis_obs,
            unconfirmed_hypotheses=list(state.unconfirmed_hypotheses),
            uncertainties=list(state.uncertainties),
            clarification_question=state.clarification_question,
            proposed_action=None,
            metadata=meta,
        )
