"""Per-task log context: request, organization, execution and node ids join every log line."""

import contextvars
from typing import Any

log_context: contextvars.ContextVar[dict[str, Any] | None] = contextvars.ContextVar(
    "log_context", default=None
)


def bind(**fields: Any) -> contextvars.Token[dict[str, Any] | None]:
    return log_context.set({**(log_context.get() or {}), **fields})


def process_usage() -> tuple[int, int]:
    """(max RSS bytes, CPU seconds) of this process, from the kernel."""
    import resource  # noqa: PLC0415 - POSIX only

    usage = resource.getrusage(resource.RUSAGE_SELF)
    return usage.ru_maxrss * 1024, int(usage.ru_utime + usage.ru_stime)
