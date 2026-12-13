"""Create an organization with its first owner and an owner API key.

With ORBIT_AUTH_REQUIRED=true this is the only way in: the API never creates organizations
for API keys. Run on the server: `python -m orbit.access.bootstrap --name Acme --slug acme
--email you@acme.com --owner "Your Name"`. The token is printed once.
"""

import argparse
import asyncio
import uuid

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from orbit.access.auth import new_token
from orbit.access.models import ApiKey, AuditEvent, Member
from orbit.core.config import get_settings
from orbit.core.db import create_engine
from orbit.organizations.service import create_organization


async def bootstrap(
    session: AsyncSession, *, name: str, slug: str, email: str, owner: str
) -> tuple[uuid.UUID, str]:
    org = await create_organization(session, name, slug)
    member = Member(organization_id=org.id, email=email.lower(), name=owner, role="owner")
    session.add(member)
    await session.flush()
    token, digest = new_token()
    key = ApiKey(
        organization_id=org.id,
        member_id=member.id,
        name="bootstrap",
        prefix=token[:12],
        token_hash=digest,
        role="owner",
    )
    session.add(key)
    session.add(
        AuditEvent(
            organization_id=org.id,
            actor="bootstrap (server)",
            action="organization.bootstrap",
            resource_type="organization",
            resource_id=str(org.id),
            data={"owner": member.email},
        )
    )
    await session.commit()
    return org.id, token


async def _main(args: argparse.Namespace) -> None:
    engine = create_engine(get_settings())
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            org_id, token = await bootstrap(
                session, name=args.name, slug=args.slug, email=args.email, owner=args.owner
            )
    finally:
        await engine.dispose()
    print(f"organization_id={org_id}")
    print(f"owner_api_key={token}")
    print("Store the key now: it is not shown again.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("name", "slug", "email", "owner"):
        parser.add_argument(f"--{flag}", required=True)
    asyncio.run(_main(parser.parse_args()))
