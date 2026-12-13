"""Rule-based failure diagnosis: what an error code means and what to do next.

Deterministic on purpose: it reads the error the engine recorded and never calls a model,
so it costs nothing and cannot invent a cause. Unknown codes get no diagnosis.
"""

from typing import Any

# code -> (likely cause, next action)
RULES: dict[str, tuple[str, str]] = {
    "ref_not_found": (
        "An expression points at data that does not exist in this run.",
        "Workflow input is nodes.<trigger>.output.*; 'input' is the previous node's output. "
        "Open the failed step's input to see what was available.",
    ),
    "invalid_expression": ("An expression could not be parsed.", "Fix the {{ }} syntax."),
    "http_status": (
        "The remote service answered with an error status.",
        "Check the step output for the status and body; set fail_on_status off to route "
        "on status instead of failing.",
    ),
    "connection_error": (
        "The remote service could not be reached.",
        "Check the URL and that the service is up; add retries for transient outages.",
    ),
    "ssrf_blocked": (
        "The URL resolves to a private or reserved address, which ORBIT never calls.",
        "Use a public HTTPS endpoint.",
    ),
    "invalid_url": ("The request URL is not a valid http(s) URL.", "Fix the URL template."),
    "too_many_redirects": ("The service redirected too many times.", "Call the final URL."),
    "response_too_large": ("The response exceeded the size limit.", "Request less data."),
    "request_too_large": ("The request body exceeded the size limit.", "Send less data."),
    "record_too_large": ("The record exceeded the data store size limit.", "Store less."),
    "record_not_found": (
        "The data store has no record under that key.",
        "Check the collection and key, or route the error output.",
    ),
    "execution_timeout": (
        "The run passed its deadline.",
        "Look for slow steps or long delays; raise node timeouts only if they are expected.",
    ),
    "worker_lost": (
        "The worker running the step stopped responding several times.",
        "Check the Operations page for workers and restart them; the step was not run twice.",
    ),
    "missing_credential": (
        "The agent has no usable credential.",
        "Add a provider credential on the Agents page and attach it to the agent.",
    ),
    "invalid_key": ("The provider rejected the API key.", "Replace the credential."),
    "provider_rate_limited": (
        "The model provider is rate limiting this key.",
        "Retry later or raise the provider limit.",
    ),
    "provider_error": ("The model provider returned an error.", "Retry; check provider status."),
    "provider_unavailable": ("The agent's provider is not available.", "Pick another model."),
    "ai_unavailable": (
        "AI features are off on this server (no ORBIT_SECRET_KEY).",
        "Ask the operator to configure the credential vault.",
    ),
    "ai_budget_exhausted": (
        "The agent used all model calls allowed for this step.",
        "Raise max_model_calls on the node or narrow the task.",
    ),
    "agent_iteration_limit": (
        "The agent reached its iteration limit without an answer.",
        "Raise max_iterations or give clearer instructions.",
    ),
    "ai_quota_exceeded": (
        "The organization used its monthly AI tokens.",
        "Wait for the next month or move to a larger plan.",
    ),
    "agent_not_found": ("No agent with that name exists.", "Create it or fix the node."),
    "agent_paused": ("The agent is paused.", "Resume it on the Agents page."),
    "model_refusal": ("The model declined the task.", "Review the task and instructions."),
    "delegation_depth": ("Agents delegated too deeply.", "Flatten the delegation chain."),
    "data_store_unavailable": ("The data store could not be reached.", "Retry the run."),
    "not_executable": ("The node type cannot run yet.", "Replace it with an executable node."),
    "invalid_config": ("A node's configuration is invalid.", "Open the node and fix it."),
}


def diagnose(error: dict[str, Any] | None) -> dict[str, str] | None:
    if not error or error.get("code") not in RULES:
        return None
    cause, action = RULES[error["code"]]
    return {"cause": cause, "action": action}
