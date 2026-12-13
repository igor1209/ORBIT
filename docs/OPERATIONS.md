# Operations runbook

## Processes

| Process | Command | Scale |
|---|---|---|
| Migrations (one-shot, before the others) | `alembic upgrade head` | 1 |
| API | `uvicorn orbit.main:create_app --factory --host 0.0.0.0 --port 8000` | N (stateless; rate-limit counters are per process) |
| Worker | `python -m orbit.execution.worker` | N; each runs `ORBIT_WORKER_CONCURRENCY` steps at once |
| PostgreSQL | managed or the compose service | 1 primary |

- **Adding workers:** start more worker processes. Nothing needs to be registered; each one claims with `SKIP LOCKED` and shows up in Operations within one sweep (`ORBIT_WORKER_SWEEP_INTERVAL_S`).
- **Stopping a worker:** SIGTERM stops claiming and gives in-flight steps `ORBIT_WORKER_SHUTDOWN_GRACE_S` to finish. Steps still running after that lose their lease and are re-queued by another worker.
- **Database connections:** each worker opens up to `concurrency + 2` connections; each API process opens `ORBIT_DATABASE_POOL_SIZE`. Keep the sum under Postgres `max_connections`; Operations shows the current numbers.

## Configuration (production)

| Variable | Production value |
|---|---|
| `ORBIT_ENVIRONMENT` | `production` (the API refuses to start without auth) |
| `ORBIT_AUTH_REQUIRED` | `true`; create the first owner key with `python -m orbit.access.bootstrap …` |
| `ORBIT_SECRET_KEY` | 32 random bytes, base64. Keep it in the secret manager and back it up apart from the database: without it, stored credentials cannot be read |
| `ORBIT_DATABASE_URL` | primary DSN; TLS through the driver's `sslmode` |
| `ORBIT_LOG_JSON` | `true` |
| `ORBIT_RATE_LIMIT_PER_MINUTE` / `ORBIT_WEBHOOK_RATE_LIMIT_PER_MINUTE` | 600 / 120 by default; 0 disables |
| `ORBIT_WORKER_CONCURRENCY` | 10 by default; raise it for I/O-bound flows |
| `ORBIT_WORKER_ORG_MAX_RUNNING` | 50 by default; how many running steps one organization may hold platform-wide |
| `ORBIT_EXECUTION_DEFAULT_DEADLINE_S` | 3600; also how long an approval can wait |
| `ORBIT_HTTP_ALLOW_PRIVATE` | `false` (never true in production) |

## Health and monitoring

- **Probes:** `/health/live` is liveness. `/health/ready` is readiness and checks the database; it returns 503 when the database is down.
- **Metrics:** `/metrics` serves Prometheus text with aggregates only. Scrape it from the internal network; nginx does not proxy it.
- **Suggested alerts:**
  - `orbit_workers_live == 0` for 1 minute.
  - `orbit_queue_oldest_ready_seconds > 60`.
  - The failure rate in Operations goes above 5%.
  - `orbit_worker_active_steps / orbit_worker_slots > 0.8` for 10 minutes: add workers.
- **Operations page** (`/operations`, admin role): runs, failure rate, p95 run time, queue, workers (live, stopped or missing), node latency and retries, errors with links to the failed runs, access changes and AI use. It refreshes every 5 s.
- **Tracing a request:** every response carries `X-Request-ID`. Worker log lines carry `execution_id`, `node_id` and `attempt`; follow a run through `GET /executions/{id}/events`.

## Backup and restore

Back up the database and `ORBIT_SECRET_KEY`. They are separate on purpose.

1. Back up nightly:
   ```bash
   pg_dump --format=custom --no-owner "$DATABASE_URL" > orbit-$(date +%F).dump
   ```
2. Restore into an empty database:
   ```bash
   pg_restore --no-owner --dbname "$EMPTY_DATABASE_URL" orbit-YYYY-MM-DD.dump
   ```
