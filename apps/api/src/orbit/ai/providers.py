"""Model providers behind one small interface. Messages use the Anthropic content-block shape.

Adding a provider means implementing `complete` and registering it in PROVIDERS and MODELS;
the agent runtime does not change.
"""

from dataclasses import dataclass, field
from typing import Any, Protocol

import anthropic


@dataclass(frozen=True, slots=True)
class ModelInfo:
    id: str
    label: str
    tools: bool
    max_output_tokens: int
    # USD per million tokens, list price; used only for labelled estimates.
    input_price: float
    output_price: float


@dataclass(slots=True)
class ToolCall:
    id: str
    name: str
    input: dict[str, Any]


@dataclass(slots=True)
class Completion:
    stop_reason: str
    text: str
    tool_calls: list[ToolCall]
    # Appended verbatim as the assistant turn (thinking blocks must go back unchanged).
    assistant_content: list[Any]
    input_tokens: int | None = None
    output_tokens: int | None = None
    model: str = ""


@dataclass(slots=True)
class ProviderError(Exception):
    code: str
    message: str
    retryable: bool = False
    details: dict[str, Any] = field(default_factory=dict)


class Provider(Protocol):
    async def complete(
        self,
        *,
        api_key: str,
        model: str,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        max_tokens: int,
    ) -> Completion: ...


# Models with server-side refusal fallback (`fallbacks: "default"`).
_FALLBACK_MODELS = frozenset({"claude-opus-5-5", "claude-sonnet-5-5"})


class AnthropicProvider:
    async def complete(
        self,
        *,
        api_key: str,
        model: str,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        max_tokens: int,
    ) -> Completion:
        extra: dict[str, Any] = {}
        if model in _FALLBACK_MODELS:
            extra = {"betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}
        if tools:
            extra["tools"] = tools
        client = anthropic.AsyncAnthropic(api_key=api_key, max_retries=2, timeout=120.0)
        try:
            response = await client.beta.messages.create(
                model=model,
                max_tokens=max_tokens,
                system=system,
                messages=messages,  # type: ignore[arg-type]
                **extra,
            )
        except anthropic.AuthenticationError as exc:
            raise ProviderError("provider_auth_failed", "The API key was rejected") from exc
        except anthropic.PermissionDeniedError as exc:
            raise ProviderError("provider_forbidden", "The API key lacks permission") from exc
        except anthropic.NotFoundError as exc:
            raise ProviderError("model_not_found", f"Model '{model}' is not available") from exc
        except anthropic.RateLimitError as exc:
            raise ProviderError("provider_rate_limited", "Rate limited", retryable=True) from exc
        except anthropic.BadRequestError as exc:
            raise ProviderError("provider_bad_request", exc.message[:500]) from exc
        except anthropic.APIStatusError as exc:
            raise ProviderError(
                "provider_error", f"Provider returned {exc.status_code}", retryable=True
            ) from exc
        except anthropic.APIConnectionError as exc:
            raise ProviderError(
                "provider_unreachable", "Could not reach the provider", True
            ) from exc
        finally:
            await client.close()

        content = [b.model_dump(mode="json", exclude_none=True) for b in response.content]
        return Completion(
            stop_reason=response.stop_reason or "",
            text="".join(b["text"] for b in content if b.get("type") == "text"),
            tool_calls=[
                ToolCall(b["id"], b["name"], b.get("input") or {})
                for b in content
                if b.get("type") == "tool_use"
            ],
            assistant_content=content,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            model=response.model,
        )


PROVIDERS: dict[str, Provider] = {"anthropic": AnthropicProvider()}

MODELS: dict[str, tuple[ModelInfo, ...]] = {
    "anthropic": (
        ModelInfo("claude-opus-5-5", "Claude Opus 5.5", True, 128_000, 4.0, 20.0),
        ModelInfo("claude-sonnet-5-5", "Claude Sonnet 5.5", True, 128_000, 2.0, 10.0),
        ModelInfo("claude-haiku-5-5", "Claude Haiku 5.5", True, 128_000, 0.10, 0.50),
    ),
}
