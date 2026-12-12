"""Executors that only transform data in memory."""

from typing import Any

from orbit.execution.executors.base import NodeContext, NodeResult
from orbit.execution.expressions import ExpressionError, evaluate, render, walk
from orbit.workflows.node_configs import (
    ConditionConfig,
    EmptyConfig,
    SetVariableConfig,
    TransformConfig,
    ValidateConfig,
    parse_path,
)

_TYPE_CHECKS: dict[str, Any] = {
    "string": lambda v: isinstance(v, str),
    "number": lambda v: isinstance(v, int | float) and not isinstance(v, bool),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "null": lambda v: v is None,
}


async def passthrough(ctx: NodeContext, _: EmptyConfig) -> NodeResult:
    """Merge (input is {source_node_id: output}) and Delay (the wait happened in the queue)."""
    return NodeResult(output=ctx.input)


async def condition(ctx: NodeContext, config: ConditionConfig) -> NodeResult:
    result = evaluate(config.condition, ctx.scope)
    return NodeResult(output=ctx.input, handle="true" if result else "false")


async def validate(ctx: NodeContext, config: ValidateConfig) -> NodeResult:
    errors: list[dict[str, str]] = []
    for rule in config.rules:
        try:
            value = walk(ctx.input, parse_path(rule.path, rooted=False), rule.path)
        except ExpressionError:
            if rule.required:
                errors.append({"path": rule.path, "message": "is required"})
            continue
        if rule.type is not None and not _TYPE_CHECKS[rule.type](value):
            errors.append({"path": rule.path, "message": f"must be of type {rule.type}"})
    if errors:
        return NodeResult(output={"errors": errors, "data": ctx.input}, handle="invalid")
    return NodeResult(output=ctx.input, handle="valid")


async def set_variable(ctx: NodeContext, config: SetVariableConfig) -> NodeResult:
    value = render(config.value, ctx.scope)
    return NodeResult(output={config.name: value}, variables={config.name: value})


async def transform(ctx: NodeContext, config: TransformConfig) -> NodeResult:
    return NodeResult(output=render(config.output, ctx.scope))
