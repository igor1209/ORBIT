import uuid
from typing import Any

from httpx import AsyncClient

VALID: dict[str, Any] = {
    "schema_version": 1,
    "nodes": [
        {"id": "t", "type": "trigger.manual", "name": "Start"},
        {"id": "x", "type": "data.transform", "name": "Shape"},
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
    types = {t["type"] for t in (await client.get("/api/v1/node-types")).json()}
    assert {"trigger.webhook", "logic.condition", "data.http_request"} <= types
