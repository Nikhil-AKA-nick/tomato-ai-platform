import json
import httpx
import pytest
from fastapi.testclient import TestClient
from gateway import create_app

CHAT = "/v1/chat/completions"
TEAM = "/api/eval/team"
BODY = {"model": "unknown", "messages": [{"role": "user", "content": "hello"}]}


@pytest.fixture
def setup(monkeypatch):
    monkeypatch.setenv("ENABLE_EVAL_HOOKS", "true")
    monkeypatch.setenv("ENABLE_CHAOS_TESTING", "true")
    calls = []

    def upstream(req):
        payload = json.loads(req.content)
        calls.append(payload)
        if payload["model"] == "a":
            return httpx.Response(429)
        if payload.get("stream"):
            return httpx.Response(200, content=b"data: [DONE]\n\n")
        return httpx.Response(200, json={"model": payload["model"]})

    client = TestClient(
        create_app(
            {"groq": ("a", "one"), "gemini": ("b", "two")},
            httpx.MockTransport(upstream),
        )
    )
    return client, calls


def auth(client, **options):
    key = client.post(TEAM, json=options).json()["api_key"]
    return {"Authorization": "Bearer " + key}


def test_hooks_off(monkeypatch):
    monkeypatch.delenv("ENABLE_EVAL_HOOKS", raising=False)
    assert TestClient(create_app()).post(TEAM).status_code == 404


def test_limits(setup):
    c, calls = setup
    assert c.post(CHAT, json=BODY).status_code == 401
    for options, status in [
        ({"rpm": 0}, 429),
        ({"budget_inr": 0}, 429),
        ({"blocked_topics": ["HELLO"]}, 403),
    ]:
        assert c.post(CHAT, json=BODY, headers=auth(c, **options)).status_code == status
    assert not calls


def test_fallback(setup):
    c, calls = setup
    assert c.get("/api/eval/providers").json() == {"providers": ["groq", "gemini"]}
    headers = auth(c, rpm=1)
    assert c.post(CHAT, json=BODY, headers=headers).json() == {"model": "b"}
    assert [x["model"] for x in calls] == ["a", "b"]
    assert c.post(CHAT, json=BODY, headers=headers).status_code == 429


def test_chaos_stream(setup):
    c, calls = setup
    headers = {**auth(c), "X-Tomato-Chaos": "fail-provider=groq"}
    tools = [{"type": "function", "function": {"name": "get_order"}}]
    r = c.post(CHAT, json={**BODY, "stream": True, "tools": tools}, headers=headers)
    assert r.text == "data: [DONE]\n\n"
    assert len(calls) == 1 and calls[0]["tools"] == tools
