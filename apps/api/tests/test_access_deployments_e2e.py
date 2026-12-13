"""Section 11 vertical: organization -> team -> workflow -> environments -> versions ->
staging -> production -> execution -> audit -> permission revoked -> access denied.

Runs with ORBIT_AUTH_REQUIRED on: every call carries a real API key.
"""

from collections.abc import AsyncIterator
from typing import Any

import pytest
from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker

from orbit.access.bootstrap import bootstrap
from orbit.core.config import Settings
from orbit.core.db import create_engine
from orbit.execution.worker import Worker
from orbit.main import create_app
from tests.support import edge, node


@pytest.fixture
async def secured(settings: Settings) -> AsyncIterator[tuple[AsyncClient, Settings]]:
    secure = settings.model_copy(update={"auth_required": True})
    app = create_app(secure)
    async with (
        LifespanManager(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c,
    ):
        yield c, secure


async def _bootstrap(settings: Settings, slug: str) -> tuple[str, dict[str, str]]:
    engine = create_engine(settings)
    async with async_sessionmaker(engine, expire_on_commit=False)() as session:
        org, token = await bootstrap(
            session, name=slug, slug=slug, email=f"owner@{slug}.test", owner="Owner"
        )
    await engine.dispose()
    return str(org), {"Authorization": f"Bearer {token}"}


def _definition(label: str) -> dict[str, Any]:
    return {
        "nodes": [
            node("start", "trigger.manual"),
            node(
                "save",
                "data.store",
                {
                    "collection": "orders",
                    "key": "{{ nodes.start.output.order }}",
                    "data": {
                        "api": {"$ref": "vars.api_url"},
                        "region": {"$ref": "vars.region"},
                        "label": label,
                    },
                },
            ),
        ],
        "edges": [edge("start", "save")],
    }


async def test_team_environments_deploy_audit_and_revocation(  # noqa: PLR0915 - one story
    secured: tuple[AsyncClient, Settings], worker: Worker
) -> None:
    client, settings = secured
    org, owner = await _bootstrap(settings, "acme")
    base = f"/api/v1/organizations/{org}"

    # No key, wrong key: refused.
    assert (await client.get(f"{base}/workflows")).status_code == 401
    bad = {"Authorization": "Bearer orbit_nope"}
    assert (await client.get(f"{base}/workflows", headers=bad)).status_code == 401

    # Team: a developer with their own key.
    r = await client.post(
        f"{base}/members",
        json={"email": "dev@acme.test", "name": "Dev", "role": "developer"},
        headers=owner,
    )
    assert r.status_code == 201, r.text
    dev_id = r.json()["id"]
    r = await client.post(
        f"{base}/api-keys",
        json={"name": "dev laptop", "member_id": dev_id, "role": "developer"},
        headers=owner,
    )
    assert r.status_code == 201, r.text
    dev_key = r.json()
    dev = {"Authorization": f"Bearer {dev_key['token']}"}
    listed = (await client.get(f"{base}/api-keys", headers=owner)).json()
    assert all("token" not in k for k in listed)

    # Permissions apply: a developer manages neither people nor variables.
    r = await client.post(
        f"{base}/members", json={"email": "x@acme.test", "name": "X", "role": "viewer"}, headers=dev
    )
    assert r.status_code == 403
    assert (await client.get(f"{base}/audit", headers=dev)).status_code == 403
    r = await client.put(f"{base}/environments/staging/variables", json={"a": 1}, headers=dev)
    assert r.status_code == 403

    # Variables: global plus per environment.
    for scope, values in {
        "global": {"region": "br"},
        "staging": {"api_url": "https://staging.acme.test"},
        "production": {"api_url": "https://api.acme.test"},
    }.items():
        r = await client.put(f"{base}/environments/{scope}/variables", json=values, headers=owner)
        assert r.status_code == 204, r.text

    # Workflow, version 1.
    r = await client.post(
        f"{base}/workflows", json={"name": "Orders", "definition": _definition("v1")}, headers=dev
    )
    assert r.status_code == 201, r.text
    wf = r.json()["id"]
    assert (await client.post(f"{base}/workflows/{wf}/publish", headers=dev)).status_code == 200
    deployments = f"{base}/workflows/{wf}/deployments"

    # Production needs an admin, and the version must have passed staging first.
    prod_v1 = {"environment": "production", "version": 1}
    assert (await client.post(deployments, json=prod_v1, headers=dev)).status_code == 403
    r = await client.post(deployments, json=prod_v1, headers=owner)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "promotion_required"

    # Running an environment with nothing deployed is refused.
    runs = f"{base}/workflows/{wf}/executions"
    r = await client.post(runs, json={"environment": "staging"}, headers=dev)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "not_deployed"

    # Staging: deploy, run, check the record carries staging variables.
    r = await client.post(deployments, json={"environment": "staging", "version": 1}, headers=dev)
    assert r.status_code == 201, r.text
    r = await client.post(
        runs, json={"environment": "staging", "input": {"order": "s1"}}, headers=dev
    )
    assert r.status_code == 201, r.text
    assert r.json()["environment"] == "staging"
    await worker.run_until_idle()
    records = (await client.get(f"{base}/collections/orders/records", headers=dev)).json()
    assert {x["key"]: x["data"] for x in records}["s1"] == {
        "api": "https://staging.acme.test",
        "region": "br",
        "label": "v1",
    }

    # Promote to production and run there.
    assert (await client.post(deployments, json=prod_v1, headers=owner)).status_code == 201
    r = await client.post(
        runs, json={"environment": "production", "input": {"order": "p1"}}, headers=dev
    )
    assert r.status_code == 201, r.text
    await worker.run_until_idle()
    execution = (await client.get(f"{base}/executions/{r.json()['id']}", headers=dev)).json()
    assert execution["status"] == "COMPLETED"
    records = (await client.get(f"{base}/collections/orders/records", headers=dev)).json()
    assert {x["key"]: x["data"] for x in records}["p1"]["api"] == "https://api.acme.test"

    # Version 2 through the same path, then roll production back to 1.
    r = await client.put(f"{base}/workflows/{wf}/draft", json=_definition("v2"), headers=dev)
    assert r.status_code == 200, r.text
    assert (await client.post(f"{base}/workflows/{wf}/publish", headers=dev)).status_code == 200
    diff = (await client.get(f"{base}/workflows/{wf}/compare?base=1&target=2", headers=dev)).json()
    assert diff["nodes_changed"] == ["save"] and diff["nodes_added"] == []
    await client.post(deployments, json={"environment": "staging", "version": 2}, headers=dev)
    r = await client.post(
        deployments, json={"environment": "production", "version": 2}, headers=owner
    )
    assert r.status_code == 201, r.text
    r = await client.post(deployments, json=prod_v1 | {"note": "v2 regression"}, headers=owner)
    assert r.status_code == 201, r.text
    assert r.json()["previous_version"] == 2
    history = (await client.get(deployments, headers=dev)).json()
    assert [(d["environment"], d["version"]) for d in history] == [
        ("production", 1),
        ("production", 2),
        ("staging", 2),
        ("production", 1),
        ("staging", 1),
    ]

    # Audit: who did what, newest first.
    audit = (await client.get(f"{base}/audit?limit=200", headers=owner)).json()
    actions = [(e["action"], e["actor"]) for e in audit]
    assert ("workflow.rollback", "owner@acme.test (bootstrap)") in actions
    assert ("workflow.deploy", "dev@acme.test (dev laptop)") in actions
    assert ("executions.trigger", "dev@acme.test (dev laptop)") in actions
    assert ("workflows.publish", "dev@acme.test (dev laptop)") in actions
    assert ("member.add", "owner@acme.test (bootstrap)") in actions
    assert ("variables.update", "owner@acme.test (bootstrap)") in actions
    assert actions[-1] == ("organization.bootstrap", "bootstrap (server)")

    # Revoke: dev becomes viewer; reads still work, writes are denied.
    r = await client.put(f"{base}/members/{dev_id}", json={"role": "viewer"}, headers=owner)
    assert r.status_code == 200, r.text
    assert (await client.get(f"{base}/workflows", headers=dev)).status_code == 200
    r = await client.post(runs, json={"environment": "staging"}, headers=dev)
    assert r.status_code == 403
    # Then the key itself is revoked.
    assert (
        await client.delete(f"{base}/api-keys/{dev_key['id']}", headers=owner)
    ).status_code == 204
    assert (await client.get(f"{base}/workflows", headers=dev)).status_code == 401

    # Tenancy: a key never reaches another organization, and the last owner stays.
    other, _ = await _bootstrap(settings, "globex")
    r = await client.get(f"/api/v1/organizations/{other}/workflows", headers=owner)
    assert r.status_code == 404
    members = (await client.get(f"{base}/members", headers=owner)).json()
    owner_id = next(m["id"] for m in members if m["role"] == "owner")
    r = await client.put(f"{base}/members/{owner_id}", json={"role": "admin"}, headers=owner)
    assert r.status_code == 409


async def test_sign_in_lists_only_the_keys_organization(
    secured: tuple[AsyncClient, Settings], client: AsyncClient
) -> None:
    secure_client, settings = secured
    acme, acme_key = await _bootstrap(settings, "acme")
    globex, _ = await _bootstrap(settings, "globex")

    assert (await secure_client.get("/api/v1/organizations")).status_code == 401
    r = await secure_client.get("/api/v1/organizations", headers=acme_key)
    assert r.status_code == 200
    assert [o["id"] for o in r.json()] == [acme]

    # Development without auth: the anonymous owner sees every organization.
    r = await client.get("/api/v1/organizations")
    assert sorted(o["id"] for o in r.json()) == sorted([acme, globex])
