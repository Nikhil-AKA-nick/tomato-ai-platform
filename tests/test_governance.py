import httpx
import time
from fastapi.testclient import TestClient
from gateway import create_app


def test_experiment_and_tools(monkeypatch, tmp_path):
    monkeypatch.setenv("ADMIN_PASSWORD", "console-test")
    monkeypatch.delenv("REDIS_URL", raising=False)
    calls = []

    def upstream(req):
        calls.append(req.url.host)
        return httpx.Response(
            200,
            json={
                "usage": {"total_tokens": 7},
                "choices": [{"message": {"content": "OK"}}],
            },
        )

    app = create_app(
        {"groq": ("g", "mock"), "gemini": ("m", "mock")},
        httpx.MockTransport(upstream),
        "sqlite:///" + str(tmp_path / "console.db"),
    )
    with TestClient(app) as c:
        assert c.post("/mcp", json={}).status_code == 401
        c.headers.update({"x-admin": "console-test"})
        key = c.post("/console/team", json={"name": "Sandbox"}).json()["api_key"]

        def state():
            return c.get("/console/state").json()

        t = state()["teams"][0]["id"]
        c.post(
            "/console/experiment", json={"team": t, "split": 100, "shadow": 100}
        ).raise_for_status()
        c.post(
            "/console/chat", json={"team": t, "message": "Say OK"}
        ).raise_for_status()
        for _ in range(60):
            if len(state()["traces"]) == 2:
                break
            time.sleep(0.03)
        primary, shadow = sorted(
            state()["traces"], key=lambda row: bool(row.get("shadow_of"))
        )
        assert primary["arm"] == "gemini" and shadow["shadow_of"] == primary["request"]
        assert state()["teams"][0]["tokens"] == 14
        assert calls == ["generativelanguage.googleapis.com", "api.groq.com"]
        headers = {"Authorization": "Bearer " + key}
        body = {
            "model": "auto",
            "messages": [{"role": "user", "content": "Customer"}],
            "tools": [{"type": "function"}],
        }
        c.post("/v1/chat/completions", json=body, headers=headers).raise_for_status()
        assert len(calls) == 3
        assert (
            c.post("/console/inspect", json={"text": "मोबाइल नंबर ९८७ ६५४ ३२१०"})
            .json()["sanitized"]
            .endswith("[PHONE]")
        )
        rpc = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
        tools = c.post("/mcp", json=rpc).json()["result"]["tools"]
        assert len(tools) == 3
        for tool in tools:
            result = c.post(
                "/mcp",
                json={**rpc, "method": "tools/call", "params": {"name": tool["name"]}},
            )
            assert result.json()["result"]["content"]
        c.post("/console/revoke", json={"team": t}).raise_for_status()
        assert (
            c.post("/v1/chat/completions", json=body, headers=headers).status_code
            == 401
        )
