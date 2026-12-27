# Tomato architecture

```mermaid
flowchart LR
 Browser --> Caddy
 SDK --> Caddy
 Caddy --> Gateway
 subgraph FastAPI
 UI --> Control
 Control --> Agent
 Agent --> Engine
 Control --> Eval
 Eval --> Engine
 Gateway --> Engine
 Engine --> Queue
 Queue --> RedisStream
 RedisStream --> Writer
 Engine --> Cache
 end
 Engine --> Groq
 Engine --> Gemini
 Gateway --> Redis
 Control --> SQL
 Writer --> SQL
 Engine --> SQL
```

Caddy terminates TLS. The FastAPI worker serves the static console, control routes, agent and data plane. Compose separates Postgres, Redis, the trace consumer and Caddy. The evaluation task and queue publisher share the API process. RAM queue and cache are not durable. Run one worker.

## Data
gateway_teams stores SHA-256 digests of random API keys, JSON policy, counters and reservations. Postgres row locks guard the JSON ledger during signed balance changes. Fixed-minute Redis RPM uses MULTI/EXEC. SQLite with WAL provides standalone development. records stores immutable prompt IDs, production reference, eval jobs with datasets, quote and refund IDs and sanitized traces. No raw messages stored in traces.

## Walkthrough
Request path ends after response and usage settlement. Trace insertion is delegated through a bounded queue to a writer thread. Lost events increment a counter. Retries use exponential backoff with jitter, HTTP 429 skips to fallback, five transient failures open a provider for 30 seconds. After cooldown the first request claims a 30 second probe window in one process. A 429 triggers a bounded cooldown. No failover after stream commitment.
Cache holds up to 500 BGE vectors. Eligibility excludes tools, IDs, PII matches and multi-turn prompts. Partition by team, route order, model and topic tokens. Similarity can still produce incorrect FAQ matches. Use synthetic data. Templates and agent requests bypass caching.
At 10× load the shared budget row, provider quotas, CPU inference and trace writer contend. Split the workers, deploy durable event transport, introduce coordinated probes and idempotent settlement before scaling horizontally.
A crash can leave reservations pending and missing provider usage is not reconciled. Costs use editable illustrative blended rates. Demo refunds are per team and order in a fixed synthetic catalog. There is no real payment or customer identity integration.

## v2 experiment boundaries
Experiments apply to single-turn auto requests without streaming, tool definitions, schema constraints, detected redaction or chaos. Assignment is random per request. Shadow calls are capped at eight concurrent tasks and charge the team independently. The comparison is operational, not a quality score. Trace replay uses request IDs to overwrite duplicate deliveries. An unavailable Redis instance, process failure before publish or stream trimming can still lose events. Eval jobs are in-process and interrupted jobs require rerunning. Public evaluation hooks provision disposable keys and consume quota. This deployment is for competition traffic.
