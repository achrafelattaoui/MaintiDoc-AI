"""Stdio MCP Client connecting MaintiDoc LangGraph orchestrator to MCP server.

Spawns the local MCP server as a subprocess communicating strictly over standard I/O (stdio).
Enforces maximum tool call budgets and treats returned content strictly as data, never instructions.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
from typing import Any

from app.agent.tools import HistoryItem
from app.core.config import get_settings


class McpToolError(RuntimeError):
    """Structured error returned by MCP tools (clean error code and message, never a crash)."""

    def __init__(self, code: int, message: str) -> None:
        super().__init__(f"MCP error {code}: {message}")
        self.code = code
        self.message = message


class McpStdioClient:
    """Client for stdio-based MCP server implementing HistoryTool protocol."""

    def __init__(self, server_module: str = "mcp_server.server") -> None:
        self.server_module = server_module
        self.process: subprocess.Popen | None = None
        self.call_count = 0
        self._lock = threading.Lock()
        self.settings = get_settings()
        self._start_server()

    def _start_server(self) -> None:
        """Start local MCP server subprocess via stdio."""
        cmd = [sys.executable, "-m", self.server_module]
        env = os.environ.copy()
        # Ensure project root is in PYTHONPATH
        cwd = os.getcwd()
        env["PYTHONPATH"] = f"{cwd}{os.pathsep}{env.get('PYTHONPATH', '')}"

        self.process = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            env=env,
        )

        # Initialize MCP session
        init_req = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "maintidoc-agent", "version": "1.0.0"},
            },
        }
        self._send_request(init_req)

    def _send_request(self, req: dict[str, Any]) -> dict[str, Any]:
        """Send a JSON-RPC request and await response from stdout."""
        with self._lock:
            if not self.process or self.process.poll() is not None:
                self._start_server()

            assert self.process is not None
            assert self.process.stdin is not None
            assert self.process.stdout is not None

            line = json.dumps(req, ensure_ascii=False) + "\n"
            self.process.stdin.write(line)
            self.process.stdin.flush()

            resp_line = self.process.stdout.readline()
            if not resp_line:
                stderr_output = ""
                if self.process.stderr:
                    try:
                        stderr_output = self.process.stderr.read()
                    except Exception:
                        pass
                raise RuntimeError(
                    f"MCP server subprocess closed unexpectedly. Stderr: {stderr_output}"
                )

            return json.loads(resp_line.strip())

    def reset_call_count(self) -> None:
        """Reset tool call counter for a new agent session."""
        self.call_count = 0

    def call_tool(
        self,
        name: str,
        arguments: dict[str, Any],
    ) -> Any:
        """Execute tool call on MCP server with strict budget check."""
        max_calls = getattr(self.settings, "AGENT_MAX_MCP_CALLS", 3)
        if self.call_count >= max_calls:
            raise RuntimeError(
                f"Budget d'appels MCP dépassé ({self.call_count}/{max_calls}). "
                "L'opération est interrompue par sûreté."
            )

        self.call_count += 1
        req_id = self.call_count + 100
        req = {
            "jsonrpc": "2.0",
            "id": req_id,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        }
        resp = self._send_request(req)

        if "error" in resp:
            err = resp["error"]
            raise McpToolError(code=int(err.get("code", 500)), message=str(err.get("message", "Unknown error")))

        result_content = resp.get("result", {}).get("content", [])
        if result_content and isinstance(result_content, list):
            text_val = result_content[0].get("text", "")
            try:
                return json.loads(text_val)
            except Exception:
                return text_val

        return resp.get("result")

    # -----------------------------------------------------------------------
    # HistoryTool protocol implementation
    # -----------------------------------------------------------------------
    def search_history(
        self,
        query: str,
        limit: int = 3,
        user_groups: list[str] | None = None,
    ) -> list[HistoryItem]:
        """Search past intervention tickets via MCP get_equipment_history tool."""
        groups = user_groups or ["techniciens_stockage", "responsables"]

        # Clean query to extract asset or component (e.g. SAN-LAB-2000, B03, Fabric A)
        raw_items = self.call_tool(
            "get_equipment_history",
            {
                "equipment_id": query,
                "user_groups": groups,
                "limit": limit,
            },
        )

        items: list[HistoryItem] = []
        if isinstance(raw_items, list):
            for r in raw_items:
                items.append(
                    HistoryItem(
                        ticket_id=r.get("ticket_id", "INC-UNKNOWN"),
                        date=str(r.get("created_at", "")[:10]),
                        asset=r.get("equipment_id", "SAN-LAB-2000"),
                        summary=f"{r.get('title', '')} : {r.get('description', '')}",
                        actions_taken=f"Statut actuel : {r.get('status', 'closed')}, Gravité : {r.get('severity', 'medium')}",
                        provenance=f"MCP:tickets:{r.get('ticket_id')}",
                    )
                )
        return items

    def get_open_tickets(
        self,
        equipment_id: str,
        user_groups: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        """Retrieve open tickets for equipment via MCP."""
        groups = user_groups or ["techniciens_stockage", "responsables"]
        return self.call_tool(
            "get_open_tickets",
            {
                "equipment_id": equipment_id,
                "user_groups": groups,
            },
        )

    def create_ticket(
        self,
        equipment_id: str,
        title: str,
        description: str,
        approval_token: str,
        user_id: str,
        user_groups: list[str] | None = None,
        severity: str = "medium",
    ) -> dict[str, Any]:
        """Create ticket via MCP tool after human operator validation."""
        groups = user_groups or ["techniciens_stockage", "responsables"]
        return self.call_tool(
            "create_ticket",
            {
                "equipment_id": equipment_id,
                "title": title,
                "description": description,
                "approval_token": approval_token,
                "user_id": user_id,
                "user_groups": groups,
                "severity": severity,
            },
        )

    def close(self) -> None:
        """Terminate the server process cleanly."""
        if self.process and self.process.poll() is None:
            try:
                self.process.terminate()
                self.process.wait(timeout=2.0)
            except Exception:
                if self.process:
                    self.process.kill()
