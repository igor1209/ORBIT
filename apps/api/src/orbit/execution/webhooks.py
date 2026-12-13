"""Public webhook endpoint: POST /hooks/{token} starts the workflow's Webhook Trigger.

The token is the only credential (256 random bits, stored as a SHA-256 hash). Unknown,
rotated and archived tokens all answer the same 404.
"""

import asyncio
import json
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, Path, Request
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession

from orbit.core.config import Settings
from orbit.core.db import get_session
from orbit.core.errors import DomainError, NotFoundError, UnprocessableError
from orbit.execution import service
from orbit.execution.states import EXECUTION_TERMINAL, ExecutionStatus, TriggerType
from orbit.workflows import service as workflows
from orbit.workflows.node_configs import WebhookTriggerConfig

router = APIRouter(tags=["webhooks"])
Session = Annotated[AsyncSession, Depends(get_session)]
MAX_BODY_BYTES = 256 * 1024


class PayloadTooLarge(DomainError):
    status_code = 413


async def _json_body(request: Request) -> dict[str, Any]:
    raw = bytearray()
    async for chunk in request.stream():
        raw += chunk
        if len(raw) > MAX_BODY_BYTES:
            raise PayloadTooLarge("payload_too_large", "Webhook payloads are limited to 256 KiB")
    if not raw.strip():
        return {}
    try:
        body = json.loads(raw)
    except ValueError as exc:
        raise UnprocessableError("invalid_json", "The body is not valid JSON") from exc
    if not isinstance(body, dict):
        raise UnprocessableError("invalid_json", "The body must be a JSON object")
    return body


@router.post("/hooks/{token}", responses={200: {}, 202: {}, 500: {}})
async def receive(
    request: Request,
    session: Session,
    token: Annotated[str, Path(min_length=20, max_length=100)],
    idempotency_key: Annotated[
        str | None, Header(alias="Idempotency-Key", min_length=1, max_length=200)
    ] = None,
) -> JSONResponse:
    workflow = await workflows.find_by_webhook_token(session, token)
    if workflow is None:
        raise NotFoundError("webhook_not_found", "Webhook not found")
    payload = await _json_body(request)
    settings: Settings = request.app.state.settings
    org_id = workflow.organization_id
    detail, _ = await service.trigger(
        session,
        org_id,
        workflow.id,
        input=payload,
        version=None,
        trigger_node_id=None,
        idempotency_key=idempotency_key,
        deadline_s=settings.execution_default_deadline_s,
        trigger_type=TriggerType.WEBHOOK,
    )
    published = await workflows.get_published_definition(
        session, org_id, workflow.id, detail.workflow_version
    )
    node = next(n for n in published.definition.nodes if n.id == detail.trigger_node_id)
    config = WebhookTriggerConfig.model_validate(node.config)

    if config.respond == "when_finished":
        loop = asyncio.get_running_loop()
        until = loop.time() + config.timeout_s
        delay = 0.05
        while detail.status not in EXECUTION_TERMINAL and loop.time() < until:
            await asyncio.sleep(delay)
            delay = min(delay * 2, 0.5)
            async with request.app.state.sessionmaker() as poll:
                detail = await service.get_execution(poll, org_id, detail.id)

    ref = {"execution_id": str(detail.id), "status": detail.status}
    if config.respond == "immediately" or detail.status not in EXECUTION_TERMINAL:
        return JSONResponse(ref, status_code=202)
    if detail.status == ExecutionStatus.COMPLETED:
        return JSONResponse(detail.output, status_code=200)
    error = detail.error or {}
    # Only code and message: details may carry upstream responses.
    error = {"code": error.get("code"), "message": error.get("message")}
    return JSONResponse({**ref, "error": error}, status_code=500)