3. Run `alembic upgrade head` against the restored database, then start the API and workers with the **same** `ORBIT_SECRET_KEY`.
4. Runs that were `RUNNING` when the backup was taken resume: their leases have expired, so the sweeper re-queues their steps. Steps already sent to external systems may run again. HTTP nodes send idempotency keys so the receiver can deduplicate.

Test a restore at least once a quarter, into a scratch database.

## Release and rollback

- **Release:** build images tagged with the git SHA, run the migration job, then roll the API and workers.
- **Rolling back the application:** redeploy the previous image tag. Migrations are additive and backwards-compatible within a release. Before any `alembic downgrade`, read that migration's `downgrade()`: some refuse to run while data depends on them (for example, steps in `WAITING` for 0004).
- **Rolling back a workflow:** deploy an older version to the environment (ADR-0007). This is not a code rollback.

## Data retention

Delete finished executions older than N days. Steps, events and approvals cascade with them; audit events and the AI usage ledger are kept. Running work is never touched.

1. Dry run first, to see what would go:
   ```bash
   python -m orbit.execution.retention --older-than-days 90
   ```
2. Then delete. This cannot be undone, so take a backup first:
   ```bash
   python -m orbit.execution.retention --older-than-days 90 --apply
   ```

## Load and failure tests

`apps/api/scripts/loadtest.py` drives a running API.

- It creates a throwaway organization and a chain workflow, then starts N runs with Idempotency-Keys, replaying each one with `--replay`.
- It waits for every run to finish, then checks integrity: one execution per key, every run `COMPLETED`, every sampled step run exactly once.
- It never deletes anything. On a local API, set `ORBIT_RATE_LIMIT_PER_MINUTE=0`, because the test itself exceeds the default limit.

| Profile | Command |
|---|---|
| smoke | `--runs 50 --concurrency 5 --nodes 3 --replay` |
| standard | `--runs 300 --concurrency 20 --nodes 3 --replay` |
| wide | `--runs 200 --concurrency 10 --nodes 30 --replay` |

### Results on 2026-12-12

Setup: a laptop, PostgreSQL 18, 2 API processes, 2 workers with concurrency 10 each.

| Profile | Before (poll only) | After (wake on completion) | Integrity |
|---|---|---|---|
| standard (300 runs × 4 steps) | 26.0 s, 46 steps/s | 19.6 s, 61 steps/s | 300/300 completed, 0 duplicates |
| wide (200 runs × 31 steps) | 156.2 s, 40 steps/s | 69.2 s, 90 steps/s | 200/200 completed, 0 duplicates |

- **Trigger latency (standard):** p50 about 330 ms, p95 about 600–700 ms. Each trigger runs in one transaction that creates all steps and completes the trigger inline.
- **Worker killed mid-load:** the `kill -9` test started 150 runs × 11 steps and killed one worker after 8 s. 15 steps were running and 8 of them belonged to the dead worker.
  - Those 8 were reclaimed (`step.reclaimed`) after the 30 s lease.
  - All 150 runs completed, with no step run twice.
  - The queue was empty at the end.
  - The dead worker showed as "missing" in Operations.
- **Automated, in CI** (`tests/test_reliability_e2e.py`):
  - transient failure and retry;
  - Idempotency-Key replay;
  - crash and lease recovery;
  - cancel and permanent failure;
  - events, metrics and Operations reflecting real states;
  - tenant isolation of the operations view;
  - the fairness cap;
  - a worker with an unreachable database keeps running;
  - `429` with `Retry-After` and `X-Request-ID`;
  - retention.
- **Database outage:** readiness returns 503 (`tests/test_health.py`), and a worker that cannot reach the database keeps polling instead of crashing. A live failover drill is not automated.

### Performance budgets

| What | Budget | Measured |
|---|---|---|
| API trigger, p95, local load | < 1 s | 0.6–0.7 s |
| Step overhead on a trivial node | < 50 ms at 2×10 slots | about 11–22 ms of worker time per step |
| Initial JS (gzip) | < 150 KB | 130 KB |
| Builder chunk (gzip), loaded on demand | < 120 KB | 94 KB |
| Operations endpoint | < 300 ms on 10k recent steps | not yet measured at that size |
