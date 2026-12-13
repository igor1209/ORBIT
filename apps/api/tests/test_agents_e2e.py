"""Section 15 (phase 3): task -> supervisor -> specialist -> tool -> approval pause -> decision.

The model provider is replaced by a scripted one (no network, no external credentials);
everything else is real: vault, agents, delegation, tool permissions, worker, approvals.
"""

from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import create_engine, text

from orbit.ai import providers
from orbit.ai.providers import Completion, ToolCall
from orbit.core.config import Settings
from orbit.execution.worker import Worker
from tests.support import detail, edge, make_org, node, publish, run, steps_by_node


class ScriptedProvider:
    """Answers by agent (first line of the system prompt) and by turn."""

    def __init__(self) -> None:
        self.keys: list[str] = []
        self.seen_results: list[Any] = []

    async def complete(
        self,
        *,
        api_key: str,
        model: str,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        max_tokens: int,
    ) -> Completion:
        self.keys.append(api_key)
        who = system.split("\n", 1)[0]
        last = messages[-1]["content"]
        turn = sum(1 for m in messages if m["role"] == "assistant")
        if isinstance(last, list):
            self.seen_results.append(last)
        names = {t["name"] for t in tools}

        def call(name: str, args: dict[str, Any]) -> Completion:
            assert name in names or name == "http_get", (name, names)
            call_id = f"{who}-{turn}"
            block = {"type": "tool_use", "id": call_id, "name": name, "input": args}
            return Completion(
                "tool_use", "", [ToolCall(call_id, name, args)], [block], 120, 30, model
            )

        def say(text_: str) -> Completion:
            return Completion(
                "end_turn", text_, [], [{"type": "text", "text": text_}], 80, 20, model
            )

        if who == "SUPERVISOR":
            if turn == 0:
                return call(
                    "delegate_to_agent", {"agent": "researcher", "task": messages[0]["content"]}
                )
            return say("Refund 40 for o1")
        if who == "RESEARCHER":
            if turn == 0:
                return call("http_get", {"url": "http://169.254.169.254/"})  # not authorized
            if turn == 1:
                return call("record_get", {"collection": "orders", "key": "o1"})
            return say("Order o1 amount 40")
        if who == "LOOPER":
            return call("record_get", {"collection": "orders", "key": "o1"})
        raise AssertionError(who)


@pytest.fixture
def scripted(monkeypatch: pytest.MonkeyPatch) -> ScriptedProvider:
    provider = ScriptedProvider()
    monkeypatch.setitem(providers.PROVIDERS, "anthropic", provider)
    return provider


async def _agents(client: AsyncClient, org: str) -> None:
    base = f"/api/v1/organizations/{org}"
    r = await client.post(
        base + "/credentials", json={"name": "main", "provider": "anthropic", "secret": "sk-test"}
    )
    assert r.status_code == 201, r.text
    assert "sk-test" not in r.text
    cred = r.json()["id"]
    common = {"model": "claude-opus-5-5", "credential_id": cred}
    for body in (
        {"name": "researcher", "instructions": "RESEARCHER", "tools": ["record_get"], **common},
        {"name": "supervisor", "instructions": "SUPERVISOR", "delegates": ["researcher"], **common},
        {
            "name": "looper",
            "instructions": "LOOPER",
            "tools": ["record_get"],
            "max_iterations": 3,
            **common,
        },
    ):
        r = await client.post(base + "/agents", json=body)
        assert r.status_code == 201, r.text
        assert r.json()["ready"] is True


async def _workflow(client: AsyncClient, org: str, agent: str = "supervisor") -> str:
    return await publish(
        client,
        org,
        [
            node("start", "trigger.manual"),
            node(
                "boss", "ai.agent", {"agent": agent, "task": "Should we refund {{ input.order }}?"}
            ),
            node("approve", "human.approval", {"title": "{{ nodes.boss.output.answer }}"}),
            node(
                "save",
                "data.store",
                {
                    "collection": "refunds",
                    "key": "{{ nodes.start.output.order }}",
                    "data": {"$ref": "nodes.approve.output"},
                },
            ),
            node("drop", "data.set_variable", {"name": "refund", "value": "rejected"}),
        ],
        [
            edge("start", "boss"),
            edge("boss", "approve"),
            edge("approve", "save", "approved"),
            edge("approve", "drop", "rejected"),
        ],
    )


def _seed(settings: Settings, org: str) -> None:
    engine = create_engine(str(settings.database_url))
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO data_records (id, organization_id, collection, key, data) "
                "VALUES (uuidv7(), :org, 'orders', 'o1', '{\"amount\": 40}')"
            ),
            {"org": org},
        )
    engine.dispose()


