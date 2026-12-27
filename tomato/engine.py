import random
import asyncio, json, time, os, re, uuid
from collections import defaultdict
import httpx
import jsonschema
from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from tomato.guardrails import sanitize
from tomato.ledger import Cache
from starlette.concurrency import run_in_threadpool


class Engine:
    def __init__(self, providers, urls, transport, ledger):
        self.providers, self.urls, self.ledger = providers, urls, ledger
        self.client = httpx.AsyncClient(
            transport=transport, timeout=25, trust_env=False
        )
        self.cache = Cache()
        self.jobs = set()
        self.health = defaultdict(lambda: dict(failures=0, until=0, ms=1000))
        self.rates = {
            n: float(os.getenv(n.upper() + "_INR_PER_M", "10" if n == "groq" else "30"))
            for n in providers
        }

    async def mirror(self, key, policy, body, candidate, parent):
        try:
            await self.run(
                key, policy, body, pin=candidate, internal=True, parent=parent
            )
        except HTTPException:
            pass  # The attempt already emitted a failed trace.

    async def run(
        self, key, policy, body, chaos="", pin=None, internal=False, parent=None
    ):
        started = time.monotonic()
        trace = dict(
            team=key[:16],
            route=policy.get("route", "cheapest"),
            provider="none",
            tokens=0,
            cost=0,
            hit=False,
            fallback=False,
            attempts=[],
            spans=[],
            request=uuid.uuid4().hex[:12],
        )
        trace["shadow_of"] = parent

        def end(status):
            trace.update(
                status=status, ms=round(1000 * (time.monotonic() - started), 2)
            )
            self.ledger.emit(trace.copy())

        def fail(code, reason):
            trace["error"] = reason
            end(code)
            raise HTTPException(code, reason)

        if not policy.get("budget_inr"):
            fail(429, "Budget exhausted")
        if not isinstance(body.get("messages", []), list) or any(
            not isinstance(m, dict) for m in body.get("messages", [])
        ):
            fail(400, "Invalid messages")
        if len(json.dumps(body)) > 64000:
            fail(413, "Input too long")
        raw = json.dumps(body.get("messages"), ensure_ascii=False).casefold()
        if any(t and t.casefold() in raw for t in policy.get("blocked_topics", [])):
            fail(403, "Blocked topic")
        clean = sanitize(body)
        trace["redacted"] = clean != body
        body = clean
        msgs = body.get("messages", [])
        fmt = body.get("response_format") or {}
        if not isinstance(fmt, dict) or not isinstance(
            fmt.get("json_schema", {}), dict
        ):
            fail(400, "Invalid response_format")
        schema = fmt.get("json_schema", {}).get("schema")
        if schema is not None:
            if body.get("stream") or '"$ref"' in json.dumps(schema):
                fail(400, "Schema validation requires nonstreaming inline schema")
            try:
                jsonschema.Draft202012Validator.check_schema(schema)
            except jsonschema.SchemaError:
                fail(400, "Invalid schema")
            body["response_format"] = {"type": "json_object"}
            body["messages"] = [
                {
                    "role": "system",
                    "content": "Return JSON matching " + json.dumps(schema),
                }
            ] + msgs

        def rank(n):
            score = {
                "fastest": self.health[n]["ms"],
                "quality": int(n != "gemini"),
                "best quality": int(n != "gemini"),
            }.get(trace["route"], self.rates[n])
            return (body.get("model") != self.providers[n][0], score)

        order = [pin] if pin else sorted(self.providers, key=rank)
        eligible = (
            not internal
            and not chaos
            and not body.get("tools")
            and not schema
            and not body.get("stream")
            and not trace["redacted"]
            and len(msgs) == 1
            and isinstance(msgs[0], dict)
            and msgs[0].get("role") == "user"
            and body.get("model") not in [v[0] for v in self.providers.values()]
            and set(order) == {"groq", "gemini"}
        )
        if eligible and policy.get("split"):
            arm = "gemini" if random.randrange(100) < policy["split"] else "groq"
            order.sort(key=lambda n: n != arm)
            trace["arm"] = arm
        trace["order"] = order
        trace["reason"] = (
            "experiment" if "arm" in trace else "pinned" if pin else trace["route"]
        )
        vec = None
        if (
            self.cache.enabled
            and "arm" not in trace
            and not internal
            and not chaos
            and len(msgs) == 1
            and not trace["redacted"]
            and msgs[0].get("role") == "user"
            and set(body) <= {"model", "messages", "temperature"}
            and body.get("temperature", 0) == 0
        ):
            text = msgs[0].get("content", "")
            if (
                isinstance(text, str)
                and re.fullmatch("[a-zA-Z ?.,]+", text)
                and re.search(r"\b(policy|policies|faq)\b", text, re.I)
                and not re.search(r"\b(my|not|never|except|no)\b", text, re.I)
            ):
                scope = (
                    key,
                    tuple(order),
                    body.get("model"),
                    tuple(
                        sorted(
                            re.findall(
                                r"refund|delivery|cancel|payment|return", text.lower()
                            )
                        )
                    ),
                )
                try:
                    vec, cached = await run_in_threadpool(
                        self.cache.lookup, scope, text, policy.get("threshold", 0.96)
                    )
                    if cached:
                        trace.update(hit=True, provider="cache")
                        end(200)
                        return {
                            **cached,
                            "usage": {
                                "prompt_tokens": 0,
                                "completion_tokens": 0,
                                "total_tokens": 0,
                            },
                        }
                except Exception:
                    trace["cache_error"] = True
        usage = {}
        hold = 0

        def settle(p):
            tokens = usage.get("total_tokens", 0)
            charge = round(tokens * rate / 1e6, 9)
            p["held"] = max(0, p.get("held", 0) - hold)
            p["held_inr"] = max(0, p.get("held_inr", 0) - hold * rate / 1e6)
            p["tokens"] = p.get("tokens", 0) + tokens
            p["spent"] = round(p.get("spent", 0) + charge, 9)
            trace["input_tokens"] = trace.get("input_tokens", 0) + (
                usage.get("prompt_tokens") or 0
            )
            trace["output_tokens"] = trace.get("output_tokens", 0) + (
                usage.get("completion_tokens") or 0
            )
            trace["tokens"] += tokens
            trace["cost"] += charge

        for idx, n in enumerate(order):
            state = self.health[n]
            trace.update(provider=n, fallback=bool(idx))
            if chaos == "fail-provider=" + n or state["until"] > time.monotonic():
                trace["attempts"].append(
                    [n, "chaos" if chaos == "fail-provider=" + n else "open"]
                )
                continue
            model, token = self.providers[n]
            rate = self.rates[n]
            payload = {**body, "model": model}
            if payload.get("stream"):
                payload["stream_options"] = {"include_usage": True}
            cap = payload.get("max_completion_tokens", payload.get("max_tokens", 1024))
            if type(cap) != int or cap < 1 or cap > 8192:
                fail(400, "Invalid output limit")
            if n == "groq" and "gpt-oss" in model:
                payload.setdefault("reasoning_effort", "low")
            if "max_completion_tokens" not in payload:
                payload["max_tokens"] = cap
            # Claim the first post-cooldown probe before yielding to another coroutine.
            probe = bool(state["until"])
            if probe:
                state["until"] = time.monotonic() + 30
                trace["probe"] = n
            for attempt in range(3):
                hold = len(json.dumps(payload).encode()) + cap + 64

                def reserve(p):
                    if (
                        p.get("spent", 0) + p.get("held_inr", 0) + hold * rate / 1e6
                        > p["budget_inr"]
                    ):
                        p["budget_denial"] = "INR"
                        return
                    if p.get("tokens", 0) + p.get("held", 0) + hold > p.get(
                        "token_budget", 1000000
                    ):
                        p["budget_denial"] = "tokens"
                        return
                    p.pop("budget_denial", None)
                    p["held"] = p.get("held", 0) + hold
                    p["held_inr"] = p.get("held_inr", 0) + hold * rate / 1e6

                reserved = await run_in_threadpool(self.ledger.change, key, reserve)
                if reserved.get("budget_denial"):
                    if probe:
                        state["until"] = time.monotonic()
                    fail(429, "Team token or INR limit reached")
                usage = {}
                streaming = False
                response = None
                tick = time.monotonic()
                try:
                    req = self.client.build_request(
                        "POST",
                        self.urls[n],
                        json=payload,
                        headers={"Authorization": "Bearer " + token},
                    )
                    response = await self.client.send(req, stream=True)
                    status = response.status_code
                    trace["attempts"].append([n, status])
                    trace["spans"].append(
                        dict(
                            provider=n,
                            start_ms=round((tick - started) * 1000, 1),
                            headers_ms=round((time.monotonic() - tick) * 1000, 1),
                            status=status,
                        )
                    )
                    if status != 200:
                        if status not in (408, 429) and status < 500:
                            state.update(until=0, failures=0)
                            break
                        raise httpx.TransportError("retry")
                    if payload.get("stream"):
                        lines = response.aiter_lines()
                        first = await anext(lines, None)
                        if first is None:
                            raise httpx.TransportError("empty")

                        async def relay():
                            outcome = 502

                            def parse(line):
                                nonlocal outcome
                                if line.strip() == "data: [DONE]":
                                    outcome = 200
                                elif line.startswith("data:"):
                                    try:
                                        item = json.loads(line[5:])
                                        usage.update(
                                            item.get("usage")
                                            or item.get("x_groq", {}).get("usage")
                                            or {}
                                        )
                                    except ValueError:
                                        pass
                                return line + "\n"

                            try:
                                yield parse(first)
                                async for line in lines:
                                    yield parse(line)
                            finally:
                                await response.aclose()
                                await run_in_threadpool(self.ledger.change, key, settle)
                                end(outcome)

                        streaming = True
                        state.update(
                            failures=0,
                            until=0,
                            ms=int((time.monotonic() - tick) * 1000),
                        )
                        return StreamingResponse(
                            relay(),
                            media_type="text/event-stream",
                            headers={"X-Trace-ID": trace["request"]},
                        )
                    await response.aread()
                    result = response.json()
                    usage = result.get("usage") or {}
                    if schema is not None:
                        try:
                            obj = json.loads(result["choices"][0]["message"]["content"])
                            jsonschema.Draft202012Validator(schema).validate(obj)
                        except (
                            KeyError,
                            ValueError,
                            TypeError,
                            jsonschema.ValidationError,
                        ):
                            if trace.get("repair") or attempt == 2:
                                fail(422, "Schema repair failed")
                            trace["repair"] = True
                            payload["messages"] += [
                                {
                                    "role": "user",
                                    "content": "Correct your invalid output and return only JSON matching the schema.",
                                }
                            ]
                            continue
                    state.update(
                        failures=0, until=0, ms=int((time.monotonic() - tick) * 1000)
                    )
                    if vec is not None and not idx:
                        self.cache.save(scope, vec, result, policy.get("ttl", 300))
                    await run_in_threadpool(self.ledger.change, key, settle)
                    streaming = True
                    end(200)
                    if (
                        eligible
                        and random.randrange(100) < policy.get("shadow", 0)
                        and len(self.jobs) < 8
                        and not idx
                    ):
                        candidate = next(x for x in order if x != n)
                        job = asyncio.create_task(
                            self.mirror(key, policy, body, candidate, trace["request"])
                        )
                        self.jobs.add(job)
                        job.add_done_callback(self.jobs.discard)
                    return result
                except (httpx.TransportError, ValueError):
                    if response is None:
                        trace["attempts"].append([n, "transport error"])
                        trace["spans"].append(
                            dict(
                                provider=n,
                                start_ms=round((tick - started) * 1000, 1),
                                headers_ms=round((time.monotonic() - tick) * 1000, 1),
                                status="failed",
                            )
                        )
                    if status_if_known(response) == 429:
                        delay = response.headers.get("retry-after", "30")
                        state["until"] = time.monotonic() + min(
                            120, max(2, float(delay) if delay.isdigit() else 30)
                        )
                    state["failures"] += 1
                    if state["failures"] >= 5 and state["until"] <= time.monotonic():
                        state["until"] = time.monotonic() + 30
                    if (
                        status_if_known(response) == 429
                        or state["until"] > time.monotonic()
                    ):
                        break
                    if attempt < 2:
                        await asyncio.sleep(random.uniform(0.07, 0.15) * (2**attempt))
                finally:
                    if not streaming:
                        if response is not None:
                            await response.aclose()
                        await run_in_threadpool(self.ledger.change, key, settle)
        fail(503, "No provider available")


def status_if_known(response):
    return response.status_code if response is not None else 0
