import json
import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, computed_field, field_validator

from orbit.execution.diagnosis import diagnose
from orbit.workflows.definition import Edge, Node

MAX_INPUT_BYTES = 256 * 1024


class ExecutionCreate(BaseModel):
    input: dict[str, Any] = Field(default_factory=dict)
    version: int | None = Field(default=None, ge=1)
    trigger_node_id: str | None = Field(default=None, max_length=64)
    # Run what is deployed there, with its variables. Exclusive with `version`.
    environment: Literal["development", "staging", "production"] | None = None

    @field_validator("input")
    @classmethod
    def _size(cls, value: dict[str, Any]) -> dict[str, Any]:
        if len(json.dumps(value, separators=(",", ":"))) > MAX_INPUT_BYTES:
            raise ValueError(f"input exceeds {MAX_INPUT_BYTES // 1024} KiB")
        return value


class ExecutionSummary(BaseModel):
    id: uuid.UUID
    workflow_id: uuid.UUID
    workflow_name: str
    workflow_version: int
    status: str
    trigger_type: str
    environment: str | None
    retry_of_id: uuid.UUID | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    duration_ms: int | None
    error: dict[str, Any] | None


class StepRead(BaseModel):
    node_id: str
    node_name: str
    node_type: str
    status: str
    attempt: int
    max_attempts: int
    input: Any
    output: Any
    error: dict[str, Any] | None
    output_handle: str | None
    started_at: datetime | None
    finished_at: datetime | None
    duration_ms: int | None


class ExecutionDetail(ExecutionSummary):
    trigger_node_id: str | None
    input: dict[str, Any]
    variables: dict[str, Any]
    output: Any
    deadline_at: datetime
    steps: list[StepRead]
    nodes: list[Node]
    edges: list[Edge]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def diagnosis(self) -> dict[str, str] | None:
        failed = next((st.error for st in self.steps if st.status == "FAILED"), None)
        return diagnose(self.error) or diagnose(failed)


class ExecutionPage(BaseModel):
    items: list[ExecutionSummary]
    next_cursor: uuid.UUID | None


class ExecutionEventRead(BaseModel):
    id: uuid.UUID
    node_id: str | None
    attempt: int | None
    type: str
    data: dict[str, Any]
    created_at: datetime
