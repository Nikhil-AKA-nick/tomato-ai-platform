# Tomato architecture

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

## Demo boundaries
The public code starts a new server-side session. Only the browser holds the session token. The request dependency binds its team to a context variable. SQL filters scope traces and refunds, while record kinds namespace prompt versions, runs and the active version. A random team digest scopes cache entries and budgets. The server checks ownership and caps before changing policies. Demo users cannot issue or revoke operator keys. Global provider health is shared.

Session access expires after 30 minutes or process restart. Demo records remain in SQL. This is a single-process demo design. Production would need lifecycle cleanup, shared session storage, identity-based permissions and abuse limits on team provisioning. Real credentials and customer data must stay out of this environment.

## Request and refund integrity
The gateway buffers schema-constrained responses for one validation repair. SSE attempts only switch providers before the first event. Traces include separate prompt and completion counts when available. Provider spans measure time to response headers, not full generation. Refund tools verify the selected order, require a recorded quote before confirmation and check the ledger again under the process lock. The receipt uses the recorded INR amount and a deterministic template to prevent currency hallucinations.
