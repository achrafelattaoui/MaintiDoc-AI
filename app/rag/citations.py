"""Citation verification module for MaintiDoc.

Ensures every citation emitted by the system:
1. Actually exists in the retrieved evidence context.
2. Complies with the user's RBAC access permissions.
3. Semantically and lexically supports the specific claim.
"""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Any, Protocol

from pydantic import BaseModel, Field


class CitationStatus(StrEnum):
    """Status classification for a citation candidate."""

    VALID = "valid"
    NOT_RETRIEVED = "not_retrieved"
    UNAUTHORIZED = "unauthorized"
    UNSUPPORTED = "unsupported"


class CitationReference(BaseModel):
    """Structured representation of a citation emitted by the model."""

    document_id: str
    version: str = "1.1"
    page: int
    element_id: str
    claim: str = ""
    citation_tag: str | None = None


class CitationCheckResult(BaseModel):
    """Detailed audit result for an individual citation reference."""

    citation: CitationReference
    status: CitationStatus
    reason: str
    support_score: float = Field(default=0.0, ge=0.0, le=1.0)
    matching_evidence_id: str | None = None


class CitationValidationReport(BaseModel):
    """Comprehensive validation report for an entire response."""

    is_valid: bool
    total_citations: int
    valid_citations: list[CitationCheckResult] = Field(default_factory=list)
    not_retrieved_citations: list[CitationCheckResult] = Field(default_factory=list)
    unauthorized_citations: list[CitationCheckResult] = Field(default_factory=list)
    unsupported_citations: list[CitationCheckResult] = Field(default_factory=list)
    grounding_rate: float = Field(default=1.0, ge=0.0, le=1.0)
    verifier_type: str = "lexical_overlap"


class CitationSupportEvaluator(Protocol):
    """Protocol for checking whether cited evidence supports a claim."""

    def evaluate_support(
        self, claim: str, evidence_text: str
    ) -> tuple[bool, float, str]:
        """Check support between claim and evidence.

        Returns:
            Tuple of (is_supported, support_score, reason).
        """
        ...


class LexicalOverlapEvaluator:
    """First-level citation support verifier based on token coverage and keyword overlap."""

    def __init__(self, min_token_overlap: float = 0.25) -> None:
        self.min_token_overlap = min_token_overlap

    def _tokenize(self, text: str) -> set[str]:
        words = re.findall(r"\w+", text.lower())
        # Filter very short stopwords
        return {w for w in words if len(w) > 2}

    def evaluate_support(
        self, claim: str, evidence_text: str
    ) -> tuple[bool, float, str]:
        """Evaluate if the cited text contains key terms supporting the claim."""
        claim_tokens = self._tokenize(claim)
        evidence_tokens = self._tokenize(evidence_text)

        if not claim_tokens:
            # If claim has no substantial words, accept by default if evidence exists
            return True, 1.0, "Empty or trivial claim"

        common_tokens = claim_tokens & evidence_tokens
        overlap_ratio = len(common_tokens) / len(claim_tokens)

        # Detect technical acronyms/codes in claim (e.g. WWPN, MPIO, SAN-LAB, INC-104)
        acronyms = set(re.findall(r"\b[A-Z0-9-]{3,}\b", claim))
        if acronyms:
            evidence_upper = evidence_text.upper()
            found_acronyms = sum(1 for a in acronyms if a in evidence_upper)
            # If at least one specific technical code/ticket cited is present in the evidence
            if found_acronyms >= 1:
                overlap_ratio = max(overlap_ratio, 0.4 * (found_acronyms / len(acronyms)) + 0.2)

        is_supported = overlap_ratio >= self.min_token_overlap
        reason = (
            f"Token overlap: {overlap_ratio:.2f} ({len(common_tokens)}/{len(claim_tokens)} tokens)"
            if is_supported
            else f"Insufficient overlap: {overlap_ratio:.2f} < {self.min_token_overlap}"
        )
        return is_supported, round(min(overlap_ratio, 1.0), 4), reason


class LLMCitationVerifier:
    """Extension point for full LLM-based Natural Language Inference (NLI) verification.

    Reserved for agentic validation workflows in later phases.
    """

    def __init__(self, llm_client: Any = None) -> None:
        self.llm_client = llm_client

    def evaluate_support(
        self, claim: str, evidence_text: str
    ) -> tuple[bool, float, str]:
        """Verify claim entitlement via LLM structured prompt."""
        # Extension point: delegates to an NLI prompt or small classification model
        return True, 1.0, "LLM verification placeholder"


