"""Shared helpers for the execution tests: API shortcuts and a scripted local HTTP server."""

import json
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from httpx import AsyncClient


async def make_org(client: AsyncClient, slug: str = "acme") -> str:
    r = await client.post("/api/v1/organizations", json={"name": slug, "slug": slug})
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


def node(nid: str, type_: str, config: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"id": nid, "type": type_, "name": nid.title(), "config": config or {}}


def edge(source: str, target: str, handle: str = "out") -> dict[str, Any]:
    return {
        "id": f"{source}-{handle}-{target}",
        "source": source,
        "target": target,
        "source_handle": handle,
    }


async def publish(
    client: AsyncClient, org: str, nodes: list[dict[str, Any]], edges: list[dict[str, Any]]
) -> str:
    base = f"/api/v1/organizations/{org}/workflows"
    r = await client.post(
        base, json={"name": "Flow", "definition": {"nodes": nodes, "edges": edges}}
    )
    assert r.status_code == 201, r.text
    wf = r.json()
    assert wf["draft_issues"] == [], wf["draft_issues"]
    r = await client.post(f"{base}/{wf['id']}/publish")
    assert r.status_code == 200, r.text
    return str(wf["id"])


async def run(
    client: AsyncClient,
    org: str,
    wf: str,
    input: dict[str, Any] | None = None,
    key: str | None = None,
) -> dict[str, Any]:
    headers = {"Idempotency-Key": key} if key else {}
    r = await client.post(
        f"/api/v1/organizations/{org}/workflows/{wf}/executions",
        json={"input": input or {}},
        headers=headers,
    )
    assert r.status_code in {200, 201}, r.text
    body: dict[str, Any] = r.json()
    return body


async def detail(client: AsyncClient, org: str, execution_id: str) -> dict[str, Any]:
    r = await client.get(f"/api/v1/organizations/{org}/executions/{execution_id}")
    assert r.status_code == 200, r.text
    body: dict[str, Any] = r.json()
    return body


def steps_by_node(execution: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {s["node_id"]: s for s in execution["steps"]}


@dataclass
class Recorded:
    method: str
    path: str
    headers: dict[str, str]
    body: bytes


@dataclass
class ScriptedServer:
    """Responses are scripted per path; the last one repeats. Records every request."""

    base_url: str = ""
    script: dict[str, list[tuple[int, Any]]] = field(default_factory=dict)
    requests: list[Recorded] = field(default_factory=list)
    delay_s: dict[str, float] = field(default_factory=dict)

    def on(self, path: str, *responses: tuple[int, Any]) -> None:
        self.script[path] = list(responses)

    def hits(self, path: str) -> list[Recorded]:
        return [r for r in self.requests if r.path.split("?")[0] == path]


@contextmanager
def scripted_server() -> Iterator[ScriptedServer]:
    state = ScriptedServer()

    class Handler(BaseHTTPRequestHandler):
        def _handle(self) -> None:
            length = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(length) if length else b""
            path = self.path.split("?")[0]
            state.requests.append(Recorded(self.command, self.path, dict(self.headers), body))
            if path in state.delay_s:
                time.sleep(state.delay_s[path])
            queue = state.script.get(path, [(404, {"error": "not scripted"})])
            status, payload = queue.pop(0) if len(queue) > 1 else queue[0]
            if isinstance(payload, tuple):  # (headers, body) for redirects
                headers, payload = payload
            else:
                headers = {}
            raw = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            for k, v in headers.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(raw)

        do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = _handle

        def log_message(self, format: str, *args: Any) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    state.base_url = f"http://127.0.0.1:{server.server_address[1]}"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield state
    finally:
        server.shutdown()
        server.server_close()
