import uuid

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from orbit.core.errors import ConflictError, NotFoundError
from orbit.organizations.models import Organization


async def create_organization(session: AsyncSession, name: str, slug: str) -> Organization:
    org = Organization(name=name, slug=slug)
    session.add(org)
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise ConflictError("organization_slug_taken", f"Slug '{slug}' is already in use") from exc
    return org


async def get_organization(session: AsyncSession, org_id: uuid.UUID) -> Organization:
    org = await session.scalar(select(Organization).where(Organization.id == org_id))
    if org is None:
        raise NotFoundError("organization_not_found", "Organization not found")
    return org
