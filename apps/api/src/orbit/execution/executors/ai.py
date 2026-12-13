"""AI Agent and Request Approval nodes."""

import json

from orbit.execution.executors.base import NodeContext, NodeError, NodeResult
from orbit.execution.expressions import render
from orbit.workflows.node_configs import AgentNodeConfig, ApprovalConfig


async def ai_agent(ctx: NodeContext, config: AgentNodeConfig) -> NodeResult:
    if ctx.sessionmaker is None or ctx.organization_id is None or ctx.settings is None:
        raise NodeError("ai_unavailable", "AI agents are not available here")  # pragma: no cover
    # Imported here: orbit.ai.runtime imports this package (NodeError), a cycle at import time.
    from orbit.ai.runtime import Budget, RunContext, load_agent, run_agent  # noqa: PLC0415
    from orbit.ai.tools import ToolContext  # noqa: PLC0415

    task = render(config.task, ctx.scope)
    if not isinstance(task, str):
        task = json.dumps(task, default=str)
    run = RunContext(
        settings=ctx.settings,
        tool_ctx=ToolContext(
            ctx.organization_id, ctx.sessionmaker, ctx.allow_private_http, ctx.resolver
        ),
        execution_id=ctx.execution_id,
        node_id=ctx.node_id,
        budget=Budget(config.max_model_calls, config.max_tool_calls),
    )
    agent = await load_agent(run, config.agent)
    answer = await run_agent(run, agent, task)
    return NodeResult(
        output={"agent": agent.name, "answer": answer, "trace": run.trace},
        event_data={
            "model_calls": config.max_model_calls - run.budget.model_calls,
            "tool_calls": config.max_tool_calls - run.budget.tool_calls,
        },
    )


async def request_approval(ctx: NodeContext, config: ApprovalConfig) -> NodeResult:
    title = render(config.title, ctx.scope)
    return NodeResult(
        output={"title": str(title)[:500], "details": render(config.details, ctx.scope)},
        waiting=True,
    )
