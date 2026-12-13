"""Workflow definition contract (schema_version 1) and structural validation.

Pure module: no database, no HTTP. The editor, the API, the execution engine and the
AI workflow generator all consume this same contract.
"""

from collections import deque
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from orbit.workflows.node_configs import config_errors

MAX_NODES = 500
MAX_EDGES = 2000
_ID = r"^[A-Za-z0-9_-]{1,64}$"


class NodeCategory(StrEnum):
    TRIGGER = "trigger"
    LOGIC = "logic"
    DATA = "data"
    AI = "ai"
    HUMAN = "human"


@dataclass(frozen=True, slots=True)
class NodeType:
    """Structural contract of a node type: where it may sit in the graph.

    Per-type `config` schemas live in `orbit.workflows.node_configs`.
    """

    type: str
    category: NodeCategory
    label: str
    outputs: tuple[str, ...]
    accepts_input: bool = True
    multi_input: bool = False  # only join nodes may have more than one incoming edge


NODE_TYPES: dict[str, NodeType] = {
    t.type: t
    for t in (
        NodeType("trigger.manual", NodeCategory.TRIGGER, "Manual Trigger", ("out",), False),
        NodeType("trigger.webhook", NodeCategory.TRIGGER, "Webhook Trigger", ("out",), False),
        NodeType("trigger.schedule", NodeCategory.TRIGGER, "Schedule Trigger", ("out",), False),
        NodeType("logic.condition", NodeCategory.LOGIC, "Condition", ("true", "false")),
        NodeType("logic.delay", NodeCategory.LOGIC, "Delay", ("out",)),
        NodeType("logic.merge", NodeCategory.LOGIC, "Merge", ("out",), multi_input=True),
        NodeType("data.validate", NodeCategory.DATA, "Validate Data", ("valid", "invalid")),
        NodeType("data.set_variable", NodeCategory.DATA, "Set Variable", ("out",)),
        NodeType("data.transform", NodeCategory.DATA, "Transform Data", ("out",)),
        NodeType("data.http_request", NodeCategory.DATA, "HTTP Request", ("out", "error")),
        NodeType("ai.agent", NodeCategory.AI, "AI Agent", ("out", "error")),
        NodeType(
            "human.approval", NodeCategory.HUMAN, "Request Approval", ("approved", "rejected")
        ),
        NodeType("data.store", NodeCategory.DATA, "Data Store", ("out", "error")),
        NodeType("data.database_query", NodeCategory.DATA, "Database Query", ("out", "error")),
    )
}


class Position(BaseModel):
    model_config = ConfigDict(extra="forbid")
    x: float
    y: float


class Node(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=_ID)
    type: str = Field(max_length=100)
    name: str = Field(min_length=1, max_length=200)
    config: dict[str, Any] = Field(default_factory=dict)
    position: Position = Field(default_factory=lambda: Position(x=0, y=0))


class Edge(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=_ID)
    source: str = Field(pattern=_ID)
    target: str = Field(pattern=_ID)
    source_handle: str = Field(default="out", max_length=64)


class WorkflowDefinition(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1] = 1
    nodes: list[Node] = Field(default_factory=list, max_length=MAX_NODES)
    edges: list[Edge] = Field(default_factory=list, max_length=MAX_EDGES)


class ValidationIssue(BaseModel):
    code: str
    message: str
    node_id: str | None = None
    edge_id: str | None = None
    path: str | None = None  # location inside the node's config (`invalid_config` only)


