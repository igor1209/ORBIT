from typing import Any

import pytest
from pydantic import ValidationError

from orbit.workflows.definition import WorkflowDefinition, validate_definition


def _def(nodes: list[tuple[str, str]], edges: list[tuple[str, str, str]]) -> WorkflowDefinition:
    return WorkflowDefinition.model_validate(
        {
            "nodes": [{"id": i, "type": t, "name": i} for i, t in nodes],
            "edges": [
                {"id": f"e{n}", "source": s, "target": d, "source_handle": h}
                for n, (s, h, d) in enumerate(edges)
            ],
        }
    )


def codes(d: WorkflowDefinition) -> list[str]:
    return [i.code for i in validate_definition(d)]


FIRST_SCENARIO: list[tuple[str, str]] = [
    ("hook", "trigger.webhook"),
    ("check", "data.validate"),
    ("fetch", "data.http_request"),
    ("shape", "data.transform"),
    ("rule", "logic.condition"),
    ("save", "data.database_query"),
]


def test_first_scenario_is_valid() -> None:
    d = _def(
        FIRST_SCENARIO,
        [
            ("hook", "out", "check"),
            ("check", "valid", "fetch"),
            ("fetch", "out", "shape"),
            ("shape", "out", "rule"),
            ("rule", "true", "save"),
        ],
    )
    assert validate_definition(d) == []


def test_empty_definition_needs_trigger() -> None:
    assert codes(WorkflowDefinition()) == ["no_trigger"]


def test_cycle_detected() -> None:
    d = _def(
        [("t", "trigger.manual"), ("a", "data.transform"), ("b", "logic.merge")],
        [("t", "out", "b"), ("b", "out", "a"), ("a", "out", "b")],
    )
    assert "cycle" in codes(d)


def test_unknown_handle_and_type() -> None:
    d = _def([("t", "trigger.manual"), ("x", "nope.node")], [("t", "true", "x")])
    assert set(codes(d)) == {"unknown_node_type", "unknown_output_handle"}


def test_trigger_cannot_receive_input() -> None:
    d = _def([("t", "trigger.manual"), ("u", "trigger.webhook")], [("t", "out", "u")])
    assert "trigger_has_input" in codes(d)


def test_only_merge_accepts_multiple_inputs() -> None:
    nodes = [("t", "trigger.manual"), ("c", "logic.condition"), ("x", "data.transform")]
    d = _def(nodes, [("t", "out", "c"), ("c", "true", "x"), ("c", "false", "x")])
    assert codes(d) == ["multiple_inputs"]
    nodes[2] = ("x", "logic.merge")
    assert codes(_def(nodes, [("t", "out", "c"), ("c", "true", "x"), ("c", "false", "x")])) == []


def test_unreachable_and_dangling() -> None:
    d = _def([("t", "trigger.manual"), ("lost", "data.transform")], [("t", "out", "ghost")])
    assert set(codes(d)) == {"edge_unknown_node", "unreachable_node"}


def test_duplicates_and_self_loop() -> None:
    d = _def(
        [("t", "trigger.manual"), ("t", "trigger.manual"), ("a", "data.transform")],
        [("t", "out", "a"), ("t", "out", "a"), ("a", "out", "a")],
    )
    assert set(codes(d)) == {"duplicate_node_id", "duplicate_edge", "self_loop"}


@pytest.mark.parametrize(
    "payload",
    [
        {"schema_version": 2},
        {"nodes": [{"id": "bad id!", "type": "trigger.manual", "name": "x"}]},
        {"nodes": [], "unexpected": True},
    ],
)
def test_shape_rejected(payload: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        WorkflowDefinition.model_validate(payload)
