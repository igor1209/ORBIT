import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from orbit.access.auth import Forbidden, audit, current, new_token, rank
from orbit.access.models import ApiKey, AuditEvent, Member
from orbit.billing import plans
from orbit.core.db import get_session
from orbit.core.errors import ConflictError, NotFoundError

router = APIRouter(prefix="/api/v1/organizations/{org_id}", tags=["access"])
Session = Annotated[AsyncSession, Depends(get_session)]
Role = Literal["viewer", "operator", "developer", "admin", "owner"]


class MemberCreate(BaseModel):
    email: str = Field(max_length=320, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    name: str = Field(min_length=1, max_length=200)
    role: Role


class MemberUpdate(BaseModel):
    role: Role
    status: Literal["active", "removed"] = "active"


class MemberRead(BaseModel):
    model_config = {"from_attributes": True}
    id: uuid.UUID
    email: str
    name: str
    role: str
    status: str
    created_at: datetime


class KeyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    member_id: uuid.UUID
    role: Role
    expires_in_days: int | None = Field(default=90, ge=1, le=365)


class KeyRead(BaseModel):
    model_config = {"from_attributes": True}
    id: uuid.UUID
    name: str
    prefix: str
    member_id: uuid.UUID
    role: str
    expires_at: datetime | None
    last_used_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime


class KeyCreated(KeyRead):
    token: str  # shown once


class AuditRead(BaseModel):
    model_config = {"from_attributes": True}
    id: uuid.UUID
    actor: str
    action: str
    resource_type: str
    resource_id: str | None
    data: dict[str, Any]
    created_at: datetime


def _grant_check(request: Request, role: str) -> None:
    """Nobody hands out more power than they hold."""
    if rank(role) > rank(current(request).role):
        raise Forbidden("forbidden", f"You cannot grant the {role} role")


async def _member(session: AsyncSession, org_id: uuid.UUID, member_id: uuid.UUID) -> Member:
    member = await session.get(Member, member_id)
    if member is None or member.organization_id != org_id:
        raise NotFoundError("member_not_found", "Member not found")
    return member


@router.get("/members", response_model=list[MemberRead])
async def list_members(org_id: uuid.UUID, session: Session) -> Any:
    return list(
        await session.scalars(
            select(Member).where(Member.organization_id == org_id).order_by(Member.created_at)
        )
    )


@router.post("/members", response_model=MemberRead, status_code=status.HTTP_201_CREATED)
async def add_member(
    org_id: uuid.UUID, body: MemberCreate, session: Session, request: Request
) -> Any:
    _grant_check(request, body.role)
    await plans.require(session, org_id, "members")
    member = Member(
        organization_id=org_id, email=body.email.lower(), name=body.name, role=body.role
    )
    session.add(member)
    try:
        await session.flush()
    except IntegrityError as exc:
        raise ConflictError("member_exists", "This email is already a member") from exc
    audit(
        session,
        request,
        org_id,
        "member.add",
        "member",
        member.id,
        email=member.email,
        role=member.role,
    )
    await session.commit()
    return member


@router.put("/members/{member_id}", response_model=MemberRead)
async def update_member(
    org_id: uuid.UUID, member_id: uuid.UUID, body: MemberUpdate, session: Session, request: Request
) -> Any:
    member = await _member(session, org_id, member_id)
    _grant_check(request, body.role)
    _grant_check(request, member.role)  # an admin cannot demote or remove an owner
    if member.role == "owner" and (body.role != "owner" or body.status != "active"):
        owners = await session.scalar(
            select(func.count()).where(
                Member.organization_id == org_id, Member.role == "owner", Member.status == "active"
            )
        )
        if owners == 1:
            raise ConflictError("last_owner", "An organization keeps at least one owner")
    before = (member.role, member.status)
    member.role, member.status = body.role, body.status
    audit(
        session,
        request,
        org_id,
        "member.update",
        "member",
        member.id,
        email=member.email,
        role=[before[0], body.role],
        status=[before[1], body.status],
    )
    await session.commit()
    return member


@router.get("/api-keys", response_model=list[KeyRead])
async def list_keys(org_id: uuid.UUID, session: Session) -> Any:
    return list(
        await session.scalars(
            select(ApiKey).where(ApiKey.organization_id == org_id).order_by(ApiKey.created_at)
        )
    )


@router.post("/api-keys", response_model=KeyCreated, status_code=status.HTTP_201_CREATED)
async def create_key(org_id: uuid.UUID, body: KeyCreate, session: Session, request: Request) -> Any:
    member = await _member(session, org_id, body.member_id)
    if member.status != "active":
        raise ConflictError("member_removed", "The member was removed")
    _grant_check(request, body.role)
    token, digest = new_token()
    key = ApiKey(
        organization_id=org_id,
        member_id=member.id,
        name=body.name,
        prefix=token[:12],
        token_hash=digest,
        role=body.role,
        expires_at=None
        if body.expires_in_days is None
        else datetime.now(UTC) + timedelta(days=body.expires_in_days),
    )
    session.add(key)
    await session.flush()
    audit(
        session,
        request,
        org_id,
        "api_key.create",
        "api_key",
        key.id,
        name=key.name,
        member=member.email,
        role=key.role,
    )
    await session.commit()
    return KeyCreated(**KeyRead.model_validate(key).model_dump(), token=token)


@router.delete("/api-keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_key(
    org_id: uuid.UUID, key_id: uuid.UUID, session: Session, request: Request
) -> None:
    key = await session.get(ApiKey, key_id)
    if key is None or key.organization_id != org_id:
        raise NotFoundError("api_key_not_found", "API key not found")
    if key.revoked_at is None:
        key.revoked_at = datetime.now(UTC)
        audit(session, request, org_id, "api_key.revoke", "api_key", key.id, name=key.name)
        await session.commit()


@router.get("/audit", response_model=list[AuditRead])
async def list_audit(
    org_id: uuid.UUID,
    session: Session,
    resource_id: str | None = None,
    before: datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> Any:
    stmt = select(AuditEvent).where(AuditEvent.organization_id == org_id)
    if resource_id is not None:
        stmt = stmt.where(AuditEvent.resource_id == resource_id)
    if before is not None:
        stmt = stmt.where(AuditEvent.created_at < before)
    return list(await session.scalars(stmt.order_by(AuditEvent.created_at.desc()).limit(limit)))
