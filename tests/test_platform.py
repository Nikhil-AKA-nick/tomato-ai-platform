import httpx, json, pytest
from fastapi.testclient import TestClient
from gateway import create_app


@pytest.fixture
def console(tmp_path, monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", "test-only")
    monkeypatch.delenv("REDIS_URL", raising=False)
    monkeypatch.setenv("EMBEDDINGS", "off")
    requests = []

    def upstream(request):
        payload = json.loads(request.content)
        requests.append(payload)
        msg = '{"amount":60}' if len(requests) > 1 else "wrong"
        return httpx.Response(
            200,
            json=dict(
                usage=dict(total_tokens=10), choices=[dict(message=dict(content=msg))]
            ),
        )

    app = create_app(
        {"groq": ("test", "example")},
        httpx.MockTransport(upstream),
        "sqlite:///" + str(tmp_path / "test.db"),
    )
    with TestClient(app) as c:
        assert c.get("/console/state").status_code == 401
        c.headers.update({"x-admin": "test-only"})
        yield c, requests


def test_validation_and_usage(console):
    c, requests = console
    key = c.post("/console/team", json={"name": "Support"}).json()["api_key"]
    fmt = {
        "type": "json_schema",
        "json_schema": {
            "name": "refund",
            "schema": {"type": "object", "required": ["amount"]},
        },
    }
    r = c.post(
        "/v1/chat/completions",
        headers={"authorization": "Bearer " + key},
        json={
            "model": "auto",
            "messages": [{"role": "user", "content": "My phone 9876543210"}],
            "response_format": fmt,
        },
    )
    assert r.status_code == 200 and len(requests) == 2
    assert "9876543210" not in str(requests)
    team = c.get("/console/state").json()["teams"][0]
    assert team["tokens"] == 20 and team["held"] == 0 and team["spent"] > 0


def test_token_cap(console):
    c, requests = console
    c.post("/console/team", json={"name": "Low", "token_budget": 1})
    team = c.get("/console/state").json()["teams"][0]["id"]
    assert (
        c.post("/console/chat", json={"team": team, "message": "hello"}).status_code
        == 429
    )
    assert not requests


def test_refund_requires_quote(console):
    c, requests = console
    c.post("/console/team", json={"name": "Low"})
    team = c.get("/console/state").json()["teams"][0]["id"]
    r = c.post(
        "/console/refund", json={"team": team, "order": "TOM-1024", "confirm": True}
    )
    assert r.status_code == 409 and not requests


def test_budget_alert_clear(console):
    c, _ = console
    c.post("/console/team", json={"name": "Support", "token_budget": 10})
    team = c.get("/console/budgets").json()[0]
    assert (
        c.post(
            "/console/chat", json={"team": team["id"], "message": "hello"}
        ).status_code
        == 429
    )
    assert c.get("/console/budgets").json()[0]["budget_denial"] == "tokens"
    c.post(
        "/console/team",
        params={"team_id": team["id"]},
        json={"name": "Support", "token_budget": 10000},
    ).raise_for_status()
    assert not c.get("/console/budgets").json()[0].get("budget_denial")
