"""Change an organization's plan from the server. With no payment provider connected, plan
changes are an operator action, never a self-service API call.

    python -m orbit.billing.set_plan --org <uuid> --plan pro
"""

import argparse
import asyncio
import uuid

from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker

from orbit.access.models import AuditEvent
from orbit.billing.plans import PLANS
from orbit.core.config import get_settings
from orbit.core.db import create_engine
from orbit.organizations.models import Organization  # noqa: F401 - registers the FK target


async def _main(org: uuid.UUID, plan: str) -> None:
    engine = create_engine(get_settings())
    try:
        async with async_sessionmaker(engine)() as session:
            before = await session.scalar(
                text(
                    "UPDATE organizations o SET plan = :plan FROM organizations old "
                    "WHERE o.id = :org AND old.id = o.id RETURNING old.plan"
                ),
                {"org": org, "plan": plan},
            )
            if before is None:
                raise SystemExit(f"organization {org} not found")
            session.add(
                AuditEvent(
                    organization_id=org,
                    actor="operator (server)",
                    action="plan.change",
                    resource_type="organization",
                    resource_id=str(org),
                    data={"from": before, "to": plan},
                )
            )
            await session.commit()
    finally:
        await engine.dispose()
    print(f"{org}: {before} -> {plan}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--org", type=uuid.UUID, required=True)
    parser.add_argument("--plan", choices=sorted(PLANS), required=True)
    args = parser.parse_args()
    asyncio.run(_main(args.org, args.plan))
