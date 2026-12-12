import uuid
from typing import Any

from asgi_lifespan import LifespanManager
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from orbit.core.config import Settings
from orbit.main import create_app

VALID: dict[str, Any] = {
    "schema_version": 1,
    "nodes": [
        {"id": "t", "type": "trigger.manual", "name": "Start"},
        {
            "id": "x",
            "type": "data.transform",
            "name": "Shape",
            "config": {"output": {"$ref": "input"}},
        },
    ],
    "edges": [{"id": "e1", "source": "t", "target": "x"}],
}


async def _org(client: AsyncClient, slug: str = "acme") -> str:
    r = await client.post("/api/v1/organizations", json={"name": "Acme", "slug": slug})
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


async def test_org_slug_conflict(client: AsyncClient) -> None:
    await _org(client)
    r = await client.post("/api/v1/organizations", json={"name": "Other", "slug": "acme"})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "organization_slug_taken"


async def test_draft_publish_lifecycle(client: AsyncClient) -> None:
    org = await _org(client)
    base = f"/api/v1/organizations/{org}/workflows"

    r = await client.post(base, json={"name": "Onboarding"})
    assert r.status_code == 201
    wf = r.json()
    assert wf["has_draft"] is True and wf["latest_published_version"] is None
    assert [i["code"] for i in wf["draft_issues"]] == ["no_trigger"]

    # Invalid draft cannot be published.
    r = await client.post(f"{base}/{wf['id']}/publish")
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "definition_invalid"

    r = await client.put(f"{base}/{wf['id']}/draft", json=VALID)
    assert r.status_code == 200 and r.json()["draft_issues"] == []

    r = await client.post(f"{base}/{wf['id']}/publish")
    assert r.status_code == 200
    assert r.json()["version"] == 1 and r.json()["state"] == "published"

    # Nothing left to publish; editing again opens version 2 and leaves v1 untouched.
    assert (await client.post(f"{base}/{wf['id']}/publish")).status_code == 422
    edited = {**VALID, "nodes": [*VALID["nodes"][:1], {**VALID["nodes"][1], "name": "Reshape"}]}
    r = await client.put(f"{base}/{wf['id']}/draft", json=edited)
    assert [v["version"] for v in r.json()["versions"]] == [1, 2]
    v1 = (await client.get(f"{base}/{wf['id']}/versions/1")).json()
    assert v1["definition"]["nodes"][1]["name"] == "Shape"

    listing = (await client.get(base)).json()
    assert listing[0]["latest_published_version"] == 1 and listing[0]["has_draft"] is True


async def test_tenant_isolation(client: AsyncClient) -> None:
    org_a, org_b = await _org(client, "a"), await _org(client, "b")
    wf = (await client.post(f"/api/v1/organizations/{org_a}/workflows", json={"name": "x"})).json()

    base_b = f"/api/v1/organizations/{org_b}/workflows"
    assert (await client.get(f"{base_b}/{wf['id']}")).status_code == 404
    assert (await client.put(f"{base_b}/{wf['id']}/draft", json=VALID)).status_code == 404
    assert (await client.post(f"{base_b}/{wf['id']}/publish")).status_code == 404
    assert (await client.get(base_b)).json() == []

    base_a = f"/api/v1/organizations/{org_a}/workflows"
    await client.put(f"{base_a}/{wf['id']}/draft", json=VALID)
    assert (await client.post(f"{base_a}/{wf['id']}/publish")).status_code == 200
    assert (await client.get(f"{base_a}/{wf['id']}/versions/1")).status_code == 200
    assert (await client.get(f"{base_b}/{wf['id']}/versions/1")).status_code == 404


async def test_unknown_org_and_bad_payload(client: AsyncClient) -> None:
    missing = f"/api/v1/organizations/{uuid.uuid4()}/workflows"
    assert (await client.get(missing)).status_code == 404
    org = await _org(client)
    r = await client.post(
        f"/api/v1/organizations/{org}/workflows",
        json={"name": "x", "definition": {"schema_version": 9}},
    )
    assert r.status_code == 422


async def test_stateless_validation_and_catalog(client: AsyncClient) -> None:
    r = await client.post("/api/v1/workflow-definitions/validate", json=VALID)
    assert r.json() == {"valid": True, "issues": []}
    catalog = {t["type"]: t for t in (await client.get("/api/v1/node-types")).json()}
    assert {"trigger.webhook", "logic.condition", "data.http_request"} <= set(catalog)
    http = catalog["data.http_request"]
    assert http["executable"] is True and http["outputs"] == ["out", "error"]
    assert "url" in http["config_schema"]["properties"]
    assert catalog["data.database_query"]["executable"] is False
    assert catalog["data.database_query"]["config_schema"] is None
    assert "not" in str(catalog["logic.condition"]["config_schema"])


async def test_invalid_config_blocks_publish(client: AsyncClient) -> None:
    org = await _org(client)
    base = f"/api/v1/organizations/{org}/workflows"
    bad = {**VALID, "nodes": [VALID["nodes"][0], {**VALID["nodes"][1], "config": {}}]}
    wf = (await client.post(base, json={"name": "x", "definition": bad})).json()
    assert [(i["code"], i["path"]) for i in wf["draft_issues"]] == [("invalid_config", "output")]
    r = await client.post(f"{base}/{wf['id']}/publish")
    assert r.status_code == 422 and r.json()["error"]["details"][0]["code"] == "invalid_config"


async def test_archived_workflow_versions_hidden(client: AsyncClient, settings: Settings) -> None:
    org = await _org(client)
    base = f"/api/v1/organizations/{org}/workflows"
    wf = (await client.post(base, json={"name": "x", "definition": VALID})).json()
    await client.post(f"{base}/{wf['id']}/publish")
    engine = create_async_engine(str(settings.database_url))
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE workflows SET archived_at = now()"))
    await engine.dispose()
    assert (await client.get(f"{base}/{wf['id']}/versions/1")).status_code == 404


async def test_unexpected_error_is_opaque_500(settings: Settings) -> None:
    app = create_app(settings)

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("secret detail")

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with LifespanManager(app), AsyncClient(transport=transport, base_url="http://t") as c:
        r = await c.get("/boom")
    assert r.status_code == 500
    assert r.json() == {"error": {"code": "internal_error", "message": "Internal server error"}}
