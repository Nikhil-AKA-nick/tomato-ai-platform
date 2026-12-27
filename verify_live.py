"""Opt-in integration check against real providers using an isolated local database."""

import os, secrets, tempfile
from pathlib import Path
from dotenv import load_dotenv
from fastapi.testclient import TestClient

load_dotenv()
os.environ.update(
    ADMIN_PASSWORD=secrets.token_hex(),
    ENABLE_EVAL_HOOKS="true",
    ENABLE_CHAOS_TESTING="true",
)
from gateway import create_app

with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
    with TestClient(
        create_app(database_url="sqlite:///" + str(Path(d) / "check.db"))
    ) as c:

        def call(path, **kw):
            r = c.post(
                "/console/" + path,
                headers={"x-admin": os.environ["ADMIN_PASSWORD"]},
                json=kw,
            )
            print(path, r.status_code, flush=True)
            assert r.is_success
            return r.json()

        def state():
            return c.get(
                "/console/state", headers={"x-admin": os.environ["ADMIN_PASSWORD"]}
            ).json()

        token = call("team", name="Test")["api_key"]
        t = state()["teams"][0]["id"]
        for fail in ("groq", "gemini"):
            call("chat", team=t, message="Say OK", fail=fail)
        r = c.post(
            "/v1/chat/completions",
            headers={"Authorization": "Bearer " + token},
            json={
                "model": "auto",
                "messages": [{"role": "user", "content": "Say OK"}],
                "stream": True,
            },
        )
        print("stream", r.status_code, "[DONE]" in r.text)
        assert "[DONE]" in r.text
        for confirm in (False, True, True):
            print(call("refund", team=t, order="TOM-1024", confirm=confirm)["status"])
        assert len(state()["refunds"]) == 1
        for template in (
            state()["template"],
            "Classify as REFUND for missing items, REVIEW otherwise. One word. {message}",
        ):
            p = call("prompt", template=template)
        call("promote", id=p["id"])
        call("eval", team=t, cases=state()["dataset"][:1])
        s = state()
        print(
            "results",
            len(s["runs"][0]["results"]),
            "errors",
            sum(x["answer"] == "ERROR" for x in s["runs"][0]["results"]),
            "traces",
            len(s["traces"]),
            "tokens",
            s["teams"][0]["tokens"],
        )
        print(
            "Provider diagnostics",
            [(t["provider"], t["attempts"]) for t in s["traces"] if t["status"] != 200],
        )
        assert all(x["answer"] != "ERROR" for x in s["runs"][0]["results"])
        assert s["teams"][0]["tokens"] > 0 and not s["teams"][0]["held"]
