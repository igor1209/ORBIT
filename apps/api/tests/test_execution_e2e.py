"""End-to-end: the first scenario through the API and the worker against a local HTTP server."""

from httpx import AsyncClient

from orbit.execution.worker import Worker
from tests.support import detail, edge, make_org, node, publish, run, scripted_server, steps_by_node


async def test_first_scenario_end_to_end(client: AsyncClient, worker: Worker) -> None:
    org = await make_org(client)
    with scripted_server() as server:
        server.on("/customers/c1", (200, {"id": "c1", "vip": True}))
        nodes = [
            node("start", "trigger.manual"),
            node("check", "data.validate", {"rules": [{"path": "customer_id", "type": "string"}]}),
            node(
                "fetch",
                "data.http_request",
                {"url": server.base_url + "/customers/{{ input.customer_id }}"},
            ),
            node(
                "shape",
                "data.transform",
                {
                    "output": {
                        "id": {"$ref": "nodes.fetch.output.body.id"},
                        "vip": {"$ref": "nodes.fetch.output.body.vip"},
                    }
                },
            ),
            node(
                "rule",
                "logic.condition",
                {"condition": {"left": {"$ref": "input.vip"}, "op": "eq", "right": True}},
            ),
            node(
                "save", "data.set_variable", {"name": "result", "value": "Recorded {{ input.id }}"}
            ),
        ]
        edges = [
            edge("start", "check"),
            edge("check", "fetch", "valid"),
            edge("fetch", "shape"),
            edge("shape", "rule"),
            edge("rule", "save", "true"),
        ]
        wf = await publish(client, org, nodes, edges)
        started = await run(client, org, wf, {"customer_id": "c1"}, key="k1")
        assert started["status"] == "RUNNING"
        replay = await run(client, org, wf, {"customer_id": "c1"}, key="k1")
        assert replay["id"] == started["id"]

        await worker.run_until_idle()
        done = await detail(client, org, started["id"])

    assert done["status"] == "COMPLETED", done
    steps = steps_by_node(done)
    assert [s["node_id"] for s in done["steps"]] == [n["id"] for n in nodes]
    assert all(s["status"] == "COMPLETED" for s in steps.values())
    assert done["variables"] == {"result": "Recorded c1"}
    assert done["output"] == {"save": {"result": "Recorded c1"}}
    assert len(server.hits("/customers/c1")) == 1

    other = await make_org(client, "other")
    base = f"/api/v1/organizations/{other}/executions/{started['id']}"
    assert (await client.get(base)).status_code == 404
    assert (await client.post(base + "/cancel")).status_code == 404
    assert (await client.post(base + "/retry")).status_code == 404
