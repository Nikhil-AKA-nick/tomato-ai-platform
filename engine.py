import asyncio, json, time, os, re, uuid
from collections import defaultdict
import httpx
import jsonschema
from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from guardrails import sanitize
from ledger import Cache
from starlette.concurrency import run_in_threadpool

class Engine:
    def __init__(self, providers, urls, transport, ledger):
        self.providers, self.urls, self.ledger = providers, urls, ledger
        self.client=httpx.AsyncClient(transport=transport,timeout=25,trust_env=False)
        self.cache=Cache()
        self.health=defaultdict(lambda:dict(failures=0,until=0,ms=1000))
        self.rates={n:float(os.getenv(n.upper()+"_INR_PER_M", "10" if n=="groq" else "30")) for n in providers}

    async def run(self, key, policy, body, chaos="", pin=None, internal=False):
        started=time.monotonic()
        trace=dict(team=key[:16],route=policy.get("route","cheapest"),provider="none",tokens=0,
                   cost=0,hit=False,fallback=False,attempts=[],request=uuid.uuid4().hex[:12])
        def end(status):
            trace.update(status=status,ms=round(1000*(time.monotonic()-started),2))
            self.ledger.emit(trace.copy())
        def fail(code, reason):
            end(code)
            raise HTTPException(code,reason)
        if not policy.get("budget_inr"):
            fail(429,"Budget exhausted")
        if len(json.dumps(body))>64000:
            fail(413,"Input too long")
        raw=json.dumps(body.get("messages"),ensure_ascii=False).casefold()
        if any(t and t.casefold() in raw for t in policy.get("blocked_topics",[])):
            fail(403,"Blocked topic")
        clean=sanitize(body)
        trace["redacted"]=clean!=body
        body=clean
        msgs=body.get("messages",[])
        fmt=body.get("response_format") or {}
        schema=fmt.get("json_schema",{}).get("schema")
        if schema is not None:
            if body.get("stream") or '"$ref"' in json.dumps(schema):
                fail(400,"Schema validation requires nonstreaming inline schema")
            try:
                jsonschema.Draft202012Validator.check_schema(schema)
            except jsonschema.SchemaError:
                fail(400,"Invalid schema")
            body["response_format"]={"type":"json_object"}
            body["messages"]=[{"role":"system","content":"Return JSON matching "+json.dumps(schema)}]+msgs
        def rank(n):
            score={"fastest":self.health[n]["ms"],"quality":int(n!="gemini"),
                   "best quality":int(n!="gemini")}.get(trace["route"],self.rates[n])
            return (body.get("model")!=self.providers[n][0],score)
        order=[pin] if pin else sorted(self.providers,key=rank)
        vec=None
        if (self.cache.enabled and not internal and not chaos and len(msgs)==1 and
            not trace["redacted"] and msgs[0].get("role")=="user" and
            set(body)<= {"model","messages","temperature"} and body.get("temperature",0)==0):
            text=msgs[0].get("content","")
            if isinstance(text,str) and re.fullmatch("[a-zA-Z ?.,]+",text) and re.search(r"\b(policy|policies|faq)\b",text,re.I) and not re.search(r"\b(my|not|never|except|no)\b",text,re.I):
                scope=(key,tuple(order),body.get("model"),tuple(sorted(re.findall(r"refund|delivery|cancel|payment|return",text.lower()))))
                try:
                    vec,cached=await run_in_threadpool(self.cache.lookup,scope,text,policy.get("threshold",.96))
                    if cached:
                        trace.update(hit=True,provider="cache")
                        end(200)
                        return {**cached,"usage":{"prompt_tokens":0,"completion_tokens":0,"total_tokens":0}}
                except Exception:
                    trace["cache_error"]=True
        usage={}
        hold=0
        def settle(p):
            tokens=usage.get("total_tokens",0)
            charge=round(tokens*rate/1e6,9)
            p["held"]=max(0,p.get("held",0)-hold)
            p["held_inr"]=max(0,p.get("held_inr",0)-hold*rate/1e6)
            p["tokens"]=p.get("tokens",0)+tokens
            p["spent"]=round(p.get("spent",0)+charge,9)
            trace["tokens"]+=tokens
            trace["cost"]+=charge
        for idx,n in enumerate(order):
            state=self.health[n]
            trace.update(provider=n,fallback=bool(idx))
            if chaos=="fail-provider="+n or state["until"]>time.monotonic():
                trace["attempts"].append([n,"chaos" if chaos=="fail-provider="+n else "open"])
                continue
            model,token=self.providers[n]
            rate=self.rates[n]
            payload={**body,"model":model}
            if payload.get("stream"):
                payload["stream_options"]={"include_usage":True}
            cap=payload.get("max_completion_tokens",payload.get("max_tokens",1024))
            if type(cap)!=int or cap<1 or cap>8192:
                fail(400,"Invalid output limit")
            if "max_completion_tokens" not in payload:
                payload["max_tokens"]=cap
            for attempt in range(2):
                hold=len(json.dumps(payload).encode())+cap+64
                def reserve(p):
                    if (p.get("spent",0)+p.get("held_inr",0)+hold*rate/1e6>p["budget_inr"]
                        or p.get("tokens",0)+p.get("held",0)+hold>p.get("token_budget",1000000)):
                        raise OverflowError
                    p["held"]=p.get("held",0)+hold
                    p["held_inr"]=p.get("held_inr",0)+hold*rate/1e6
                try:
                    await run_in_threadpool(self.ledger.change,key,reserve)
                except OverflowError:
                    fail(429,"Team token or INR limit reached")
                usage={}
                streaming=False
                response=None
                tick=time.monotonic()
                try:
                    req=self.client.build_request("POST",self.urls[n],json=payload,
                         headers={"Authorization":"Bearer "+token})
                    response=await self.client.send(req,stream=True)
                    status=response.status_code
                    trace["attempts"].append([n,status])
                    if status!=200:
                        if status not in (408,429) and status<500:
                            break
                        raise httpx.TransportError("retry")
                    if payload.get("stream"):
                        lines=response.aiter_lines()
                        first=await anext(lines,None)
                        if first is None:
                            raise httpx.TransportError("empty")
                        async def relay():
                            outcome=502
                            def parse(line):
                                nonlocal outcome
                                if line.strip()=="data: [DONE]":
                                    outcome=200
                                elif line.startswith("data:"):
                                    try:
                                        item=json.loads(line[5:])
                                        usage.update(item.get("usage") or item.get("x_groq",{}).get("usage") or {})
                                    except ValueError:
                                        pass
                                return line+"\n"
                            try:
                                yield parse(first)
                                async for line in lines:
                                    yield parse(line)
                            finally:
                                await response.aclose()
                                await run_in_threadpool(self.ledger.change,key,settle)
                                end(outcome)
                        streaming=True
                        state.update(failures=0,until=0,ms=int((time.monotonic()-tick)*1000))
                        return StreamingResponse(relay(),media_type="text/event-stream",headers={"X-Trace-ID":trace["request"]})
                    await response.aread()
                    result=response.json()
                    usage=result.get("usage") or {}
                    if schema is not None:
                        try:
                            obj=json.loads(result["choices"][0]["message"]["content"])
                            jsonschema.Draft202012Validator(schema).validate(obj)
                        except (KeyError,ValueError,TypeError,jsonschema.ValidationError):
                            if attempt or trace.get("repair"):
                                fail(422,"Schema repair failed")
                            trace["repair"]=True
                            payload["messages"]+=[{"role":"user","content":"Correct your invalid output and return only JSON matching the schema."}]
                            continue
                    state.update(failures=0,until=0,ms=int((time.monotonic()-tick)*1000))
                    if vec is not None and not idx:
                        self.cache.save(scope,vec,result,policy.get("ttl",300))
                    await run_in_threadpool(self.ledger.change,key,settle)
                    streaming=True
                    end(200)
                    return result
                except (httpx.TransportError,ValueError):
                    state["failures"]+=1
                    if state["failures"]>=5:
                        state["until"]=time.monotonic()+30
                    if status_if_known(response)==429 or state["until"]>time.monotonic():
                        break
                    if not attempt:
                        await asyncio.sleep(.15)
                finally:
                    if not streaming:
                        if response is not None:
                            await response.aclose()
                        await run_in_threadpool(self.ledger.change,key,settle)
        fail(503,"No provider available")


def status_if_known(response):
    return response.status_code if response is not None else 0
