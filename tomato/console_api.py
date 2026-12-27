from tomato.demo import scope, register
import os, secrets, json, asyncio, time
from fastapi import HTTPException, Header, Depends, BackgroundTasks
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from typing import Literal
from tomato.guardrails import sanitize

DEFAULT = "For a missing item, return REFUND. Otherwise return REVIEW. Output only one word. Customer says: {message}"
DATA = [
    {"message": "My drink is missing", "expected": "REFUND"},
    {"message": "The rider was late", "expected": "REVIEW"},
]
ORDERS = {
    "TOM-1024": {"item": "Cola", "amount": 60},
    "TOM-2048": {"item": "Margherita", "amount": 249},
}


class Config(BaseModel):
    name: str = Field(min_length=1, max_length=50)
    route: Literal["cheapest", "fastest", "quality"] = "cheapest"
    rpm: int = Field(30, ge=0, le=500)
    budget_inr: float = Field(10, ge=0, le=10000)
    token_budget: int = Field(100000, ge=0)
    threshold: float = Field(0.96, ge=0.8, le=1)
    ttl: int = Field(300, ge=0, le=86400)
    blocked_topics: list[str] = []


def mount(app, engine, store, digest):
    db = engine.ledger
    for order, fixture in ORDERS.items():
        if not db.get("order-" + order):
            db.put("order", fixture, "order-" + order)
    secret = os.getenv("ADMIN_PASSWORD", "")
    secondary = os.getenv("SECOND_ADMIN_PASSWORD", "")
    lock = asyncio.Lock()

    resolve_session = register(app, store, db, digest, DEFAULT)

    async def admin(x_admin: str = Header("")):
        session = resolve_session(x_admin) if x_admin.startswith("demo_") else None
        primary_ok = secrets.compare_digest(x_admin.encode(), secret.encode())
        secondary_ok = secrets.compare_digest(x_admin.encode(), secondary.encode())
        if not session and (
            not secret or not x_admin or not (primary_ok or secondary_ok)
        ):
            raise HTTPException(401, "Enter the console password")

        marker = scope.set(session)
        try:
            yield
        finally:
            scope.reset(marker)

    protected = [Depends(admin)]
    from tomato.governance import mount_governance
    from fastapi.staticfiles import StaticFiles

    app.mount("/assets", StaticFiles(directory="web"), name="assets")
    mount_governance(app, engine, protected)

    @app.post("/console/experiment", dependencies=protected)
    def experiment(data: dict):
        k = context(data)
        split = int(data.get("split", 0))
        shadow = int(data.get("shadow", 0))
        if not 0 <= split <= 100 or not 0 <= shadow <= 100:
            raise HTTPException(400, "Use percentages between 0 and 100")
        db.change(k, lambda p: p.update(split=split, shadow=shadow))
        return {"gemini_percent": split, "shadow_percent": shadow}

    @app.post("/console/revoke", dependencies=protected)
    def revoke(data: dict):
        if scope.get():
            raise HTTPException(403, "Operator only")
        db.change(context(data), lambda p: p.update(revoked=True))
        return {"revoked": True}

    @app.get("/")
    def home():
        return FileResponse("web/index.html")

    @app.get("/console/budgets", dependencies=protected)
    def budgets():
        return [
            team
            for team in db.list_teams()
            if team.get("name") and not team.get("revoked")
        ]

    @app.get("/console/state", dependencies=protected)
    def state():
        return dict(
            models={n: v[0] for n, v in engine.providers.items()},
            demo=bool(scope.get()),
            teams=db.list_teams(),
            traces=db.rows("trace", 500),
            prompts=db.rows("prompt"),
            active=db.rows("active"),
            runs=db.rows("run"),
            refunds=db.rows("refund"),
            providers=list(engine.providers),
            rates=engine.rates,
            health=dict(engine.health),
            dropped=db.dropped,
            template=DEFAULT,
            dataset=DATA,
            orders=ORDERS,
        )

    @app.post("/console/team", dependencies=protected)
    def team(config: Config, team_id: str = ""):
        if scope.get() and (
            not team_id
            or config.rpm > 20
            or config.budget_inr > 2
            or config.token_budget > 30000
        ):
            raise HTTPException(
                403, "Demo limits: one team, 20 RPM, 2 INR, 30000 tokens"
            )
        if team_id:
            k = db.resolve(team_id)
            if not k:
                raise HTTPException(404, "Unknown team")
            db.change(k, lambda p: p.update(config.model_dump(), budget_denial=None))
            return {"saved": True}
        token = "tomato_" + secrets.token_urlsafe(32)
        store.add(digest(token), config.model_dump())
        return {"api_key": token}

    def context(data):
        k = db.resolve(data.get("team", ""))
        if not k or not data.get("team"):
            raise HTTPException(404, "Create or select a team")
        return k

    async def call(k, body, chaos="", pin=None, internal=False):
        from starlette.concurrency import run_in_threadpool

        policy, allowed = await run_in_threadpool(store.authorize, k)
        if policy.get("revoked"):
            raise HTTPException(401, "Key revoked")
        if not allowed:
            raise HTTPException(429, "RPM exhausted")
        return await engine.run(k, policy, body, chaos, pin, internal)

    @app.post("/console/chat", dependencies=protected)
    async def chat(data: dict):
        text = data["message"]
        if data.get("active"):
            active = db.rows("active")
            if not active:
                raise HTTPException(400, "Promote a prompt first")
            text = active[0]["template"].replace("{message}", text)
        return await call(
            context(data),
            dict(model="auto", messages=[dict(role="user", content=text)]),
            ("fail-provider=" + data["fail"] if data.get("fail") else ""),
            internal=bool(data.get("active")),
        )

    @app.post("/console/prompt", dependencies=protected)
    def prompt(data: dict):
        text = sanitize(data["template"])
        if "{message}" not in text or len(text) > 4000:
            raise HTTPException(400, "Include {message} in the template")
        return {"id": db.put("prompt", dict(template=text))}

    @app.post("/console/promote", dependencies=protected)
    def promote(data: dict):
        for p in db.rows("prompt"):
            if p["id"] == data["id"]:
                return db.put(
                    "active",
                    dict(version=p["id"], template=p["template"]),
                    "production",
                )
        raise HTTPException(404, "Version missing")

    async def evaluate(k, versions, cases, job):
        results = []
        for p in versions:
            for provider in engine.providers:
                for case in cases:
                    start = time.monotonic()
                    answer = "ERROR"
                    cost = 0
                    reason = None
                    for attempt in range(2):
                        remaining = engine.health[provider]["until"] - time.monotonic()
                        if remaining > 0:
                            db.put(
                                "run",
                                dict(
                                    results=results,
                                    cases=cases,
                                    status=f"Waiting for {provider} quota",
                                ),
                                job,
                            )
                            await asyncio.sleep(remaining + 0.2)
                        try:
                            res = await call(
                                k,
                                dict(
                                    model="auto",
                                    max_tokens=256,
                                    messages=[
                                        dict(
                                            role="user",
                                            content=p["template"].replace(
                                                "{message}", case["message"]
                                            ),
                                        )
                                    ],
                                ),
                                pin=provider,
                                internal=True,
                            )
                            answer = res["choices"][0]["message"]["content"].strip()
                            cost = (
                                res["usage"]["total_tokens"]
                                * engine.rates[provider]
                                / 1e6
                            )
                            reason = None
                            break
                        except HTTPException as exc:
                            reason = exc.detail
                            if (
                                exc.status_code != 503
                                or engine.health[provider]["until"] <= time.monotonic()
                            ):
                                break
                        except (KeyError, TypeError, IndexError, AttributeError):
                            reason = "Invalid provider response"
                            break
                    results.append(
                        dict(
                            error=reason,
                            version=p["id"][:6],
                            provider=provider,
                            answer=sanitize(answer[:120]),
                            correct=answer != "ERROR"
                            and answer.casefold()
                            == case["expected"].strip().casefold(),
                            ms=round((time.monotonic() - start) * 1000),
                            cost=cost,
                        )
                    )
                    db.put(
                        "run", dict(results=results, cases=cases, status="running"), job
                    )
        db.put("run", dict(results=results, cases=cases, status="complete"), job)

    @app.post("/console/eval", dependencies=protected)
    async def evaluate_latest(data: dict, tasks: BackgroundTasks):
        versions = db.rows("prompt", 2)
        cases = sanitize(data["cases"])
        if scope.get() and len(cases) > 2:
            raise HTTPException(400, "Demo supports two cases")
        if (
            len(versions) != 2
            or not 1 <= len(cases) <= 10
            or not all(
                isinstance(c, dict)
                and all(
                    isinstance(c.get(field), str) for field in ("message", "expected")
                )
                for c in cases
            )
        ):
            raise HTTPException(400, "Save two versions and supply 1–10 labeled cases")
        k = context(data)
        job = db.put("run", dict(results=[], status="queued", cases=cases))
        tasks.add_task(evaluate, k, versions, cases, job)
        return {"job": job}

    @app.post("/console/refund", dependencies=protected)
    async def refund(data: dict):
        k = context(data)
        order = data.get("order")
        if order not in ORDERS:
            raise HTTPException(404, "Select a demo order")
        item = db.get("order-" + order)
        confirmed = data.get("confirm") is True
        rid = "refund-" + k[:16] + order
        tool = "issue_refund" if confirmed else "get_order"
        if db.get(rid):
            return dict(
                status="Already refunded",
                tool="get_refund_status",
                order=order,
                **item,
                summary=f"Order {order} already has a ₹{item['amount']} refund. No second refund was issued.",
            )
        if confirmed and not db.get("quote-" + rid):
            raise HTTPException(409, "Verify missing item first")
        spec = dict(
            type="function",
            function=dict(
                name=tool,
                description="Process the selected missing item",
                parameters={
                    "type": "object",
                    "properties": {"order": {"type": "string", "enum": [order]}},
                    "required": ["order"],
                },
            ),
        )
        messages = [
            dict(
                role="system",
                content="Use the provided tool for order "
                + order
                + ". Use exactly the order ID supplied.",
            ),
            dict(
                role="user",
                content="My "
                + item["item"]
                + " was missing from "
                + order
                + (". I confirm the refund." if confirmed else "."),
            ),
        ]
        result = await call(
            k,
            dict(model="auto", messages=messages, tools=[spec], tool_choice="required"),
            internal=True,
        )
        msg = result["choices"][0]["message"]
        action = (msg.get("tool_calls") or [{}])[0]
        try:
            valid = action["function"]["name"] == tool and json.loads(
                action["function"]["arguments"]
            ) == {"order": order}
        except (ValueError, KeyError, TypeError):
            valid = False
        if not valid:
            raise HTTPException(422, "Invalid tool arguments")
        async with lock:
            status = "Eligible"
            if confirmed:
                status = "Already refunded" if db.get(rid) else "Refunded"
                if status == "Refunded":
                    db.put("refund", dict(order=order, team=k[:16], **item), rid)
            else:
                db.put("quote", dict(order=order), "quote-" + rid)
        outcome = dict(status=status, tool=tool, order=order, **item)
        # Monetary amounts and final status always come from the ledger.
        amount = item["amount"]
        outcome["summary"] = {
            "Eligible": f"Order {order} qualifies for ₹{amount} for the missing {item['item']}. Confirm to record the mock refund.",
            "Refunded": f"Recorded a ₹{amount} refund for the missing {item['item']} on {order}. No real funds moved.",
            "Already refunded": f"Order {order} already has a ₹{amount} refund. No second refund was issued.",
        }[status]
        return outcome
