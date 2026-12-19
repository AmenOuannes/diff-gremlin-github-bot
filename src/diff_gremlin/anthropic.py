"""Minimal Anthropic Messages API client."""

from .llm import ProviderError, post_json

API = "https://api.anthropic.com/v1/messages"
VERSION = "2026-10-21"
MAX_TOKENS = 16_000  # thinking and the answer share this budget


def build_payload(model: str, messages: list[dict]) -> dict:
    """Anthropic takes the system prompt as its own field, not as a message."""
    system = "\n\n".join(m["content"] for m in messages if m["role"] == "system")
    payload = {
        "model": model,
        "max_tokens": MAX_TOKENS,
        "messages": [m for m in messages if m["role"] != "system"],
        "output_config": {"effort": "medium"},
    }
    if system:
        payload["system"] = system
    return payload


def extract_text(data: dict) -> str:
    """Join the text blocks. The answer can start with thinking blocks, so never read block 0."""
    blocks = data.get("content") if isinstance(data, dict) else None
    if not isinstance(blocks, list):
        raise ProviderError("Anthropic response has no content")
    text = "".join(
        b["text"]
        for b in blocks
        if isinstance(b, dict) and b.get("type") == "text" and b.get("text")
    )
    if not text.strip():
        raise ProviderError(f"Anthropic returned no text (stop_reason={data.get('stop_reason')})")
    return text


def complete(api_key: str, model: str, messages: list[dict], url: str = API) -> str:
    headers = {"x-api-key": api_key, "anthropic-version": VERSION}
    return extract_text(post_json(url, headers, build_payload(model, messages), "Anthropic"))