def parse_citations_from_text(text: str) -> list[CitationReference]:
    """Extract standard MaintiDoc citations formatted as [DOC:vX:pY:ELEM] or [pXX_elem]."""
    citations: list[CitationReference] = []

    # Pattern 1: Complete provenance [DOC-ID:v1.1:p03:element_id]
    pattern_full = re.compile(
        r"\[([A-Z0-9_-]+):v([0-9.]+):p(\d{1,3}):([A-Za-z0-9_-]+)\]"
    )
    for match in pattern_full.finditer(text):
        doc_id, version, page, elem_id = match.groups()
        citations.append(
            CitationReference(
                document_id=doc_id,
                version=version,
                page=int(page),
                element_id=elem_id,
                citation_tag=match.group(0),
            )
        )

    # Pattern 2: Short provenance [p03_table_01] or [page_02_text]
    pattern_short = re.compile(r"\[(p\d{2}_[a-z]+_\d{2}|page_\d{2}_text)\]")
    for match in pattern_short.finditer(text):
        elem_id = match.group(1)
        # Extract page number from element id
        p_match = re.search(r"\d{2}", elem_id)
        page = int(p_match.group(0)) if p_match else 1
        citations.append(
            CitationReference(
                document_id="SAN-MAN-001",
                version="1.1",
                page=page,
                element_id=elem_id,
                citation_tag=match.group(0),
            )
        )

    return citations


def validate_citations(
    citations: list[CitationReference],
    retrieved_evidence: list[dict[str, Any]],
    user_groups: list[str],
    evaluator: CitationSupportEvaluator | None = None,
) -> CitationValidationReport:
    """Audit citations against retrieved evidence and user authorization.

    Args:
        citations: List of citations to audit.
        retrieved_evidence: List of evidence items actually injected into context.
        user_groups: Authorized groups for the current session.
        evaluator: Support checker (defaults to LexicalOverlapEvaluator).

    Returns:
        Structured CitationValidationReport.
    """
    if evaluator is None:
        evaluator = LexicalOverlapEvaluator()

    # Index evidence by normalized key: (doc_id, page, element_id)
    evidence_by_key: dict[tuple[str, int, str], dict[str, Any]] = {}
    for ev in retrieved_evidence:
        d = ev.get("document_id", "")
        p = int(ev.get("page", 0))
        eid = ev.get("element_id") or ev.get("id") or ""
        evidence_by_key[(d, p, eid)] = ev
        # Also index by element_id alone as a secondary key
        evidence_by_key[("", p, eid)] = ev

    valid_list: list[CitationCheckResult] = []
    not_retrieved_list: list[CitationCheckResult] = []
    unauthorized_list: list[CitationCheckResult] = []
    unsupported_list: list[CitationCheckResult] = []

    for cit in citations:
        # Match evidence
        matched_ev = evidence_by_key.get((cit.document_id, cit.page, cit.element_id))
        if matched_ev is None:
            # Fallback by page and element_id
            matched_ev = evidence_by_key.get(("", cit.page, cit.element_id))

        if matched_ev is None:
            not_retrieved_list.append(
                CitationCheckResult(
                    citation=cit,
                    status=CitationStatus.NOT_RETRIEVED,
                    reason=(
                        f"Element '{cit.element_id}' (page {cit.page}) was not part "
                        "of the retrieved context."
                    ),
                    support_score=0.0,
                )
            )
            continue

        # Check authorization (RBAC)
        ev_groups = matched_ev.get("access_groups")
        if ev_groups is not None:
            if not set(ev_groups).intersection(set(user_groups)):
                unauthorized_list.append(
                    CitationCheckResult(
                        citation=cit,
                        status=CitationStatus.UNAUTHORIZED,
                        reason=(
                            f"User groups {user_groups} not authorized to access "
                            f"element '{cit.element_id}' requiring {ev_groups}."
                        ),
                        support_score=0.0,
                        matching_evidence_id=cit.element_id,
                    )
                )
                continue

        # Check support
        ev_text = matched_ev.get("content") or matched_ev.get("ocr_text") or ""
        is_supported, score, reason = evaluator.evaluate_support(cit.claim, ev_text)

        if not is_supported:
            unsupported_list.append(
                CitationCheckResult(
                    citation=cit,
                    status=CitationStatus.UNSUPPORTED,
                    reason=f"Claim is not supported by cited excerpt: {reason}",
                    support_score=score,
                    matching_evidence_id=cit.element_id,
                )
            )
        else:
            valid_list.append(
                CitationCheckResult(
                    citation=cit,
                    status=CitationStatus.VALID,
                    reason=f"Verified: {reason}",
                    support_score=score,
                    matching_evidence_id=cit.element_id,
                )
            )

    total = len(citations)
    valid_count = len(valid_list)
    grounding_rate = (valid_count / total) if total > 0 else 1.0
    is_valid = (
        len(not_retrieved_list) == 0
        and len(unauthorized_list) == 0
        and len(unsupported_list) == 0
    )

    return CitationValidationReport(
        is_valid=is_valid,
        total_citations=total,
        valid_citations=valid_list,
        not_retrieved_citations=not_retrieved_list,
        unauthorized_citations=unauthorized_list,
        unsupported_citations=unsupported_list,
        grounding_rate=round(grounding_rate, 4),
        verifier_type="lexical_overlap"
        if isinstance(evaluator, LexicalOverlapEvaluator)
        else "custom",
    )
