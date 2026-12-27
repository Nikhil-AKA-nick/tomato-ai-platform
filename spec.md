# Technical design

## Deployment boundary
One GCP Linux VM initially. Caddy terminates TLS and streams without buffering. Route /v1 and /api/eval to FastAPI gateway, management paths to control API, other paths to Next.js. Compose isolates gateway, control, agent, trace consumer, eval worker, PostgreSQL with pgvector and Redis. Only gateway receives provider secrets. Separate service identities and admin sessions from scoped team keys.

## Wire contract
- POST /api/eval/team accepts optional rpm, budget_inr, blocked_topics and returns {"api_key":"..."}. Store a digest only. Disable hooks outside evaluation deployment.
- GET /api/eval/providers returns {"providers":["groq","gemini"]} for configured providers.
- POST /v1/chat/completions requires Authorization: Bearer <key>. Unknown models including auto follow team policy. Preserve tool IDs, finish reasons and SSE [DONE]. X-Tomato-Chaos: fail-provider=<name> bypasses cache and simulates failure for that request only.

## Request path
1. Authenticate, validate body size and scope. Rate limit per key using atomic Redis window. Redact recursively before embeddings, inference or instrumentation. Never log headers or raw exceptions.
2. Apply team topic policy and resolve immutable prompt version. Only cache approved deterministic public FAQs. Skip tools, private context, IDs and ambiguous numbers. Partition by team, policy, model, prompt, language and schema. Require cosine threshold and unexpired TTL. Measure hits over eligible lookups.
3. Rank capable providers by versioned cost, rolling first-token latency or pinned eval accuracy. Reserve estimated input plus capped output transactionally against team token and INR balances. Price each billable attempt with decimal rates. Reconcile actual provider usage, retain unresolved reservations for missing usage and expire abandoned work through reconciliation.
4. Retry 429, 5xx and timeouts with bounded jitter and Retry-After within deadline. Open after five consecutive eligible failures for 30 seconds, then permit one distributed probe. Success closes, failure reopens. Synthetic failures never poison shared health. Fail over only before sending output. Terminate interrupted streams without splicing providers.
5. Validate strict JSON before release, buffering schema responses and allowing one repair. Validate tool arguments separately. Settle usage even on cancellation. Enqueue sanitized spans to bounded local buffer without awaiting trace storage. Count drops. Forward to Redis Streams with consumer groups, idempotent inserts, pending reclaim and dead-letter handling. Accounting remains independent.

## Persistence and jobs
Postgres tables scoped by team_id. teams → keys, policies, reservations, usage_ledger and traces → attempts. Unique attempt ID prevents double charging. prompts → versions with immutable templates and atomic active pointer. datasets → cases, runs → results unique by run/case/model/version. Cache vectors include expiry and embedding model ID. Orders → items → refunds with transactional remaining-value check and unique idempotency key.

Eval worker snapshots dataset, disables cache and pins models to avoid mislabeled fallback results. Grade exact expected decision, amount and tool arguments. Report failures in denominator. Agent loads orders by authenticated customer, checks eligibility and calculates amount server-side. Bind confirmation to order and amount. Never execute mutations in replay, shadow or eval mode.

## Operations
Fail closed when authorization or budget state is unavailable. Back up Postgres off-host and test restore. At 10× traffic measure provider quotas, database pools, embedding CPU and queue lag. Split workers first and share circuit state across replicas. Single VM remains a failure domain.
Benchmark using controlled SSE upstream and paired per-request first-byte timestamps. Report p95 of individual overhead samples, concurrency, environment and errors separately from real provider smoke results.
