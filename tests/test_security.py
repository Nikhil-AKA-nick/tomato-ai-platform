from fastapi.testclient import TestClient
from gateway import create_app
from tomato.guardrails import sanitize


def test_nested_redaction():
    sample = [{"content": "फोन ९८७६५४३२१० 1234 5678 9012 ABCDE1234F a@example.org"}]
    assert sanitize(sample)[0]["content"] == "फोन [PHONE] [AADHAAR] [PAN] [EMAIL]"


def test_restart(tmp_path, monkeypatch):
    monkeypatch.setenv("ENABLE_EVAL_HOOKS", "true")
    monkeypatch.delenv("REDIS_URL", raising=False)
    url = "sqlite:///" + str(tmp_path / "gateway.db")
    client = TestClient(create_app({}, database_url=url))
    key = client.post("/api/eval/team", json={"rpm": 1}).json()["api_key"]
    assert key.encode() not in (tmp_path / "gateway.db").read_bytes()
    for status in (503, 429):
        client = TestClient(create_app({}, database_url=url))
        assert (
            client.post(
                "/v1/chat/completions",
                json={"messages": []},
                headers={"Authorization": "Bearer " + key},
            ).status_code
            == status
        )
