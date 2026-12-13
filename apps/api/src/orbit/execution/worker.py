"""Execution worker: `python -m orbit.execution.worker` (ADR-0005).

Loop: claim QUEUED steps (SKIP LOCKED, committed at once) -> run each outside any
transaction under a timeout while a heartbeat extends the lease -> record the outcome with a
compare-and-set on (claimed_by, attempt). A sweeper reclaims expired leases, fails steps whose
worker keeps disappearing and times out executions past their deadline.

shortcut: polling (0.5s -> 2s backoff); use LISTEN/NOTIFY or the queue hint when latency matters.
"""

import asyncio
import contextlib
import logging
import os
import random
import signal
import socket
import uuid
from typing import Any

from pydantic import ValidationError
from sqlalchemy import func
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from orbit.core.config import Settings, get_settings
from orbit.core.context import bind, process_usage
from orbit.core.db import create_engine
from orbit.core.http import Resolver, system_resolver
from orbit.core.logging import configure_logging
from orbit.execution import service
from orbit.execution.executors import (
    DEFAULT_TIMEOUT_S,
    EXECUTORS,
    HTTP_TIMEOUT_MARGIN_S,
    NodeContext,
    NodeError,
    NodeResult,
)
from orbit.execution.expressions import ExpressionError
from orbit.execution.service import ClaimedStep, StepContext
from orbit.ops.models import WorkerHeartbeat
from orbit.workflows.node_configs import (
    AgentNodeConfig,
    HttpRequestConfig,
    RetryPolicy,
    parse_config,
)

logger = logging.getLogger(__name__)


def backoff_s(policy: RetryPolicy, attempt: int) -> float:
    """Exponential with jitter: min(max, base * 2^(attempt-1)) * U(0.5, 1)."""
    ceiling: float = min(policy.backoff_max_s, policy.backoff_base_s * 2.0 ** (attempt - 1))
    return ceiling * random.uniform(0.5, 1.0)  # noqa: S311 - jitter, not security


