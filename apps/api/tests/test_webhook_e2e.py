"""Section 15 scenario: Webhook -> Validate -> Transform -> IF -> HTTP -> Data Store -> response."""

import asyncio
import json
from typing import Any

from httpx import AsyncClient, Response

from orbit.execution.worker import Worker
from tests.support import edge, make_org, node, publish, scripted_server

NO_WAIT = {"max_attempts": 2, "backoff_base_s": 0, "backoff_max_s": 0}


def _nodes(base_url: str) -> list[dict[str, Any]]:
    return [
        node("hook", "trigger.webhook", {"respond": "when_finished", "timeout_s": 10}),
        node(
            "check",
            "data.validate",
            {"rules": [{"path": "id", "type": "string"}, {"path": "amount", "type": "number"}]},
        ),
        node(
            "shape",
            "data.transform",
            {"output": {"order": {"$ref": "input.id"}, "amount": {"$ref": "input.amount"}}},
        ),
        node(
            "big",
            "logic.condition",
            {"condition": {"left": {"$ref": "input.amount"}, "op": "gte", "right": 100}},
        ),
        node(
            "notify",
            "data.http_request",
            {
                "method": "POST",
                "url": base_url + "/notify",
                "body": {"$ref": "nodes.shape.output"},
                "retry": NO_WAIT,
            },
        ),
        node(
            "save",
            "data.store",
            {
                "collection": "orders",
                "key": "{{ nodes.shape.output.order }}",
                "data": {
                    "amount": {"$ref": "nodes.shape.output.amount"},
                    "ticket": {"$ref": "nodes.notify.output.body.ticket"},
                },
            },
        ),
    ]


EDGES = [
    edge("hook", "check"),
    edge("check", "shape", "valid"),
    edge("shape", "big"),
    edge("big", "notify", "true"),
    edge("notify", "save"),
]


async def _call(client: AsyncClient, worker: Worker, path: str, body: Any) -> Response:
    """POST to the webhook while a worker drains the queue, as in production."""
    task = asyncio.create_task(client.post(path, json=body))
    while not task.done():
        await worker.run_until_idle()
        await asyncio.sleep(0.02)
    return task.result()


async def _setup(client: AsyncClient, base_url: str) -> tuple[str, str]:
    org = await make_org(client)
    wf = await publish(client, org, _nodes(base_url), EDGES)
    r = await client.post(f"/api/v1/organizations/{org}/workflows/{wf}/webhook")
    assert r.status_code == 201, r.text
    return org, r.json()["path"]


async def test_webhook_scenario_persists_and_responds(client: AsyncClient, worker: Worker) -> None:
    with scripted_server() as server:
        server.on("/notify", (200, {"ticket": "T-1"}))
        org, path = await _setup(client, server.base_url)
        r = await _call(client, worker, path, {"id": "o1", "amount": 250})
        sent = server.hits("/notify")

    assert r.status_code == 200, r.text
    assert r.json() == {
        "save": {"collection": "orders", "key": "o1", "data": {"amount": 250, "ticket": "T-1"}}
    }
    assert len(sent) == 1
    assert json.loads(sent[0].body) == {"order": "o1", "amount": 250}

    records = await client.get(f"/api/v1/organizations/{org}/collections/orders/records")
    assert [(x["key"], x["data"]) for x in records.json()] == [
        ("o1", {"amount": 250, "ticket": "T-1"})
    ]
    runs = (await client.get(f"/api/v1/organizations/{org}/executions")).json()["items"]
    assert [(x["trigger_type"], x["status"]) for x in runs] == [("webhook", "COMPLETED")]


async def test_small_amount_skips_branch(client: AsyncClient, worker: Worker) -> None:
    with scripted_server() as server:
        org, path = await _setup(client, server.base_url)
        r = await _call(client, worker, path, {"id": "o2", "amount": 5})
        assert server.hits("/notify") == []
    assert r.status_code == 200, r.text
    assert (await client.get(f"/api/v1/organizations/{org}/collections")).json() == []


async def test_upstream_failure_fails_run_and_response(client: AsyncClient, worker: Worker) -> None:
    with scripted_server() as server:
        server.on("/notify", (503, {"secret": "upstream detail"}))
        org, path = await _setup(client, server.base_url)
        r = await _call(client, worker, path, {"id": "o3", "amount": 500})
        assert len(server.hits("/notify")) == 2  # retried once

    assert r.status_code == 500
    body = r.json()
    assert body["status"] == "FAILED"
    assert set(body["error"]) == {"code", "message"}
    assert "upstream detail" not in r.text
    assert (await client.get(f"/api/v1/organizations/{org}/collections")).json() == []


async def test_webhook_rejects_bad_tokens_and_payloads(client: AsyncClient) -> None:
    org, path = await _setup(client, "http://127.0.0.1:9")
    assert (await client.post("/hooks/" + "x" * 43, json={})).status_code == 404
    assert (await client.post(path, content=b"not json")).status_code == 422
    assert (await client.post(path, json=[1])).status_code == 422
    big = {"v": "x" * (256 * 1024)}
    assert (await client.post(path, json=big)).status_code == 413

    # Rotating invalidates the old token.
    workflows = (await client.get(f"/api/v1/organizations/{org}/workflows")).json()
    assert workflows[0]["webhook_enabled"] is True
    await client.post(f"/api/v1/organizations/{org}/workflows/{workflows[0]['id']}/webhook")
    assert (await client.post(path, json={})).status_code == 404
