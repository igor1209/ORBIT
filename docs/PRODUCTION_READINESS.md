# Production readiness — audit and status (Phase 5, 2026-12-12)

This audit was done against the code, not the earlier docs. Each finding has a severity and a status. Measurements are in [OPERATIONS.md](OPERATIONS.md#load-and-failure-tests).

## Architecture as found

- **Shape:** a modular monolith. One FastAPI API, N stateless worker processes, PostgreSQL as the only stateful service. No Redis and no broker.
- **Queue:** `execution_steps` is the queue (ADR-0005).
  - Claims use `UPDATE … FOR UPDATE SKIP LOCKED` with a lease and a heartbeat.
  - A sweeper re-queues expired leases (`step.reclaimed`). After 3 reclaims the step fails with `worker_lost`.
  - Deadlines time out runs.
- **Consistency with the database:** enqueue and state change happen in the same transaction, because the queue *is* the database. An outbox is therefore unnecessary: there is no second system to keep in sync. Successors are created in the transaction that records the predecessor's outcome.
- **Idempotency:**
  - A trigger `Idempotency-Key` is unique per organization; a replay returns the same execution.
  - Every state transition is a compare-and-set on `(status, claimed_by, attempt)`, so a late or duplicate worker result is discarded.
  - HTTP nodes send one idempotency key per attempt.
- **States:**
  - Executions: `RUNNING`, `COMPLETED`, `FAILED`, `CANCELLED`, `TIMED_OUT`.
  - Steps: `PENDING`, `QUEUED` (ready or delayed by `available_at`), `RUNNING`, `WAITING` (human approval), `COMPLETED`, `FAILED`, `SKIPPED`, `CANCELLED`.
  - A run is complete only when the engine finishes it, never when the triggering process exits.
- **Already tested before this phase:** retry with backoff and jitter, error routing, cancel, deadline, webhook paths, approval pause and resume, RBAC, tenant isolation, SSRF guard.

## Findings

| # | Severity | Finding | Status |
|---|---|---|---|
| 1 | High | No fairness between organizations: one tenant's burst could take every worker slot (FIFO by `available_at`). | **Fixed.** The claim skips organizations already at `ORBIT_WORKER_ORG_MAX_RUNNING` running steps, backed by the partial index `ix_execution_steps_running_org`. The cap is soft: one claim batch may overshoot it. |
| 2 | High | Workers polled 0.5–2 s between claims even when they had just enqueued the next step, so chained nodes waited for the poll. | **Fixed.** The loop wakes as soon as a local step finishes. Measured result: 30-node runs went from 156 s to 69 s (2.3×). |
| 3 | High | Workers could not be seen: nothing showed whether any worker was alive, how busy it was, or how much memory it used. | **Fixed.** The `workers` heartbeat table is upserted every sweep with active steps, peak RSS and CPU. It shows up in the Operations Center and in `/metrics`. A process killed with `kill -9` shows as "missing". |
| 4 | High | No metrics endpoint and no operational view; diagnosis meant reading logs. | **Fixed.** `/metrics` (Prometheus text, aggregates only), `GET /organizations/{org}/operations` (admin) and the Operations page. |
| 5 | High | No rate limiting on the API or on public webhooks. | **Partly fixed.** A fixed one-minute window per API key or IP (`ORBIT_RATE_LIMIT_PER_MINUTE`) and per webhook token answers `429` with `Retry-After`. The counters are per process: N replicas allow N× the limit. A shared counter (Redis or Postgres) is the next step. |
| 6 | Medium | Logs had no request id, and the worker's lines had no organization or execution id. | **Fixed.** `X-Request-ID` is accepted or generated and echoed back. A contextvar adds `request_id`, `organization_id`, `execution_id`, `node_id`, `node_type` and `attempt` to every JSON line. |
| 7 | Medium | Execution tables grow without bound. | **Fixed.** A retention CLI (dry run by default) deletes finished runs older than N days, in batches. Steps, events and approvals cascade with them; audit and AI usage are kept. |
| 8 | Medium | Initial frontend bundle was 725 KB (230 KB gzip) on every page, React Flow included. | **Fixed.** Route-level code splitting brings it to 419 KB (130 KB gzip, −43%). The builder (276 KB) loads only on the builder route. |
| 9 | Medium | No recovery test with a crashed worker. | **Fixed.** A test claims with a worker that never reports, lets the lease expire and checks that another worker finishes the run once. It was also checked live with `kill -9` under load (below). |
| 10 | Medium | `load_step_context` reads every completed step's output for each step, so a run costs O(n²) reads in its node count. | **Open.** It is visible at 30 nodes (90 steps/s against about 61 at 3 nodes per run of work). The fix is to read only the outputs the node's expressions reference, or to cache per execution in the worker. |
| 11 | Medium | Claim discovery is polling only; idle workers poll every 2 s. | **Open, accepted.** `LISTEN/NOTIFY` on enqueue would cut idle latency and load. The cost is low at current scale. |
| 12 | Medium | No per-workflow or per-agent spend limits beyond the per-node AI budget and agent limits. | **Partly fixed (Phase 6).** Plan quotas cap workflows, monthly runs, members, agents, monthly AI tokens and concurrent steps per organization (ADR-0008). Per-workflow and per-agent spend limits are still open. |
| 13 | Low | `/metrics` has no authentication. | **Accepted.** It exposes only aggregates with no organization labels, and nginx does not proxy it. Expose it only to the scraper's network. |
| 14 | Low | The audit middleware writes after the response, so a failed write is logged but not retried. | **Accepted** (ADR-0007). Access and deploy changes are audited inside their own transaction. |
| 15 | Low | No SSE or WebSocket: screens poll (Approvals and Operations every 5 s). | **Accepted** at current scale. |

## Security review summary

| Area | State |
|---|---|
| Tenant isolation | Every query filters by organization; composite FKs enforce it in the schema. A key used on another organization gets 404. Covered by tests. |
| Authorization | Central backend dependency with role per route (ADR-0007). The frontend only reflects it. |
| SSRF | The HTTP node and the agent `http_get` tool resolve the host and block private, loopback and link-local addresses unless `ORBIT_HTTP_ALLOW_PRIVATE` is set. Covered by tests. |
| SQL injection | All SQL is SQLAlchemy or `text()` with bound parameters. Ruff S608 is enforced. |
| XSS | React escapes output; no `dangerouslySetInnerHTML`. |
| CSRF | Not applicable: auth is a bearer header, not cookies. |
| Secrets | Credentials use AES-256-GCM with a key outside the database. API keys and webhook tokens are stored as SHA-256 and shown once. Headers are redacted in logs. |
| Prompt injection | Tool results are passed to the model as data; tools are authorized in code; delegation and budgets are bounded (ADR-0006). |
| Untrusted code | None is run. There is no code node; expressions are a path and template language, not `eval`. |
| Containers | The API image runs as a non-root user and has a healthcheck. Migrations run as a one-shot job before API and workers start. |
| Abuse | Rate limits as in finding 5; the webhook body is capped at 256 KiB. |
| Dependencies | Locked (`uv.lock`, `package-lock.json`). An automated vulnerability scan (`pip-audit`, `npm audit`) is not in CI yet. |

## Not done in this phase

- Redis or a broker, Kubernetes, OpenTelemetry tracing. Logs carry a request id and execution id end to end, which covers correlation today. OTel is worth adding when there is a collector to send to.
- Execution priority classes.
- A separate pool for heavy steps.
- Live chaos tests of database failover.
- Production compose profile and image signing.
