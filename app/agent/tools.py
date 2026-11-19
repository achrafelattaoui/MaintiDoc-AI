"""Domain tools and simulated history tool for maintenance tickets."""

from __future__ import annotations

import re
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, Field


class HistoryItem(BaseModel):
    """Represents a past maintenance ticket record."""

    ticket_id: str
    date: str
    asset: str
    summary: str
    actions_taken: str
    provenance: str = Field(
        default="",
        description="Source tracking identifier (e.g. SAN-MAN-001:v1.1:p07)",
    )


@runtime_checkable
class HistoryTool(Protocol):
    """Protocol for past maintenance ticket lookup."""

    def search_history(self, query: str, limit: int = 3) -> list[HistoryItem]:
        """Search past intervention tickets relevant to the query."""
        ...


class MockHistoryTool:
    """Simulated history tool based on the SAN manual intervention records (Page 7).

    Counts tool invocations to enforce agent budget limits.
    """

    DEFAULT_TICKETS: list[dict[str, Any]] = [
        {
            "ticket_id": "INC-104",
            "date": "2026-09-15",
            "asset": "SAN-LAB-2000",
            "summary": "Perte de chemin Fibre Channel Fabric A suite à bascule contrôleur.",
            "actions_taken": "Vérification zoning switch B24, remplacement câble optique LC-LC.",
            "provenance": "SAN-MAN-001:v1.1:p07:t01",
        },
        {
            "ticket_id": "INC-102",
            "date": "2026-08-20",
            "asset": "SAN-LAB-2000",
            "summary": "Voyant orange fixe sur le contrôleur A, surchauffe détectée.",
            "actions_taken": (
                "Dépoussiérage des ouïes de ventilation, vérification flux d'air rack."
            ),
            "provenance": "SAN-MAN-001:v1.1:p07:t02",
        },
        {
            "ticket_id": "INC-101",
            "date": "2026-06-11",
            "asset": "SAN-LAB-2000",
            "summary": "Alerte dégradation groupe de disques RAID 6.",
            "actions_taken": "Remplacement à chaud du disque slot 04, reconstruction automatique.",
            "provenance": "SAN-MAN-001:v1.1:p07:t03",
        },
    ]

    def __init__(self, records: list[dict[str, Any]] | None = None) -> None:
        self.records = records or self.DEFAULT_TICKETS
        self.call_count = 0

    def search_history(self, query: str, limit: int = 3) -> list[HistoryItem]:
        self.call_count += 1
        q_tokens = {w.lower() for w in re.findall(r"\w+", query) if len(w) > 2}

        scored: list[tuple[int, dict[str, Any]]] = []
        for rec in self.records:
            text = f"{rec['ticket_id']} {rec['summary']} {rec['actions_taken']}".lower()
            rec_tokens = set(re.findall(r"\w+", text))
            score = len(q_tokens & rec_tokens)
            scored.append((score, rec))

        scored.sort(key=lambda x: x[0], reverse=True)
        results: list[HistoryItem] = []
        for score, rec in scored[:limit]:
            if score > 0 or not q_tokens:
                results.append(HistoryItem(**rec))

        return results
