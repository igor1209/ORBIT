"""Delete finished executions older than a cutoff (their steps, events and approvals cascade).

Dry run by default: prints what would go. `--apply` deletes in batches of 1000, each in its
own short transaction, so the engine keeps running. Audit events and the AI usage ledger are
kept (they hold only ids). Running, queued and waiting executions are never touched.

    python -m orbit.execution.retention --older-than-days 90            # report
    python -m orbit.execution.retention --older-than-days 90 --apply    # delete
"""

import argparse
import asyncio

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from orbit.core.config import get_settings
from orbit.core.db import create_engine

# Retries point at their original (retry_of_id): an original goes only once no retry refers
# to it, so the retry is deleted first and the original in a later batch.
_CANDIDATES = """
    SELECT e.id FROM workflow_executions e
     WHERE e.status IN ('COMPLETED', 'FAILED', 'CANCELLED', 'TIMED_OUT')
       AND e.finished_at < now() - make_interval(days => :days)
       AND NOT EXISTS (SELECT 1 FROM workflow_executions r WHERE r.retry_of_id = e.id)
"""


async def purge(session: AsyncSession, days: int, *, apply: bool, batch: int = 1000) -> int:
    if not apply:
        n = await session.scalar(text(f"SELECT count(*) FROM ({_CANDIDATES}) c"), {"days": days})  # noqa: S608
        return int(n or 0)
    total = 0
    while True:
        deleted = await session.execute(
            text(
                f"""DELETE FROM workflow_executions WHERE id IN (
                      {_CANDIDATES} ORDER BY e.finished_at LIMIT :batch FOR UPDATE SKIP LOCKED)"""  # noqa: S608
            ),
            {"days": days, "batch": batch},
        )
        await session.commit()
        count: int = deleted.rowcount  # type: ignore[attr-defined]
        total += count
        if count == 0:
            return total


async def _main(days: int, apply: bool) -> None:
    engine = create_engine(get_settings())
    try:
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            n = await purge(session, days, apply=apply)
    finally:
        await engine.dispose()
    print(f"{'deleted' if apply else 'would delete'} {n} executions older than {days} days")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--older-than-days", type=int, required=True)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if args.older_than_days < 1:
        parser.error("--older-than-days must be at least 1")
    asyncio.run(_main(args.older_than_days, args.apply))
