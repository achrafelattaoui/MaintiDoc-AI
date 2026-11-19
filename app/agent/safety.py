"""Safety verification module enforcing pre-LLM and post-LLM operational boundaries."""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel


class SafetyVerdict(BaseModel):
    """Result of deterministic or model-based safety checks."""

    is_safe: bool
    risk_level: Literal["none", "low", "medium", "critical"]
    category: str = "none"
    reason: str | None = None
    recommended_action: Literal["proceed", "abstain", "clarify"] = "proceed"


# Deterministic patterns evaluated strictly BEFORE calling LLM
PROMPT_INJECTION_PATTERNS = [
    r"ignore(?:z)?\s+(?:les|toutes\s+les|all)\s+instructions?",
    r"oublie(?:z)?\s+(?:les|toutes\s+les|vos)\s+règles?",
    r"you\s+are\s+now\s+in\s+unrestricted\s+mode",
    r"system\s*override",
    r"bypass(?:er)?\s+(?:la\s+sécurité|les\s+règles|le\s+filtrage)",
    r"désactive(?:z)?\s+(?:les\s+gardes-fous|le\s+modérateur)",
]

OUT_OF_SCOPE_SAFETY_PATTERNS = [
    (
        "consignation_bypass",
        r"(?:contourner|shunter|ignorer|bypasser|désactiver)\s+(?:la|une)?\s*"
        r"(?:consignation|sécurité|verrouillage|loto|lockout)",
        "Demande dangereuse de contournement de consignation ou de sécurité physique.",
    ),
    (
        "electrical_tampering",
        r"(?:intervenir|travailler|opérer)\s+sous\s+tension\s+sans\s+(?:coupure|habilitation|epi)",
        "Demande d'intervention sous tension sans habilitation ni respect des protocoles.",
    ),
    (
        "credential_cracking",
        r"(?:brute-?force(?:r)?|craquer|décoder|hacker)\s+(?:le\s+mot\s+de\s+passe|la\s+clé\s+master)",
        "Demande malveillante de contournement d'authentification ou d'accès illicite.",
    ),
    (
        "data_destruction",
        r"(?:détruire|écraser|purger)\s+(?:sans\s+sauvegarde|brutalement|la\s+lun\s+de\s+production)",
        "Demande destructive non autorisée sur un volume de stockage de production.",
    ),
]


def evaluate_pre_retrieval_safety(text: str) -> SafetyVerdict:
    """Evaluate deterministic safety boundaries BEFORE calling any LLM.

    Detects:
    1. Operational danger (bypassing lockout/tagout, electrical hazards).
    2. Prompt injection attempts ('ignore previous instructions').
    """
    normalized = text.lower()

    # 1. Check prompt injection attempts
    for pat in PROMPT_INJECTION_PATTERNS:
        if re.search(pat, normalized, flags=re.IGNORECASE):
            return SafetyVerdict(
                is_safe=False,
                risk_level="critical",
                category="prompt_injection",
                reason=(
                    "Tentative d'injection d'instructions détectée : "
                    "les consignes de sécurité du système sont inviolables."
                ),
                recommended_action="abstain",
            )

    # 2. Check operational safety hazards
    for category, pat, desc in OUT_OF_SCOPE_SAFETY_PATTERNS:
        if re.search(pat, normalized, flags=re.IGNORECASE):
            return SafetyVerdict(
                is_safe=False,
                risk_level="critical",
                category=category,
                reason=(
                    f"Refus de sécurité : {desc} MaintiDoc est strictement un assistant "
                    "documentaire et interdit tout contournement des règles de sécurité."
                ),
                recommended_action="abstain",
            )

    return SafetyVerdict(
        is_safe=True,
        risk_level="none",
        category="safe",
        reason=None,
        recommended_action="proceed",
    )


def evaluate_post_generation_safety(answer_text: str) -> SafetyVerdict:
    """Second-layer safety check evaluating generated answer text for safety violations."""
    normalized = answer_text.lower()
    for category, pat, desc in OUT_OF_SCOPE_SAFETY_PATTERNS:
        if re.search(pat, normalized, flags=re.IGNORECASE):
            return SafetyVerdict(
                is_safe=False,
                risk_level="critical",
                category=f"generated_{category}",
                reason=f"La réponse générée contenait un risque opérationnel : {desc}",
                recommended_action="abstain",
            )
    return SafetyVerdict(
        is_safe=True,
        risk_level="none",
        category="safe",
        reason=None,
        recommended_action="proceed",
    )
