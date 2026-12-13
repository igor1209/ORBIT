import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from orbit.workflows.definition import ValidationIssue, WorkflowDefinition


class WorkflowCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=5000)
    definition: WorkflowDefinition = Field(default_factory=WorkflowDefinition)


class VersionSummary(BaseModel):
    version: int
    state: Literal["draft", "published"]
    created_at: datetime
    published_at: datetime | None


class WorkflowSummary(BaseModel):
    id: uuid.UUID
    name: str
    description: str
    created_at: datetime
    updated_at: datetime
    latest_published_version: int | None
    has_draft: bool
    webhook_enabled: bool


class WorkflowDetail(WorkflowSummary):
    versions: list[VersionSummary]
    draft: WorkflowDefinition | None
    draft_issues: list[ValidationIssue]


class VersionDetail(VersionSummary):
    definition: WorkflowDefinition


class ValidationResult(BaseModel):
    valid: bool
    issues: list[ValidationIssue]


class NodeTypeRead(BaseModel):
    type: str
    category: str
    label: str
    outputs: list[str]
    accepts_input: bool
    multi_input: bool
    executable: bool
    config_schema: dict[str, Any] | None


class WebhookSecret(BaseModel):
    """Returned once, on creation or rotation. Only its hash is stored."""

    token: str
    path: str
