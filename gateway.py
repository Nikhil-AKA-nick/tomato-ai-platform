"""Local gateway with persisted team policies."""

import hashlib
import uuid
import os
import secrets
from tomato.storage import Store
from tomato.ledger import Ledger
from tomato.engine import Engine
from tomato.console_api import mount
from starlette.concurrency import run_in_threadpool

import httpx
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

URLS = {
    "groq": "https://api.groq.com/openai/v1/chat/completions",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
}


class Team(BaseModel):
    rpm: int = Field(default=30, ge=0)
    budget_inr: float = Field(default=10, ge=0)
    blocked_topics: list[str] = Field(default_factory=list)


def configured():
    return {
        name: (
            os.environ[name.upper() + "_MODEL"],
            os.environ[name.upper() + "_API_KEY"],
        )
        for name in URLS
        if all(os.getenv(name.upper() + suffix) for suffix in ("_MODEL", "_API_KEY"))
    }


def digest(key):
    return hashlib.sha256(key.encode()).hexdigest()


def create_app(providers=None, transport=None, database_url=None):
    app = FastAPI(
        title="Tomato AI Gateway",
        version="2.0",
        description="OpenAI-compatible inference, evaluation and governance",
    )
    url = database_url or (
        "sqlite://"
        if providers is not None
        else os.getenv("DATABASE_URL") or "sqlite:///gateway.db"
    )
    store = Store(url)
    providers = configured() if providers is None else providers

    engine = Engine(providers, URLS, transport, Ledger(store))
    mount(app, engine, store, digest)

    @app.get("/health")
    def health():
        return {"configured_providers": len(providers), "version": "2.0"}

    if os.getenv("ENABLE_EVAL_HOOKS") == "true":

        @app.get("/api/eval/providers")
        def names():
            return {"providers": list(providers)}

        @app.post("/api/eval/team")
        async def provision(team: Team = Team()):
            key = "tomato_" + secrets.token_urlsafe(32)
            await run_in_threadpool(store.add, digest(key), team.model_dump())
            return {"api_key": key}

    @app.post("/v1/chat/completions")
    async def chat(
        body: dict, authorization: str = Header(""), x_tomato_chaos: str = Header("")
    ):
        scheme, _, key = authorization.partition(" ")
        if scheme.lower() != "bearer" or not key:
            raise HTTPException(401, "Invalid API key")
        policy, allowed = await run_in_threadpool(store.authorize, digest(key))
        if policy is None or policy.get("revoked"):
            raise HTTPException(401, "Invalid API key")
        if not allowed:
            engine.ledger.emit(
                dict(
                    team=digest(key)[:16],
                    request=uuid.uuid4().hex[:12],
                    status=429,
                    route=policy.get("route", "cheapest"),
                    provider="none",
                    ms=0,
                    attempts=[],
                    tokens=0,
                    cost=0,
                    hit=False,
                    fallback=False,
                    reason="RPM exhausted",
                )
            )
            raise HTTPException(429, "RPM exhausted")
        chaos = x_tomato_chaos if os.getenv("ENABLE_CHAOS_TESTING") == "true" else ""
        return await engine.run(digest(key), policy, body, chaos)

    return app


app = create_app()
