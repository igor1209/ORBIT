import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from orbit.access.auth import current
from orbit.core.db import get_session
from orbit.organizations import service
from orbit.organizations.models import Organization
from orbit.organizations.schemas import OrganizationCreate, OrganizationRead

router = APIRouter(prefix="/api/v1/organizations", tags=["organizations"])
Session = Annotated[AsyncSession, Depends(get_session)]


@router.post("", response_model=OrganizationRead, status_code=status.HTTP_201_CREATED)
async def create(body: OrganizationCreate, session: Session) -> Organization:
    return await service.create_organization(session, body.name, body.slug)


@router.get("", response_model=list[OrganizationRead])
async def list_visible(request: Request, session: Session) -> list[Organization]:
    """Organizations the caller can open: its API key's, or every one for the dev owner."""
    org_id = current(request).organization_id
    query = select(Organization).order_by(Organization.name)
    if org_id is not None:
        query = query.where(Organization.id == org_id)
    return list(await session.scalars(query))


@router.get("/{org_id}", response_model=OrganizationRead)
async def read(org_id: uuid.UUID, session: Session) -> Organization:
    return await service.get_organization(session, org_id)
