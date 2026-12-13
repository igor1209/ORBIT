"""Starter templates: real, publishable definitions built only from executable nodes.

Using a template creates an independent draft copy in the organization (it counts against
the workflow quota). Nothing links the copy back to the template afterwards.
"""

from typing import Any


def _n(nid: str, type_: str, name: str, config: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"id": nid, "type": type_, "name": name, "config": config or {}}


def _e(source: str, target: str, handle: str = "out") -> dict[str, Any]:
    return {
        "id": f"{source}-{handle}-{target}",
        "source": source,
        "target": target,
        "source_handle": handle,
    }


TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "webhook-intake",
        "name": "Webhook intake with validation",
        "category": "Business Operations",
        "description": "Receive JSON on a private URL, reject payloads missing required "
        "fields, and keep valid ones in a collection keyed by their id.",
        "requirements": ["Create the webhook URL on the workflow page after publishing"],
        "definition": {
            "nodes": [
                _n("hook", "trigger.webhook", "Receive", {"respond": "when_finished"}),
                _n(
                    "check",
                    "data.validate",
                    "Validate",
                    {
                        "rules": [
                            {"path": "id", "type": "string"},
                            {"path": "email", "type": "string"},
                        ]
                    },
                ),
                _n(
                    "save",
                    "data.store",
                    "Save",
                    {
                        "collection": "intake",
                        "key": "{{ nodes.hook.output.id }}",
                        "data": {"$ref": "nodes.hook.output"},
                    },
                ),
            ],
            "edges": [_e("hook", "check"), _e("check", "save", "valid")],
        },
    },
    {
        "id": "approval-gate",
        "name": "Human approval before recording",
        "category": "Finance",
        "description": "Ask a person to approve a request; approved requests are recorded, "
        "rejected ones are recorded separately with the reviewer's comment.",
        "requirements": ["Someone with the operator role decides in Approvals"],
        "definition": {
            "nodes": [
                _n("start", "trigger.manual", "Start"),
                _n(
                    "ask",
                    "human.approval",
                    "Approve request",
                    {
                        "title": "Approve {{ input.amount }} for {{ input.reference }}?",
                        "details": {"$ref": "input"},
                    },
                ),
                _n(
                    "ok",
                    "data.store",
                    "Record approved",
                    {
                        "collection": "approved",
                        "key": "{{ nodes.start.output.reference }}",
                        "data": {"$ref": "nodes.ask.output"},
                    },
                ),
                _n(
                    "no",
                    "data.store",
                    "Record rejected",
                    {
                        "collection": "rejected",
                        "key": "{{ nodes.start.output.reference }}",
                        "data": {"$ref": "nodes.ask.output"},
                    },
                ),
            ],
            "edges": [_e("start", "ask"), _e("ask", "ok", "approved"), _e("ask", "no", "rejected")],
        },
    },
    {
        "id": "fetch-and-keep",
        "name": "Fetch an API and keep the result",
        "category": "Data Processing",
        "description": "Call an HTTP endpoint with retries, then store the response body. "
        "Failures follow the error path and are recorded too.",
        "requirements": ["A public HTTPS endpoint (private addresses are blocked)"],
        "definition": {
            "nodes": [
                _n("start", "trigger.manual", "Start"),
                _n(
                    "call",
                    "data.http_request",
                    "Call API",
                    {
                        "url": "{{ input.url }}",
                        "retry": {"max_attempts": 3},
                    },
                ),
                _n(
                    "save",
                    "data.store",
                    "Keep response",
                    {
                        "collection": "responses",
                        "key": "{{ execution.id }}",
                        "data": {"$ref": "nodes.call.output.body"},
                    },
                ),
                _n(
                    "fail",
                    "data.store",
                    "Keep failure",
                    {
                        "collection": "failures",
                        "key": "{{ execution.id }}",
                        "data": {"$ref": "input"},
                    },
                ),
            ],
            "edges": [_e("start", "call"), _e("call", "save"), _e("call", "fail", "error")],
        },
    },
    {
        "id": "ai-triage",
        "name": "AI triage with human sign-off",
        "category": "AI Automation",
        "description": "An agent reviews a request and proposes an answer; a person approves "
        "it before it is recorded.",
        "requirements": [
            "An agent named 'triage' (Agents page)",
            "An Anthropic credential on that agent",
        ],
        "definition": {
            "nodes": [
                _n("start", "trigger.manual", "Start"),
                _n(
                    "triage",
                    "ai.agent",
                    "Triage",
                    {
                        "agent": "triage",
                        "task": "Review this request and propose a reply: {{ input.request }}",
                    },
                ),
                _n(
                    "ask",
                    "human.approval",
                    "Approve reply",
                    {
                        "title": "{{ nodes.triage.output.answer }}",
                    },
                ),
                _n(
                    "save",
                    "data.store",
                    "Record reply",
                    {
                        "collection": "replies",
                        "key": "{{ execution.id }}",
                        "data": {"$ref": "nodes.triage.output"},
                    },
                ),
            ],
            "edges": [_e("start", "triage"), _e("triage", "ask"), _e("ask", "save", "approved")],
        },
    },
]

BY_ID = {t["id"]: t for t in TEMPLATES}
