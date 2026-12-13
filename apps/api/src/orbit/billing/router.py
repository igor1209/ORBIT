import uuid
from dataclasses import asdict
from typing import Annotated, Any

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from orbit.billing import plans
from orbit.core.db import get_session

router = APIRouter(prefix="/api/v1", tags=["billing"])
Session = Annotated[AsyncSession, Depends(get_session)]


@router.get("/plans")
async def list_plans() -> list[dict[str, Any]]:
    """Plan limits (provisional; no prices: billing is not connected)."""
    return [asdict(p) for p in plans.PLANS.values()]


@router.get("/organizations/{org_id}/usage")
async def usage(org_id: uuid.UUID, session: Session) -> dict[str, Any]:
    """Plan, use against each limit this month, use by workflow and agent, activation."""
    return await plans.usage(session, org_id)
