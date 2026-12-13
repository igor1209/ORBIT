"""Pure unit tests: DAG scheduling, expressions, SSRF guard (no database)."""

from typing import Any

import pytest

from orbit.core import http
from orbit.execution.executors import EXECUTORS
from orbit.execution.expressions import ExpressionError, evaluate, render
from orbit.execution.graph import StepView, advance, leaf_outputs, topological_order
from orbit.execution.states import StepStatus
from orbit.workflows.definition import WorkflowDefinition
from orbit.workflows.node_configs import EXECUTABLE_TYPES, ConditionConfig

C, P, Q, R, S = (
    StepStatus.COMPLETED,
    StepStatus.PENDING,
    StepStatus.QUEUED,
    StepStatus.RUNNING,
    StepStatus.SKIPPED,
)


def _def(nodes: dict[str, str], edges: list[tuple[str, str, str]]) -> WorkflowDefinition:
    return WorkflowDefinition.model_validate(
        {
            "nodes": [{"id": i, "type": t, "name": i} for i, t in nodes.items()],
            "edges": [
                {"id": f"e{n}", "source": s, "target": d, "source_handle": h}
                for n, (s, h, d) in enumerate(edges)
            ],
        }
    )


def _views(**states: StepStatus | tuple[StepStatus, str, Any]) -> dict[str, StepView]:
    out = {}
    for nid, st in states.items():
        out[nid] = StepView(*st) if isinstance(st, tuple) else StepView(st)
    return out


def test_registry_matches_executable_types() -> None:
    assert set(EXECUTORS) | {"trigger.manual", "trigger.webhook"} == EXECUTABLE_TYPES


def test_advance_linear() -> None:
    d = _def(
        {"t": "trigger.manual", "a": "data.transform", "b": "data.transform"},
        [("t", "out", "a"), ("a", "out", "b")],
    )
    changes = advance(d, _views(t=(C, "out", {"x": 1}), a=P, b=P))
    assert changes.queued == {"a": {"x": 1}} and changes.skipped == []
    changes = advance(d, _views(t=(C, "out", {}), a=(C, "out", 2), b=P))
    assert changes.queued == {"b": 2}


def test_advance_condition_cascades_skips() -> None:
    d = _def(
        {
            "t": "trigger.manual",
            "c": "logic.condition",
            "yes": "data.transform",
            "no": "data.transform",
            "after_no": "data.transform",
        },
        [("t", "out", "c"), ("c", "true", "yes"), ("c", "false", "no"), ("no", "out", "after_no")],
    )
    changes = advance(d, _views(t=C, c=(C, "true", "in"), yes=P, no=P, after_no=P))
    assert changes.queued == {"yes": "in"}
    assert changes.skipped == ["no", "after_no"]


def _merge_def() -> WorkflowDefinition:
    return _def(
        {
            "t": "trigger.manual",
            "c": "logic.condition",
            "a": "data.transform",
            "b": "data.transform",
            "m": "logic.merge",
        },
        [
            ("t", "out", "c"),
            ("c", "true", "a"),
            ("c", "false", "b"),
            ("a", "out", "m"),
            ("b", "out", "m"),
        ],
    )


def test_advance_merge_with_dead_branch() -> None:
    d = _merge_def()
    first = advance(d, _views(t=C, c=(C, "true", 0), a=P, b=P, m=P))
    assert first.queued == {"a": 0} and first.skipped == ["b"]
    second = advance(d, _views(t=C, c=(C, "true", 0), a=(C, "out", "A"), b=S, m=P))
    assert second.queued == {"m": {"a": "A"}}


def test_advance_merge_waits_for_every_branch() -> None:
    d = _def(
        {"t": "trigger.manual", "a": "data.transform", "b": "data.transform", "m": "logic.merge"},
        [("t", "out", "a"), ("t", "out", "b"), ("a", "out", "m"), ("b", "out", "m")],
    )
    assert advance(d, _views(t=C, a=(C, "out", 1), b=R, m=P)).queued == {}
    done = advance(d, _views(t=C, a=(C, "out", 1), b=(C, "out", 2), m=P))
    assert done.queued == {"m": {"a": 1, "b": 2}}


def test_advance_error_handle_routing() -> None:
    d = _def(
        {
            "t": "trigger.manual",
            "h": "data.http_request",
            "ok": "data.transform",
            "oops": "data.transform",
        },
        [("t", "out", "h"), ("h", "out", "ok"), ("h", "error", "oops")],
    )
    changes = advance(d, _views(t=C, h=(C, "error", {"error": {}}), ok=P, oops=P))
    assert changes.queued == {"oops": {"error": {}}} and changes.skipped == ["ok"]


def test_advance_multiple_triggers() -> None:
    d = _def(
        {
            "t": "trigger.manual",
            "w": "trigger.webhook",
            "a": "data.transform",
            "z": "data.transform",
        },
        [("t", "out", "a"), ("w", "out", "z")],
    )
    changes = advance(d, _views(t=(C, "out", 1), w=S, a=P, z=P))
    assert changes.queued == {"a": 1} and changes.skipped == ["z"]


def test_leaf_outputs_and_topological_order() -> None:
    d = _merge_def()
    views = _views(
        t=(C, "out", 0), c=(C, "false", 0), a=S, b=(C, "out", "B"), m=(C, "out", {"b": "B"})
    )
    assert leaf_outputs(d, views) == {"m": {"b": "B"}}
    assert topological_order(d) == ["t", "c", "a", "b", "m"]


