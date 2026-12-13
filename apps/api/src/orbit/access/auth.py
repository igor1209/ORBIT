"""Who is calling and what they may do. Enforced for every route in one place.

A request carries `Authorization: Bearer orbit_...` (an API key) or nothing. Without a key,
development deployments with ORBIT_AUTH_REQUIRED unset act as an anonymous owner (the
pre-auth behaviour); staging and production refuse to start without auth.

Permissions come from the PERMISSIONS table below (method + route path), defaulting to
viewer for GET and developer for writes. Handlers add finer checks (e.g. production deploys).
"""

import hashlib
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated, Any

from fastapi import Depends, Request
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from orbit.access.models import ROLES, ApiKey, AuditEvent, Member
from orbit.core.config import Settings
from orbit.core.db import get_session
from orbit.core.errors import DomainError, NotFoundError

TOKEN_PREFIX = "orbit_"  # noqa: S105 - a public marker, not a secret
ORG = "/api/v1/organizations/{org_id}"

PERMISSIONS: dict[tuple[str, str], str] = {
    ("POST", ORG + "/workflows/{workflow_id}/executions"): "operator",
    ("POST", ORG + "/executions/{execution_id}/cancel"): "operator",
    ("POST", ORG + "/executions/{execution_id}/retry"): "operator",
    ("POST", ORG + "/approvals/{approval_id}/decision"): "operator",
    ("POST", ORG + "/credentials"): "admin",
    ("DELETE", ORG + "/credentials/{credential_id}"): "admin",
    ("GET", ORG + "/members"): "admin",
    ("POST", ORG + "/members"): "admin",
    ("PUT", ORG + "/members/{member_id}"): "admin",
    ("GET", ORG + "/api-keys"): "admin",
    ("POST", ORG + "/api-keys"): "admin",
    ("DELETE", ORG + "/api-keys/{key_id}"): "admin",
    ("PUT", ORG + "/environments/{environment}/variables"): "admin",
    ("GET", ORG + "/audit"): "admin",
    ("GET", ORG + "/operations"): "admin",
}
PUBLIC_PREFIXES = ("/health", "/hooks/", "/docs", "/openapi.json", "/redoc", "/metrics")


class Unauthenticated(DomainError):
    status_code = 401


class Forbidden(DomainError):
    status_code = 403


def rank(role: str) -> int:
    return ROLES.index(role)


@dataclass(frozen=True, slots=True)
class Principal:
    organization_id: uuid.UUID | None  # None: anonymous development owner of every org
    role: str
    actor: str
    member_id: uuid.UUID | None = None
    api_key_id: uuid.UUID | None = None

    def require(self, role: str) -> None:
        if rank(self.role) < rank(role):
            raise Forbidden("forbidden", f"This action needs the {role} role or higher")


ANONYMOUS = Principal(None, "owner", "anonymous (development)")


def new_token() -> tuple[str, bytes]:
    token = TOKEN_PREFIX + secrets.token_urlsafe(32)
    return token, token_hash(token)


def token_hash(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


async def _principal(request: Request, session: AsyncSession, settings: Settings) -> Principal:
    header = request.headers.get("authorization", "")
    if not header:
        if settings.auth_required:
            raise Unauthenticated("unauthenticated", "Send Authorization: Bearer <API key>")
        return ANONYMOUS
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.startswith(TOKEN_PREFIX):
        raise Unauthenticated("unauthenticated", "Malformed Authorization header")
    row = (
        await session.execute(
            select(ApiKey, Member)
            .join(Member, Member.id == ApiKey.member_id)
            .where(ApiKey.token_hash == token_hash(token))
        )
    ).first()
    now = datetime.now(UTC)
    if (
        row is None
        or row.ApiKey.revoked_at is not None
        or (row.ApiKey.expires_at is not None and row.ApiKey.expires_at <= now)
        or row.Member.status != "active"
    ):
        raise Unauthenticated("unauthenticated", "Invalid, expired or revoked API key")
    key, member = row.ApiKey, row.Member
    await session.execute(update(ApiKey).where(ApiKey.id == key.id).values(last_used_at=now))
    await session.commit()
    role = min(key.role, member.role, key=rank)  # a key never exceeds its member
    return Principal(
        member.organization_id, role, f"{member.email} ({key.name})", member.id, key.id
    )


async def authorize(request: Request, session: AsyncSession, settings: Settings) -> Principal:
    route = request.scope.get("route")
    path: str = getattr(route, "path", request.url.path)
    if path.startswith(PUBLIC_PREFIXES):
        return ANONYMOUS
    principal = await _principal(request, session, settings)
    request.state.principal = principal
    raw_org = request.path_params.get("org_id")
    if raw_org is None:
        # Global routes: catalogs and validation are read-only; creating an organization is
        # a bootstrap action reserved to the development anonymous owner for now.
        if (
            request.method == "POST"
            and path == "/api/v1/organizations"
            and principal.organization_id is not None
        ):
            raise Forbidden("forbidden", "API keys cannot create organizations")
        return principal
    try:
        org_id = uuid.UUID(str(raw_org))
    except ValueError:
        return principal  # FastAPI answers 422 for the malformed path parameter
    if principal.organization_id is not None and principal.organization_id != org_id:
        raise NotFoundError("organization_not_found", "Organization not found")
    default = "viewer" if request.method == "GET" else "developer"
    principal.require(PERMISSIONS.get((request.method, path), default))
    return principal


async def require_access(
    request: Request, session: Annotated[AsyncSession, Depends(get_session)]
) -> None:
    """Global dependency: authenticate and check the route permission before any handler."""
    await authorize(request, session, request.app.state.settings)


def current(request: Request) -> Principal:
    principal: Principal = getattr(request.state, "principal", ANONYMOUS)
    return principal


def audit(
    session: AsyncSession,
    request: Request,
    org_id: uuid.UUID,
    action: str,
    resource_type: str,
    resource_id: object = None,
    **data: Any,
) -> None:
    """Stage an audit row in the caller's transaction (it commits with the change)."""
    p = current(request)
    session.add(
        AuditEvent(
            organization_id=org_id,
            actor=p.actor,
            member_id=p.member_id,
            api_key_id=p.api_key_id,
            action=action,
            resource_type=resource_type,
            resource_id=None if resource_id is None else str(resource_id),
            data=data,
        )
    )
