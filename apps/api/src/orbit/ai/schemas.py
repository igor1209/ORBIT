import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr

NAME = r"^[A-Za-z0-9_-]{1,64}$"


class _In(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CredentialCreate(_In):
    name: str = Field(min_length=1, max_length=100)
    provider: Literal["anthropic"]
    secret: SecretStr = Field(min_length=1, max_length=4000)


class CredentialRead(BaseModel):
    id: uuid.UUID
    name: str
    provider: str
    created_at: datetime


class ModelRead(BaseModel):
    provider: str
    id: str
    label: str
    tools: bool
    max_output_tokens: int
    input_price: float
    output_price: float


class AgentBase(_In):
    description: str = Field(default="", max_length=2000)
    instructions: str = Field(min_length=1, max_length=20_000)
    provider: Literal["anthropic"] = "anthropic"
    model: str = Field(min_length=1, max_length=100)
    credential_id: uuid.UUID | None = None
    tools: list[str] = Field(default_factory=list, max_length=20)
    delegates: list[str] = Field(default_factory=list, max_length=10)
    max_iterations: int = Field(default=6, ge=1, le=20)
    max_tool_calls: int = Field(default=10, ge=0, le=50)
    max_output_tokens: int = Field(default=4000, ge=256, le=16_000)
    status: Literal["active", "paused"] = "active"


class AgentCreate(AgentBase):
    name: str = Field(pattern=NAME)


class AgentRead(AgentBase):
    id: uuid.UUID
    name: str
    created_at: datetime
    updated_at: datetime
    ready: bool  # has a credential and a known model
    problems: list[str]


class AgentTest(_In):
    task: str = Field(min_length=1, max_length=20_000)


class AgentTestResult(BaseModel):
    answer: str
    trace: list[dict[str, object]]


class UsageRow(BaseModel):
    agent: str | None
    model: str
    calls: int
    errors: int
    input_tokens: int
    output_tokens: int
    avg_latency_ms: int
    estimated_cost_usd: float | None  # list-price estimate; None when the model is unknown


class ApprovalRead(BaseModel):
    id: uuid.UUID
    execution_id: uuid.UUID
    node_id: str
    title: str
    details: object
    status: str
    comment: str | None
    created_at: datetime
    decided_at: datetime | None


class ApprovalDecision(_In):
    approve: bool
    comment: str | None = Field(default=None, max_length=2000)
