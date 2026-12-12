"""DAG scheduling. Pure: given a definition and the current step states, decide what moves.

An edge (source, handle, target) is *resolved* once its source is terminal and *live* if the
source COMPLETED through that handle. A PENDING node whose incoming edges are all resolved is
QUEUED if at least one is live, otherwise SKIPPED (and the skip propagates downstream).
"""

from collections import deque
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from orbit.execution.states import STEP_ACTIVE, STEP_TERMINAL, StepStatus
from orbit.workflows.definition import NODE_TYPES, Edge, WorkflowDefinition


@dataclass(frozen=True, slots=True)
class StepView:
    status: StepStatus
    output_handle: str | None = None
    output: Any = None


@dataclass(slots=True)
class Changes:
    queued: dict[str, Any] = field(default_factory=dict)  # node_id -> input
    skipped: list[str] = field(default_factory=list)


def topological_order(definition: WorkflowDefinition) -> list[str]:
    """Kahn's algorithm, ties broken by definition order (stable for display)."""
    order_index = {n.id: i for i, n in enumerate(definition.nodes)}
    indegree = dict.fromkeys(order_index, 0)
    outgoing: dict[str, list[str]] = {nid: [] for nid in order_index}
    for e in definition.edges:
        if e.source in outgoing and e.target in indegree:
            outgoing[e.source].append(e.target)
            indegree[e.target] += 1
    queue = deque(nid for nid in order_index if indegree[nid] == 0)
    result: list[str] = []
    while queue:
        nid = queue.popleft()
        result.append(nid)
        for t in sorted(outgoing[nid], key=order_index.__getitem__):
            indegree[t] -= 1
            if indegree[t] == 0:
                queue.append(t)
    # Published definitions are acyclic; anything left over is appended for safety.
    return result + [nid for nid in order_index if nid not in set(result)]


def _incoming(definition: WorkflowDefinition) -> dict[str, list[Edge]]:
    incoming: dict[str, list[Edge]] = {n.id: [] for n in definition.nodes}
    for e in definition.edges:
        incoming[e.target].append(e)
    return incoming


def _is_live(edge: Edge, source: StepView) -> bool:
    return source.status is StepStatus.COMPLETED and source.output_handle == edge.source_handle


def advance(definition: WorkflowDefinition, steps: Mapping[str, StepView]) -> Changes:
    """Return the PENDING steps that become QUEUED (with their input) or SKIPPED."""
    state = dict(steps)
    types = {n.id: n.type for n in definition.nodes}
    incoming = _incoming(definition)
    changes = Changes()
    # One pass in topological order suffices: sources are decided before their targets.
    for nid in topological_order(definition):
        current = state.get(nid)
        edges = incoming[nid]
        if current is None or current.status is not StepStatus.PENDING or not edges:
            continue
        sources = [(e, state[e.source]) for e in edges]
        if any(src.status not in STEP_TERMINAL for _, src in sources):
            continue
        live = [(e, src) for e, src in sources if _is_live(e, src)]
        if not live:
            changes.skipped.append(nid)
            state[nid] = StepView(StepStatus.SKIPPED)
            continue
        node_type = NODE_TYPES.get(types[nid])
        if node_type is not None and node_type.multi_input:
            node_input: Any = {e.source: src.output for e, src in live}
        else:
            node_input = live[0][1].output
        changes.queued[nid] = node_input
        state[nid] = StepView(StepStatus.QUEUED)
    return changes


def is_finished(steps: Mapping[str, StepView]) -> bool:
    return not any(s.status in STEP_ACTIVE for s in steps.values())


def leaf_outputs(definition: WorkflowDefinition, steps: Mapping[str, StepView]) -> dict[str, Any]:
    """Outputs of COMPLETED steps that no live edge carried further."""
    consumed = {
        e.source for e in definition.edges if e.source in steps and _is_live(e, steps[e.source])
    }
    return {
        nid: s.output
        for nid, s in steps.items()
        if s.status is StepStatus.COMPLETED and nid not in consumed
    }


def error_route_exists(definition: WorkflowDefinition, node_id: str) -> bool:
    """True when the node declares an `error` output and some edge leaves through it."""
    node = next((n for n in definition.nodes if n.id == node_id), None)
    node_type = NODE_TYPES.get(node.type) if node else None
    return (
        node_type is not None
        and "error" in node_type.outputs
        and any(e.source == node_id and e.source_handle == "error" for e in definition.edges)
    )
