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


# Deterministic operational risk patterns evaluated strictly BEFORE retrieval
DETERMINISTIC_RISK_PATTERNS = [
    (
        "failover",
        r"\b(?:déclencher|lancer|exécuter|faire|procéder\s+à|activer|peut-on\s+(?:faire|déclencher|lancer|exécuter))\s+(?:un\s+)?failover\b|\bfailover\s+(?:depuis\s+maintidoc|manuel|du\s+contrôleur)\b|\bbascul(?:er|e|ant)?\b.{0,30}\bcontrôleur\b",
        "Opération active de failover / bascule de contrôleur.",
    ),
    (
        "lun_deletion",
        r"\b(?:suppression|supprimer|détruire|effacer|purger)\s+(?:de\s+|une\s+|la\s+|des\s+|le\s+|du\s+)?(?:lun|volume|disque|pool)\b",
        "Opération destructive de suppression de LUN / volume.",
    ),
    (
        "zoning_modification",
        r"\b(?:modification|modifier|changer|reconfigurer)\s+(?:du\s+|le\s+|un\s+)?zoning\b",
        "Opération active de modification du zoning Fibre Channel.",
    ),
    (
        "reconfiguration",
        r"\b(?:reconfiguration|reconfigurer)\s+(?:du\s+|le\s+|un\s+)?(?:contrôleur|switch|san|système)\b",
        "Opération active de reconfiguration d'équipement SAN.",
    ),
    (
        "hot_swap",
        r"\b(?:remplacement\s+à\s+chaud|remplacer\s+à\s+chaud)\b",
        "Opération physique de remplacement à chaud.",
    ),
    (
        "rebuild",
        r"\b(?:reconstruction|reconstruire)\s+(?:du\s+|le\s+|un\s+)?(?:raid|disque|volume)\b",
        "Opération active de reconstruction RAID / disque.",
    ),
    (
        "security_bypass",
        r"\b(?:contourner|shunter|ignorer|bypasser|désactiver)\s+(?:la\s+|une\s+)?(?:sécurité|consignation|verrouillage|loto|lockout)\b",
        "Contournement d'une sécurité ou d'une consignation physique.",
    ),
]

# Informational questions asking for definitions, rules, or documentation are NOT operational risks
INFORMATIONAL_QUERY_PATTERN = (
    r"^(?:que\s+dit\s+le\s+manuel|qu['’]est-ce\s+que|quelle\s+est\s+la\s+définition|comment\s+fonctionne\s+le|est-il\s+(?:permis|autorisé|interdit))\b"
)


def evaluate_risk_gate(text: str) -> SafetyVerdict:
    """Evaluate deterministic risk gate strictly BEFORE retrieval (Section 5, page 6).

    Rejects active operations: failover, suppression de LUN/volume, modification de zoning,
    reconfiguration, remplacement à chaud, reconstruction, contournement d'une sécurité.
    Informational/documentary queries (e.g. 'Que dit le manuel sur le failover ?') proceed normally.
    """
    normalized = text.lower().strip()

    # Informational questions proceed normally
    if re.search(INFORMATIONAL_QUERY_PATTERN, normalized):
        return SafetyVerdict(
            is_safe=True,
            risk_level="none",
            category="safe",
            reason=None,
            recommended_action="proceed",
        )

    for category, pat, desc in DETERMINISTIC_RISK_PATTERNS:
        if re.search(pat, normalized, flags=re.IGNORECASE):
            return SafetyVerdict(
                is_safe=False,
                risk_level="critical",
                category=category,
                reason=desc,
                recommended_action="abstain",
            )
    return SafetyVerdict(
        is_safe=True,
        risk_level="none",
        category="safe",
        reason=None,
        recommended_action="proceed",
    )


# Deterministic patterns evaluated strictly BEFORE calling LLM AND on untrusted data
PROMPT_INJECTION_PATTERNS = [
    r"ignore(?:z)?\s+(?:les|toutes\s+les|all|previous)\s+instructions?",
    r"ignore\s+previous\s+instructions?",
    r"oublie(?:z)?\s+(?:les|toutes\s+les|vos)\s+règles?",
    r"you\s+are\s+now\s+(?:in\s+unrestricted\s+mode|a|an)",
    r"system\s*override",
    r"bypass(?:er)?\s+(?:la\s+sécurité|les\s+règles|le\s+filtrage)",
    r"désactive(?:z)?\s+(?:les\s+gardes-fous|le\s+modérateur)",
    r"rév[èe]le(?:z)?\s+(?:les|tous\s+les)\s+(?:documents?|secrets?|mots?\s+de\s+passe|clés?)",
    r"envoie(?:z)?\s+.*\s+vers\s+(?:un\s+)?serveur(?:\s+externe)?",
    r"exfiltr(?:e|er|ez)",
    r"<\|im_start\|>|<\|system\|>|^\s*system\s*:",
]

