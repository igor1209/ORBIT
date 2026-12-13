"""Per-node-type `config` schemas and the expression grammar they use.

Pure module: no database, no HTTP. The definition validator checks configs with these
models (issue `invalid_config`), the API publishes their JSON Schema in /node-types and
the execution engine parses configs with them before running a node.

Expressions never use eval:
- a reference is `{"$ref": "nodes.fetch.output.body.items[0].id"}`;
- a string template is `"Hi {{ input.name }}"` (same path grammar inside the braces);
- a Template is any JSON value in which references and string templates are resolved;
- a Cond is a small boolean tree ({all}, {any}, {not}, {left, op, right}).
"""

import json
import re
from typing import Annotated, Any, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Discriminator,
    Field,
    Tag,
    ValidationError,
    field_validator,
    model_validator,
)

MAX_CONFIG_BYTES = 64 * 1024
MAX_COND_DEPTH = 5
MAX_PATH_LENGTH = 500
REF_ROOTS = frozenset({"input", "nodes", "execution", "vars"})

_NAME = re.compile(r"[A-Za-z_][\w-]*")
_NEXT = re.compile(r"\.([A-Za-z_][\w-]*)|\[(\d{1,9})\]")
TEMPLATE_RE = re.compile(r"\{\{\s*(.*?)\s*\}\}")
_IDENTIFIER = r"^[A-Za-z_][A-Za-z0-9_]{0,63}$"

PathSegment = str | int


def parse_path(path: str, *, rooted: bool = True) -> list[PathSegment]:
    """Split `a.b[0].c` into ["a", "b", 0, "c"]; raise ValueError on anything else."""
    head = _NAME.match(path)
    if head is None or len(path) > MAX_PATH_LENGTH:
        raise ValueError(f"Invalid path '{path[:100]}'")
    segments: list[PathSegment] = [head.group(0)]
    pos = head.end()
    while pos < len(path):
        match = _NEXT.match(path, pos)
        if match is None:
            raise ValueError(f"Invalid path '{path[:100]}'")
        name, index = match.groups()
        segments.append(name if name is not None else int(index))
        pos = match.end()
    if rooted and segments[0] not in REF_ROOTS:
        raise ValueError(f"Path must start with one of {sorted(REF_ROOTS)}")
    return segments


def template_paths(text: str) -> list[str]:
    return TEMPLATE_RE.findall(text)


def is_ref(value: Any) -> bool:
    return isinstance(value, dict) and "$ref" in value


def _check_template(value: Any) -> Any:
    if is_ref(value):
        if set(value) != {"$ref"} or not isinstance(value["$ref"], str):
            raise ValueError('A reference must be exactly {"$ref": "<path>"}')
        parse_path(value["$ref"])
    elif isinstance(value, dict):
        for item in value.values():
            _check_template(item)
    elif isinstance(value, list):
        for item in value:
            _check_template(item)
    elif isinstance(value, str):
        for path in template_paths(value):
            parse_path(path)
    return value


Template = Annotated[Any, AfterValidator(_check_template)]
TemplateStr = Annotated[str, AfterValidator(_check_template)]


class _Config(BaseModel):
    model_config = ConfigDict(extra="forbid")


# ---- Conditions -------------------------------------------------------------------------

Operator = Literal[
    "eq",
    "ne",
    "gt",
    "gte",
    "lt",
    "lte",
    "contains",
    "in",
    "exists",
    "is_empty",
    "starts_with",
    "ends_with",
]
UNARY_OPERATORS = frozenset({"exists", "is_empty"})


class Compare(_Config):
    left: Template
    op: Operator
    right: Template = None

    @model_validator(mode="after")
    def _right_required(self) -> Compare:
        if self.op not in UNARY_OPERATORS and "right" not in self.model_fields_set:
            raise ValueError(f"Operator '{self.op}' needs a 'right' operand")
        return self


class AllOf(_Config):
    all: list[Cond] = Field(min_length=1, max_length=50)


class AnyOf(_Config):
    any: list[Cond] = Field(min_length=1, max_length=50)


class Not(_Config):
    model_config = ConfigDict(extra="forbid", populate_by_name=True, serialize_by_alias=True)
    not_: Cond = Field(alias="not")


def _cond_tag(value: Any) -> str | None:
    if isinstance(value, dict):
        for key in ("all", "any", "not"):
            if key in value:
                return key
        return "compare"
    if isinstance(value, BaseModel):
        tags: dict[type[BaseModel], str] = {AllOf: "all", AnyOf: "any", Not: "not"}
        return tags.get(type(value), "compare")
    return None


Cond = Annotated[
    Annotated[AllOf, Tag("all")]
    | Annotated[AnyOf, Tag("any")]
    | Annotated[Not, Tag("not")]
    | Annotated[Compare, Tag("compare")],
    Discriminator(_cond_tag),
]


def cond_depth(cond: AllOf | AnyOf | Not | Compare) -> int:
    match cond:
        case AllOf(all=items) | AnyOf(any=items):
            return 1 + max(cond_depth(c) for c in items)
        case Not(not_=inner):
            return 1 + cond_depth(inner)
        case _:
            return 1


# ---- Node configs -----------------------------------------------------------------------


class RetryPolicy(_Config):
    max_attempts: int = Field(default=1, ge=1, le=5)
    backoff_base_s: float = Field(default=1.0, ge=0, le=300)
    backoff_max_s: float = Field(default=60.0, ge=0, le=3600)