# ---- expressions ---------------------------------------------------------------------------

SCOPE: dict[str, Any] = {
    "input": {"name": "Ana", "items": [{"id": 7}], "n": 3, "tags": ["vip"]},
    "nodes": {"fetch": {"output": {"body": {"items": [{"id": "x1"}]}}}},
    "execution": {"id": "e1"},
    "vars": {"total": 10},
}


def test_render_refs_and_templates() -> None:
    template = {
        "id": {"$ref": "nodes.fetch.output.body.items[0].id"},
        "greeting": "Hi {{ input.name }}, you have {{ input.n }}",
        "typed": "{{ input.items }}",
        "list": [{"$ref": "vars.total"}, "plain"],
    }
    assert render(template, SCOPE) == {
        "id": "x1",
        "greeting": "Hi Ana, you have 3",
        "typed": [{"id": 7}],
        "list": [10, "plain"],
    }


@pytest.mark.parametrize(
    "path",
    ["input.__class__", "input.__dict__", "input.name.__class__", "input.items[5]", "vars.nope"],
)
def test_ref_never_reaches_python_attributes(path: str) -> None:
    with pytest.raises(ExpressionError) as exc:
        render({"$ref": path}, SCOPE)
    assert exc.value.code == "ref_not_found"


def _cond(raw: dict[str, Any]) -> bool:
    return evaluate(ConditionConfig.model_validate({"condition": raw}).condition, SCOPE)


def test_conditions() -> None:
    n = {"$ref": "input.n"}
    assert _cond({"left": n, "op": "gt", "right": 2})
    assert _cond(
        {
            "all": [
                {"left": n, "op": "lte", "right": 3},
                {"not": {"left": n, "op": "eq", "right": 4}},
            ]
        }
    )
    assert _cond(
        {
            "any": [
                {"left": {"$ref": "input.tags"}, "op": "contains", "right": "vip"},
                {"left": 1, "op": "eq", "right": 2},
            ]
        }
    )
    assert _cond({"left": "vip", "op": "in", "right": {"$ref": "input.tags"}})
    assert _cond({"left": {"$ref": "input.name"}, "op": "starts_with", "right": "A"})
    assert not _cond({"left": {"$ref": "input.missing"}, "op": "exists"})
    assert _cond({"left": {"$ref": "input.name"}, "op": "exists"})
    assert _cond({"left": [], "op": "is_empty"})


@pytest.mark.parametrize(
    "raw",
    [
        {"left": {"$ref": "input.name"}, "op": "gt", "right": 1},
        {"left": 1, "op": "eq", "right": "1"},
        {"left": 1, "op": "starts_with", "right": "1"},
        {"left": 5, "op": "contains", "right": 1},
    ],
)
def test_cross_type_comparison_is_an_error(raw: dict[str, Any]) -> None:
    with pytest.raises(ExpressionError) as exc:
        _cond(raw)
    assert exc.value.code == "type_mismatch"


# ---- SSRF guard ----------------------------------------------------------------------------


def _resolver(*addresses: str) -> http.Resolver:
    async def resolve(host: str, port: int) -> list[str]:
        return list(addresses)

    return resolve


@pytest.mark.parametrize(
    "address",
    [
        "127.0.0.1",
        "127.10.0.5",
        "10.1.2.3",
        "172.16.0.1",
        "192.168.1.1",
        "169.254.169.254",
        "::1",
        "::ffff:127.0.0.1",
        "0.0.0.0",  # noqa: S104
        "fc00::1",
        "fe80::1",
        "224.0.0.1",
        "2002:7f00:1::",
        "100.64.0.1",
    ],
)
async def test_ssrf_blocks_non_public_addresses(address: str) -> None:
    with pytest.raises(http.HttpError) as exc:
        await http.request("GET", "http://example.test/", resolver=_resolver(address))
    assert exc.value.code == "ssrf_blocked"


async def test_ssrf_blocks_if_any_resolved_address_is_private() -> None:
    with pytest.raises(http.HttpError) as exc:
        await http.request("GET", "https://x.test/", resolver=_resolver("8.8.8.8", "10.0.0.1"))
    assert exc.value.code == "ssrf_blocked"


@pytest.mark.parametrize(
    "url",
    ["file:///etc/passwd", "ftp://example.com/", "http://user:pass@example.com/", "gopher://x"],
)
async def test_ssrf_rejects_scheme_and_userinfo(url: str) -> None:
    with pytest.raises(http.HttpError) as exc:
        await http.request("GET", url, resolver=_resolver("8.8.8.8"))
    assert exc.value.code == "invalid_url"


async def test_literal_private_ip_blocked_with_system_resolver() -> None:
    for url in ("http://127.0.0.1:9/", "http://[::1]:9/", "http://169.254.169.254/latest"):
        with pytest.raises(http.HttpError) as exc:
            await http.request("GET", url)
        assert exc.value.code == "ssrf_blocked"


def test_redaction() -> None:
    redacted = http.redact_headers(
        {"Authorization": "Bearer x", "X-Api-Key": "k", "Cookie": "c", "Accept": "json"}
    )
    assert redacted == {
        "Authorization": http.REDACTED,
        "X-Api-Key": http.REDACTED,
        "Cookie": http.REDACTED,
        "Accept": "json",
    }
