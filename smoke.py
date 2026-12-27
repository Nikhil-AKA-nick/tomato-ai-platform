"""Opt-in synthetic checks, no response bodies or secrets printed."""
import os
import json
import httpx
from dotenv import load_dotenv
from gateway import URLS, configured

load_dotenv()
failed = False
for name, url in URLS.items():
    if name not in configured():
        print(name, "missing settings")
        failed = True
        continue
    model, token = configured()[name]
    for mode in ("text", "stream", "tool"):
        payload = dict(model=model, messages=[dict(role="user", content="Reply OK")])
        if mode == "stream":
            payload.update(stream=True, stream_options={"include_usage": True})
        if mode == "tool":
            payload["messages"][0]["content"] = "Call get_order for order TOM-123."
            payload["tools"] = [{"type":"function","function":{"name":"get_order",
                "parameters":{"type":"object","properties":{"id":{"type":"string"}},"required":["id"]}}}]
            payload["tool_choice"] = "required"
        try:
            r = httpx.post(url, headers={"Authorization": "Bearer " + token},
                           json=payload, timeout=20, trust_env=False)
            if r.status_code != 200:
                print(name, mode, r.status_code)
                failed = True
                if r.status_code in (401,403,404,429):
                    break
                continue
            if mode == "stream":
                events = [json.loads(s[6:]) for s in r.text.splitlines()
                          if s.startswith("data: ") and "[DONE]" not in s]
                ok = "[DONE]" in r.text and any(c["delta"].get("content") for e in events for c in e["choices"])
                usage = any(e.get("usage") or e.get("x_groq",{}).get("usage") for e in events)
            else:
                msg = r.json()["choices"][0]["message"]
                ok = bool(msg.get("content")) if mode == "text" else msg["tool_calls"][0]["function"]["name"] == "get_order"
                usage = bool(r.json().get("usage"))
            print(name, mode, "valid", ok, "usage", usage)
            failed |= not (ok and usage)
        except Exception as exc:
            print(name, mode, type(exc).__name__)
            failed = True
raise SystemExit(int(failed))
