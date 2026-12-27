"""Operator-only guardrail preview and read-only MCP Streamable HTTP tools."""

import json
from datetime import datetime, timedelta, timezone
from fastapi import Response
from tomato.guardrails import sanitize

IST = timezone(timedelta(hours=5, minutes=30))
TOOLS = {
    "top_spender_yesterday": "Highest estimated INR spend yesterday in IST",
    "provider_health": "Observed latency and circuit failure counts",
    "recent_errors": "Up to ten latest failed gateway traces",
}


def mount_governance(app, engine, protected):
    ledger = engine.ledger

    @app.post("/console/inspect", dependencies=protected)
    def inspect(data: dict):
        return {"sanitized": sanitize(str(data.get("text", ""))[:4096])}

    @app.post("/mcp", dependencies=protected)
    def mcp(data: dict):
        method = data.get("method")
        if "id" not in data:
            return Response(status_code=202)
        envelope = {"jsonrpc": "2.0", "id": data["id"]}
        if method == "initialize":
            version = data.get("params", {}).get("protocolVersion")
            result = {
                "protocolVersion": version
                if version in ("2025-03-26", "2025-06-18", "2025-11-25")
                else "2025-06-18",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "tomato", "version": "1.0.0"},
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {
                "tools": [
                    {
                        "name": name,
                        "description": description,
                        "inputSchema": {
                            "type": "object",
                            "properties": {},
                            "additionalProperties": False,
                        },
                    }
                    for name, description in TOOLS.items()
                ]
            }
        elif method == "tools/call" and data.get("params", {}).get("name") in TOOLS:
            name = data["params"]["name"]
            if name == "provider_health":
                value = {n: dict(engine.health[n]) for n in engine.providers}
            elif name == "recent_errors":
                value = [t for t in ledger.rows("trace", 500) if t["status"] >= 400][
                    :10
                ]
            else:
                today = datetime.now(IST).replace(
                    hour=0, minute=0, second=0, microsecond=0
                )
                totals = ledger.spend(
                    (today - timedelta(days=1)).timestamp(), today.timestamp()
                )
                value = {
                    "day": str(today.date() - timedelta(days=1)),
                    "leader": max(totals, key=totals.get, default=None),
                    "estimated_inr": max(totals.values(), default=0),
                }
            result = {"content": [{"type": "text", "text": json.dumps(value)}]}
        else:
            return {
                **envelope,
                "error": {"code": -32601, "message": "Unknown method or tool"},
            }
        return {**envelope, "result": result}
