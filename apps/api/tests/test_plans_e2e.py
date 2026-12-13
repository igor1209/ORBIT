"""Plans and quotas: limits hold under concurrent creates, usage reflects real rows,
templates create publishable copies, and activation follows what the organization did."""

import asyncio
import dataclasses

import pytest
from httpx import AsyncClient
from sqlalchemy import create_engine, text

from orbit.billing import plans
from orbit.core.config import Settings
from orbit.execution.worker import Worker
from tests.support import make_org, run

FLOW = {"nodes": [{"id": "s", "type": "trigger.manual", "name": "S", "config": {}}], "edges": []}


def _set_plan(settings: Settings, org: str, plan: str) -> None:
    engine = create_engine(str(settings.database_url))
    with engine.begin() as conn:
        conn.execute(
            text("UPDATE organizations SET plan = :p WHERE id = :o"), {"p": plan, "o": org}
        )
    engine.dispose()


async def test_quota_is_safe_under_concurrency_and_usage_is_real(
    client: AsyncClient, settings: Settings, worker: Worker, monkeypatch: pytest.MonkeyPatch
) -> None:
    org = await make_org(client, "quota")
    base = f"/api/v1/organizations/{org}"
    assert (await client.get(base)).json()["plan"] == "free"

    # Free allows 5 workflows. Twelve concurrent creates: exactly 5 succeed.
    results = await asyncio.gather(
        *(
            client.post(f"{base}/workflows", json={"name": f"w{i}", "definition": FLOW})
            for i in range(12)
        )
    )
    codes = sorted(r.status_code for r in results)
    assert codes.count(201) == 5, codes
    refused = next(r for r in results if r.status_code == 402).json()["error"]
    assert refused["code"] == "quota_exceeded"
    assert refused["details"] == {"metric": "workflows", "limit": 5, "used": 5, "plan": "free"}

    # A template counts against the same quota.
    r = await client.post(f"{base}/workflows/from-template/approval-gate")
    assert r.status_code == 402

    _set_plan(settings, org, "starter")
    r = await client.post(f"{base}/workflows/from-template/approval-gate")
    assert r.status_code == 201, r.text
    assert r.json()["draft_issues"] == []
    assert (await client.post(f"{base}/workflows/from-template/nope")).status_code == 404

    wf = next(r for r in results if r.status_code == 201).json()["id"]
    assert (await client.post(f"{base}/workflows/{wf}/publish")).status_code == 200
    await run(client, org, wf)
    await worker.run_until_idle()

    usage = (await client.get(f"{base}/usage")).json()
    assert usage["plan"]["id"] == "starter"
    assert usage["billing"]["status"] == "not_configured"
    assert usage["metrics"]["workflows"] == {"used": 6, "limit": 20, "ratio": 0.3}
    assert usage["metrics"]["executions_per_month"]["used"] == 1
    assert usage["metrics"]["ai_tokens_per_month"]["used"] == 0
    assert usage["by_workflow"][0]["executions"] == 1
    assert usage["activation"]["published_workflow"] is True
    assert usage["activation"]["completed_run"] is True
    assert usage["activation"]["created_agent"] is False

    # Monthly executions: at the limit the trigger is refused before anything is queued.
    monkeypatch.setitem(
        plans.PLANS, "starter", dataclasses.replace(plans.PLANS["starter"], executions_per_month=1)
    )
    r = await client.post(f"{base}/workflows/{wf}/executions", json={"input": {}})
    assert r.status_code == 402, r.text
    assert r.json()["error"]["details"]["metric"] == "executions_per_month"
    usage = (await client.get(f"{base}/usage")).json()
    assert "executions_per_month" in usage["alerts"]

    listed = (await client.get("/api/v1/plans")).json()
    assert [p["id"] for p in listed] == ["free", "starter", "pro", "business", "enterprise"]
    assert all("price" not in p for p in listed)


async def test_every_template_validates(client: AsyncClient) -> None:
    templates = (await client.get("/api/v1/templates")).json()
    assert len(templates) >= 4
    for t in templates:
        r = await client.post("/api/v1/workflow-definitions/validate", json=t["definition"])
        assert r.status_code == 200, r.text
        assert r.json()["valid"], (t["id"], r.json())
