"""data.http_request: all traffic goes through orbit.core.http (SSRF policy)."""

import json

from orbit.core import http
from orbit.execution.executors.base import NodeContext, NodeError, NodeResult
from orbit.execution.expressions import render, render_string, to_text
from orbit.workflows.node_configs import HttpRequestConfig


async def http_request(ctx: NodeContext, config: HttpRequestConfig) -> NodeResult:
    url = to_text(render_string(config.url, ctx.scope))
    headers = {k: to_text(render_string(v, ctx.scope)) for k, v in config.headers.items()}
    query = {k: to_text(render_string(v, ctx.scope)) for k, v in config.query.items()}
    content: bytes | None = None
    if config.body is not None and config.method != "GET":
        body = render(config.body, ctx.scope)
        if isinstance(body, str):
            content = body.encode()
            headers.setdefault("Content-Type", "text/plain; charset=utf-8")
        else:
            content = json.dumps(body).encode()
            headers.setdefault("Content-Type", "application/json")
    if config.method != "GET":
        headers.setdefault("Idempotency-Key", ctx.idempotency_key)

    request_info = {
        "method": config.method,
        "url": url,
        "query": query,
        "headers": http.redact_headers(headers),
    }
    try:
        response = await http.request(
            config.method,
            url,
            headers=headers,
            params=query,
            content=content,
            timeout_s=config.timeout_s,
            follow_redirects=config.follow_redirects,
            allow_private=ctx.allow_private_http,
            resolver=ctx.resolver,
        )
    except http.HttpError as exc:
        raise NodeError(
            exc.code, exc.message, retryable=exc.retryable, details={"request": request_info}
        ) from exc

    output = {
        "status": response.status,
        "headers": http.redact_headers(response.headers),
        "body": response.body,
    }
    if config.fail_on_status and response.status >= 400:  # noqa: PLR2004
        raise NodeError(
            "http_status",
            f"HTTP {response.status}",
            retryable=response.status >= 500 or response.status == 429,  # noqa: PLR2004
            details={"request": request_info, "response": output},
        )
    return NodeResult(output=output, event_data={"request": request_info})
