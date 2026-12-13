"""Executor registry: node type -> coroutine(ctx, parsed config) -> NodeResult."""

from orbit.execution.executors import builtin
from orbit.execution.executors.ai import ai_agent, request_approval
from orbit.execution.executors.base import Executor, NodeContext, NodeError, NodeResult
from orbit.execution.executors.datastore import data_store
from orbit.execution.executors.http import http_request

EXECUTORS: dict[str, Executor] = {
    "logic.condition": builtin.condition,
    "logic.delay": builtin.passthrough,
    "logic.merge": builtin.passthrough,
    "data.validate": builtin.validate,
    "data.set_variable": builtin.set_variable,
    "data.transform": builtin.transform,
    "data.http_request": http_request,
    "data.store": data_store,
    "ai.agent": ai_agent,
    "human.approval": request_approval,
}

DEFAULT_TIMEOUT_S = 30.0
HTTP_TIMEOUT_MARGIN_S = 20.0  # connect + redirects on top of the read timeout

__all__ = ["DEFAULT_TIMEOUT_S", "EXECUTORS", "NodeContext", "NodeError", "NodeResult"]