class Worker:
    def __init__(
        self,
        settings: Settings,
        sessionmaker: async_sessionmaker[AsyncSession] | None = None,
        *,
        worker_id: str | None = None,
        resolver: Resolver | None = None,
    ) -> None:
        self.settings = settings
        self._engine: AsyncEngine | None = None
        if sessionmaker is None:
            # Own pool: every in-flight step may briefly need a connection, plus claim/sweep.
            self._engine = create_engine(settings, pool_size=settings.worker_concurrency + 2)
            sessionmaker = async_sessionmaker(self._engine, expire_on_commit=False)
        self.sessionmaker = sessionmaker
        self.id = (worker_id or f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:8]}")[
            :100
        ]
        self.resolver = resolver or system_resolver
        self._stopping = asyncio.Event()
        self._tasks: set[asyncio.Task[None]] = set()
        # Set when a step finishes: its successors are usually claimable right away, so the
        # loop claims again instead of sleeping out the poll delay.
        self._wake = asyncio.Event()

    # ---- lifecycle -------------------------------------------------------------------

    def stop(self) -> None:
        """Stop claiming; in-flight steps get `worker_shutdown_grace_s` to finish."""
        self._stopping.set()

    async def close(self) -> None:
        if self._engine is not None:
            await self._engine.dispose()

    async def run(self) -> None:
        logger.info("worker started", extra={"worker_id": self.id})
        sweeper = asyncio.create_task(self._sweep_loop())
        delay = self.settings.worker_poll_min_s
        try:
            while not self._stopping.is_set():
                free = self.settings.worker_concurrency - len(self._tasks)
                claimed = await self._safe_claim(free) if free > 0 else []
                for step in claimed:
                    task = asyncio.create_task(self.process(step))
                    self._tasks.add(task)
                    task.add_done_callback(self._step_done)
                if claimed and len(claimed) == free:
                    delay = self.settings.worker_poll_min_s
                    await asyncio.sleep(0)
                    continue
                if claimed:
                    delay = self.settings.worker_poll_min_s
                if self._wake.is_set():
                    self._wake.clear()
                    delay = self.settings.worker_poll_min_s
                    continue
                with contextlib.suppress(TimeoutError):
                    await asyncio.wait_for(self._woken(), timeout=delay)
                delay = min(delay * 2, self.settings.worker_poll_max_s)
        finally:
            sweeper.cancel()
            if self._tasks:
                _, pending = await asyncio.wait(
                    self._tasks, timeout=self.settings.worker_shutdown_grace_s
                )
                for task in pending:
                    task.cancel()  # their leases expire and the sweeper re-queues them
                if pending:
                    await asyncio.wait(pending)
            with contextlib.suppress(Exception):
                await self.report(stopped=True)
            logger.info("worker stopped", extra={"worker_id": self.id})

    async def run_until_idle(self, timeout_s: float = 30.0) -> None:
        """Process until no running execution has QUEUED/RUNNING steps (tests, scripts)."""
        async with asyncio.timeout(timeout_s):
            while True:
                await self.sweep()
                claimed = await self.claim(self.settings.worker_concurrency)
                if claimed:
                    await asyncio.gather(*(self.process(step) for step in claimed))
                    continue
                async with self.sessionmaker() as session:
                    if not await service.has_pending_work(session):
                        return
                await asyncio.sleep(0.05)

    # ---- claim / process -------------------------------------------------------------

    async def claim(self, limit: int) -> list[ClaimedStep]:
        async with self.sessionmaker.begin() as session:
            return await service.claim(
                session,
                self.id,
                limit,
                self.settings.worker_lease_s,
                self.settings.worker_org_max_running,
            )

    def _step_done(self, task: asyncio.Task[None]) -> None:
        self._tasks.discard(task)
        self._wake.set()

    async def _woken(self) -> None:
        """Return on stop or when a local step finished (others' work arrives by polling)."""
        stop = asyncio.ensure_future(self._stopping.wait())
        wake = asyncio.ensure_future(self._wake.wait())
        try:
            await asyncio.wait({stop, wake}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            stop.cancel()
            wake.cancel()

    async def _safe_claim(self, limit: int) -> list[ClaimedStep]:
        try:
            return await self.claim(limit)
        except Exception:
            logger.exception("claim failed", extra={"worker_id": self.id})
            return []

    async def process(self, step: ClaimedStep) -> None:
        log = {"execution_id": str(step.execution_id), "node_id": step.node_id}
        bind(
            organization_id=str(step.organization_id),
            execution_id=str(step.execution_id),
            node_id=step.node_id,
            node_type=step.node_type,
            attempt=step.attempt,
        )  # this task's own context: every log line of the step carries the ids
        try:
            async with self.sessionmaker() as session:
                ctx = await service.load_step_context(session, step)
            if ctx is None:
                return
            outcome = await self._run_with_lease(step, ctx)
            if outcome is None:
                logger.info("claim lost; result discarded", extra=log)
                return
            async with self.sessionmaker.begin() as session:
                await self._record(session, step, ctx, outcome)
        except Exception:
            # The claim stays; its lease expires and the sweeper re-queues the step.
            logger.exception("step processing failed", extra=log)

    async def _record(
        self,
        session: AsyncSession,
        step: ClaimedStep,
        ctx: StepContext,
        outcome: NodeResult | NodeError,
    ) -> None:
        if isinstance(outcome, NodeResult) and outcome.waiting:
            await service.wait_step(session, step, self.id, request=outcome.output)
            return
        if isinstance(outcome, NodeResult):
            await service.complete_step(
                session,
                step,
                self.id,
                output=outcome.output,
                handle=outcome.handle,
                variables=outcome.variables,
                event_data=outcome.event_data,
            )
            return
        error = outcome.as_dict()
        if outcome.retryable and step.attempt < step.max_attempts:
            delay = backoff_s(_retry_policy(ctx, step.node_id), step.attempt)
            await service.schedule_retry(session, step, self.id, error, delay)
        else:
            await service.fail_step(session, step, self.id, error)

    async def _run_with_lease(
        self, step: ClaimedStep, ctx: StepContext
    ) -> NodeResult | NodeError | None:
        """Run the node while heartbeating. None means the claim was lost (e.g. cancelled)."""
        task = asyncio.create_task(self._execute(step, ctx))
        lost = False

        async def beat() -> None:
            nonlocal lost
            while True:
                await asyncio.sleep(self.settings.worker_lease_s / 3)
                try:
                    async with self.sessionmaker.begin() as session:
                        alive = await service.heartbeat(
                            session, step, self.id, self.settings.worker_lease_s
                        )
                except Exception:
                    logger.warning("heartbeat failed", exc_info=True)
                    continue
                if not alive:
                    lost = True
                    task.cancel()
                    return

        heart = asyncio.create_task(beat())
        try:
            return await task
        except asyncio.CancelledError:
            if lost:
                return None
            raise
        finally:
            heart.cancel()

    async def _execute(  # noqa: PLR0911 - each failure mode maps to its own NodeError
        self, step: ClaimedStep, ctx: StepContext
    ) -> NodeResult | NodeError:
        node = next((n for n in ctx.definition.nodes if n.id == step.node_id), None)
        executor = EXECUTORS.get(step.node_type)
        if node is None or executor is None:
            return NodeError("not_executable", f"Node type '{step.node_type}' cannot run")
        try:
            config = parse_config(node.type, node.config)
        except ValidationError:
            return NodeError("invalid_config", "The node configuration is invalid")
        node_ctx = NodeContext(
            execution_id=step.execution_id,
            node_id=step.node_id,
            attempt=step.attempt,
            input=step.input,
            scope=_scope(step, ctx),
            allow_private_http=self.settings.http_allow_private,
            resolver=self.resolver,
            organization_id=step.organization_id,
            sessionmaker=self.sessionmaker,
            settings=self.settings,
        )
        timeout = DEFAULT_TIMEOUT_S
        if isinstance(config, HttpRequestConfig):
            timeout = config.timeout_s + HTTP_TIMEOUT_MARGIN_S
        elif isinstance(config, AgentNodeConfig):
            timeout = config.timeout_s
        try:
            async with asyncio.timeout(timeout):
                return await executor(node_ctx, config)
        except TimeoutError:
            return NodeError(
                "timeout", f"The node did not finish within {timeout:g}s", retryable=True
            )
        except NodeError as exc:
            return exc
        except ExpressionError as exc:
            return NodeError(exc.code, exc.message)
        except Exception:
            logger.exception("executor crashed", extra={"node_type": step.node_type})
            return NodeError("internal_error", "Unexpected error while running the node")

    # ---- sweeper ---------------------------------------------------------------------

    async def report(self, *, stopped: bool = False) -> None:
        """Upsert this worker's heartbeat row (Operations Center: live workers, load, memory)."""
        rss, cpu = process_usage()
        values = {
            "hostname": socket.gethostname()[:255],
            "pid": os.getpid(),
            "concurrency": self.settings.worker_concurrency,
            "active_steps": len(self._tasks),
            "rss_bytes": min(rss, 2**31 - 1),
            "cpu_seconds": cpu,
            "last_seen_at": func.now(),
            "stopped_at": func.now() if stopped else None,
        }
        async with self.sessionmaker.begin() as session:
            stmt = pg_insert(WorkerHeartbeat).values(id=self.id, **values)
            await session.execute(stmt.on_conflict_do_update(index_elements=["id"], set_=values))

    async def sweep(self) -> None:
        await self.report()
        async with self.sessionmaker.begin() as session:
            reclaimed = await service.reclaim_expired_leases(session)
        if reclaimed:
            logger.warning("reclaimed expired leases", extra={"count": reclaimed})
        async with self.sessionmaker() as session:
            lost = await service.lost_steps(session)
        for execution_id, step_id in lost:
            async with self.sessionmaker.begin() as session:
                await service.fail_lost_step(session, execution_id, step_id)
        async with self.sessionmaker() as session:
            overdue = await service.overdue_executions(session)
        for execution_id in overdue:
            async with self.sessionmaker.begin() as session:
                await service.time_out(session, execution_id)

    async def _sweep_loop(self) -> None:
        while True:
            try:
                await self.sweep()
            except Exception:
                logger.exception("sweep failed")
            await asyncio.sleep(self.settings.worker_sweep_interval_s)


def _scope(step: ClaimedStep, ctx: StepContext) -> dict[str, Any]:
    return {
        "input": step.input,
        "nodes": {nid: {"output": out} for nid, out in ctx.node_outputs.items()},
        "execution": {
            "id": str(step.execution_id),
            "workflow_id": str(ctx.workflow_id),
            "input": ctx.execution_input,
        },
        "vars": ctx.variables,
    }


def _retry_policy(ctx: StepContext, node_id: str) -> RetryPolicy:
    node = next(n for n in ctx.definition.nodes if n.id == node_id)
    config = parse_config(node.type, node.config)
    return getattr(config, "retry", None) or RetryPolicy()


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level, settings.log_json)

    async def _main() -> None:
        worker = Worker(settings)
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            loop.add_signal_handler(sig, worker.stop)
        try:
            await worker.run()
        finally:
            await worker.close()

    asyncio.run(_main())


if __name__ == "__main__":
    main()
