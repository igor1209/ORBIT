"""Plans and quotas (ADR-0008). Limits are enforced in the backend; billing is not connected.

The numbers are provisional engineering limits, sized from what a run costs this platform
(database rows per step, worker slots, provider tokens). They are not published prices and
must be revisited with real cost data before launch. `None` means not limited by the plan.
"""

import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from orbit.core.errors import DomainError, NotFoundError


@dataclass(frozen=True, slots=True)
class Plan:
    id: str
    label: str
    workflows: int | None
    executions_per_month: int | None
    members: int | None
    agents: int | None
    ai_tokens_per_month: int | None
    running_steps: int | None  # concurrent steps; also capped by ORBIT_WORKER_ORG_MAX_RUNNING
    history_days: int | None  # target for retention; not enforced automatically yet


PLANS: dict[str, Plan] = {
    p.id: p
    for p in (
        Plan("free", "Free", 5, 1_000, 3, 3, 200_000, 5, 7),
        Plan("starter", "Starter", 20, 10_000, 5, 5, 2_000_000, 10, 30),
        Plan("pro", "Pro", 100, 100_000, 20, 20, 10_000_000, 25, 90),
        Plan("business", "Business", 500, 1_000_000, 100, 100, 50_000_000, 50, 365),
        Plan("enterprise", "Enterprise", None, None, None, None, None, None, None),
    )
}

# Metric -> SQL counting current use for one organization (:org, :month_start).
USAGE_SQL: dict[str, str] = {
    "workflows": "SELECT count(*) FROM workflows WHERE organization_id = :org "
    "AND archived_at IS NULL",
    "executions_per_month": "SELECT count(*) FROM workflow_executions "
    "WHERE organization_id = :org AND created_at >= :month_start",
    "members": "SELECT count(*) FROM members WHERE organization_id = :org AND status = 'active'",
    "agents": "SELECT count(*) FROM agents WHERE organization_id = :org",
    "ai_tokens_per_month": "SELECT coalesce(sum(coalesce(input_tokens, 0) "
    "+ coalesce(output_tokens, 0)), 0) FROM ai_calls "
    "WHERE organization_id = :org AND created_at >= :month_start",
}


_PLAN = text("SELECT plan FROM organizations WHERE id = :org")
_PLAN_FOR_UPDATE = text("SELECT plan FROM organizations WHERE id = :org FOR UPDATE")
ALERT_RATIO = 0.8  # usage share that raises a limit alert


class QuotaExceeded(DomainError):
    status_code = 402


def month_start() -> datetime:
    now = datetime.now(UTC)
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


async def plan_of(session: AsyncSession, org_id: uuid.UUID, *, lock: bool = False) -> Plan:
    stmt = _PLAN_FOR_UPDATE if lock else _PLAN
    plan_id = await session.scalar(stmt, {"org": org_id})
    if plan_id is None:
        raise NotFoundError("organization_not_found", "Organization not found")
    return PLANS[plan_id]


async def used(session: AsyncSession, org_id: uuid.UUID, metric: str) -> int:
    value = await session.scalar(
        text(USAGE_SQL[metric]), {"org": org_id, "month_start": month_start()}
    )
    return int(value or 0)


async def require(session: AsyncSession, org_id: uuid.UUID, metric: str, adding: int = 1) -> None:
    """Refuse when `adding` more would pass the plan limit.

    Locks the organization row first, so concurrent creates for one organization are
    serialized until the caller's transaction ends: two requests cannot both take the last
    unit. Call it in the same transaction as the insert, before it.
    """
    plan = await plan_of(session, org_id, lock=True)
    limit = getattr(plan, metric)
    if limit is None:
        return
    current = await used(session, org_id, metric)
    if current + adding > limit:
        raise QuotaExceeded(
            "quota_exceeded",
            f"The {plan.label} plan allows {limit:,} {metric.replace('_', ' ')}; "
            f"{current:,} are in use",
            {"metric": metric, "limit": limit, "used": current, "plan": plan.id},
        )


async def usage(session: AsyncSession, org_id: uuid.UUID) -> dict[str, Any]:
    plan = await plan_of(session, org_id)
    p = {"org": org_id, "month_start": month_start()}
    metrics = {}
    for metric in USAGE_SQL:
        current = await used(session, org_id, metric)
        limit = getattr(plan, metric)
        metrics[metric] = {
            "used": current,
            "limit": limit,
            "ratio": None if not limit else round(current / limit, 4),
        }
    by_workflow = await session.execute(
        text(
            """SELECT w.id, w.name, count(e.id) AS executions,
                      count(e.id) FILTER (WHERE e.status = 'FAILED') AS failed
                 FROM workflow_executions e JOIN workflows w ON w.id = e.workflow_id
                WHERE e.organization_id = :org AND e.created_at >= :month_start
                GROUP BY w.id, w.name ORDER BY executions DESC LIMIT 20"""
        ),
        p,
    )
    by_agent = await session.execute(
        text(
            """SELECT a.name, count(*) AS calls,
                      coalesce(sum(c.input_tokens), 0) AS input_tokens,
                      coalesce(sum(c.output_tokens), 0) AS output_tokens
                 FROM ai_calls c LEFT JOIN agents a ON a.id = c.agent_id
                WHERE c.organization_id = :org AND c.created_at >= :month_start
                GROUP BY a.name ORDER BY calls DESC LIMIT 20"""
        ),
        p,
    )
    return {
        "plan": asdict(plan),
        "period_start": p["month_start"],
        "billing": {"provider": None, "status": "not_configured"},
        "metrics": metrics,
        "alerts": [
            m for m, v in metrics.items() if v["ratio"] is not None and v["ratio"] >= ALERT_RATIO
        ],
        "by_workflow": [dict(r._mapping) for r in by_workflow],
        "by_agent": [dict(r._mapping) for r in by_agent],
        "activation": await activation(session, org_id),
    }


async def activation(session: AsyncSession, org_id: uuid.UUID) -> dict[str, bool]:
    """First-run checklist, from real rows: what this organization has actually done."""
    checks = {
        "created_workflow": "SELECT 1 FROM workflows WHERE organization_id = :org",
        "published_workflow": "SELECT 1 FROM workflow_versions WHERE organization_id = :org "
        "AND state = 'published'",
        "completed_run": "SELECT 1 FROM workflow_executions WHERE organization_id = :org "
        "AND status = 'COMPLETED'",
        "invited_member": "SELECT 1 FROM members WHERE organization_id = :org",
        "added_credential": "SELECT 1 FROM credentials WHERE organization_id = :org",
        "created_agent": "SELECT 1 FROM agents WHERE organization_id = :org",
        "deployed_to_production": "SELECT 1 FROM deployments WHERE organization_id = :org "
        "AND environment = 'production'",
    }
    return {
        name: (await session.scalar(text(sql + " LIMIT 1"), {"org": org_id})) is not None
        for name, sql in checks.items()
    }


def claim_cap_sql() -> str:
    """CASE expression giving each plan's running-step cap, for the claim query."""
    cases = " ".join(
        f"WHEN '{p.id}' THEN {p.running_steps}" for p in PLANS.values() if p.running_steps
    )
    return f"CASE o.plan {cases} ELSE :org_cap END"
