from fastapi.testclient import TestClient
from gateway import create_app


def test_independent_passwords(monkeypatch, tmp_path):
    monkeypatch.setenv("ADMIN_PASSWORD", "primary-fixture")
    monkeypatch.delenv("REDIS_URL", raising=False)
    for enabled in (True, False):
        monkeypatch.setenv(
            "SECOND_ADMIN_PASSWORD", "secondary-fixture" if enabled else ""
        )
        with TestClient(
            create_app({}, database_url="sqlite:///" + str(tmp_path / "admin.db"))
        ) as c:
            for password, expected in [
                ("primary-fixture", 200),
                ("secondary-fixture", 200 if enabled else 401),
                ("", 401),
                ("wrong", 401),
            ]:
                headers = {"X-Admin": password}
                assert c.get("/console/state", headers=headers).status_code == expected
                assert (
                    c.post(
                        "/mcp", json={"id": 1, "method": "tools/list"}, headers=headers
                    ).status_code
                    == expected
                )
