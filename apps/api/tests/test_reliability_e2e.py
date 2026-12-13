"""Section 14 vertical: queue, worker, retry, crash recovery, cancel, permanent failure,
events, metrics, operations view and tenant isolation, against the real engine.
"""

import asyncio
from typing import Any

from httpx import AsyncClient

from orbit.core.config import Settings
from orbit.execution.worker import Worker
from tests.support import (
    detail,
    edge,
    make_org,
    node,
    publish,
    run,
    scripted_server,
    steps_by_node,
)

NO_WAIT = {"max_attempts": 3, "backoff_base_s": 0, "backoff_max_s": 0}


def _flow(url: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    return (
        [
            node("start", "trigger.manual"),
            node("call", "data.http_request", {"method": "POST", "url": url, "retry": NO_WAIT}),
            node("mark", "data.set_variable", {"name": "status", "value": "{{ input.status }}"}),
            node(
                "save",
                "data.store",
                {
                    "collection": "calls",
                    "key": "{{ execution.id }}",
                    "data": {"$ref": "nodes.call.output.body"},
                },
            ),
        ],
        [edge("start", "call"), edge("call", "mark"), edge("mark", "save")],
    )


async def _events(client: AsyncClient, org: str, execution_id: str) -> list[str]:
    r = await client.get(f"/api/v1/organizations/{org}/executions/{execution_id}/events")
    assert r.status_code == 200, r.text
    return [e["type"] for e in r.json()]


async def test_retry_crash_recovery_cancel_metrics_and_isolation(  # noqa: PLR0915 - one story
    client: AsyncClient, worker: Worker, settings: Settings
) -> None:
    org = await make_org(client, "acme")
    other = await make_org(client, "globex")
    with scripted_server() as server:
        server.on("/flaky", (503, {}), (200, {"ok": 1}))
        server.on("/ok", (200, {"ok": 2}))
        server.on("/down", (500, {"error": "down"}))
        flaky = await publish(client, org, *_flow(server.base_url + "/flaky"))
        steady = await publish(client, org, *_flow(server.base_url + "/ok"))
        broken = await publish(client, org, *_flow(server.base_url + "/down"))

        # 1-6: enqueue, claim, transient failure, retry, completion across node types.
        first = await run(client, org, flaky, key="order-1")
        replay = await run(client, org, flaky, key="order-1")
        assert replay["id"] == first["id"]  # deduplicated by Idempotency-Key
        await worker.run_until_idle()
        done = await detail(client, org, first["id"])
        assert done["status"] == "COMPLETED", done
        assert steps_by_node(done)["call"]["attempt"] == 2
        assert {"step.retry_scheduled", "execution.completed"} <= set(
            await _events(client, org, first["id"])
        )

        # 7-8: a worker claims a step and dies (never reports). Its lease expires; another
        # worker reclaims and finishes the run exactly once.
        crashed = Worker(
            settings.model_copy(update={"worker_lease_s": 1}),
            worker.sessionmaker,
            worker_id="crashed-worker",
        )
        second = await run(client, org, steady)
        claimed = await crashed.claim(10)
        assert [s.node_id for s in claimed] == ["call"]
        await asyncio.sleep(1.3)
        await worker.run_until_idle()
        recovered = await detail(client, org, second["id"])
        assert recovered["status"] == "COMPLETED", recovered
        assert "step.reclaimed" in await _events(client, org, second["id"])
        assert len(server.hits("/ok")) == 1  # the crashed worker never called out

        # 9: cancel before any worker runs it.
        third = await run(client, org, steady)
        r = await client.post(f"/api/v1/organizations/{org}/executions/{third['id']}/cancel")
        assert r.status_code == 200, r.text
        await worker.run_until_idle()
        assert (await detail(client, org, third["id"]))["status"] == "CANCELLED"

        # Permanent failure: retries exhausted, the run fails with the node's error.
        fourth = await run(client, org, broken)
        await worker.run_until_idle()
        failed = await detail(client, org, fourth["id"])
        assert failed["status"] == "FAILED", failed
        assert steps_by_node(failed)["call"]["attempt"] == 3
        assert failed["diagnosis"]["cause"].startswith("The remote service answered")
        assert (await detail(client, org, third["id"]))["diagnosis"] is None

    # 10-12: events above; metrics and the operations view reflect the real states.
    metrics = (await client.get("/metrics")).text
    for line in (
        'orbit_executions{status="COMPLETED"} 2',
        'orbit_executions{status="CANCELLED"} 1',
        'orbit_executions{status="FAILED"} 1',
        "orbit_workers_live 1",
    ):
        assert line in metrics, metrics
    ops = (await client.get(f"/api/v1/organizations/{org}/operations")).json()
    by_status = {r["status"]: r["n"] for r in ops["organization"]["executions"]}
    assert by_status == {"COMPLETED": 2, "CANCELLED": 1, "FAILED": 1}
    http = next(n for n in ops["organization"]["nodes"] if n["node_type"] == "data.http_request")
    assert http["retried"] == 2 and http["failed"] == 1
    assert [(e["code"], e["n"]) for e in ops["organization"]["errors"]] == [("http_status", 1)]
    assert [w["id"] for w in ops["platform"]["workers"] if w["live"]] == ["test-worker"]
    assert ops["platform"]["queue"] == []  # nothing left behind

    # 13: the other organization sees none of it.
    empty = (await client.get(f"/api/v1/organizations/{other}/operations")).json()
    assert empty["organization"]["executions"] == []
    assert empty["organization"]["nodes"] == []


async def test_org_fairness_cap_and_database_outage(
    settings: Settings, client: AsyncClient
) -> None:
    org = await make_org(client, "busy")
    wf = await publish(
        client,
        org,
        [
            node("start", "trigger.manual"),
            node("mark", "data.set_variable", {"name": "x", "value": 1}),
        ],
        [edge("start", "mark")],
    )
    for _ in range(3):
        await run(client, org, wf)
    capped = Worker(settings.model_copy(update={"worker_org_max_running": 2}), worker_id="capped")
    try:
        first = await capped.claim(10)
        assert len(first) == 3  # the cap is soft within one batch (documented)
        assert await capped.claim(10) == []  # ...and holds once the org is at its limit
    finally:
        await capped.close()

    # A worker whose database is unreachable keeps polling instead of crashing.
    offline = Worker(
        settings.model_copy(
            update={
                "database_url": "postgresql+psycopg://orbit@127.0.0.1:1/none",
                "database_connect_timeout_s": 0.5,
            }
        ),
        worker_id="offline",
    )
    try:
        assert await offline._safe_claim(1) == []
    finally:
        await offline.close()


async def test_rate_limit_returns_429(settings: Settings) -> None:
    from asgi_lifespan import LifespanManager  # noqa: PLC0415
    from httpx import ASGITransport  # noqa: PLC0415

    from orbit.main import create_app  # noqa: PLC0415
    from orbit.ops import http  # noqa: PLC0415

    http._WINDOWS.clear()
    app = create_app(settings.model_copy(update={"rate_limit_per_minute": 3}))
    async with (
        LifespanManager(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c,
    ):
        codes = [(await c.get("/api/v1/node-types")).status_code for _ in range(4)]
        assert codes == [200, 200, 200, 429]
        r = await c.get("/api/v1/node-types", headers={"X-Request-ID": "abc"})
        assert r.headers["X-Request-ID"] == "abc" and int(r.headers["Retry-After"]) >= 1
    http._WINDOWS.clear()


async def test_retention_keeps_recent_and_active_runs(
    client: AsyncClient, worker: Worker, settings: Settings
) -> None:
    from sqlalchemy import create_engine, text  # noqa: PLC0415
    from sqlalchemy.ext.asyncio import async_sessionmaker  # noqa: PLC0415

    from orbit.core.db import create_engine as async_engine  # noqa: PLC0415
    from orbit.execution.retention import purge  # noqa: PLC0415

    org = await make_org(client, "old")
    wf = await publish(
        client,
        org,
        [
            node("start", "trigger.manual"),
            node("mark", "data.set_variable", {"name": "x", "value": 1}),
        ],
        [edge("start", "mark")],
    )
    old, recent = await run(client, org, wf), await run(client, org, wf)
    await worker.run_until_idle()
    pending = await run(client, org, wf)  # still RUNNING: never purged
    sync = create_engine(str(settings.database_url))
    with sync.begin() as conn:
        conn.execute(
            text(
                "UPDATE workflow_executions SET finished_at = now() - interval '100 days', "
                "started_at = now() - interval '101 days' WHERE id = :id"
            ),
            {"id": old["id"]},
        )
    engine = async_engine(settings)
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        assert await purge(session, 90, apply=False) == 1
        assert await purge(session, 90, apply=True) == 1
    await engine.dispose()
    with sync.connect() as conn:
        left = {str(r[0]) for r in conn.execute(text("SELECT id FROM workflow_executions"))}
        steps = conn.execute(
            text("SELECT count(*) FROM execution_steps WHERE execution_id = :id"), {"id": old["id"]}
        ).scalar()
    sync.dispose()
    assert left == {recent["id"], pending["id"]}
    assert steps == 0
