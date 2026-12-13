import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from orbit.core.config import Settings
from orbit.core.http import Resolver, system_resolver
from orbit.execution.expressions import Scope


@dataclass(frozen=True, slots=True)
class NodeContext:
    execution_id: uuid.UUID
    node_id: str
    attempt: int
    input: Any
    scope: Scope
    allow_private_http: bool = False
    resolver: Resolver = system_resolver
    organization_id: uuid.UUID | None = None
    sessionmaker: async_sessionmaker[AsyncSession] | None = None
    settings: Settings | None = None

    @property
    def idempotency_key(self) -> str:
        # Same attempt (e.g. a reclaimed lease) -> same key, so the remote side can dedupe.
        return f"{self.execution_id}:{self.node_id}:{self.attempt}"


@dataclass(slots=True)
class NodeResult:
    output: Any
    handle: str = "out"
    variables: dict[str, Any] = field(default_factory=dict)
    # Extra context recorded on the step.completed event (already redacted).
    event_data: dict[str, Any] = field(default_factory=dict)
    # Pause the step (WAITING) until a human decides; `output` becomes the approval request.
    waiting: bool = False


class NodeError(Exception):
    def __init__(
        self, code: str, message: str, *, retryable: bool = False, details: Any = None
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable
        self.details = details

    def as_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.details is not None:
            data["details"] = self.details
        return data


Executor = Callable[[NodeContext, Any], Awaitable[NodeResult]]
ConfigModel = type[BaseModel]
