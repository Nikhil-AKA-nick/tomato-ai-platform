# Tomato AI Platform

[**Open the live workspace**](https://34.47.255.231.sslip.io/) · [User guide](https://34.47.255.231.sslip.io/assets/guide.html) · [API reference](https://34.47.255.231.sslip.io/docs) · [Health](https://34.47.255.231.sslip.io/health) · [Verification report](TEST_REPORT.md)

Tomato’s 40 product teams need a common way to use AI without losing track of cost, reliability or customer privacy. This project puts one OpenAI-compatible gateway between applications and two real providers. The refund agent demonstrates how a support team uses it.

## Interviewer access

[Open Tomato AI](https://34.47.255.231.sslip.io/) and select **Operator sign-in**. No username is required.

| Access | Password | What you can test |
|---|---|---|
| Demo | `TomatoDemo` | Explore a dedicated workspace, run evaluations and resolve mock refunds. |
| Full administrator | Provided privately by the project owner | Create and revoke keys, change budgets and inspect all teams. |

For one-click access, select **Explore demo** on the homepage.

Each demo session lasts up to 30 minutes, with 20 requests per minute, 30,000 tokens and ₹2 of estimated usage. Reloading loses your session. Use only synthetic examples. Provider free-tier quotas can delay requests.

[![Tomato AI home with live gateway status and interactive checks](docs/images/home.png)](https://34.47.255.231.sslip.io/)

## Try three workflows

1. **Keep support online.** Run **Provider outage** on the homepage. The lab excludes Groq and verifies a Gemini response. Try **Semantic cache** to compare token counts for two similar questions.
2. **Resolve a complaint.** Enter the demo, choose **Refund agent**, verify the missing cola on TOM-1024, then confirm ₹60. Repeat the claim. The ledger prevents a second refund. Open **Traces** and expand an attempt.
3. **Decide which prompt to ship.** Open **Prompt studio** and run the two prepared versions on both providers. Refresh to inspect accuracy, latency, cost and individual failures. Promote a version, then use it in **Playground**. Demo promotions remain scoped to your session.

## What each feature solves

| Operator question | Feature | Verification |
|---|---|---|
| Can our existing app stream and call tools? | 1 · Bearer keys, chat completions, SSE and function calls | [API contract](#api-contract) |
| What happens during an outage? | 2 · Cost, speed or quality preference, retries, circuit cooldown and fallback | Playground → Simulate failure |
| Why did support hit its limit? | 3 · RPM, token reservations, estimated INR and 80% alerts | Teams & keys → Review limits |
| Can we avoid duplicate calls? | 4 · Team-scoped BGE vectors, threshold and TTL for eligible FAQs | Live tests → Semantic cache |
| Are customer identifiers leaving the app? | 5 · Pattern redaction including Hindi digits, topic blocks and one JSON repair | Governance → Inspect input |
| Can a bad prompt be rolled back? | 6 · Versioned templates, labeled cases, two-model comparisons and promotion | Prompt studio |
| Which call failed and how much did it cost? | 7 · Redis Streams, separate writer, p50/p95, errors, spend and request timelines | Overview → Traces |
| Can the model invent a refund? | 8 · Server-validated order, amount, confirmation and duplicate check | Refund agent |
| How do we test a candidate? | 9 · Background shadow calls and paired status, latency and estimated cost | Experiments |
| What else can operators measure? | 10 · Randomized A/B allocation, read-only MCP tools and Hindi PII checks | Experiments and Governance |

### Screenshots

Captured from the local release with synthetic orders and live provider calls. The values are examples from that run.

![Team metrics and request latency](docs/images/overview.png)

<details><summary>Refund agent and verified INR receipt</summary>

![Refund result](docs/images/refund.png)

</details>

<details><summary>Provider timing and trace details</summary>

![Trace explorer](docs/images/trace.png)

</details>

<details><summary>Hindi and English privacy preview</summary>

![PII inspection](docs/images/privacy.png)

</details>

## Architecture

```mermaid
flowchart LR
  A[Product teams] --> C[Caddy HTTPS]
  B[Console and demo] --> C
  subgraph API[FastAPI process]
    D[Control plane] --> E[Refund tools]
    D --> F[Evaluation jobs]
    E --> G[Gateway engine]
    F --> G
    G --> H[Policy and budget checks]
    H --> I{Eligible FAQ match?}
    I -->|Miss or bypass| J[Router and retries]
    I -->|Hit| K[Cached result]
    G -. Sanitized event .-> Q[Bounded queue]
  end
  C --> D
  C --> G
  J --> L[Groq]
  J --> M[Gemini]
  H --> R[(Redis RPM)]
  H --> P[(PostgreSQL)]
  D --> P
  Q --> S[Redis Stream]
  S --> W[Trace worker]
  W --> P
```

The control plane, evaluation jobs and gateway run in one FastAPI process. Caddy, PostgreSQL, Redis and the trace consumer run separately. The gateway checks budget before inference and sends sanitized trace events to a bounded queue so database trace writes stay off the request path. The same gateway applies to agent and evaluation traffic.

[Data model and trade-offs](ARCHITECTURE.md) · [Full feature checklist](EVALUATION.md) · [Deployment](DEPLOYMENT.md)

## API contract

```python
import httpx

base = "https://34.47.255.231.sslip.io"
with httpx.Client(base_url=base, timeout=45) as client:
    team = client.post("/api/eval/team", json={"rpm": 5, "budget_inr": 1})
    team.raise_for_status()
    key = team.json()["api_key"]
    reply = client.post(
        "/v1/chat/completions",
        headers={"Authorization": f"Bearer {key}", "X-Tomato-Chaos": "fail-provider=groq"},
        json={"model": "auto", "messages": [{"role": "user", "content": "Reply OK"}]},
    )
    reply.raise_for_status()
    print(reply.json()["choices"][0]["message"]["content"])
```

GET `/api/eval/providers` lists accepted provider names. Unknown models use team policy. Set `stream: true` for SSE or pass OpenAI-style `tools`. JSON schema repair requires a non-streaming request. Test hooks are environment-gated. Disable them after evaluation.

## Run locally

Python 3.12 from the repository root

```shell
python -m venv .venv
# Activate the environment for your shell, then run
python -m pip install -r requirements-dev.txt
cp .env.example .env
```

Set a private ADMIN_PASSWORD, GROQ_API_KEY, GEMINI_API_KEY and model IDs. Tested with `openai/gpt-oss-20b` and `gemini-3.5-flash-lite`. Enable ENABLE_EVAL_HOOKS and ENABLE_CHAOS_TESTING for the lab. Set EMBEDDINGS=on for local semantic matching. Keep SECOND_ADMIN_PASSWORD private or blank. For Compose, also configure SITE and a random alphanumeric POSTGRES_PASSWORD.

```shell
python -m uvicorn gateway:app --env-file .env --port 8080
```

Open http://127.0.0.1:8080. Local mode defaults to SQLite, local fixed-window limits and a writer thread. Compose uses PostgreSQL, Redis and a separate trace worker.

## Evidence and limitations

- Run `python -m pytest -q` with RUN_EMBEDDINGS=true for the full suite. `python browser_check.py` uses installed Edge. `verify_lab.py`, `verify_live.py` and `capture_docs.py` use real provider quota.
- G2 load test — `python benchmark.py` completed 50 concurrent local HTTP streams. Windows SQLite p50 was **253.6 ms** and p95 **349.8 ms** to first event after subtracting paired controlled upstream time. This includes loopback client transport and misses the 50 ms goal. No cloud latency claim.
- Alerts refresh every 30 seconds in a visible signed-in tab. They cover INR and token usage, exhaustion and rejected reservations. Costs use configurable blended rates, not invoices. Quality routing uses a configured model preference.
- This is a synthetic competition deployment. Pending reservations can survive crashes. Sessions and background evaluation tasks are process-local. Access expires but database records remain. Public test endpoints can consume quota. See [architecture](ARCHITECTURE.md) before considering production traffic.

## Source map and AI usage

`gateway.py` exposes the API. `tomato/` contains the inference engine, storage, worker, operator console, demo isolation and governance. `web/` contains the browser UI and guide. `tests/` contains regression checks.

Codex assisted with design, code, UI, test execution, debugging, deployment scripts and documentation. Groq and Gemini provided synthetic inference, tool calls and evaluation results. Screenshots were captured from the application in Edge.
