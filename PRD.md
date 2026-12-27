# Tomato AI Platform

## Release objective
By 27 December 2026, 23:59 IST, give an evaluator one public HTTPS link that works in incognito through 31 January 2027. A developer can integrate once, a platform operator can investigate failures and spend, and a support agent can safely resolve a refund. Use synthetic orders and real inference. Target ₹0 within verified quotas.

## Acceptance scenarios
|ID / points|What the evaluator should be able to prove|
|---|---|
|M1 / 15|Create two teams. Use an unmodified OpenAI client to stream text and request tools from each of two real providers. Revoked and invalid keys fail.|
|M2 / 15|Select cheapest, fastest or highest quality per route. Inject failure of the preferred provider and receive a valid answer. Inspect retries, circuit state and recovery.|
|M3 / 10|Exhaust key RPM, team tokens and rupees independently. Confirm distinct 429 errors and reconcile concurrent calls against provider usage.|
|M4 / 8|Paraphrase a public FAQ and observe a cache hit. Change team, order ID, prompt version or TTL and prove isolation. Tune threshold and inspect hit rate.|
|M5 / 12|Inspect sanitized outbound text and traces for Indian phones, PAN, Aadhaar and email. Reject blocked topics before inference. Allow exactly one schema repair and show failure if still invalid.|
|M6 / 12|Edit prompt variables, create a labeled dataset, run v1 and v2 on two models and inspect accuracy, latency, cost and failed cases. Promote and roll back without restart.|
|M7 / 10|Open a request timeline with provider attempts, route, tokens, ₹, cache, fallback and duration. Filter p50/p95, spend and error rate by team and time.|
|M8 / 8|Resolve a missing item using real tool calls through the gateway. Confirm amount before mock issuance. Repeat the request and prove a single refund.|
|Engineering / 10|Reproduce setup, run contract tests and inspect deployed benchmark methodology, architecture and trade-offs.|

## Operator experience
Start with overview, then a live lab linking each experiment to its trace. Include team, key, policy and budget editors (G1). Show loading, degraded and empty states. Display estimated INR separately from billed costs. Demo users can mutate only disposable fixtures. Never display stored secrets.

## Extensions in delivery order
G2 measures 50 concurrent streams with a p95 gateway overhead target below 50 ms. Hindi PII fixtures cover Devanagari digits and mixed-language labels. G3 compares sanitized shadow responses asynchronously with tools disabled. A/B experiments report outcome, latency and cost per arm. A read-only MCP tool answers yesterday’s top-spending team in IST. Ship extensions only with live evidence.

## Release gate
Public repository created after unlock, secret-free history, README with setup, test access, status and AI usage log, ARCHITECTURE with diagram, schema and trade-offs. Verify every endpoint externally before locking links. Prepare a 20-minute walkthrough covering hot path, circuit recovery, cache mistakes and 10× traffic.
