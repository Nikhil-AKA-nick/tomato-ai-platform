"""Local first-event timing. Uses a loopback SSE provider and real gateway HTTP."""
import os, asyncio, time, tempfile, math
import httpx, uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse
from gateway import URLS, create_app

up=FastAPI()
durations={}
@up.post("/")
async def reply(request:Request):
    tick=time.perf_counter()
    text=(await request.json())["messages"][0]["content"]
    async def stream():
        await asyncio.sleep(.12)
        durations[text]=time.perf_counter()-tick
        yield 'data: {"choices":[{"delta":{"content":"OK"}}]}\n\n'
        await asyncio.sleep(.05)
        yield 'data: {"choices":[],"usage":{"total_tokens":3}}\n\ndata: [DONE]\n\n'
    return StreamingResponse(stream(),media_type="text/event-stream")

async def main(path):
    os.environ.update(ENABLE_EVAL_HOOKS="true",EMBEDDINGS="off")
    URLS["groq"]="http://127.0.0.1:18761/"
    gw=create_app({"groq":("fake","mock")},database_url="sqlite:///"+path+"/bench.db")
    servers=[uvicorn.Server(uvicorn.Config(app,host="127.0.0.1",port=18761+i,log_level="error"))
             for i,app in enumerate([up,gw])]
    jobs=[asyncio.create_task(s.serve()) for s in servers]
    try:
        while not all(s.started for s in servers):
            await asyncio.sleep(.1)
        async with httpx.AsyncClient(base_url="http://127.0.0.1:18762",trust_env=False) as c:
            key=(await c.post("/api/eval/team",json={"rpm":200})).json()["api_key"]
            async def send(n):
                text="test"+str(n)
                start=time.perf_counter()
                async with c.stream("POST","/v1/chat/completions",headers={"Authorization":"Bearer "+key},
                        json=dict(messages=[dict(role="user",content=text)],stream=True,model="auto")) as r:
                    r.raise_for_status()
                    lines=r.aiter_lines()
                    assert "OK" in await anext(lines)
                    ms=1000*(time.perf_counter()-start-durations[text])
                    assert "[DONE]" in "".join([line async for line in lines])
                    return ms
            await send(-1)
            timings=sorted(await asyncio.gather(*(send(i) for i in range(50))))
            print("50 streams completed. p50 %.1f ms, p95 %.1f ms"%(timings[24],timings[47]))
    finally:
        for server in servers:
            server.should_exit=True
        await asyncio.gather(*jobs)
if __name__=="__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as path:
        asyncio.run(main(path))
