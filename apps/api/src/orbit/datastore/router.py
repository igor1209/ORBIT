import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Path, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from orbit.core.db import get_session
from orbit.datastore.models import DataRecord
from orbit.organizations.service import get_organization

router = APIRouter(prefix="/api/v1/organizations/{org_id}/collections", tags=["data"])
Session = Annotated[AsyncSession, Depends(get_session)]


class CollectionRead(BaseModel):
    name: str
    records: int
    updated_at: datetime


class RecordRead(BaseModel):
    key: str
    data: Any
    created_at: datetime
    updated_at: datetime


@router.get("", response_model=list[CollectionRead])
async def list_collections(org_id: uuid.UUID, session: Session) -> list[CollectionRead]:
    await get_organization(session, org_id)
    rows = await session.execute(
        select(DataRecord.collection, func.count(), func.max(DataRecord.updated_at))
        .where(DataRecord.organization_id == org_id)
        .group_by(DataRecord.collection)
        .order_by(DataRecord.collection)
    )
    return [CollectionRead(name=n, records=c, updated_at=u) for n, c, u in rows.all()]


@router.get("/{collection}/records", response_model=list[RecordRead])
async def list_records(
    org_id: uuid.UUID,
    session: Session,
    collection: Annotated[str, Path(max_length=64)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> list[RecordRead]:
    await get_organization(session, org_id)
    rows = await session.scalars(
        select(DataRecord)
        .where(DataRecord.organization_id == org_id, DataRecord.collection == collection)
        .order_by(DataRecord.updated_at.desc(), DataRecord.id.desc())
        .limit(limit)
    )
    return [
        RecordRead(key=r.key, data=r.data, created_at=r.created_at, updated_at=r.updated_at)
        for r in rows
    ]
