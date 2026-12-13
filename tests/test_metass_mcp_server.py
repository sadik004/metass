"""Zero-mock tests for the standalone MetassMCPServer."""
from __future__ import annotations

import json

from cortexa.gateways.metass_mcp_server import MetassMCPServer


def test_metass_mcp_initialize_ping_and_list_tools() -> None:
    srv = MetassMCPServer()

    init_resp = srv.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
    assert init_resp is not None
    assert init_resp["result"]["serverInfo"]["name"] == "metass-mcp"

    ping_resp = srv.handle_jsonrpc({"jsonrpc": "2.0", "id": 2, "method": "ping"})
    assert ping_resp == {"jsonrpc": "2.0", "id": 2, "result": {}}

    # Notification without id must return None
    assert srv.handle_jsonrpc({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None

    list_resp = srv.handle_jsonrpc({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
    assert list_resp is not None
    names = {t["name"] for t in list_resp["result"]["tools"]}
    assert names == {
        "meta_hospital_diagnose",
        "meta_hospital_treat",
        "meta_capi_dispatch_safe",
        "meta_ad_library_xray",
        "meta_run_econometrics_colab",
    }


def test_metass_mcp_unknown_tool_and_diagnose_call() -> None:
    srv = MetassMCPServer()

    unknown_resp = srv.handle_jsonrpc(
        {
            "jsonrpc": "2.0",
            "id": 10,
            "method": "tools/call",
            "params": {"name": "nonexistent_tool", "arguments": {}},
        }
    )
    assert unknown_resp is not None
    assert unknown_resp["error"]["code"] == -32602

    diag_resp = srv.handle_jsonrpc(
        {
            "jsonrpc": "2.0",
            "id": 11,
            "method": "tools/call",
            "params": {
                "name": "meta_hospital_diagnose",
                "arguments": {
                    "spend": "1000.00",
                    "revenue": "3200.00",
                    "cogs": "900.00",
                    "impressions": 50000,
                    "clicks": 1200,
                    "purchases": 40,
                },
            },
        }
    )
    assert diag_resp is not None
    payload = json.loads(diag_resp["result"]["content"][0]["text"])
    assert "ok" in payload
