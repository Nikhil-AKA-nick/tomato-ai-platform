# Evaluation guide

Check GET /health for version 2.1 and two providers. The public lab needs no credentials. Use synthetic requests. Choose Explore demo or enter TomatoDemo at Operator sign-in. Full administrative key management requires a private operator password. Never put a password or provider key in the repository.

| Area | How to verify |
|---|---|
| M1 | POST /api/eval/team with {}. Use api_key in a Bearer header. Send model auto, messages and stream true to /v1/chat/completions. Check for SSE [DONE]. Try the Tool call button. |
| M2 | GET /api/eval/providers. Set X-Tomato-Chaos to fail-provider=groq or fail-provider=gemini. In Traces expand attempts. Select route on Teams & keys. Quality uses a configured preference, fastest uses last observed latency. |
| M3 | Set rpm to 1 and repeat. Set budget_inr to 0 for independent rejection. Compare usage with tokens and configured illustrative blended rates. |
| M4 | Lab → Semantic cache. Compare provider token counts on paraphrases. Repeat with another team for a cold lookup. Cache is conservative for public FAQ questions. |
| M5 | Governance → Inspect input. Check Hindi digits, phone, email, PAN and Aadhaar placeholders. Run topic and schema checks. A simulated malformed response exercises repair in tests/test_platform.py. |
| M6 | Save two templates containing {message}. Run comparison. Refresh until complete. Compare both models on exact matches, cost and latency. Promote either version and choose Use promoted prompt. |
| M7 | Overview → latency chart, p50, p95, errors, hits and team spend. Traces → inspect individual attempts. Allow a moment for the writer. |
| M8 | Select a demo team. Refund agent → verify order → confirm. Repeat the same order and check Already refunded. No actual funds move. |
| G1 | Create a scoped key, edit policy, test and revoke. |
| G2 | python benchmark.py. See TEST_REPORT.md. The local p95 target was missed. |
| G3 | Experiments → shadow 100%. Send a normal single-turn synthetic message in Playground. Refresh Experiments for paired latency, cost and candidate status. Reset sampling afterward. |
| Bonus | Experiments → Gemini allocation 50%. Compare assigned arms over multiple requests. Governance → Hindi redaction and MCP tools. |

### MCP
POST /mcp using Content-Type application/json and X-Admin. This is a stateless JSON-RPC subset for initialize, ping, tools/list and tools/call. No sessions or subscriptions. Use the restricted test environment only. Example body

    {"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":"top_spender_yesterday","arguments":{}}}

Yesterday is the previous calendar day in IST. Spend is the sum of available estimated trace costs. Missing data returns a null leader.

### Walkthrough
Follow an authenticated request through RPM, redaction, routing, cache eligibility, SQL reservation, provider attempts and settlement. The request path enqueues a sanitized event in RAM. An asynchronous publisher writes to Redis and the consumer persists events by request ID. Explain how a stream cannot safely switch after the first emitted chunk. Discuss quota recovery, false cache hits, single-host risk and the next bottleneck at 10× traffic.
