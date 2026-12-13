"""Tool registry for agents. A tool is a name, a JSON schema, a pydantic model and a coroutine.

Agents only see and run the tools listed on them. Adding a tool means adding a Tool here.
"""

import json
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from orbit.core import http
from orbit.datastore.models import DataRecord

MAX_RESULT_CHARS = 20_000


@dataclass(frozen=True, slots=True)
class ToolContext:
    organization_id: uuid.UUID
    sessionmaker: async_sessionmaker[AsyncSession]
    allow_private_http: bool
    resolver: http.Resolver


class ToolError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


class HttpGetArgs(_Args):
    url: str = Field(min_length=1, max_length=2048)


class RecordGetArgs(_Args):
    collection: str = Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
    key: str = Field(min_length=1, max_length=500)


class RecordPutArgs(RecordGetArgs):
    data: Any


@dataclass(frozen=True, slots=True)
class Tool:
    name: str
    description: str
    args: type[_Args]
    run: Callable[[ToolContext, Any], Awaitable[Any]]

    def spec(self) -> dict[str, Any]:
        schema = self.args.model_json_schema()
        schema.pop("title", None)
        return {"name": self.name, "description": self.description, "input_schema": schema}


async def _http_get(ctx: ToolContext, args: HttpGetArgs) -> Any:
    try:
        response = await http.request(
            "GET",
            args.url,
            timeout_s=10,
            allow_private=ctx.allow_private_http,
            resolver=ctx.resolver,
        )
    except http.HttpError as exc:
        raise ToolError(exc.code, exc.message) from exc
    return {"status": response.status, "body": response.body}


async def _record_get(ctx: ToolContext, args: RecordGetArgs) -> Any:
    async with ctx.sessionmaker() as session:
        row = (
            await session.execute(
                select(DataRecord.data).where(
                    DataRecord.organization_id == ctx.organization_id,
                    DataRecord.collection == args.collection,
                    DataRecord.key == args.key,
                )
            )
        ).first()
    if row is None:
        raise ToolError("record_not_found", f"No record '{args.key}' in '{args.collection}'")
    return row[0]


async def _record_put(ctx: ToolContext, args: RecordPutArgs) -> Any:
    if len(json.dumps(args.data, default=str)) > 64 * 1024:
        raise ToolError("record_too_large", "Records are limited to 64 KiB")
    stmt = pg_insert(DataRecord).values(
        organization_id=ctx.organization_id,
        collection=args.collection,
        key=args.key,
        data=args.data,
    )
    stmt = stmt.on_conflict_do_update(
        constraint="uq_data_records_org_collection_key",
        set_={"data": stmt.excluded.data, "updated_at": func.now()},
    )
    async with ctx.sessionmaker() as session, session.begin():
        await session.execute(stmt)
    return {"saved": True, "collection": args.collection, "key": args.key}


TOOLS: dict[str, Tool] = {
    t.name: t
    for t in (
        Tool(
            "http_get",
            "Fetch a public URL with GET and return its status and parsed body.",
            HttpGetArgs,
            _http_get,
        ),
        Tool(
            "record_get",
            "Read a JSON record from this organization's data store by collection and key.",
            RecordGetArgs,
            _record_get,
        ),
        Tool(
            "record_put",
            "Create or replace a JSON record in this organization's data store.",
            RecordPutArgs,
            _record_put,
        ),
    )
}

# Reserved name of the delegation tool the runtime adds when an agent has delegates.
DELEGATE_TOOL = "delegate_to_agent"
