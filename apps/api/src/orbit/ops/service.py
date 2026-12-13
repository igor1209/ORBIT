"""Operational read models. Every number is a query over the source-of-truth tables."""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


async def _rows(session: AsyncSession, sql: str, **params: Any) -> list[dict[str, Any]]:
    return [dict(r._mapping) for r in (await session.execute(text(sql), params)).all()]


async def organization_overview(
    session: AsyncSession, org_id: uuid.UUID, hours: int
) -> dict[str, Any]:
    p = {"org": org_id, "since": datetime.now(UTC) - timedelta(hours=hours)}
    executions = await _rows(
        session,
        """SELECT status, count(*) AS n,
                   avg(extract(epoch FROM finished_at - started_at)) * 1000 AS avg_ms,
                   percentile_cont(0.95) WITHIN GROUP (
                       ORDER BY extract(epoch FROM finished_at - started_at)) * 1000 AS p95_ms
              FROM workflow_executions
             WHERE organization_id = :org AND created_at > :since
             GROUP BY status""",
        **p,
    )
    queue = await _rows(
        session,
        """SELECT CASE WHEN status = 'QUEUED' AND available_at > now() THEN 'DELAYED'
                       ELSE status END AS state, count(*) AS n
             FROM execution_steps
            WHERE organization_id = :org AND status IN ('QUEUED', 'RUNNING', 'WAITING')
            GROUP BY 1""",
        org=org_id,
    )
    nodes = await _rows(
        session,
        """SELECT node_type, count(*) AS runs,
                   count(*) FILTER (WHERE status = 'FAILED') AS failed,
                   count(*) FILTER (WHERE attempt > 1) AS retried,
                   percentile_cont(0.5) WITHIN GROUP (
                       ORDER BY extract(epoch FROM finished_at - started_at)) * 1000 AS p50_ms,
                   percentile_cont(0.95) WITHIN GROUP (
                       ORDER BY extract(epoch FROM finished_at - started_at)) * 1000 AS p95_ms
              FROM execution_steps
             WHERE organization_id = :org AND finished_at > :since AND started_at IS NOT NULL
             GROUP BY node_type ORDER BY runs DESC""",
        **p,
    )
    errors = await _rows(
        session,
        """SELECT error->>'code' AS code, count(*) AS n, max(finished_at) AS last_at
              FROM workflow_executions
             WHERE organization_id = :org AND status IN ('FAILED', 'TIMED_OUT')
               AND created_at > :since
             GROUP BY 1 ORDER BY n DESC LIMIT 10""",
        **p,
    )
    recent_failures = await _rows(
        session,
        """SELECT id, workflow_id, status, error, finished_at
              FROM workflow_executions
             WHERE organization_id = :org AND status IN ('FAILED', 'TIMED_OUT')
               AND created_at > :since
             ORDER BY finished_at DESC NULLS LAST LIMIT 10""",
        **p,
    )
    ai = await _rows(
        session,
        """SELECT count(*) AS calls, count(*) FILTER (WHERE status = 'error') AS errors,
                   coalesce(sum(input_tokens), 0) AS input_tokens,
                   coalesce(sum(output_tokens), 0) AS output_tokens
              FROM ai_calls WHERE organization_id = :org AND created_at > :since""",
        **p,
    )
    security = await _rows(
        session,
        """SELECT actor, action, resource_type, resource_id, created_at FROM audit_events
             WHERE organization_id = :org AND created_at > :since
               AND (action LIKE 'member.%' OR action LIKE 'api_key.%'
                    OR action LIKE 'ai.%credential%' OR action = 'variables.update')
             ORDER BY created_at DESC LIMIT 20""",
        **p,
    )
    approvals = await _rows(
        session,
        "SELECT count(*) AS n FROM approvals WHERE organization_id = :org AND status = 'pending'",
        org=org_id,
    )
    return {
        "window_hours": hours,
        "executions": executions,
        "queue": queue,
        "nodes": nodes,
        "errors": errors,
        "recent_failures": recent_failures,
        "ai": ai[0],
        "pending_approvals": approvals[0]["n"],
        "security_events": security,
    }


async def platform(session: AsyncSession, stale_after_s: float) -> dict[str, Any]:
    """Tenant-neutral infrastructure state: workers and global queue depth (no org data)."""
    workers = await _rows(
        session,
        """SELECT id, hostname, pid, concurrency, active_steps, rss_bytes, cpu_seconds,
                  started_at, last_seen_at, stopped_at,
                  stopped_at IS NULL AND last_seen_at > now() - make_interval(secs => :stale)
                      AS live
             FROM workers
            WHERE stopped_at IS NULL OR stopped_at > now() - interval '1 day'
            ORDER BY live DESC, last_seen_at DESC LIMIT 50""",
        stale=stale_after_s,
    )
    queue = await _rows(
        session,
        """SELECT CASE WHEN status = 'QUEUED' AND available_at > now() THEN 'DELAYED'
                       ELSE status END AS state, count(*) AS n,
                  extract(epoch FROM now() - min(available_at) FILTER (
                      WHERE status = 'QUEUED' AND available_at <= now())) AS oldest_ready_s
             FROM execution_steps WHERE status IN ('QUEUED', 'RUNNING', 'WAITING')
            GROUP BY 1""",
    )
    db = await _rows(
        session,
        """SELECT count(*) FILTER (WHERE state = 'active') AS active,
                  count(*) AS total,
                  (SELECT setting::int FROM pg_settings WHERE name = 'max_connections') AS max
             FROM pg_stat_activity WHERE datname = current_database()""",
    )
    return {"workers": workers, "queue": queue, "database_connections": db[0]}


async def prometheus(
    session: AsyncSession, stale_after_s: float
) -> list[tuple[str, dict[str, str], float]]:
    """Global, org-free series for a scraper. (name, labels, value)."""
    out: list[tuple[str, dict[str, str], float]] = []
    for r in await _rows(
        session, "SELECT status, count(*) AS n FROM workflow_executions GROUP BY 1"
    ):
        out.append(("orbit_executions", {"status": r["status"]}, r["n"]))
    plat = await platform(session, stale_after_s)
    for r in plat["queue"]:
        out.append(("orbit_steps", {"state": r["state"]}, r["n"]))
        if r["oldest_ready_s"] is not None:
            out.append(("orbit_queue_oldest_ready_seconds", {}, float(r["oldest_ready_s"])))
    live = [w for w in plat["workers"] if w["live"]]
    out.append(("orbit_workers_live", {}, len(live)))
    out.append(("orbit_worker_slots", {}, sum(w["concurrency"] for w in live)))
    out.append(("orbit_worker_active_steps", {}, sum(w["active_steps"] for w in live)))
    for r in await _rows(
        session,
        """SELECT count(*) FILTER (WHERE attempt > 1) AS retried, count(*) AS total
             FROM execution_steps WHERE finished_at > now() - interval '1 hour'""",
    ):
        out.append(("orbit_steps_finished_1h", {}, r["total"]))
        out.append(("orbit_steps_retried_1h", {}, r["retried"]))
    for r in await _rows(
        session,
        """SELECT coalesce(sum(input_tokens), 0) AS i, coalesce(sum(output_tokens), 0) AS o
             FROM ai_calls""",
    ):
        out.append(("orbit_ai_tokens", {"direction": "input"}, r["i"]))
        out.append(("orbit_ai_tokens", {"direction": "output"}, r["o"]))
    return out