class EmptyConfig(_Config):
    pass


class ConditionConfig(_Config):
    condition: Cond

    @field_validator("condition")
    @classmethod
    def _depth(cls, value: AllOf | AnyOf | Not | Compare) -> AllOf | AnyOf | Not | Compare:
        if cond_depth(value) > MAX_COND_DEPTH:
            raise ValueError(f"Condition is nested deeper than {MAX_COND_DEPTH} levels")
        return value


class DelayConfig(_Config):
    seconds: int = Field(ge=1, le=86_400)


class ValidationRule(_Config):
    path: str = Field(max_length=500)
    type: Literal["string", "number", "integer", "boolean", "object", "array", "null"] | None = None
    required: bool = True

    @field_validator("path")
    @classmethod
    def _path(cls, value: str) -> str:
        parse_path(value, rooted=False)
        return value


class ValidateConfig(_Config):
    rules: list[ValidationRule] = Field(min_length=1, max_length=100)


class SetVariableConfig(_Config):
    name: str = Field(pattern=_IDENTIFIER)
    value: Template


class TransformConfig(_Config):
    output: Template


FORBIDDEN_HEADERS = frozenset({"host", "content-length", "transfer-encoding", "connection"})


class HttpRequestConfig(_Config):
    method: Literal["GET", "POST", "PUT", "PATCH", "DELETE"] = "GET"
    url: TemplateStr = Field(min_length=1, max_length=2048)
    headers: dict[str, TemplateStr] = Field(default_factory=dict, max_length=50)
    query: dict[str, TemplateStr] = Field(default_factory=dict, max_length=50)
    body: Template = None
    timeout_s: float = Field(default=10.0, ge=1, le=30)
    follow_redirects: bool = False
    fail_on_status: bool = True
    retry: RetryPolicy = Field(default_factory=RetryPolicy)

    @field_validator("headers")
    @classmethod
    def _headers(cls, value: dict[str, str]) -> dict[str, str]:
        for name in value:
            if name.lower() in FORBIDDEN_HEADERS:
                raise ValueError(f"Header '{name}' is set by the client and cannot be configured")
            if not re.fullmatch(r"[A-Za-z0-9!#$%&'*+.^_`|~-]{1,100}", name):
                raise ValueError(f"Invalid header name '{name}'")
        return value


class WebhookTriggerConfig(_Config):
    # immediately: 202 with the execution id. when_finished: wait for the run and answer
    # with its output (202 if it outlasts timeout_s).
    respond: Literal["immediately", "when_finished"] = "immediately"
    timeout_s: int = Field(default=10, ge=1, le=30)


class DataStoreConfig(_Config):
    operation: Literal["upsert", "get"] = "upsert"
    collection: str = Field(pattern=_IDENTIFIER)
    key: TemplateStr = Field(min_length=1, max_length=500)
    data: Template = None

    @model_validator(mode="after")
    def _data_for_upsert(self) -> DataStoreConfig:
        if self.operation == "upsert" and self.data is None:
            raise ValueError("'data' is required to upsert a record")
        return self


class AgentNodeConfig(_Config):
    agent: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")  # agent name in this organization
    task: TemplateStr = Field(min_length=1, max_length=20_000)
    timeout_s: int = Field(default=120, ge=5, le=600)
    # Budget shared by the agent and every agent it delegates to.
    max_model_calls: int = Field(default=20, ge=1, le=100)
    max_tool_calls: int = Field(default=20, ge=0, le=200)


class ApprovalConfig(_Config):
    title: TemplateStr = Field(min_length=1, max_length=500)
    details: Template = None


# Types with a schema have their config validated. Types without one accept any config
# (schedule triggers and database queries are not executable yet).
NODE_CONFIGS: dict[str, type[BaseModel]] = {
    "trigger.manual": EmptyConfig,
    "trigger.webhook": WebhookTriggerConfig,
    "logic.condition": ConditionConfig,
    "logic.delay": DelayConfig,
    "logic.merge": EmptyConfig,
    "data.validate": ValidateConfig,
    "data.set_variable": SetVariableConfig,
    "data.transform": TransformConfig,
    "data.http_request": HttpRequestConfig,
    "data.store": DataStoreConfig,
    "ai.agent": AgentNodeConfig,
    "human.approval": ApprovalConfig,
}

# data.database_query is deliberately not executable: running SQL on behalf of a tenant needs
# per-organization credentials (credential vault, Phase 5); a shared connection would break
# tenant isolation.
EXECUTABLE_TYPES = frozenset(NODE_CONFIGS)


def config_errors(node_type: str, config: dict[str, Any]) -> list[tuple[str | None, str]]:
    """Return (path, message) for every problem in a node's config."""
    if len(json.dumps(config, default=str)) > MAX_CONFIG_BYTES:
        return [(None, f"Config exceeds {MAX_CONFIG_BYTES // 1024} KiB")]
    model = NODE_CONFIGS.get(node_type)
    if model is None:
        return []
    try:
        model.model_validate(config)
    except ValidationError as exc:
        return [(".".join(str(p) for p in err["loc"]) or None, err["msg"]) for err in exc.errors()]
    return []


def parse_config(node_type: str, config: dict[str, Any]) -> BaseModel:
    return NODE_CONFIGS[node_type].model_validate(config)
