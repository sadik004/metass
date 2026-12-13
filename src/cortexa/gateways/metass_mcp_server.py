"""Standalone JSON-RPC 2.0 Stdio MCP Server for the Metass (Meta Hospital) Engine."""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from cortexa.gateways.meta_hospital_tools import (
    METAS_TOOL_DEFINITIONS,
    METAS_TOOL_NAMES,
    MetaHospitalMcpRouter,
)

_logger = logging.getLogger(__name__)


class UnknownToolError(KeyError):
    """Raised when an MCP client invokes an unregistered Metass tool."""


class MetassMCPServer:
    """Zero-framework JSON-RPC 2.0 Stdio MCP server exposing Metass tools."""

    PROTOCOL_VERSION = "2024-11-05"

    def __init__(self) -> None:
        self._router: Optional[MetaHospitalMcpRouter] = None

    @classmethod
    def list_tools(cls) -> List[Dict[str, Any]]:
        """Return the registered Metass MCP tool definitions."""
        return list(METAS_TOOL_DEFINITIONS)

    @staticmethod
    def _text_result(
        payload: Any,
        is_error: bool = False,
        max_chars: Optional[int] = None,
    ) -> Dict[str, Any]:
        text = json.dumps(payload, ensure_ascii=False, default=str)
        if max_chars is not None:
            limit = int(max_chars)
        else:
            raw_env = os.environ.get("METASS_MCP_MAX_RESULT_CHARS", "16000").strip()
            try:
                limit = int(raw_env)
            except ValueError:
                limit = 16_000
        if limit > 0 and len(text) > limit:
            orig_len = len(text)
            preview_budget = max(64, limit - 160)
            while preview_budget >= 0:
                capped_payload = {
                    "truncated": True,
                    "original_chars": orig_len,
                    "max_chars": limit,
                    "preview": text[:preview_budget],
                }
                encoded = json.dumps(capped_payload, ensure_ascii=False)
                if len(encoded) <= limit or preview_budget == 0:
                    text = encoded
                    break
                preview_budget = max(0, preview_budget - max(32, len(encoded) - limit + 16))
        return {
            "content": [{"type": "text", "text": text}],
            "isError": is_error,
        }

    def _dispatch_tool(self, name: str, args: Dict[str, Any]) -> Dict[str, Any]:
        if name not in METAS_TOOL_NAMES:
            raise UnknownToolError(name)
        if self._router is None:
            self._router = MetaHospitalMcpRouter()
        res = self._router.handle_tool_call(name, args)
        out = self._text_result(res)
        out["isError"] = not bool(res.get("ok", True))
        return out

    def handle_jsonrpc(self, request: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Handle a single JSON-RPC 2.0 MCP request."""
        if not isinstance(request, dict):
            return {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32600, "message": "Invalid Request"},
            }
        # Per JSON-RPC 2.0 / MCP spec, notifications (no id) receive no response.
        if "id" not in request:
            return None

        req_id = request.get("id")
        method = str(request.get("method", ""))
        params = request.get("params") or {}

        if method == "initialize":
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": self.PROTOCOL_VERSION,
                    "serverInfo": {"name": "metass-mcp", "version": "1.0.0"},
                    "capabilities": {"tools": {}},
                },
            }
        if method == "ping":
            return {"jsonrpc": "2.0", "id": req_id, "result": {}}
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": self.list_tools()}}
        if method == "tools/call":
            t_name = str(params.get("name", ""))
            args = params.get("arguments") or {}
            try:
                res = self._dispatch_tool(t_name, dict(args))
                return {"jsonrpc": "2.0", "id": req_id, "result": res}
            except UnknownToolError:
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32602, "message": f"Unknown tool: {t_name}"},
                }
            except Exception as exc:
                _logger.warning("Metass MCP tool '%s' execution error: %s", t_name, exc)
                err_msg = str(exc)
                home_str = str(Path.home())
                if home_str in err_msg:
                    err_msg = err_msg.replace(home_str, "~")
                if home_str.replace("\\", "/") in err_msg:
                    err_msg = err_msg.replace(home_str.replace("\\", "/"), "~")
                return {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": self._text_result({"error": err_msg}, is_error=True),
                }

        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }

    def close(self) -> None:
        """Release any held router resources."""
        self._router = None


def main() -> None:
    """Stdio JSON-RPC loop for Metass MCP execution."""
    import sys

    srv = MetassMCPServer()
    try:
        for line in sys.stdin:
            raw = line.strip()
            if not raw:
                continue
            try:
                req = json.loads(raw)
            except json.JSONDecodeError as exc:
                sys.stdout.write(
                    json.dumps(
                        {
                            "jsonrpc": "2.0",
                            "id": None,
                            "error": {"code": -32700, "message": str(exc)},
                        }
                    )
                    + "\n"
                )
                sys.stdout.flush()
                continue
            resp = srv.handle_jsonrpc(req)
            if resp is not None:
                sys.stdout.write(json.dumps(resp) + "\n")
                sys.stdout.flush()
    finally:
        srv.close()


if __name__ == "__main__":
    main()
