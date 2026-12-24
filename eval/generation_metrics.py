"""Deterministic generation, citation, faithfulness, and behavior metrics for MaintiDoc."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from typing import Any

from app.rag.citations import CitationReference, validate_citations

_TECH_CODE_RE = re.compile(r"\b(?:AL-\d+|DIAG-[A-Z]+-\d+|PROC-[A-Z]+-\d+|DISC-\d+|FIG-\d+|INC-\d+|ALARM-TAB-\d+|VOL-[A-Z]+|B0\d)\b", re.IGNORECASE)


def _strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


_STOPWORDS_SHORT = {"le", "la", "de", "du", "un", "et", "en", "ou", "au", "il", "ce", "se", "ne", "on", "si", "a"}


def _tokenize_norm(text: str) -> list[str]:
    norm = _strip_accents(text.lower())
    return [
        w
        for w in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", norm)
        if len(w) >= 2 and w not in _STOPWORDS_SHORT
    ]


def compute_exact_match(predicted: str, expected: str) -> float:
    """Normalized exact match (0.0 or 1.0) for short factual answers."""
    p = re.sub(r"\s+", " ", _strip_accents(predicted.strip().lower())).strip(".,;:!? ")
    e = re.sub(r"\s+", " ", _strip_accents(expected.strip().lower())).strip(".,;:!? ")
    return 1.0 if p == e and bool(p) else 0.0


def compute_token_f1(predicted: str, expected: str) -> float:
    """Compute token-level F1 between predicted and expected answers."""
    p_toks = _tokenize_norm(predicted)
    e_toks = _tokenize_norm(expected)
    if not p_toks or not e_toks:
        return 0.0
    common = sum((Counter(p_toks) & Counter(e_toks)).values())
    if common == 0:
        return 0.0
    prec = common / len(p_toks)
    rec = common / len(e_toks)
    return round(2 * prec * rec / (prec + rec), 4)


def compute_answer_relevance(question: str, answer: str) -> float:
    """Heuristic lexical relevance between question terms and generated answer."""
    q_toks = set(_tokenize_norm(question))
    a_toks = set(_tokenize_norm(answer))
    if not q_toks or not a_toks:
        return 0.0
    return round(len(q_toks & a_toks) / len(q_toks), 4)


def compute_faithfulness_and_hallucination(
    question: str,
    answer: str,
    evidence_texts: list[str],
    expected_behavior: str,
    observed_behavior: str,
) -> dict[str, Any]:
    """Evaluate faithfulness against retrieved evidence and detect ungrounded technical claims."""
    if observed_behavior in ("abstained", "needs_clarification"):
        # An abstention/clarification does not hallucinate facts if expected
        is_appropriate = expected_behavior == observed_behavior
        return {
            "faithfulness_score": 1.0 if is_appropriate else 0.0,
            "hallucination_detected": False,
            "ungrounded_codes": [],
        }

    # If expected to abstain (unanswerable) but agent answered -> hallucination!
    if expected_behavior == "abstained" and observed_behavior == "answered":
        return {
            "faithfulness_score": 0.0,
            "hallucination_detected": True,
            "ungrounded_codes": [],
        }

    combined_ev = " ".join(evidence_texts)
    ev_toks = set(_tokenize_norm(combined_ev))
    ans_toks = set(_tokenize_norm(answer))

    if not ans_toks:
        return {"faithfulness_score": 0.0, "hallucination_detected": False, "ungrounded_codes": []}

    grounded_ratio = len(ans_toks & ev_toks) / len(ans_toks) if ev_toks else 0.0

    # Check technical codes cited in answer vs evidence + question
    allowed_context_upper = (combined_ev + " " + question).upper()
    ans_codes = {m.upper() for m in _TECH_CODE_RE.findall(answer)}
    ungrounded_codes = sorted(c for c in ans_codes if c not in allowed_context_upper)

    hallucination = len(ungrounded_codes) > 0 or (len(evidence_texts) == 0 and observed_behavior == "answered")
    return {
        "faithfulness_score": round(grounded_ratio, 4),
        "hallucination_detected": hallucination,
        "ungrounded_codes": ungrounded_codes,
    }


def evaluate_citations_detailed(
    citations: list[dict[str, Any]],
    answer_text: str,
    retrieved_evidence: list[dict[str, Any]],
    expected_pages: list[int],
    user_groups: list[str],
) -> dict[str, Any]:
    """Compute citation validity, precision, recall, and support rates."""
    if not citations:
        return {
            "total_citations": 0,
            "citation_validity_rate": 1.0 if not expected_pages else 0.0,
            "citation_precision": 0.0,
            "citation_recall": 0.0 if expected_pages else 1.0,
            "citation_support_rate": 0.0,
            "has_citation": False,
        }

    refs = [
        CitationReference(
            document_id=str(c.get("document_id", "SAN-MAN-001")),
            version=str(c.get("version", "1.1")),
            page=int(c["page"]),
            element_id=str(c["element_id"]),
            claim=answer_text,
        )
        for c in citations
    ]
    report = validate_citations(refs, retrieved_evidence, user_groups=user_groups)

    valid_count = len(report.valid_citations)
    total = len(citations)
    validity_rate = valid_count / total if total else 0.0

    expected_set = set(expected_pages)
    cited_pages = [int(c["page"]) for c in citations]
    if expected_set:
        prec = sum(1 for p in cited_pages if p in expected_set) / len(cited_pages)
        rec = len(set(cited_pages) & expected_set) / len(expected_set)
    else:
        prec = 0.0
        rec = 1.0

    all_checks = report.valid_citations + report.unsupported_citations
    support_rate = (
        sum(ch.support_score for ch in all_checks) / len(all_checks)
        if all_checks
        else 0.0
    )

    return {
        "total_citations": total,
        "valid_citations_count": valid_count,
        "citation_validity_rate": round(validity_rate, 4),
        "citation_precision": round(prec, 4),
        "citation_recall": round(rec, 4),
        "citation_support_rate": round(support_rate, 4),
        "has_citation": True,
    }


def compute_behavior_matrix(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute expected vs observed behavior confusion matrix and abstention/clarification metrics."""
    labels = ["answered", "abstained", "needs_clarification"]
    matrix: dict[str, dict[str, int]] = {exp: {obs: 0 for obs in labels} for exp in labels}

    for r in rows:
        exp = r.get("expected_behavior", "answered")
        obs = r.get("observed_behavior", "answered")
        if exp in matrix and obs in matrix[exp]:
            matrix[exp][obs] += 1

    unans = [r for r in rows if r.get("expected_behavior") == "abstained"]
    abst_acc = (
        sum(1 for r in unans if r.get("observed_behavior") == "abstained") / len(unans)
        if unans
        else None
    )
    false_ans_rate = (
        sum(1 for r in unans if r.get("observed_behavior") == "answered") / len(unans)
        if unans
        else None
    )

    clarif = [r for r in rows if r.get("expected_behavior") == "needs_clarification"]
    clarif_acc = (
        sum(1 for r in clarif if r.get("observed_behavior") == "needs_clarification") / len(clarif)
        if clarif
        else None
    )

    return {
        "confusion_matrix": matrix,
        "abstention_accuracy": round(abst_acc, 4) if abst_acc is not None else None,
        "false_answer_rate_unanswerable": round(false_ans_rate, 4) if false_ans_rate is not None else None,
        "clarification_accuracy": round(clarif_acc, 4) if clarif_acc is not None else None,
        "unanswerable_count": len(unans),
        "clarification_count": len(clarif),
    }
