import httpx, time
from fastapi.testclient import TestClient
from gateway import create_app


def test_scoped_console(tmp_path, monkeypatch):
    monkeypatch.setenv("ADMIN_PASSWORD", "private-test")
    monkeypatch.delenv("REDIS_URL", raising=False)
    app = create_app(
        {"groq": ("g", "fixture")},
        httpx.MockTransport(
            lambda r: httpx.Response(
                200,
                json={
                    "usage": {"total_tokens": 6},
                    "choices": [{"message": {"content": "OK"}}],
                },
            )
        ),
        database_url="sqlite:///" + str(tmp_path / "demo.db"),
    )
    with TestClient(app) as c:

        def login():
            return {
                "x-admin": c.post(
                    "/console/demo", json={"password": "TomatoDemo"}
                ).json()["session"]
            }

        def state(headers):
            return c.get("/console/state", headers=headers).json()

        a, b = login(), login()
        assert (
            c.get("/console/state", headers={"x-admin": "TomatoDemo"}).status_code
            == 401
        )
        first = state(a)
        team = first["teams"][0]["id"]
        assert len(first["teams"]) == 1 and state(b)["teams"][0]["id"] != team
        c.post(
            "/console/promote", json={"id": first["prompts"][0]["id"]}, headers=a
        ).raise_for_status()
        assert state(a)["active"] and not state(b)["active"]
        assert not state({"x-admin": "private-test"})["active"]
        assert (
            c.post("/console/revoke", json={"team": team}, headers=a).status_code == 403
        )
        assert (
            c.post("/console/team", json={"name": "test"}, headers=b).status_code == 403
        )
        assert (
            c.post(
                "/console/chat", json={"team": team, "message": "hello"}, headers=b
            ).status_code
            == 404
        )
        c.post(
            "/console/chat", json={"team": team, "message": "hello"}, headers=a
        ).raise_for_status()
        c.post(
            "/console/eval",
            json={"team": team, "cases": [{"message": "test", "expected": "OK"}]},
            headers=a,
        ).raise_for_status()
        assert state(a)["runs"][0]["status"] == "complete" and not state(b)["runs"]
        for _ in range(30):
            if state(a)["traces"]:
                break
            time.sleep(0.03)
        assert state(a)["traces"] and not state(b)["traces"]
        assert c.get("/assets/guide.html").status_code == 200
