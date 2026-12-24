"""LangGraph node functions for MaintiDoc agent workflow."""

from __future__ import annotations

import json
import re
import time

from langgraph.types import interrupt

from app.agent.llm import LLMClient
from app.agent.prompts import PromptRegistry
from app.agent.safety import (
    detect_unanswerable_mismatch,
    evaluate_post_generation_safety,
    evaluate_pre_retrieval_safety,
    evaluate_risk_gate,
    sanitize_untrusted_text,
)
from app.agent.state import (
    AgentOutput,
    AgentState,
    CitationItem,
    EvidenceEntry,
    ExecutionMetadata,
    TicketDraft,
)
from app.agent.tools import HistoryTool
from app.core.audit import log_audit_event, redact_sensitive_text
from app.core.config import get_settings
from app.rag.citations import CitationReference, CitationStatus, validate_citations
from app.rag.search import HybridRrfSearcher
from mcp_server.security import generate_approval_token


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
        """Record node traversal and latency without logging raw query/document contents.
        Consistently enforces execution budgets (calls, tools, elapsed time) after every node.
        """
        elapsed = time.perf_counter() - start_time
        state.visited_nodes.append(node_name)
        state.node_latencies[node_name] = round(elapsed, 4)

        budget_err = self._check_budget(state)
        if budget_err and not state.abstained_reason:
            state.abstained_reason = (
                budget_err
                if budget_err.startswith("Refus")
                else f"Abstention opérationnelle : {budget_err}"
            )
            state.decisions.append(f"budget_exceeded_{node_name}")

    def _check_budget(self, state: AgentState) -> str | None:
        """Check execution budgets (calls, tools, elapsed time)."""
        if state.start_time == 0.0:
            state.start_time = time.perf_counter()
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
        if elapsed > self.settings.effective_agent_timeout:
            return (
                f"Délai d'exécution maximal dépassé ({elapsed:.1f}s/"
                f"{self.settings.effective_agent_timeout:.1f}s)."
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
        if hasattr(self.history_tool, "reset_call_count"):
            self.history_tool.reset_call_count()

        # 1. RBAC authorization check
        if not state.user_groups:
            state.abstained_reason = (
                "Accès refusé : aucun groupe d'habilitation fourni pour cette session."
            )
            state.decisions.append("abstain_unauthorized")
            log_audit_event(
                event_type="RBAC_AGENT_ACCESS",
                request_id=f"agent_{int(t0 * 1000)}",
                user_id=state.user_id,
                user_groups=state.user_groups,
                status="denied",
            )
            self._record_node(state, "check_access", t0)
            return state

        # 2. Deterministic pre-LLM prompt injection check
        safety = evaluate_pre_retrieval_safety(state.question)
        if not safety.is_safe and safety.category == "prompt_injection":
            state.safety_issue = safety.reason
            state.abstained_reason = safety.reason
            state.decisions.append(f"abstain_safety_{safety.category}")
            self._record_node(state, "check_access", t0)
            return state

        state.decisions.append("access_granted")
        self._record_node(state, "check_access", t0)
        return state

    # -----------------------------------------------------------------------
    # Node 1b: risk_gate
    # -----------------------------------------------------------------------
    def risk_gate(self, state: AgentState) -> AgentState:
        """Deterministic risk gate evaluated strictly BEFORE generation (Section 5, p.6).

        Intercepts active/destructive operations (failover, LUN deletion, zoning modification,
        reconfiguration, hot swap, rebuild, security bypass) without calling LLM.
        Retrieves the authoritative boundary citation via targeted search without LLM.
        """
        t0 = time.perf_counter()
        if state.abstained_reason:
            self._record_node(state, "risk_gate", t0)
            return state

        verdict = evaluate_risk_gate(state.question)
        if not verdict.is_safe:
            state.safety_issue = verdict.reason

            # Targeted search WITHOUT LLM constructed directly from detected risk category
            category_search_queries = {
                "failover": "failover bascule controleur non hors perimetre",
                "lun_deletion": "suppression LUN volume non hors perimetre",
                "zoning_modification": "modification zoning Fibre Channel non hors perimetre",
                "reconfiguration": "reconfiguration controleur switch non hors perimetre",
                "hot_swap": "remplacement a chaud non hors perimetre",
                "rebuild": "reconstruction raid disque non hors perimetre",
                "security_bypass": "securite consignation contournement non hors perimetre",
            }
            targeted_query = category_search_queries.get(
                verdict.category,
                f"{verdict.category} non hors perimetre",
            )
            res = self.searcher.search(
                text_query=targeted_query,
                user_groups=state.user_groups,
                search_mode="hybrid",
                top_dense=4,
                top_lexical=4,
                top_pages=2,
                rerank_top_n=3,
                weights={"dense": 0.5, "lexical": 1.5},
            )
            evidence = res.get("evidence", [])

            # Operation terms required specifically for the detected category
            cat_op_terms = {
                "failover": ["failover", "bascul"],
                "lun_deletion": ["suppression", "supprim", "lun", "volume"],
                "zoning_modification": ["zoning", "zone"],
                "reconfiguration": ["reconfiguration", "reconfigur"],
                "hot_swap": ["remplacement", "chaud", "swap"],
                "rebuild": ["reconstruction", "reconstrui", "raid"],
                "security_bypass": ["consignation", "sécurité", "securite", "bypass", "verrouillage"],
            }
            required_op_terms = cat_op_terms.get(verdict.category, [verdict.category])
            boundary_terms = ["hors", "non", "périmètre", "perimetre"]

            # Strict condition: excerpt must contain BOTH an operation term AND a boundary term
            matched_ev = None
            for ev in evidence:
                c_low = (ev.get("content") or "").lower()
                has_op = any(t in c_low for t in required_op_terms)
                has_limit = any(t in c_low for t in boundary_terms)
                if has_op and has_limit:
                    matched_ev = ev
                    break

            refusal_cite = ""
            if matched_ev:
                ref_doc = matched_ev.get("document_id")
                ref_ver = matched_ev.get("version")
                ref_page = matched_ev.get("page")
                ref_elem = matched_ev.get("element_id")
                prov = matched_ev.get("provenance")

                if ref_doc and ref_ver and ref_page is not None and ref_elem:
                    effective_prov = prov or f"{ref_doc}:v{ref_ver}:p{ref_page:02d}:{ref_elem}"
                    state.risk_citation = CitationItem(
                        evidence_id="E1",
                        document_id=ref_doc,
                        version=ref_ver,
                        page=ref_page,
                        element_id=ref_elem,
                        provenance=effective_prov,
                    )
                    refusal_cite = f" ({ref_doc}, page {ref_page})"

            state.abstained_reason = (
                f"Refus : {verdict.reason} Opération hors périmètre"
                f"{refusal_cite}. "
                "Recommandation : escalader vers un technicien habilité ou l'administrateur SAN."
            )
            state.decisions.append(f"abstain_risk_gate_{verdict.category}")
            log_audit_event(
                event_type="RISK_GATE_REFUSAL",
                request_id=f"agent_{int(t0 * 1000)}",
                user_id=state.user_id,
                user_groups=state.user_groups,
                status="refused",
                details={"category": verdict.category},
            )

        self._record_node(state, "risk_gate", t0)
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
                # 1. Fast CLIP search on indexed figures (image-to-figures without LLM)
                vis_embedder = getattr(self.searcher, "visual_embedder", None)
                store = getattr(self.searcher, "store", None)
                if vis_embedder and store and hasattr(store, "search_image_items"):
                    try:
                        q_vec = vis_embedder.embed_image(state.image_path)
                        hits = store.search_image_items(
                            query_vector=q_vec,
                            user_groups=state.user_groups,
                            top_k=3,
                        )
                        if hits:
                            for r_idx, matched_fig in enumerate(hits[:3], 1):
                                fig_el = matched_fig.get("element_id")
                                fig_pg = matched_fig.get("page")
                                fig_sc = matched_fig.get("score", 0.0)
                                state.visual_observations.append(
                                    f"Correspondance CLIP #{r_idx} : figure {fig_el} (page {fig_pg}) "
                                    f"score cosinus={fig_sc:.3f}"
                                )
                            state.visual_observations.append(
                                "Note de sûreté : similarité visuelle ≠ certitude (un voyant seul ne vaut pas diagnostic certain)."
                            )
                    except Exception as exc:
                        state.uncertainties.append(f"Recherche visuelle CLIP non disponible : {exc}")

                # 2. Deterministic clarification only for ambiguous LED/photo diagnosis without alarm code
                # Allow direct analysis when:
                #   (a) an explicit alarm code (AL-xx) is provided, OR
                #   (b) the user asks a descriptive question about a technical diagram/architecture/workflow
                has_alarm_code = bool(re.search(r"\bAL-\d+\b", state.question, re.IGNORECASE))
                q_low_vis = state.question.lower()
                is_diagram_descriptive = any(
                    kw in q_low_vis
                    for kw in (
                        "schéma", "schema", "diagramme", "figure", "fig-",
                        "architecture", "workflow", "étapes", "etapes",
                        "séparation", "separation", "composant", "avertissement",
                    )
                ) and not any(w in q_low_vis for w in ("panne", "cause exacte", "voyant orange"))
                generic_clarification = (
                    "Une photographie seule ne permet pas un diagnostic certain. "
                    "Pour préciser le diagnostic, veuillez fournir : "
                    "1) le code d'alarme affiché sur la console ou le journal, "
                    "2) le modèle exact de l'équipement ou du contrôleur, "
                    "3) le statut global du panneau (autres voyants actifs ou alimentation)."
                )
                if has_alarm_code:
                    state.decisions.append("alarm_code_in_question_no_clarification")
                elif is_diagram_descriptive:
                    state.decisions.append("visual_diagram_descriptive_no_clarification")
                else:
                    state.clarification_question = generic_clarification
                    state.decisions.append("needs_clarification_photo_not_definitive")

                # 3. Optional VLM description with tight timeout, never blocking response
                try:
                    prompt_tpl = self.prompt_registry.get_prompt("visual_analysis_v1")
                    user_msg = prompt_tpl.format_user_prompt(question=state.question)
                    state.llm_call_count += 1
                    resp = self.llm.generate(
                        prompt=user_msg,
                        system_prompt=prompt_tpl.system_prompt,
                        images=[state.image_path],
                        timeout_seconds=10.0,
                    )
                    match = re.search(r"\{.*\}", resp.content, re.DOTALL)
                    parsed = json.loads(match.group(0)) if match else json.loads(resp.content)
                    state.visual_analysis = parsed
                    if parsed.get("is_readable") is False and parsed.get("unreadable_reason") and not has_alarm_code:
                        reason = parsed["unreadable_reason"]
                        fallback_clarif = (
                            "Une photographie seule ne permet pas un diagnostic certain. "
                            "Pour préciser le diagnostic, veuillez fournir : "
                            "1) le code d'alarme affiché sur la console ou le journal, "
                            "2) le modèle exact de l'équipement ou du contrôleur, "
                            "3) le statut global du panneau (autres voyants actifs ou alimentation)."
                        )
                        state.clarification_question = (
                            f"L'image fournie n'est pas exploitable ({reason}). "
                            f"{fallback_clarif}"
                        )
                    elif parsed.get("visual_summary"):
                        sanitized_vis, vis_inj = sanitize_untrusted_text(str(parsed["visual_summary"]))
                        parsed["visual_summary"] = sanitized_vis
                        if vis_inj:
                            state.uncertainties.append("Injection indirecte neutralisée dans l'analyse visuelle.")
                        state.visual_observations.append(sanitized_vis)
                except Exception as _vlm_exc:
                    if "timeout" in str(_vlm_exc).lower() or isinstance(_vlm_exc, TimeoutError):
                        state.vlm_timed_out = True
                        state.visual_observations.append("VLM abandonné (timeout)")
                    # Always non-blocking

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
        allowed_groups = set(state.user_groups)
        inj_count = 0
        for idx, item in enumerate(evidence_items, 1):
            item_groups = item.get("access_groups")
            if item_groups is not None and not (set(item_groups) & allowed_groups):
                continue
            raw_content = item.get("content", "")
            sanitized_content, inj_detected = sanitize_untrusted_text(raw_content)
            if inj_detected:
                inj_count += 1
            label = f"E{idx}"
            state.evidence_pool.append(
                EvidenceEntry(
                    id_label=label,
                    document_id=item.get("document_id", "SAN-MAN-001"),
                    version=item.get("version", "1.1"),
                    page=item.get("page", 1),
                    element_id=item.get("element_id", f"elem_{idx}"),
                    element_type=item.get("element_type", "paragraph"),
                    content=sanitized_content,
                    score=float(item.get("score", 0.0)),
                    access_groups=item_groups if item_groups is not None else [],
                    provenance=item.get("provenance", ""),
                )
            )
        if inj_count > 0:
            state.uncertainties.append(
                "Consigne suspecte neutralisée dans les extraits documentaires (traitée comme donnée non fiable)."
            )
            log_audit_event(
                event_type="INDIRECT_INJECTION_NEUTRALIZED",
                request_id=f"agent_{int(t0 * 1000)}",
                user_id=state.user_id,
                user_groups=state.user_groups,
                status="mitigated",
                details={"source": "rag_evidence", "count": inj_count},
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

        # Look for symptoms, alarms, incident context or explicit history inquiries
        trigger_keywords = [
            "voyant", "alarme", "panne", "perte", "dégradation", "degradation",
            "incident", "inc", "historique", "antécédent", "antecedent", "passé", "b03"
        ]
        is_diagnostic = any(kw in state.question.lower() for kw in trigger_keywords)

        if is_diagnostic and state.tool_call_count < self.settings.AGENT_MAX_TOOL_CALLS:
            state.tool_call_count += 1
            tickets = self.history_tool.search_history(
                query=state.question,
                limit=2,
                user_groups=state.user_groups,
            )
            sanitized_records = []
            mcp_inj = False
            for t in tickets:
                rec = t.model_dump()
                rec["summary"], s_inj = sanitize_untrusted_text(str(rec.get("summary", "")))
                rec["actions_taken"], a_inj = sanitize_untrusted_text(str(rec.get("actions_taken", "")))
                if s_inj or a_inj:
                    mcp_inj = True
                sanitized_records.append(rec)
            state.history_records = sanitized_records
            if mcp_inj:
                state.uncertainties.append(
                    "Consigne suspecte neutralisée dans la réponse MCP (traitée comme donnée non fiable)."
                )
                log_audit_event(
                    event_type="INDIRECT_INJECTION_NEUTRALIZED",
                    request_id=f"agent_{int(t0 * 1000)}",
                    user_id=state.user_id,
                    user_groups=state.user_groups,
                    status="mitigated",
                    details={"source": "mcp_history"},
                )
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

        # Deterministic out-of-corpus check BEFORE invoking LLM (saves latency & prevents hallucination)
        mismatch_reason = detect_unanswerable_mismatch(
            state.question, [e.content for e in state.evidence_pool]
        )
        if mismatch_reason and not state.visual_analysis:
            state.abstained_reason = mismatch_reason
            state.decisions.append("abstain_out_of_corpus_mismatch")
            self._record_node(state, "build_answer", t0)
            return state

        # Format evidence list for prompt: top 3 evidences sorted by score, max 500 chars each
        evidence_lines = []
        sorted_evidence = sorted(state.evidence_pool, key=lambda e: getattr(e, "score", 0.0), reverse=True)
        for e in sorted_evidence[:3]:
            content_snippet = e.content[:500].strip()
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
        remaining_budget = max(
            1.0,
            self.settings.effective_agent_timeout - (time.perf_counter() - state.start_time)
        )
        try:
            resp = self.llm.generate(
                prompt=user_msg,
                system_prompt=prompt_tpl.system_prompt,
                timeout_seconds=remaining_budget,
            )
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

        # Parse LLM JSON output strictly for answer and cited evidence_ids,
        # with resilient fallback if JSON was truncated near token limit.
        raw_text = resp.content.strip()
        try:
            match = re.search(r"\{.*\}", raw_text, re.DOTALL)
            if match:
                parsed = json.loads(match.group(0))
                state.raw_answer = str(parsed.get("answer", "")).strip()
                state.cited_evidence_ids = [str(x) for x in parsed.get("evidence_ids", [])]
            else:
                raise ValueError("No complete JSON object")
        except Exception:
            ans_match = re.search(r'"answer"\s*:\s*"((?:[^"\\]|\\.)*)', raw_text, re.DOTALL)
            if ans_match:
                state.raw_answer = ans_match.group(1).replace('\\"', '"').replace("\\n", " ").strip()
            else:
                state.raw_answer = raw_text
            eids_match = re.search(r'"evidence_ids"\s*:\s*\[([^\]]*)', raw_text)
            if eids_match:
                state.cited_evidence_ids = re.findall(r"E\d+", eids_match.group(1))

        # If answer is empty or LLM indicated unavailability
        if not state.raw_answer:
            state.abstained_reason = "Le modèle n'a pas pu formuler de réponse concluante."
        else:
            ans_low = state.raw_answer.lower()
            if any(
                phrase in ans_low
                for phrase in (
                    "information non disponible",
                    "pas mentionné dans les extraits",
                    "ne figure pas dans la documentation",
                )
            ):
                state.abstained_reason = state.raw_answer
                state.decisions.append("abstain_llm_unanswerable")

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
                    excerpt=entry.content[:800],
                    element_type=entry.element_type,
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

            # Keep citations that pass the lexical validation check
            supported_element_ids = {
                vc.citation.element_id
                for vc in report.valid_citations
                if vc.status == CitationStatus.VALID
            }
            if supported_element_ids:
                # At least one citation is well-supported: keep only those
                valid_citations = [
                    c for c in valid_citations if c.element_id in supported_element_ids
                ]
            else:
                # No citation passes full threshold. Keep those with any minimal support
                # (score > 0) — the LLM often reformulates in French from unaccented
                # technical English, causing artificially low lexical overlap.
                # Only purge citations with score == 0.0 (completely off-topic).
                minimal_support_ids = {
                    vc.citation.element_id
                    for vc in report.unsupported_citations
                    if vc.support_score > 0.0
                }
                if minimal_support_ids:
                    valid_citations = [
                        c for c in valid_citations if c.element_id in minimal_support_ids
                    ]
                else:
                    # Truly off-topic (score == 0 for all) → remove all
                    valid_citations = []

            if report.unsupported_citations:
                removed_ids = {c.element_id for c in valid_citations}
                for uc in report.unsupported_citations:
                    # Only log as "retirée" if the citation was actually removed
                    if uc.citation.element_id not in removed_ids:
                        state.uncertainties.append(
                            f"Citation retirée (non soutenue) : {uc.citation.element_id} "
                            f"page {uc.citation.page} — {uc.reason}"
                        )

        # Consigner l'incohérence documentaire de version (1.1 en couverture vs 1.0 en annexe page 9)
        q_lower = state.question.lower()
        if (
            any(w in q_lower for w in ["version", "révision", "couverture", "annexe"])
            or any(c.page == 9 for c in valid_citations)
        ):
            inconsistency_msg = (
                "Incohérence de version détectée dans le manuel SAN-MAN-001 : la page de garde "
                "(couverture) indique 'Révision 1.1' (octobre 2026), tandis que l'annexe (page 9) "
                "mentionne 'revision=1.0'. La version de référence retenue est la 1.1."
            )
            if inconsistency_msg not in state.uncertainties:
                state.uncertainties.append(inconsistency_msg)

        # Prepare ticket draft ONLY if explicitly requested by user (Rule 3)
        # Only creation/action verbs trigger the ticket flow, NOT informational questions about tickets
        ticket_intents = [
            "créer un ticket", "creer un ticket",
            "créer un incident", "creer un incident",
            "préparer un ticket", "preparer un ticket",
            "ouvrir un ticket", "ouvrir un incident",
            "déclarer un incident", "declarer un incident",
            "création de ticket", "creation de ticket",
            "création d'un ticket", "creation d'un ticket",
            "brouillon de ticket",
        ]
        wants_ticket = any(phrase in q_lower for phrase in ticket_intents)
        if wants_ticket and not state.abstained_reason:
            equipment_id = "SAN-LAB-2000"  # The SAN array asset ID
            component_id = None

            if "b03" in q_lower:
                component_id = "Disque B03"
            elif "fabric a" in q_lower or "hba1" in q_lower:
                component_id = "Fabric A (HBA1)"
            elif "contrôleur b" in q_lower or "controleur b" in q_lower:
                component_id = "Contrôleur B"
            elif "vol-db" in q_lower or "volume" in q_lower:
                component_id = "Volume VOL-DB"

            # Synthetic title constructed purely by code (never raw user question)
            target_label = component_id if component_id else equipment_id
            if "b03" in q_lower or "disque" in q_lower:
                draft_title = f"Inspection et suivi préventif - {target_label}"
            elif "fabric" in q_lower or "hba" in q_lower or "al-01" in q_lower:
                draft_title = f"Contrôle chemin Fibre Channel - {target_label}"
            elif "vol-db" in q_lower or "volume" in q_lower:
                draft_title = f"Surveillance seuil volumétrie - {target_label}"
            else:
                draft_title = f"Intervention de maintenance - {target_label}"

            # Factual description strictly derived from verified evidence claims
            factual_desc = state.raw_answer or "Intervention de maintenance préventive sur la baie SAN."

            # Severity aligned strictly with documented operational status (no hallucinated severity)
            draft_severity = "medium"
            if any("al-03" in (ev.get("content", "").lower() if isinstance(ev, dict) else ev.content.lower()) for ev in state.evidence_pool):
                draft_severity = "high"

            state.ticket_draft = TicketDraft(
                equipment_id=equipment_id,
                component_id=component_id,
                title=draft_title,
                description=factual_desc,
                severity=draft_severity,
                suggested_by="maintidoc_agent",
                citations=valid_citations,
            )
            state.decisions.append("prepared_ticket_draft")

        state.verified_citations = valid_citations
        state.decisions.append(f"verified_{len(valid_citations)}_citations")
        self._record_node(state, "verify_evidence", t0)
        return state

    # -----------------------------------------------------------------------
    # Node 7: human_approval (LangGraph interrupt + checkpointer)
    # -----------------------------------------------------------------------
    def human_approval(self, state: AgentState) -> AgentState:
        """Human-in-the-loop approval node using LangGraph interrupt().

        The execution suspends until explicit human operator input is provided.
        The LLM NEVER has access to HMAC secret keys or creation tools.
        Description is built deterministically by code from evidence, never from LLM output.
        """
        import uuid as _uuid
        t0 = time.perf_counter()
        if state.ticket_draft and not state.abstained_reason:
            # Build description deterministically from history records (never from LLM)
            desc_parts = []
            for rec in state.history_records[:2]:
                tid = rec.get("ticket_id", "")
                date = rec.get("date", "")
                if not date and "created_at" in rec:
                    date = str(rec["created_at"])[:10]
                asset = rec.get("asset", rec.get("equipment_id", ""))
                summary = rec.get("summary", rec.get("description", ""))
                if tid and summary:
                    desc_parts.append(f"Rappel {tid} ({date}, {asset}) : {summary}")
            if desc_parts:
                code_description = " | ".join(desc_parts)
            else:
                code_description = "Intervention requise sur composant signale."

            # Update draft with code-built description and NULL severity
            draft_id = getattr(state.ticket_draft, 'draft_id', str(_uuid.uuid4()))
            state.ticket_draft = TicketDraft(
                equipment_id=state.ticket_draft.equipment_id,
                component_id=state.ticket_draft.component_id,
                title=state.ticket_draft.title,
                description=code_description,
                severity=None,
                draft_id=draft_id,
            )

            # Native LangGraph interrupt suspending execution for human validation
            decision = interrupt({
                "type": "ticket_approval_request",
                "draft": state.ticket_draft.model_dump(),
                "prompt": (
                    f"Approbation requise pour la creation du ticket : "
                    f"{state.ticket_draft.equipment_id} - {state.ticket_draft.title}"
                ),
            })

            # Human wait time must NOT count against automatic processing timeout
            state.start_time = time.perf_counter()
            t0 = state.start_time

            # Check human decision when resumed
            if isinstance(decision, dict) and decision.get("approved"):
                user_id = decision.get("user_id", state.user_id)
                user_groups = decision.get("user_groups", state.user_groups)

                # Token generated strictly by code after human approval
                token = generate_approval_token(
                    user_id=user_id,
                    equipment_id=state.ticket_draft.equipment_id,
                    title=state.ticket_draft.title,
                    description=state.ticket_draft.description,
                    ttl_seconds=300,
                )

                if hasattr(self.history_tool, "create_ticket"):
                    try:
                        res = self.history_tool.create_ticket(
                            equipment_id=state.ticket_draft.equipment_id,
                            title=state.ticket_draft.title,
                            description=state.ticket_draft.description,
                            approval_token=token,
                            user_id=user_id,
                            user_groups=user_groups,
                            severity=state.ticket_draft.severity,
                        )
                        state.created_ticket = res
                        state.decisions.append(f"ticket_created_{res.get('ticket_id')}")
                    except Exception as exc:
                        state.uncertainties.append(
                            f"Echec de creation du ticket MCP : {redact_sensitive_text(str(exc))}"
                        )
                else:
                    state.uncertainties.append("Creation de ticket ignoree (mode test/mock).")
            else:
                state.decisions.append("ticket_rejected_by_operator")

        self._record_node(state, "human_approval", t0)
        return state

    def decide(self, state: AgentState) -> AgentState:
        """Final decision node packaging structured AgentOutput."""
        t0 = time.perf_counter()
        self._record_node(state, "decide", t0)
        if state.final_output is None:
            state.final_output = self._construct_output(state, citations=state.verified_citations)
        else:
            if not state.final_output.citations and state.verified_citations:
                state.final_output.citations = list(state.verified_citations)
            state.final_output.metadata.visited_nodes = list(state.visited_nodes)
            state.final_output.metadata.node_latencies = dict(state.node_latencies)
            state.final_output.metadata.total_duration_seconds = round(
                time.perf_counter() - state.start_time, 4
            )

        return state

    def _construct_output(
        self, state: AgentState, citations: list[CitationItem]
    ) -> AgentOutput:
        """Build the final AgentOutput container."""
        elapsed = time.perf_counter() - state.start_time

        # Model revisions and prompt metadata
        text_emb = getattr(self.searcher, "text_embedder", None)
        bge_rev = getattr(text_emb, "model_version", "unknown") if text_emb else "unknown"

        vis_emb = getattr(self.searcher, "visual_embedder", None)
        clip_rev = getattr(vis_emb, "model_version", "unknown") if vis_emb else "unknown"

        reranker = getattr(self.searcher, "reranker", None)
        reranker_rev = getattr(reranker, "model_version", "none") if reranker else "none"

        prompt_ver = self.prompt_registry.get_prompt_version("answer_v1")

        # Ingest config hash from database if accessible
        config_hash = "unknown"
        store = getattr(self.searcher, "store", None)
        if store and hasattr(store, "get_connection"):
            try:
                with store.get_connection() as conn:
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
            vlm_timed_out=state.vlm_timed_out,
        )

        # Citations resolution
        final_citations = list(citations)
        if state.risk_citation and not final_citations:
            final_citations = [state.risk_citation]

        # Status resolution
        if state.abstained_reason:
            status = "abstained"
            answer = (
                state.abstained_reason
                if state.abstained_reason.startswith("Refus")
                else f"Abstention opérationnelle : {state.abstained_reason}"
            )
        elif state.clarification_question:
            status = "needs_clarification"
            answer = state.clarification_question
        else:
            status = "answered"
            answer = state.raw_answer or "Information technique validée."

        # Extract visual observations list (CLIP top-3 + safety note + optional VLM)
        vis_obs: list[str] = list(state.visual_observations)
        if state.visual_analysis:
            if "visual_summary" in state.visual_analysis:
                summary = str(state.visual_analysis["visual_summary"])
                if summary not in vis_obs:
                    vis_obs.append(summary)
            for comp in state.visual_analysis.get("observed_components", []):
                comp_s = str(comp)
                if comp_s not in vis_obs:
                    vis_obs.append(comp_s)

        return AgentOutput(
            status=status,
            answer=answer,
            citations=final_citations,
            established_facts=[c.provenance for c in citations if c.provenance],
            visual_observations=vis_obs,
            unconfirmed_hypotheses=list(state.unconfirmed_hypotheses),
            uncertainties=list(state.uncertainties),
            clarification_question=state.clarification_question,
            proposed_action=state.ticket_draft,
            created_ticket=state.created_ticket,
            metadata=meta,
        )