async def test_supervisor_delegates_and_waits_for_approval(
    client: AsyncClient, worker: Worker, settings: Settings, scripted: ScriptedProvider
) -> None:
    org = await make_org(client)
    _seed(settings, org)
    await _agents(client, org)
    wf = await _workflow(client, org)
    base = f"/api/v1/organizations/{org}"

    started = await run(client, org, wf, {"order": "o1"})
    await worker.run_until_idle()
    paused = await detail(client, org, started["id"])
    steps = steps_by_node(paused)
    assert paused["status"] == "RUNNING"
    assert steps["boss"]["status"] == "COMPLETED"
    assert steps["boss"]["output"]["answer"] == "Refund 40 for o1"
    assert [t["agent"] for t in steps["boss"]["output"]["trace"]] == [
        "supervisor",
        "researcher",
        "researcher",
        "researcher",
        "supervisor",
    ]
    assert steps["approve"]["status"] == "WAITING"
    assert steps["save"]["status"] == "PENDING"
    assert set(scripted.keys) == {"sk-test"}  # decrypted from the vault
    errors = [b for r in scripted.seen_results for b in r if b.get("is_error")]
    assert len(errors) == 1 and "tool_not_authorized" in errors[0]["content"]

    pending = (await client.get(base + "/approvals", params={"status": "pending"})).json()
    assert [(a["title"], a["node_id"]) for a in pending] == [("Refund 40 for o1", "approve")]
    r = await client.post(
        f"{base}/approvals/{pending[0]['id']}/decision", json={"approve": True, "comment": "ok"}
    )
    assert r.status_code == 200, r.text
    again = await client.post(
        f"{base}/approvals/{pending[0]['id']}/decision", json={"approve": False}
    )
    assert again.status_code == 409

    await worker.run_until_idle()
    done = await detail(client, org, started["id"])
    assert done["status"] == "COMPLETED", (
        done["error"],
        [(s["node_id"], s["status"], s["error"]) for s in done["steps"]],
    )
    assert steps_by_node(done)["drop"]["status"] == "SKIPPED"
    saved = (await client.get(base + "/collections/refunds/records")).json()
    assert saved[0]["data"]["decision"] == "approved"
    events = (await client.get(f"{base}/executions/{started['id']}/events")).json()
    assert "step.waiting" in [e["type"] for e in events]

    usage = {u["agent"]: u for u in (await client.get(base + "/ai/usage")).json()}
    assert usage["supervisor"]["calls"] == 2
    assert usage["researcher"]["calls"] == 3
    assert usage["researcher"]["input_tokens"] == 120 + 120 + 80
    assert usage["supervisor"]["estimated_cost_usd"] > 0


async def test_rejection_and_cancel(
    client: AsyncClient, worker: Worker, settings: Settings, scripted: ScriptedProvider
) -> None:
    org = await make_org(client)
    _seed(settings, org)
    await _agents(client, org)
    wf = await _workflow(client, org)
    base = f"/api/v1/organizations/{org}"

    first = await run(client, org, wf, {"order": "o1"})
    second = await run(client, org, wf, {"order": "o1"})
    await worker.run_until_idle()
    pending = (await client.get(base + "/approvals", params={"status": "pending"})).json()
    by_exec = {a["execution_id"]: a["id"] for a in pending}

    await client.post(f"{base}/approvals/{by_exec[first['id']]}/decision", json={"approve": False})
    await worker.run_until_idle()
    rejected = await detail(client, org, first["id"])
    assert rejected["status"] == "COMPLETED"
    assert rejected["variables"] == {"refund": "rejected"}

    cancelled = await client.post(f"{base}/executions/{second['id']}/cancel")
    assert steps_by_node(cancelled.json())["approve"]["status"] == "CANCELLED"
    late = await client.post(
        f"{base}/approvals/{by_exec[second['id']]}/decision", json={"approve": True}
    )
    assert late.status_code == 409
    statuses = {
        a["execution_id"]: a["status"] for a in (await client.get(base + "/approvals")).json()
    }
    assert statuses == {first["id"]: "rejected", second["id"]: "cancelled"}


async def test_iteration_limit_fails_the_step(
    client: AsyncClient, worker: Worker, settings: Settings, scripted: ScriptedProvider
) -> None:
    org = await make_org(client)
    _seed(settings, org)
    await _agents(client, org)
    wf = await _workflow(client, org, agent="looper")
    started = await run(client, org, wf, {"order": "o1"})
    await worker.run_until_idle()
    failed = await detail(client, org, started["id"])
    assert failed["status"] == "FAILED"
    assert steps_by_node(failed)["boss"]["error"]["code"] == "agent_iteration_limit"


async def test_agent_config_is_validated_and_secrets_never_listed(client: AsyncClient) -> None:
    org = await make_org(client)
    base = f"/api/v1/organizations/{org}"
    bad = {"name": "x", "instructions": "i", "model": "claude-opus-5-5"}
    assert (
        await client.post(base + "/agents", json={**bad, "tools": ["shell"]})
    ).status_code == 422
    assert (
        await client.post(base + "/agents", json={**bad, "delegates": ["ghost"]})
    ).status_code == 422
    r = await client.post(base + "/agents", json=bad)
    assert r.json()["ready"] is False
    other = await make_org(client, "other")
    cred = await client.post(
        f"/api/v1/organizations/{other}/credentials",
        json={"name": "k", "provider": "anthropic", "secret": "sk-other"},
    )
    stolen = {**bad, "name": "y", "credential_id": cred.json()["id"]}
    assert (await client.post(base + "/agents", json=stolen)).status_code == 422
    listed = await client.get(f"/api/v1/organizations/{other}/credentials")
    assert "sk-other" not in listed.text
