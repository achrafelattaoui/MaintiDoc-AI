#!/usr/bin/env python3
"""Standard I/O (stdio) Model Context Protocol (MCP) server for MaintiDoc.

Complies strictly with JSON-RPC 2.0 over stdio without opening any network ports.
Enforces strict RBAC on every tool invocation and HMAC-SHA256 human approval
verification on ticket creation.
"""

from __future__ import annotations

import json
import os
import sys
import time
from datetime import datetime, timezone
from typing import Any

import psycopg
from psycopg.rows import dict_row
from pydantic import BaseModel, Field, ValidationError

from mcp_server.security import (
    compute_idempotency_key,
    get_approval_secret,
    hash_token_identifier,
    verify_approval_token,
)

# Standard authorized groups for maintenance operations
AUTHORIZED_MAINTENANCE_GROUPS = {"techniciens_stockage", "responsables"}


class GetEquipmentHistoryArgs(BaseModel):
    equipment_id: str = Field(..., min_length=1, max_length=64)
    user_groups: list[str] = Field(..., min_length=1, max_length=20)
    limit: int = Field(default=5, ge=1, le=20)


class GetOpenTicketsArgs(BaseModel):
    equipment_id: str = Field(..., min_length=1, max_length=64)
    user_groups: list[str] = Field(..., min_length=1, max_length=20)


class CreateTicketArgs(BaseModel):
    equipment_id: str = Field(..., min_length=1, max_length=64)
    title: str = Field(..., min_length=1, max_length=256)
    description: str = Field(..., min_length=1, max_length=2000)
    approval_token: str = Field(..., min_length=10, max_length=2048)
    user_id: str = Field(..., min_length=1, max_length=64)
    user_groups: list[str] = Field(..., min_length=1, max_length=20)
    severity: str | None = Field(default=None, pattern="^(low|medium|high|critical)$")


def get_db_connection() -> psycopg.Connection:
    """Connect to PostgreSQL using configured environment variables."""
    host = os.getenv("POSTGRES_HOST", "127.0.0.1")
    port = int(os.getenv("POSTGRES_PORT", "5432"))
    dbname = os.getenv("POSTGRES_DB", "maintidoc")
    user = os.getenv("POSTGRES_USER", "maintidoc_user")
    password = os.getenv("POSTGRES_PASSWORD", "maintidoc_password")

    return psycopg.connect(
        host=host,
        port=port,
        dbname=dbname,
        user=user,
        password=password,
        row_factory=dict_row,
    )


def log_metadata(action: str, metadata: dict[str, Any]) -> None:
    """Log operation metadata to stderr (leaving stdout clean for JSON-RPC stdio transport).

    Strict rule: logs metadata ONLY (IDs, timestamps, durations, statuses), never raw document or prompt texts.
    """
    ts = datetime.now(timezone.utc).isoformat()
    meta_str = " ".join(f"{k}={v}" for k, v in metadata.items())
    sys.stderr.write(f"[{ts}] [MCP_SERVER] {action} {meta_str}\n")
    sys.stderr.flush()


