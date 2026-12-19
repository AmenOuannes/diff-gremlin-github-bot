"""Pick the AI provider that has a key."""

from collections.abc import Callable
from dataclasses import dataclass

from . import anthropic, openai
from .llm import ProviderError

DEFAULT_MODELS = {"anthropic": "claude-sonnet-5-5", "openai": "gpt-6-luna"}
LABELS = {"anthropic": "Anthropic", "openai": "OpenAI"}


@dataclass(frozen=True)
class Provider:
    label: str  # shown in the comment footer
    model: str
    complete: Callable[[list[dict]], str]


def choose(env: dict[str, str]) -> Provider:
    """Use the provider named in AI_PROVIDER. In "auto" mode, use the one that has a key.
    If both have keys, auto picks Anthropic. Never prints or stores a key."""
    keys = {
        "anthropic": (env.get("ANTHROPIC_API_KEY") or "").strip(),
        "openai": (env.get("OPENAI_API_KEY") or "").strip(),
    }
    wanted = (env.get("AI_PROVIDER") or "auto").strip().lower()
    if wanted == "auto":
        wanted = next((name for name in ("anthropic", "openai") if keys[name]), "")
        if not wanted:
            raise ProviderError("no AI key: set anthropic-api-key or openai-api-key")
    elif wanted not in keys:
        raise ProviderError(f"unknown provider '{wanted}': use auto, anthropic, or openai")
    if not keys[wanted]:
        raise ProviderError(f"provider '{wanted}' is selected but its API key is empty")

    model = (env.get("AI_MODEL") or "").strip() or DEFAULT_MODELS[wanted]
    client = anthropic if wanted == "anthropic" else openai
    key = keys[wanted]
    return Provider(LABELS[wanted], model, lambda messages: client.complete(key, model, messages))
