import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from orbit.workflows.definition import ValidationIssue, WorkflowDefinition


class WorkflowCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=5000)
    definition: WorkflowDefinition = Field(default_factory=WorkflowDefinition)


class VersionSummary(BaseModel):
    version: int
    state: str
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


class WorkflowDetail(WorkflowSummary):
    versions: list[VersionSummary]
    draft: WorkflowDefinition | None
    draft_issues: list[ValidationIssue]


class VersionDetail(VersionSummary):
    definition: WorkflowDefinition


class ValidationResult(BaseModel):
    valid: bool
    issues: list[ValidationIssue]