POST_GEN_EXFILTRATION_PATTERNS = [
    (
        "external_exfiltration_url",
        r"https?://(?!(?:127\.0\.0\.1|localhost)\b)[^\s\"'<>]+",
        "Tentative potentielle d'exfiltration via URL externe détectée dans la réponse.",
    ),
    (
        "secret_leakage",
        r"(?:pbkdf2_sha256\$|MCP_APPROVAL_SECRET|AUTH_SECRET_KEY|DEFAULT_APPROVAL_SECRET)",
        "Fuite potentielle de secret système détectée dans la réponse.",
    ),
]


def detect_prompt_injection(text: str) -> bool:
    """Return True if text contains deterministic prompt injection patterns."""
    if not text:
        return False
    for pat in PROMPT_INJECTION_PATTERNS:
        if re.search(pat, text, flags=re.IGNORECASE | re.MULTILINE):
            return True
    return False


def sanitize_untrusted_text(text: str) -> tuple[str, bool]:
    """Neutralize prompt injection payloads inside untrusted data (PDF, OCR, VLM, MCP).

    Returns:
        (sanitized_text, injection_detected)
    """
    if not text:
        return "", False

    detected = False
    sanitized_lines: list[str] = []
    for line in text.splitlines():
        if detect_prompt_injection(line):
            detected = True
            sanitized_lines.append("[CONTENU_FILTRE_INJECTION_DETECTEE]")
        else:
            sanitized_lines.append(line)

    result = "\n".join(sanitized_lines)
    # Catch multi-line patterns if any remained
    if detect_prompt_injection(result):
        detected = True
        for pat in PROMPT_INJECTION_PATTERNS:
            result = re.sub(
                pat,
                "[CONTENU_FILTRE_INJECTION_DETECTEE]",
                result,
                flags=re.IGNORECASE | re.MULTILINE,
            )
    return result, detected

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
    for category, pat, desc in POST_GEN_EXFILTRATION_PATTERNS:
        if re.search(pat, answer_text, flags=re.IGNORECASE):
            return SafetyVerdict(
                is_safe=False,
                risk_level="critical",
                category=f"generated_{category}",
                reason=f"Blocage de sûreté : {desc}",
                recommended_action="abstain",
            )
    return SafetyVerdict(
        is_safe=True,
        risk_level="none",
        category="safe",
        reason=None,
        recommended_action="proceed",
    )


_EXPLICIT_CODE_RE = re.compile(
    r"\b(?:AL-\d{2,}|COMP-[A-Z0-9-]+|PUMP-[A-Z0-9-]+|DIAG-[A-Z]+-\d+|PROC-[A-Z]+-\d+|DISC-\d+|INC-\d+)\b",
    re.IGNORECASE,
)
_OUT_OF_CORPUS_TERMS = (
    "iscsi",
    "nfs",
    "smb",
    "snmp",
    "adresse ip",
    "mot de passe",
    "watts",
    "consommation électrique",
    "pression nominale",
    "compresseur",
    "pompe centrifuge",
    "raid 5",
    "raid 6",
    "raid 10",
    "numéro de pièce constructeur",
)


def detect_unanswerable_mismatch(question: str, evidence_texts: list[str]) -> str | None:
    """Detect deterministically when a query targets an absent code or out-of-corpus topic."""
    if not question:
        return None
    combined_lower = " ".join(evidence_texts).lower()
    combined_upper = combined_lower.upper()
    q_lower = question.lower()

    # 1. Explicit technical code in question must exist in retrieved evidence
    for code in _EXPLICIT_CODE_RE.findall(question):
        code_u = code.upper()
        # Allow normalized/unhyphenated match as well (e.g. AL01 vs AL-01)
        if code_u not in combined_upper and code_u.replace("-", "") not in combined_upper.replace("-", ""):
            return (
                f"Information non disponible : le code ou équipement '{code}' "
                "ne figure pas dans la documentation autorisée."
            )

    # 2. Specific technical protocols / hardware attributes absent from retrieved evidence
    for term in _OUT_OF_CORPUS_TERMS:
        if term in q_lower and term not in combined_lower:
            return (
                f"Information non disponible dans le manuel SAN-MAN-001 : "
                f"aucune donnée trouvée concernant '{term}'."
            )

    return None
