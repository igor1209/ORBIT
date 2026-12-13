"""Data Store node: org-scoped JSON records in ORBIT's own database."""

import json

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from orbit.datastore.models import DataRecord
from orbit.execution.executors.base import NodeContext, NodeError, NodeResult
from orbit.execution.expressions import render
from orbit.workflows.node_configs import DataStoreConfig

MAX_RECORD_BYTES = 64 * 1024
MAX_KEY_LENGTH = 500


async def data_store(ctx: NodeContext, config: DataStoreConfig) -> NodeResult:
    if ctx.sessionmaker is None or ctx.organization_id is None:  # pragma: no cover
        raise NodeError("data_store_unavailable", "The data store is not available here")
    key = render(config.key, ctx.scope)
    if not isinstance(key, str) or not 1 <= len(key) <= MAX_KEY_LENGTH:
        raise NodeError("invalid_key", "The key must render to a string of 1-500 characters")
    where = (
        DataRecord.organization_id == ctx.organization_id,
        DataRecord.collection == config.collection,
        DataRecord.key == key,
    )

    if config.operation == "get":
        async with ctx.sessionmaker() as session:
            row = (await session.execute(select(DataRecord.data).where(*where))).first()
        if row is None:
            raise NodeError("record_not_found", f"No record '{key}' in '{config.collection}'")
        return NodeResult(output={"collection": config.collection, "key": key, "data": row[0]})

    data = render(config.data, ctx.scope)
    if len(json.dumps(data, default=str)) > MAX_RECORD_BYTES:
        raise NodeError(
            "record_too_large", f"Records are limited to {MAX_RECORD_BYTES // 1024} KiB"
        )
    # Upsert by key: re-running the same attempt rewrites the same record (idempotent).
    stmt = pg_insert(DataRecord).values(
        organization_id=ctx.organization_id, collection=config.collection, key=key, data=data
    )
    stmt = stmt.on_conflict_do_update(
        constraint="uq_data_records_org_collection_key",
        set_={"data": stmt.excluded.data, "updated_at": func.now()},
    )
    async with ctx.sessionmaker() as session, session.begin():
        await session.execute(stmt)
    return NodeResult(output={"collection": config.collection, "key": key, "data": data})
