"""Tests for MCP tools and historical data integrity."""
from __future__ import annotations


def test_historical_tickets_exact_page7_text() -> None:
    """MockHistoryTool must carry the exact observation text from SAN-MAN-001 page 7."""
    from app.agent.tools import MockHistoryTool

    tool = MockHistoryTool()
    expected = {
        "INC-104": "Perte temporaire de chemin HBA1 ; surveillance",
        "INC-117": "Pre-alerte ; examen du groupe de protection",
        "INC-125": "Capacite a 88 % ; analyse de tendance",
        "INC-130": "Evenement non reproductible ; suivi",
    }
    ticket_map = {t["ticket_id"]: t for t in tool.records}
    for tid, expected_summary in expected.items():
        assert tid in ticket_map, f"Missing ticket {tid}"
        assert ticket_map[tid]["summary"] == expected_summary, (
            f"{tid}: got '{ticket_map[tid]['summary']}', expected '{expected_summary}'"
        )
        assert ticket_map[tid]["actions_taken"] == "", (
            f"{tid}: actions_taken should be empty, got '{ticket_map[tid]['actions_taken']}'"
        )


def test_mock_history_tool_search_returns_history_items() -> None:
    """search_history returns HistoryItem objects, not dicts."""
    from app.agent.tools import HistoryItem, MockHistoryTool

    tool = MockHistoryTool()
    results = tool.search_history("HBA1 chemin", limit=2)
    assert len(results) >= 1
    assert all(isinstance(r, HistoryItem) for r in results)
    assert results[0].ticket_id == "INC-104"
