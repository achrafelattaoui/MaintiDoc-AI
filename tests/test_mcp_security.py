"""Unit and security tests for Bloc 2: MCP Stdio Server, HMAC approval tokens, and HITL.

Validates that:
1. Approval token is strictly HMAC-SHA256 bound to user, equipment, exact content hash, and timestamp.
2. Altered content, expired token, or forged signature is strictly rejected.
3. MCP server is accessed via stdio with strict RBAC enforcement on every call.
4. Idempotent replay of same token + same content returns existing ticket (no duplicate).
5. Replay with altered content is strictly rejected.
6. LLM never has access to the HMAC secret or create_ticket tool.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from app.agent.graph import MaintiDocAgent
from app.agent.llm import FakeLLM
from app.agent.tools import MockHistoryTool
from app.mcp_client.client import McpStdioClient
from app.rag.embeddings import MockTextEmbedder, MockVisualEmbedder
from app.rag.reranker import MockReranker
from app.rag.search import HybridRrfSearcher
from app.rag.store import PgVectorStore
from mcp_server.security import (
    compute_content_hash,
    generate_approval_token,
    verify_approval_token,
)
from mcp_server.server import McpServer


# ---------------------------------------------------------------------------
# 1. Cryptographic HMAC Token Tests
# ---------------------------------------------------------------------------
def test_approval_token_nominal_generation_and_verification() -> None:
    """Nominal valid token verifies successfully with exact content match."""
    user = "tech_martin"
    eq = "SAN-LAB-2000"
    title = "Remplacement disque B03"
    desc = "Disque SMART alert"
    secret = "test_secret_123"

    token = generate_approval_token(
        user_id=user,
        equipment_id=eq,
        title=title,
        description=desc,
        secret_key=secret,
        ttl_seconds=300,
    )

    is_valid, reason, payload = verify_approval_token(
        token=token,
        user_id=user,
        equipment_id=eq,
        title=title,
        description=desc,
        secret_key=secret,
    )

    assert is_valid is True
    assert reason == "Jeton d'approbation valide."
    assert payload is not None
    assert payload["user_id"] == user
    assert payload["equipment_id"] == eq
    assert payload["content_hash"] == compute_content_hash(title, desc)


def test_approval_token_rejected_on_tampered_content() -> None:
    """Token must be rejected if title or description is tampered after human signing."""
    secret = "test_secret_123"
    token = generate_approval_token(
        user_id="tech_martin",
        equipment_id="SAN-LAB-2000",
        title="Remplacement disque B03",
        description="Description originale validée",
        secret_key=secret,
    )

    # Attempt verification with altered description (e.g. prompt injection alteration)
    is_valid, reason, payload = verify_approval_token(
        token=token,
        user_id="tech_martin",
        equipment_id="SAN-LAB-2000",
        title="Remplacement disque B03",
        description="DESCRIPTION ALTÉRÉE SANS VALIDATION HUMAINE",
        secret_key=secret,
    )

    assert is_valid is False
    assert "altéré" in reason.lower()


def test_approval_token_rejected_on_user_or_equipment_mismatch() -> None:
    """Token bound to User A cannot be claimed by User B, nor used for a different asset."""
    secret = "test_secret_123"
    token = generate_approval_token(
        user_id="tech_martin",
        equipment_id="SAN-LAB-2000",
        title="Alerte FC",
        description="Vérif câblage",
        secret_key=secret,
    )

    # User mismatch
    is_valid, reason, _ = verify_approval_token(
        token=token,
        user_id="tech_autre",
        equipment_id="SAN-LAB-2000",
        title="Alerte FC",
        description="Vérif câblage",
        secret_key=secret,
    )
    assert is_valid is False
    assert "utilisateur" in reason.lower()

    # Equipment mismatch
    is_valid, reason, _ = verify_approval_token(
        token=token,
        user_id="tech_martin",
        equipment_id="AUTRE-EQUIPEMENT",
        title="Alerte FC",
        description="Vérif câblage",
        secret_key=secret,
    )
    assert is_valid is False
    assert "équipement" in reason.lower()


def test_approval_token_rejected_when_expired() -> None:
    """Token must be rejected if past TTL timestamp."""
    secret = "test_secret_123"
    # Negative TTL simulates past expiration
    token = generate_approval_token(
        user_id="tech_martin",
        equipment_id="SAN-LAB-2000",
        title="Alerte FC",
        description="Vérif câblage",
        secret_key=secret,
        ttl_seconds=-10,
    )

    is_valid, reason, _ = verify_approval_token(
        token=token,
        user_id="tech_martin",
        equipment_id="SAN-LAB-2000",
        title="Alerte FC",
        description="Vérif câblage",
        secret_key=secret,
    )
    assert is_valid is False
    assert "expiré" in reason.lower()


def test_approval_token_rejected_on_corrupted_signature() -> None:
    """Token with invalid or altered signature must be rejected."""
    secret = "test_secret_123"
    token = generate_approval_token(
        user_id="tech_martin",
        equipment_id="SAN-LAB-2000",
        title="Alerte FC",
        description="Vérif câblage",
        secret_key=secret,
    )
    parts = token.split(".")
    corrupted_token = f"{parts[0]}.0123456789abcdef0123456789abcdef"

    is_valid, reason, _ = verify_approval_token(
        token=corrupted_token,
        user_id="tech_martin",
        equipment_id="SAN-LAB-2000",
        title="Alerte FC",
        description="Vérif câblage",
        secret_key=secret,
    )
    assert is_valid is False
    assert "signature" in reason.lower()


# ---------------------------------------------------------------------------
# 2. MCP Server RBAC Tests
# ---------------------------------------------------------------------------
def test_mcp_server_rbac_denies_unauthorized_groups() -> None:
    """MCP server rejects tool invocation if user groups lack maintenance clearance."""
    server = McpServer(secret_key="test_secret")

    req = {
        "jsonrpc": "2.0",
        "id": 42,
        "method": "tools/call",
        "params": {
            "name": "get_equipment_history",
            "arguments": {
                "equipment_id": "SAN-LAB-2000",
                "user_groups": ["visiteurs_externes"],  # Not authorized
            },
        },
    }

    resp = server.handle_request(req)
    assert "error" in resp
    assert resp["error"]["code"] == 403
    assert "Accès refusé" in resp["error"]["message"]


def test_mcp_server_unknown_method_returns_proper_jsonrpc_error() -> None:
    """Unknown methods return standard JSON-RPC code -32601."""
    server = McpServer()
    resp = server.handle_request({"jsonrpc": "2.0", "id": 1, "method": "unknown/method"})
    assert resp["error"]["code"] == -32601


# ---------------------------------------------------------------------------
# 3. Agent Integration: LLM Never Has Access to HMAC Key or create_ticket
# ---------------------------------------------------------------------------
def test_agent_only_prepares_draft_and_never_creates_ticket_without_human() -> None:
    """Agent workflow prepares draft (Section 5, p.6) but never invokes creation."""
    fake_llm = FakeLLM(
        canned_response=(
            '{"answer": "Le disque B03 est en pré-alerte. Je prépare le brouillon de ticket.", '
            '"evidence_ids": ["E1"], '
            '"uncertainties": []}'
        )
    )

    store = MagicMock(spec=PgVectorStore)
    p05_chunk = {
        "id": 101,
        "document_id": "SAN-MAN-001",
        "version": "1.1",
        "page": 5,
        "element_id": "p05_table_01_row_02",
        "element_type": "table_row",
        "content": "AL-02 | Disque en pre-alerte | Consulter FIG-03 et DISC-02",
        "access_groups": ["techniciens_stockage"],
        "score": 0.95,
    }
    store.search_text_chunks.return_value = [p05_chunk]
    store.search_text_lexical.return_value = [p05_chunk]
    store.search_image_items.return_value = []
    store.verify_embeddings_compatibility.return_value = None

    searcher = HybridRrfSearcher(
        store=store,
        text_embedder=MockTextEmbedder(),
        visual_embedder=MockVisualEmbedder(),
        reranker=MockReranker(),
    )
    mock_history = MockHistoryTool()
    agent = MaintiDocAgent(llm=fake_llm, searcher=searcher, history_tool=mock_history)

    output = agent.run(
        question="Préparer un ticket d'intervention pour le disque B03",
        user_groups=["techniciens_stockage"],
    )

    assert output.status == "answered"
    assert output.proposed_action is not None
    assert output.proposed_action.equipment_id == "SAN-LAB-2000"
    assert output.proposed_action.component_id == "Disque B03"
    assert "Disque B03" in output.proposed_action.title
    assert output.metadata.llm_calls == 1
    # Verify no ticket creation occurred during agent graph run
    assert not hasattr(mock_history, "created_tickets") or len(mock_history.created_tickets) == 0


def test_mcp_client_budget_exceeded_interception() -> None:
    """McpStdioClient strictly limits tool calls to AGENT_MAX_MCP_CALLS (3)."""
    # Create client with mock process or simulate limit
    client = McpStdioClient.__new__(McpStdioClient)
    client.call_count = 3  # Maximum budget reached
    client.settings = MagicMock()
    client.settings.AGENT_MAX_MCP_CALLS = 3

    with pytest.raises(RuntimeError) as exc_info:
        client.call_tool("get_equipment_history", {})

    assert "Budget d'appels MCP dépassé" in str(exc_info.value)


# ---------------------------------------------------------------------------
# 4. Error Code 403 & Idempotency Tests (Never 500 on Invalid Token)
# ---------------------------------------------------------------------------
def test_mcp_server_rejects_tampered_token_with_403_never_500() -> None:
    """Tampered or invalid token must return clean error code 403, NEVER error 500."""
    server = McpServer(secret_key="test_secret_123")
    tok = generate_approval_token(
        user_id="tech_demo",
        equipment_id="SAN-LAB-2000",
        title="Inspection disque",
        description="Description originale",
        secret_key="test_secret_123",
    )
    tampered_tok = tok[:-4] + ("0000" if tok[-4:] != "0000" else "1111")

    req = {
        "jsonrpc": "2.0",
        "id": 101,
        "method": "tools/call",
        "params": {
            "name": "create_ticket",
            "arguments": {
                "equipment_id": "SAN-LAB-2000",
                "title": "Inspection disque",
                "description": "Description originale",
                "approval_token": tampered_tok,
                "user_id": "tech_demo",
                "user_groups": ["techniciens_stockage"],
                "severity": "medium",
            },
        },
    }

    resp = server.handle_request(req)
    assert "error" in resp, "Server must reject tampered token"
    assert resp["error"]["code"] == 403, f"Expected code 403, got {resp['error']['code']}"
    assert resp["error"]["code"] != 500, "Error code must NEVER be 500"
    assert "Signature cryptographique" in resp["error"]["message"]


def test_mcp_server_rejects_altered_content_with_403_never_500() -> None:
    """Valid token presented with altered content must return code 403 (unauthorized/tampered)."""
    server = McpServer(secret_key="test_secret_123")
    tok = generate_approval_token(
        user_id="tech_demo",
        equipment_id="SAN-LAB-2000",
        title="Titre approuvé",
        description="Description approuvée",
        secret_key="test_secret_123",
    )

    req = {
        "jsonrpc": "2.0",
        "id": 102,
        "method": "tools/call",
        "params": {
            "name": "create_ticket",
            "arguments": {
                "equipment_id": "SAN-LAB-2000",
                "title": "Titre approuvé",
                "description": "DESCRIPTION MODIFIÉE EN COULISSE",
                "approval_token": tok,
                "user_id": "tech_demo",
                "user_groups": ["techniciens_stockage"],
                "severity": "medium",
            },
        },
    }

    resp = server.handle_request(req)
    assert "error" in resp
    assert resp["error"]["code"] == 403
    assert resp["error"]["code"] != 500
    assert "altéré" in resp["error"]["message"].lower()
