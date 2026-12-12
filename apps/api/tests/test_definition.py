from typing import Any

import pytest
from pydantic import ValidationError

from orbit.workflows.definition import WorkflowDefinition, validate_definition

# Minimal valid config per type, so structural tests are not polluted by `invalid_config`.
CONFIGS: dict[str, dict[str, Any]] = {
    "logic.condition": {"condition": {"left": 1, "op": "eq", "right": 1}},
    "logic.delay": {"seconds": 1},
    "data.validate": {"rules": [{"path": "id"}]},
    "data.set_variable": {"name": "x", "value": 1},
    "data.transform": {"output": {"$ref": "input"}},
    "data.http_request": {"url": "https://example.com"},
}


def _def(nodes: list[tuple[str, str]], edges: list[tuple[str, str, str]]) -> WorkflowDefinition:
    return WorkflowDefinition.model_validate(
        {
            "nodes": [
                {"id": i, "type": t, "name": i, "config": CONFIGS.get(t, {})} for i, t in nodes
            ],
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


def test_invalid_config_reported_with_path() -> None:
    d = WorkflowDefinition.model_validate(
        {
            "nodes": [
                {"id": "t", "type": "trigger.manual", "name": "t"},
                {
                    "id": "h",
                    "type": "data.http_request",
                    "name": "h",
                    "config": {"url": "https://x", "timeout_s": 99, "headers": {"Host": "x"}},
                },
            ],
            "edges": [{"id": "e", "source": "t", "target": "h"}],
        }
    )
    issues = validate_definition(d)
    assert {(i.code, i.node_id, i.path) for i in issues} == {
        ("invalid_config", "h", "timeout_s"),
        ("invalid_config", "h", "headers"),
    }


@pytest.mark.parametrize(
    "config",
    [
        {"condition": {"left": 1, "op": "eq"}},  # binary operator without right
        {"condition": {"left": 1, "op": "matches", "right": "x"}},  # no regex operator
        {"condition": {"left": {"$ref": "os.environ"}, "op": "exists"}},  # unknown root
        {"condition": {"left": {"$ref": "input", "x": 1}, "op": "exists"}},  # malformed ref
        {"condition": {"not": {"not": {"not": {"not": {"not": {"left": 1, "op": "exists"}}}}}}},
    ],
)
def test_condition_config_rejected(config: dict[str, Any]) -> None:
    d = _def([("t", "trigger.manual"), ("c", "logic.condition")], [("t", "out", "c")])
    d.nodes[1].config = config
    assert codes(d) == ["invalid_config"]
