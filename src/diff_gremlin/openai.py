"""Minimal OpenAI Chat Completions client."""

from .llm import ProviderError, post_json

API = "https://api.openai.com/v1/chat/completions"


def complete(api_key: str, model: str, messages: list[dict], url: str = API) -> str:
    data = post_json(
        url,
        {"Authorization": f"Bearer {api_key}"},
        {"model": model, "messages": messages},
        "OpenAI",
    )
    try:
        text = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as err:
        raise ProviderError("OpenAI response has no message content") from err
    if not text:
        raise ProviderError("OpenAI returned an empty answer")
    return text
