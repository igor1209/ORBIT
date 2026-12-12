"""Engine paths beyond the happy path: retries, error routing, cancellation, deadlines."""

from httpx import AsyncClient
from sqlalchemy import create_engine, text

from orbit.core.config import Settings
from orbit.execution.worker import Worker
from tests.support import detail, edge, make_org, node, publish, run, scripted_server, steps_by_node

NO_WAIT = {"max_attempts": 3, "backoff_base_s": 0, "backoff_max_s": 0}


async def test_http_retries_transient_failures(client: AsyncClient, worker: Worker) -> None:
    org = await make_org(client)
    with scripted_server() as server:
        server.on("/flaky", (503, {}), (503, {}), (200, {"ok": True}))
        wf = await publish(
            client,
            org,
            [
                node("start", "trigger.manual"),
                node(
                    "call",
                    "data.http_request",
                    {"method": "POST", "url": server.base_url + "/flaky", "retry": NO_WAIT},
                ),
            ],
            [edge("start", "call")],
        )
        started = await run(client, org, wf)
        await worker.run_until_idle()
        done = await detail(client, org, started["id"])
        keys = {r.headers.get("Idempotency-Key") for r in server.hits("/flaky")}

    assert done["status"] == "COMPLETED", done
    call = steps_by_node(done)["call"]
    assert call["attempt"] == 3
    assert call["output"]["body"] == {"ok": True}
    assert len(keys) == 3  # one idempotency key per attempt


async def test_client_error_is_routed_to_error_handle(client: AsyncClient, worker: Worker) -> None:
    org = await make_org(client)
    with scripted_server() as server:
        server.on("/missing", (404, {}))
        wf = await publish(
            client,
            org,
            [
                node("start", "trigger.manual"),
                node(
                    "call",
                    "data.http_request",
                    {"url": server.base_url + "/missing", "retry": NO_WAIT},
                ),
                node("fallback", "data.set_variable", {"name": "handled", "value": "yes"}),
            ],
            [edge("start", "call"), edge("call", "fallback", "error")],
        )
        started = await run(client, org, wf)
        await worker.run_until_idle()
        done = await detail(client, org, started["id"])

    steps = steps_by_node(done)
    assert done["status"] == "COMPLETED", done
    assert steps["call"]["attempt"] == 1  # 4xx is never retried
    assert steps["call"]["output_handle"] == "error"
    assert done["variables"] == {"handled": "yes"}


async def test_cancel_stops_pending_steps(client: AsyncClient) -> None:
    org = await make_org(client)
    wf = await publish(
        client,
        org,
        [node("start", "trigger.manual"), node("wait", "logic.delay", {"seconds": 3600})],
        [edge("start", "wait")],
    )
    started = await run(client, org, wf)
    base = f"/api/v1/organizations/{org}/executions/{started['id']}"

    r = await client.post(base + "/cancel")
    assert r.status_code == 200
    assert r.json()["status"] == "CANCELLED"
    assert steps_by_node(r.json())["wait"]["status"] == "CANCELLED"
    assert (await client.post(base + "/cancel")).status_code == 409

    retried = await client.post(base + "/retry")
    assert retried.status_code == 201
    assert retried.json()["retry_of_id"] == started["id"]


async def test_deadline_times_out_execution(
    client: AsyncClient, worker: Worker, settings: Settings
) -> None:
    org = await make_org(client)
    wf = await publish(
        client,
        org,
        [node("start", "trigger.manual"), node("wait", "logic.delay", {"seconds": 3600})],
        [edge("start", "wait")],
    )
    started = await run(client, org, wf)
    engine = create_engine(str(settings.database_url))
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE workflow_executions SET deadline_at = now() - interval '1 second' "
                "WHERE id = :id"
            ),
            {"id": started["id"]},
        )
    engine.dispose()

    await worker.sweep()
    done = await detail(client, org, started["id"])
    assert done["status"] == "TIMED_OUT"
    assert steps_by_node(done)["wait"]["status"] == "CANCELLED"
