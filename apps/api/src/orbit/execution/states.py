"""Execution and step state machines. Every status UPDATE is compare-and-set against these."""

from enum import StrEnum


class ExecutionStatus(StrEnum):
    CREATED = "CREATED"  # reserved: executions are inserted directly as RUNNING (ADR-0005)
    QUEUED = "QUEUED"  # reserved: concurrency limits
    RUNNING = "RUNNING"
    WAITING = "WAITING"  # reserved: human approval
    PAUSED = "PAUSED"  # reserved: operator pause
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"
    TIMED_OUT = "TIMED_OUT"


class StepStatus(StrEnum):
    PENDING = "PENDING"
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    WAITING = "WAITING"  # paused for a human decision; no claim, no lease
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"
    CANCELLED = "CANCELLED"


class TriggerType(StrEnum):
    MANUAL = "manual"
    WEBHOOK = "webhook"
    SCHEDULE = "schedule"


EXECUTION_TERMINAL = frozenset(
    {
        ExecutionStatus.COMPLETED,
        ExecutionStatus.FAILED,
        ExecutionStatus.CANCELLED,
        ExecutionStatus.TIMED_OUT,
    }
)
STEP_TERMINAL = frozenset(
    {StepStatus.COMPLETED, StepStatus.FAILED, StepStatus.SKIPPED, StepStatus.CANCELLED}
)
STEP_ACTIVE = frozenset(
    {StepStatus.PENDING, StepStatus.QUEUED, StepStatus.RUNNING, StepStatus.WAITING}
)

EXECUTION_TRANSITIONS: dict[ExecutionStatus, frozenset[ExecutionStatus]] = {
    ExecutionStatus.RUNNING: frozenset(EXECUTION_TERMINAL),
}
STEP_TRANSITIONS: dict[StepStatus, frozenset[StepStatus]] = {
    StepStatus.PENDING: frozenset({StepStatus.QUEUED, StepStatus.SKIPPED, StepStatus.CANCELLED}),
    StepStatus.QUEUED: frozenset({StepStatus.RUNNING, StepStatus.CANCELLED}),
    # RUNNING -> QUEUED is a scheduled retry or a reclaimed lease.
    StepStatus.RUNNING: frozenset(
        {
            StepStatus.COMPLETED,
            StepStatus.FAILED,
            StepStatus.QUEUED,
            StepStatus.CANCELLED,
            StepStatus.WAITING,
        }
    ),
    StepStatus.WAITING: frozenset({StepStatus.COMPLETED, StepStatus.CANCELLED}),
}


def check_execution(current: ExecutionStatus, target: ExecutionStatus) -> None:
    if target not in EXECUTION_TRANSITIONS.get(current, frozenset()):
        raise ValueError(f"Illegal execution transition {current} -> {target}")


def check_step(current: StepStatus, target: StepStatus) -> None:
    if target not in STEP_TRANSITIONS.get(current, frozenset()):
        raise ValueError(f"Illegal step transition {current} -> {target}")


def sql_list(statuses: frozenset[StepStatus] | frozenset[ExecutionStatus]) -> str:
    return ", ".join(f"'{s}'" for s in sorted(statuses))