def validate_definition(definition: WorkflowDefinition) -> list[ValidationIssue]:
    """Return every structural problem found; an empty list means publishable."""
    issues: list[ValidationIssue] = []
    nodes: dict[str, Node] = {}

    for node in definition.nodes:
        if node.id in nodes:
            issues.append(_issue("duplicate_node_id", f"Duplicate node id '{node.id}'", node.id))
            continue
        nodes[node.id] = node
        if node.type not in NODE_TYPES:
            issues.append(_issue("unknown_node_type", f"Unknown node type '{node.type}'", node.id))
            continue
        issues.extend(
            ValidationIssue(code="invalid_config", message=msg, node_id=node.id, path=path)
            for path, msg in config_errors(node.type, node.config)
        )

    incoming, outgoing = _check_edges(definition.edges, nodes, issues)

    for nid, edges_in in incoming.items():
        node_type = NODE_TYPES.get(nodes[nid].type)
        if node_type and len(edges_in) > 1 and not node_type.multi_input:
            issues.append(
                _issue(
                    "multiple_inputs",
                    "Only Merge nodes accept more than one incoming connection",
                    nid,
                )
            )

    triggers = [
        nid
        for nid, n in nodes.items()
        if (t := NODE_TYPES.get(n.type)) and t.category is NodeCategory.TRIGGER
    ]
    if not triggers:
        issues.append(ValidationIssue(code="no_trigger", message="Add at least one trigger"))

    cycle_nodes = _nodes_in_cycles(nodes.keys(), outgoing)
    issues.extend(
        _issue("cycle", "Node is on or downstream of a cycle; use a Loop node for repetition", nid)
        for nid in sorted(cycle_nodes)
    )

    if triggers:
        reachable = _reachable(triggers, outgoing)
        issues.extend(
            _issue("unreachable_node", "Node is not reachable from any trigger", nid)
            for nid in nodes
            if nid not in reachable
        )

    return issues


def _check_edges(
    edges: list[Edge], nodes: dict[str, Node], issues: list[ValidationIssue]
) -> tuple[dict[str, list[Edge]], dict[str, list[str]]]:
    """Validate connections; return the adjacency built from the valid ones."""
    edge_ids: set[str] = set()
    seen_links: set[tuple[str, str, str]] = set()
    incoming: dict[str, list[Edge]] = {nid: [] for nid in nodes}
    outgoing: dict[str, list[str]] = {nid: [] for nid in nodes}

    for edge in edges:
        if edge.id in edge_ids:
            issues.append(_edge_issue("duplicate_edge_id", f"Duplicate edge id '{edge.id}'", edge))
            continue
        edge_ids.add(edge.id)
        src, dst = nodes.get(edge.source), nodes.get(edge.target)
        if src is None or dst is None:
            issues.append(_edge_issue("edge_unknown_node", "Edge references a missing node", edge))
            continue
        if edge.source == edge.target:
            issues.append(_edge_issue("self_loop", "A node cannot connect to itself", edge))
            continue
        link = (edge.source, edge.source_handle, edge.target)
        if link in seen_links:
            issues.append(_edge_issue("duplicate_edge", "Duplicate connection", edge))
            continue
        seen_links.add(link)
        src_type, dst_type = NODE_TYPES.get(src.type), NODE_TYPES.get(dst.type)
        if src_type and edge.source_handle not in src_type.outputs:
            issues.append(
                _edge_issue(
                    "unknown_output_handle",
                    f"'{src.type}' has no output '{edge.source_handle}'",
                    edge,
                )
            )
        if dst_type and not dst_type.accepts_input:
            issues.append(_edge_issue("trigger_has_input", "Triggers cannot receive input", edge))
        incoming[edge.target].append(edge)
        outgoing[edge.source].append(edge.target)
    return incoming, outgoing


def _nodes_in_cycles(node_ids: Any, outgoing: dict[str, list[str]]) -> set[str]:
    """Kahn's algorithm: whatever cannot be topologically ordered sits on or behind a cycle."""
    indegree = {nid: 0 for nid in node_ids}
    for targets in outgoing.values():
        for t in targets:
            indegree[t] += 1
    queue = deque(nid for nid, d in indegree.items() if d == 0)
    while queue:
        nid = queue.popleft()
        for t in outgoing[nid]:
            indegree[t] -= 1
            if indegree[t] == 0:
                queue.append(t)
    return {nid for nid, d in indegree.items() if d > 0}


def _reachable(starts: list[str], outgoing: dict[str, list[str]]) -> set[str]:
    seen = set(starts)
    queue = deque(starts)
    while queue:
        for t in outgoing[queue.popleft()]:
            if t not in seen:
                seen.add(t)
                queue.append(t)
    return seen


def _issue(code: str, message: str, node_id: str | None = None) -> ValidationIssue:
    return ValidationIssue(code=code, message=message, node_id=node_id)


def _edge_issue(code: str, message: str, edge: Edge) -> ValidationIssue:
    return ValidationIssue(code=code, message=message, edge_id=edge.id)
