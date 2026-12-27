# Tomato AI Platform

[Live console](https://34.47.255.231.sslip.io/) · [API docs](https://34.47.255.231.sslip.io/docs) · [Health](https://34.47.255.231.sslip.io/health)

The console requires a separately supplied operator password. Automated gateway tests can create a disposable team via POST /api/eval/team without console access.

OpenAI-compatible gateway with a shared operator console for two real providers. See ARCHITECTURE.md for trade-offs and TEST_REPORT.md for evidence. Intended for synthetic demos.

## Judge path

Version 2.0 adds a public lab to the home page. Each button creates a disposable team and checks an actual response. Start with Provider outage, Semantic cache and Budget limit. The console and MCP require operator credentials. Never use real customer information. See [the checklist](EVALUATION.md) for exact evidence and limitations.

## Source map

| Location | Responsibility |
|---|---|
| gateway.py | ASGI entry point, bearer authentication and exact test hooks |
| tomato/engine.py | Routing, retry, streaming, settlement and experiments |
| tomato/guardrails.py | Recursive text redaction |
| tomato/storage.py, ledger.py, worker.py | SQL, Redis, queue consumer and embedding index |
| tomato/console_api.py | Team management, versioned evaluations and refund tool loop |
| tomato/governance.py | Read-only MCP and redaction preview |
| web/ | Static dashboard and standalone evaluator lab |
| tests/ | Automated contract and regression tests |

## Local
Use Python 3.12, create a virtual environment, then run the following from the project root.

    python -m pip install -r requirements.txt
    cp .env.example .env

Fill in .env privately. Set ADMIN_PASSWORD to a fresh random password, both provider keys, model IDs, EMBEDDINGS=on and both test flags to true for evaluation. Never put real keys in Git. Launch with

    python -m uvicorn gateway:app --env-file .env --port 8080

Open http://127.0.0.1:8080. Enter ADMIN_PASSWORD. Test login is password-only and must be supplied privately by the operator. /docs and the deployment evaluation hooks are public. Restrict exposure to synthetic fixtures and dedicated provider quotas. Disable hooks after judging.

## Five-minute demo
1. Teams & keys → create Support. Save the key once. Select a routing policy and a cache threshold of 0.96.
2. Playground → ask "What is the refund policy?" and "What is your refund policy?" without a forced outage. Inspect cache and cost in Traces. Try a provider outage, then a synthetic phone number.
3. Prompt studio → save the default, edit it with the {message} variable and save again. Run comparison, refresh, inspect the case-level results, promote and select Use promoted prompt in Playground.
4. Refund agent → verify missing item and confirm. Repeating should show Already refunded. Inspect the tool loop's gateway traces.
5. Refresh Overview for spend, percentiles and failures. Metrics use the most recent 500 traces except cumulative team spend.

## Contracts
POST /api/eval/team with {} or rpm, budget_inr and blocked_topics. GET /api/eval/providers. POST /v1/chat/completions accepts Authorization Bearer keys, model auto, stream and tools. X-Tomato-Chaos accepts fail-provider=groq or fail-provider=gemini. Use a non-streaming response_format.json_schema with inline schema for repair.

## Verification
Install requirements-dev.txt to include fakeredis and browser checks. Run python -m pytest -q with RUN_EMBEDDINGS=true to include vector boundaries. python benchmark.py uses loopback HTTP. Windows SQLite results for 50 concurrent SSE requests after one warm-up were p50 253.6 ms and p95 349.8 ms to first event after subtracting each paired provider duration. This misses the 50 ms goal. No cloud performance claim. python verify_live.py consumes real quota. python browser_check.py uses optional Playwright and installed Edge.

## Status
Local exercises cover two providers, basic policy routing, retry, cooldown, RPM, usage settlement, restricted FAQ embeddings, PII patterns including Hindi digits, schema retry, prompt comparison, promotion, queue-backed traces and simulated refund tools. See ARCHITECTURE.md for limitations. The v2 source adds shadow comparisons, A/B assignment, Hindi PII previews, Redis Streams and an authenticated MCP tool endpoint. Check /health for version 2.0 before considering these live. See TEST_REPORT.md for hosted checks.

## AI usage log
Codex assisted with requirements, design, implementation, shell packaging, debugging and tests. Groq and Gemini served synthetic smoke and evaluation prompts. No user credentials belong in this repository.

## Budget notifications
Open Operator sign-in. Notifications on named, active teams refresh every 30 seconds while the signed-in tab is visible. INR and token warnings appear at 80% usage. A critical message appears at the limit or if the next reservation would exceed the available balance. Review limits opens the affected team. A successful reservation or policy save clears the last denial. Usage warnings remain while applicable. No email is sent. Public test teams are excluded.

Optional SECOND_ADMIN_PASSWORD grants full operator and MCP access. Leave blank to disable. Use a unique private password. After changing the VM .env, recreate the gateway using sudo docker compose up -d --no-deps --force-recreate gateway from ~/tomato.
