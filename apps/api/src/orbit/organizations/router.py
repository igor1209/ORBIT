import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from orbit.core.db import get_session
from orbit.organizations import service
from orbit.organizations.models import Organization
from orbit.organizations.schemas import OrganizationCreate, OrganizationRead

router = APIRouter(prefix="/api/v1/organizations", tags=["organizations"])
Session = Annotated[AsyncSession, Depends(get_session)]


@router.post("", response_model=OrganizationRead, status_code=status.HTTP_201_CREATED)
async def create(body: OrganizationCreate, session: Session) -> Organization:
    return await service.create_organization(session, body.name, body.slug)


@router.get("/{org_id}", response_model=OrganizationRead)
async def read(org_id: uuid.UUID, session: Session) -> Organization:
    return await service.get_organization(session, org_id)
