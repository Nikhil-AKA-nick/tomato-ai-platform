# Local contract tests
Four passed using simulated providers. Hooks disabled, bearer and limits, 429 fallback, chaos bypass with SSE terminator and tools forwarding. One Starlette test client deprecation warning. No real model, cloud, concurrency or latency verification.
Second checkpoint: 6 local tests passed including SQLite restart and nested redaction. Direct smoke.py text, SSE and tool requests returned usage for both configured providers. Local TestClient auto chat returned 200 with choices for each chaos exclusion against real APIs. Docker engine unavailable. No hosted or load tests.
Latest checkpoint. 10 tests passed with RUN_EMBEDDINGS=true. Headless Edge verified login, team creation and 6 tabs at 1200 and 390 px. Live Groq/Gemini test returned 13 traces, 2234 tokens, 4 comparison results and 0 API errors. Refund progressed Eligible, Refunded, Already refunded. Loopback SQLite benchmark p95 647.4 ms for 50 streams after WAL. Cloud deployment, Redis and PostgreSQL not verified.
Verified FAQ miss then paraphrase hit through the local dashboard API with the BGE embedding model.
Deployment regression: enforce read access on copied Python and UI files even from mode 0600 build context. Dockerfile inspected locally. Linux rebuild still pending.
2026-12-27 hosted smoke check: fresh Edge context rendered sign-in over HTTPS. Health and provider discovery returned 200, unauthenticated console state 401. Disposable teams created. Forced Groq outage returned Gemini response. Forced Gemini outage streamed SSE through DONE. Groq requested get_order. Blocked fixture returned 403. Zero INR and fourth request with RPM 3 returned 429. Schema output valid. FAQ then paraphrase reported 252 then 0 tokens. No live admin session, payment, sustained availability or cloud load test verified.

## v2 candidate · December 27
- 12 pytest checks passed with RUN_EMBEDDINGS=true and fakeredis. Includes stream replay, experiment linkage, charges, tool exclusions, Hindi labels, role protection, revocation and MCP tool calls.
- Fresh local Edge checked 8 tabs at 1200 and 390 pixels. All 6 public lab buttons passed with local gateway and real providers before the final cooldown adjustment.
- Initial eval had two failed cases. After adding quota-aware waiting, two Groq 429 responses appeared in traces, but the final rerun completed four results with zero API errors, 15 traces and 1912 tokens. Completion does not imply 100% accuracy.
- 50 local streams completed with controlled SSE upstream and Windows SQLite. Observed p50 253.6 ms and p95 349.8 ms. The run includes client transport and falls short of the 50 ms goal.
- Redis integration used a test double. Docker upgrade and public checks completed below. Earlier hosted evidence applies to v1.

First v2 VM build failed at package import. Rollback verified via /health. Revised image sets directory traversal and file read permissions separately before the unprivileged import check. Docker unavailable on development host.

## Hosted v2 verification - 27 December 2026
Release d26baab on GCP reported version 2.0 with two providers. A fresh signed-out Edge session verified all six lab checks over HTTPS: Groq outage with Gemini fallback, semantic cache reuse, blocked topic, exhausted budget, tool call and schema check. A separate request with Gemini disabled returned HTTP 200, SSE deltas and [DONE]. A second call using the same 1 RPM key returned 429. The public documentation loaded. Unauthenticated console state and MCP calls returned 401.

The VM operator reported five containers running. External checks do not prove trace persistence, authenticated dashboard behavior or hosted performance under load.
Homepage and alerts update: 13 tests passed including reservation denial and clearing. Local Edge verified status sampling with fixture providers, 80 percent and exhausted notifications, direct review action, login and eight tabs. Public rollout pending.
14 local tests passed including primary, secondary, blank, incorrect and disabled credentials for console and MCP.
Release 2.1 local verification: 15 tests passed with vector checks enabled. Demo separation tested across two sessions, including prompts, actions, traces and evaluation runs. Edge verified demo sign-in and operator navigation at desktop and mobile widths. All six lab buttons passed locally with real providers. Synthetic tool run confirmed Eligible, Refunded, Already refunded. Four evaluation outputs, zero API errors, nine traces, 873 tokens. Release 2.1 public deployment still requires verification.
