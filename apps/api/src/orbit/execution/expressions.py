"""Evaluate references, templates and conditions (grammar in orbit.workflows.node_configs).

No eval, no getattr: paths walk only dict keys and list indexes of JSON data.
"""

import json
from typing import Any

from orbit.workflows.node_configs import (
    TEMPLATE_RE,
    AllOf,
    AnyOf,
    Compare,
    Not,
    PathSegment,
    is_ref,
    parse_path,
    template_paths,
)

Scope = dict[str, Any]


class ExpressionError(Exception):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def walk(value: Any, segments: list[PathSegment], path: str) -> Any:
    for seg in segments:
        if isinstance(value, dict) and isinstance(seg, str) and seg in value:
            value = value[seg]
            continue
        if isinstance(value, list) and isinstance(seg, int) and seg < len(value):
            value = value[seg]
            continue
        raise ExpressionError("ref_not_found", f"'{path}' does not resolve to a value")
    return value


def resolve_path(path: str, scope: Scope, *, rooted: bool = True) -> Any:
    try:
        segments = parse_path(path, rooted=rooted)
    except ValueError as exc:
        raise ExpressionError("invalid_expression", str(exc)) from exc
    return walk(scope, segments, path)


def render(template: Any, scope: Scope) -> Any:
    """Resolve every {"$ref"} and {{ }} inside a JSON value."""
    if is_ref(template):
        return resolve_path(template["$ref"], scope)
    if isinstance(template, dict):
        return {k: render(v, scope) for k, v in template.items()}
    if isinstance(template, list):
        return [render(v, scope) for v in template]
    if isinstance(template, str):
        return render_string(template, scope)
    return template


def render_string(text: str, scope: Scope) -> Any:
    paths = template_paths(text)
    if not paths:
        return text
    whole = TEMPLATE_RE.fullmatch(text.strip())
    if whole and len(paths) == 1:
        return resolve_path(paths[0], scope)  # "{{ x }}" alone keeps the value's JSON type
    return TEMPLATE_RE.sub(lambda m: to_text(resolve_path(m.group(1), scope)), text)


def to_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    return json.dumps(value, separators=(",", ":"))


# ---- Conditions -------------------------------------------------------------------------


def _kind(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int | float):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, list):
        return "array"
    return "object"


def _mismatch(op: str, left: Any, right: Any) -> ExpressionError:
    return ExpressionError(
        "type_mismatch", f"Cannot apply '{op}' to {_kind(left)} and {_kind(right)}"
    )


def evaluate(cond: AllOf | AnyOf | Not | Compare, scope: Scope) -> bool:
    match cond:
        case AllOf(all=items):
            return all(evaluate(c, scope) for c in items)
        case AnyOf(any=items):
            return any(evaluate(c, scope) for c in items)
        case Not(not_=inner):
            return not evaluate(inner, scope)
        case Compare():
            return _compare(cond, scope)
    raise ExpressionError("invalid_expression", "Unknown condition")  # pragma: no cover


def _compare(cond: Compare, scope: Scope) -> bool:  # noqa: PLR0911, PLR0912 - one branch per operator
    op = cond.op
    if op == "exists":
        try:
            return render(cond.left, scope) is not None
        except ExpressionError as exc:
            if exc.code == "ref_not_found":
                return False
            raise
    left = render(cond.left, scope)
    if op == "is_empty":
        if left is None:
            return True
        if isinstance(left, str | list | dict):
            return len(left) == 0
        raise _mismatch(op, left, None)
    right = render(cond.right, scope)
    lk, rk = _kind(left), _kind(right)
    if op in {"eq", "ne"}:
        if "null" not in {lk, rk} and lk != rk:
            raise _mismatch(op, left, right)
        return bool(left == right) == (op == "eq")
    if op in {"gt", "gte", "lt", "lte"}:
        if lk != rk or lk not in {"number", "string"}:
            raise _mismatch(op, left, right)
        return bool(
            {
                "gt": left > right,
                "gte": left >= right,
                "lt": left < right,
                "lte": left <= right,
            }[op]
        )
    if op in {"contains", "in"}:
        container, item = (left, right) if op == "contains" else (right, left)
        return _contains(op, container, item)
    if op in {"starts_with", "ends_with"}:
        if lk != "string" or rk != "string":
            raise _mismatch(op, left, right)
        return bool(left.startswith(right) if op == "starts_with" else left.endswith(right))
    raise ExpressionError("invalid_expression", f"Unknown operator '{op}'")  # pragma: no cover


def _contains(op: str, container: Any, item: Any) -> bool:
    if isinstance(container, str):
        if not isinstance(item, str):
            raise _mismatch(op, container, item)
        return item in container
    if isinstance(container, list):
        return item in container
    if isinstance(container, dict):
        if not isinstance(item, str):
            raise _mismatch(op, container, item)
        return item in container
    raise _mismatch(op, container, item)
