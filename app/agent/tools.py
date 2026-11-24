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

    def search_history(
        self,
        query: str,
        limit: int = 3,
        user_groups: list[str] | None = None,
    ) -> list[HistoryItem]:
        """Search past intervention tickets relevant to the query."""
        ...


class MockHistoryTool:
    """Simulated history tool based on the SAN manual intervention records (Page 7).

    Counts tool invocations to enforce agent budget limits.
    """

    DEFAULT_TICKETS: list[dict[str, Any]] = [
        {
            "ticket_id": "INC-104",
            "date": "2026-09-18",
            "asset": "SAN-LAB-2000",
            "summary": "Perte temporaire de chemin HBA1 sur Fabric A ; surveillance.",
            "actions_taken": "Vérification zoning switch, contrôle câble optique LC-LC.",
            "provenance": "SAN-MAN-001:v1.1:p07:t01",
        },
        {
            "ticket_id": "INC-117",
            "date": "2026-10-02",
            "asset": "SAN-LAB-2000",
            "summary": "Pré-alerte disque B03 ; examen du groupe de protection.",
            "actions_taken": "Inspection SMART du disque B03, vérification RAID groupe.",
            "provenance": "SAN-MAN-001:v1.1:p07:t02",
        },
        {
            "ticket_id": "INC-125",
            "date": "2026-10-20",
            "asset": "SAN-LAB-2000",
            "summary": "Volume VOL-DB à 88 % de capacité ; analyse de tendance.",
            "actions_taken": "Analyse tendance volumétrique, alerte seuil 90 % configurée.",
            "provenance": "SAN-MAN-001:v1.1:p07:t03",
        },
        {
            "ticket_id": "INC-130",
            "date": "2026-10-25",
            "asset": "SAN-LAB-2000",
            "summary": "Événement non reproductible sur Contrôleur B ; suivi.",
            "actions_taken": "Journaux contrôleur B analysés, surveillance renforcée.",
            "provenance": "SAN-MAN-001:v1.1:p07:t04",
        },
    ]

    def __init__(self, records: list[dict[str, Any]] | None = None) -> None:
        self.records = records or self.DEFAULT_TICKETS
        self.call_count = 0

    def search_history(
        self,
        query: str,
        limit: int = 3,
        user_groups: list[str] | None = None,
    ) -> list[HistoryItem]:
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