class McpServer:
    """Stdio-based JSON-RPC 2.0 server providing maintenance tools."""

    def __init__(self, secret_key: str | None = None) -> None:
        self.secret_key = secret_key if secret_key is not None else get_approval_secret()

    def handle_request(self, req: dict[str, Any]) -> dict[str, Any]:
        """Process incoming JSON-RPC 2.0 message."""
        req_id = req.get("id")
        method = req.get("method")
        params = req.get("params", {})

        if not method:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32600, "message": "Invalid Request: method is missing"},
            }

        # 1. MCP Protocol discovery
        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "serverInfo": {"name": "maintidoc-mcp-server", "version": "1.0.0"},
                    "capabilities": {"tools": {}},
                },
            }

        if method == "tools/list":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "tools": [
                        {
                            "name": "get_equipment_history",
                            "description": "Consult past maintenance tickets for an asset.",
                            "inputSchema": {
                                "type": "object",
                                "properties": {
                                    "equipment_id": {"type": "string"},
                                    "user_groups": {"type": "array", "items": {"type": "string"}},
                                    "limit": {"type": "integer", "default": 5},
                                },
                                "required": ["equipment_id", "user_groups"],
                            },
                        },
                        {
                            "name": "get_open_tickets",
                            "description": "Retrieve active or open incidents for an asset.",
                            "inputSchema": {
                                "type": "object",
                                "properties": {
                                    "equipment_id": {"type": "string"},
                                    "user_groups": {"type": "array", "items": {"type": "string"}},
                                },
                                "required": ["equipment_id", "user_groups"],
                            },
                        },
                        {
                            "name": "create_ticket",
                            "description": "Create a new maintenance ticket after explicit human approval.",
                            "inputSchema": {
                                "type": "object",
                                "properties": {
                                    "equipment_id": {"type": "string"},
                                    "title": {"type": "string"},
                                    "description": {"type": "string"},
                                    "approval_token": {"type": "string"},
                                    "user_id": {"type": "string"},
                                    "user_groups": {"type": "array", "items": {"type": "string"}},
                                    "severity": {"type": "string", "default": "medium"},
                                },
                                "required": ["equipment_id", "title", "description", "approval_token", "user_id", "user_groups"],
                            },
                        },
                    ]
                },
            }

        # 2. Tool invocations
        if method == "tools/call":
            tool_name = params.get("name")
            arguments = params.get("arguments", {})
            return self.execute_tool(tool_name, arguments, req_id)

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: '{method}'"},
        }

    def execute_tool(self, name: str, args: dict[str, Any], req_id: Any) -> dict[str, Any]:
        """Dispatch and execute an MCP tool with RBAC check and audit logging."""
        t0 = time.perf_counter()
        user_groups = set(args.get("user_groups", []))

        # Strict RBAC enforcement across all tools
        if not (user_groups & AUTHORIZED_MAINTENANCE_GROUPS):
            log_metadata("RBAC_DENIED", {"tool": name, "user_groups": list(user_groups)})
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {
                    "code": 403,
                    "message": "Accès refusé : habilitation insuffisante pour cet outil de maintenance.",
                },
            }

        try:
            if name == "get_equipment_history":
                validated = GetEquipmentHistoryArgs(**args)
                res = self._get_equipment_history(
                    equipment_id=validated.equipment_id,
                    user_groups=validated.user_groups,
                    limit=validated.limit,
                )
            elif name == "get_open_tickets":
                validated = GetOpenTicketsArgs(**args)
                res = self._get_open_tickets(
                    equipment_id=validated.equipment_id,
                    user_groups=validated.user_groups,
                )
            elif name == "create_ticket":
                validated = CreateTicketArgs(**args)
                res = self._create_ticket(
                    equipment_id=validated.equipment_id,
                    title=validated.title,
                    description=validated.description,
                    approval_token=validated.approval_token,
                    user_id=validated.user_id,
                    severity=validated.severity,
                )
            else:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Unknown tool: '{name}'"},
                }

            elapsed = time.perf_counter() - t0
            log_metadata("TOOL_EXEC", {"tool": name, "status": "success", "duration_ms": round(elapsed * 1000, 2)})
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}]},
            }
        except ValidationError as exc:
            log_metadata("TOOL_VALIDATION_ERROR", {"tool": name, "errors": len(exc.errors())})
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32602, "message": "Paramètres invalides pour l'outil MCP."},
            }
        except PermissionError as exc:
            log_metadata("TOOL_PERMISSION_DENIED", {"tool": name})
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": 403, "message": str(exc)},
            }
        except ValueError as exc:
            log_metadata("TOOL_VALUE_ERROR", {"tool": name})
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": 409, "message": str(exc)},
            }
        except Exception:
            log_metadata("TOOL_INTERNAL_ERROR", {"tool": name})
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32603, "message": "Erreur interne du serveur MCP."},
            }

    def _get_equipment_history(
        self,
        equipment_id: str,
        user_groups: list[str] | None = None,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        """Retrieve historical tickets for an asset from PostgreSQL with RBAC filtering."""
        groups = list(user_groups or [])
        if not groups:
            return []
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                # Matches asset ID or disk/subcomponent within equipment AND enforces ticket RBAC
                cur.execute(
                    """
                    SELECT ticket_id, equipment_id, title, description, status, severity, created_at
                    FROM tickets
                    WHERE (equipment_id ILIKE %s OR title ILIKE %s OR description ILIKE %s)
                      AND access_groups && %s::text[]
                    ORDER BY created_at DESC
                    LIMIT %s;
                    """,
                    (f"%{equipment_id}%", f"%{equipment_id}%", f"%{equipment_id}%", groups, limit),
                )
                rows = cur.fetchall()
                results = []
                for r in rows:
                    created_str = r["created_at"].isoformat() if hasattr(r["created_at"], "isoformat") else str(r["created_at"])
                    results.append({
                        "ticket_id": r["ticket_id"],
                        "equipment_id": r["equipment_id"],
                        "title": r["title"],
                        "description": r["description"],
                        "status": r["status"],
                        "severity": r["severity"],
                        "created_at": created_str,
                    })
                return results

    def _get_open_tickets(
        self,
        equipment_id: str,
        user_groups: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Retrieve open/active tickets for an asset with RBAC filtering."""
        groups = list(user_groups or [])
        if not groups:
            return []
        with get_db_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT ticket_id, equipment_id, title, description, severity, created_at
                    FROM tickets
                    WHERE (equipment_id ILIKE %s OR title ILIKE %s)
                      AND status = 'open'
                      AND access_groups && %s::text[]
                    ORDER BY created_at DESC;
                    """,
                    (f"%{equipment_id}%", f"%{equipment_id}%", groups),
                )
                rows = cur.fetchall()
                results = []
                for r in rows:
                    created_str = r["created_at"].isoformat() if hasattr(r["created_at"], "isoformat") else str(r["created_at"])
                    results.append({
                        "ticket_id": r["ticket_id"],
                        "equipment_id": r["equipment_id"],
                        "title": r["title"],
                        "description": r["description"],
                        "severity": r["severity"],
                        "created_at": created_str,
                    })
                return results

    def _create_ticket(
        self,
        equipment_id: str,
        title: str,
        description: str,
        approval_token: str,
        user_id: str,
        severity: str | None = None,
    ) -> dict[str, Any]:
        """Idempotently create a ticket after strict cryptographic approval verification."""
        # 1. Cryptographic token verification
        is_valid, reason, payload = verify_approval_token(
            token=approval_token,
            user_id=user_id,
            equipment_id=equipment_id,
            title=title,
            description=description,
            secret_key=self.secret_key,
        )
        if not is_valid or not payload:
            raise PermissionError(f"Rejet de création de ticket : {reason}")

        content_hash = payload["content_hash"]
        idempotency_key = compute_idempotency_key(user_id, equipment_id, title)
        token_hash = hash_token_identifier(approval_token)
        expires_at_dt = datetime.fromtimestamp(payload["expires_at"], tz=timezone.utc)

        with get_db_connection() as conn:
            with conn.cursor() as cur:
                # 2. Check if token or idempotency key was already submitted
                cur.execute(
                    """
                    SELECT t.ticket_id, t.equipment_id, t.title, t.status, t.created_at,
                           a.token_hash, a.content_hash, a.used_at
                    FROM tickets t
                    LEFT JOIN approvals a ON a.ticket_id = t.ticket_id
                    WHERE t.idempotency_key = %s OR a.token_hash = %s;
                    """,
                    (idempotency_key, token_hash),
                )
                existing = cur.fetchone()

                if existing:
                    # Same token + same content replayed -> return existing ticket (no duplicate)
                    if existing.get("content_hash") == content_hash:
                        log_metadata(
                            "IDEMPOTENT_REPLAY",
                            {"ticket_id": existing["ticket_id"], "user_id": user_id},
                        )
                        return {
                            "status": "ALREADY_EXISTS",
                            "action": "replayed",
                            "ticket_id": existing["ticket_id"],
                            "equipment_id": existing["equipment_id"],
                            "title": existing["title"],
                            "message": (
                                f"Ticket déjà existant ({existing['ticket_id']}). "
                                "Création idempotente : aucun doublon créé."
                            ),
                            "created_at": str(existing["created_at"]),
                        }
                    else:
                        # Replayed token with altered content -> reject
                        raise ValueError(
                            "Tentative de rejeu illicite : ce jeton a déjà été utilisé avec un contenu différent."
                        )

                # 3. Generate new ticket ID sequentially starting strictly at INC-131
                cur.execute(
                    """
                    SELECT COALESCE(MAX(
                        CASE
                            WHEN ticket_id ~ '^INC-[0-9]+$'
                            THEN SUBSTRING(ticket_id FROM 5)::integer
                            ELSE 130
                        END
                    ), 130) AS max_id FROM tickets;
                    """
                )
                count_res = cur.fetchone()
                max_seq = count_res["max_id"] if (count_res and count_res.get("max_id")) else 130
                seq = max(int(max_seq) + 1, 131)
                new_ticket_id = f"INC-{seq}"

                # 4. Insert ticket record
                cur.execute(
                    """
                    INSERT INTO tickets (
                        ticket_id, equipment_id, title, description,
                        status, severity, created_by, created_at, idempotency_key
                    ) VALUES (
                        %s, %s, %s, %s, 'open', %s, %s, NOW(), %s
                    ) RETURNING created_at;
                    """,
                    (new_ticket_id, equipment_id, title, description, severity, user_id, idempotency_key),
                )
                created_row = cur.fetchone()
                created_at_val = created_row["created_at"] if created_row else datetime.now(timezone.utc)

                # 5. Insert approval record (consuming the token)
                cur.execute(
                    """
                    INSERT INTO approvals (
                        token_hash, user_id, equipment_id, content_hash, expires_at, used_at, ticket_id
                    ) VALUES (
                        %s, %s, %s, %s, %s, NOW(), %s
                    );
                    """,
                    (token_hash, user_id, equipment_id, content_hash, expires_at_dt, new_ticket_id),
                )
                conn.commit()

                log_metadata(
                    "TICKET_CREATED",
                    {"ticket_id": new_ticket_id, "equipment_id": equipment_id, "user_id": user_id},
                )
                return {
                    "status": "CREATED",
                    "action": "created",
                    "ticket_id": new_ticket_id,
                    "equipment_id": equipment_id,
                    "title": title,
                    "severity": severity,
                    "message": f"Ticket {new_ticket_id} créé avec succès après validation humaine.",
                    "created_at": str(created_at_val),
                }


def run_stdio_server() -> None:
    """Main stdio loop reading JSON-RPC lines from stdin and writing to stdout."""
    server = McpServer()
    log_metadata("SERVER_START", {"transport": "stdio", "pid": os.getpid()})

    while True:
        try:
            line = sys.stdin.readline()
            if not line:
                break  # EOF reached
            line = line.strip()
            if not line:
                continue

            req = json.loads(line)
            resp = server.handle_request(req)
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
        except KeyboardInterrupt:
            break
        except Exception as exc:
            err_resp = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error or fatal exception: {exc}"},
            }
            sys.stdout.write(json.dumps(err_resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()

    log_metadata("SERVER_STOP", {"status": "normal_shutdown"})


if __name__ == "__main__":
    run_stdio_server()
