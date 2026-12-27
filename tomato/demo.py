"""Public demo login exchanges a published access code for a scoped, short-lived session."""

from contextvars import ContextVar
import secrets
import time
from fastapi import HTTPException

scope = ContextVar("demo_team", default=None)
PUBLIC_CODE = "TomatoDemo"


def register(app, store, db, digest, template):
    sessions = {}

    @app.post("/console/demo")
    def start(data: dict):
        if data.get("password") != PUBLIC_CODE:
            raise HTTPException(401, "Invalid demo code")
        now = time.monotonic()
        for sid, (_, expiry) in list(sessions.copy().items()):
            if expiry <= now:
                sessions.pop(sid, None)
        if len(sessions) >= 100:
            raise HTTPException(429, "All demo slots in use. Please try again later.")
        token = "demo_" + secrets.token_urlsafe(32)
        key = digest(token)
        store.add(
            key,
            dict(
                name="Support lab",
                demo=True,
                budget_inr=2,
                token_budget=30000,
                rpm=20,
                blocked_topics=["forbidden-demo"],
                route="cheapest",
                ttl=300,
                threshold=0.96,
            ),
        )
        marker = scope.set(key)
        try:
            db.put(
                "prompt",
                dict(
                    template="Classify as REFUND or REVIEW. Reply in one word. {message}"
                ),
            )
            db.put("prompt", dict(template=template))
        finally:
            scope.reset(marker)
        sessions[digest(token)] = (key, now + 1800)
        return {"session": token}

    def resolve(token):
        key, expiry = sessions.get(digest(token), (None, 0))
        return key if expiry > time.monotonic() else None

    return resolve
