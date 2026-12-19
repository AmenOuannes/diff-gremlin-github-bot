"""Minimal OpenAI Chat Completions client. Standard library only."""

import json
import urllib.error
import urllib.request

API = "https://api.openai.com/v1/chat/completions"


class ProviderError(Exception):
    """The AI provider call failed or returned an unusable answer."""


def complete(api_key: str, model: str, messages: list[dict], url: str = API) -> str:
    body = json.dumps({"model": model, "messages": messages}).encode()
    req = urllib.request.Request(
        url,
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "User-Agent": "diff-gremlin",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as err:
        # Status only. The error body can echo part of the API key.
        raise ProviderError(f"OpenAI returned HTTP {err.code}") from err
    except (urllib.error.URLError, TimeoutError) as err:
        raise ProviderError(f"OpenAI request failed: {type(err).__name__}") from err

    try:
        text = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as err:
        raise ProviderError("OpenAI response has no message content") from err
    if not text:
        raise ProviderError("OpenAI returned an empty answer")
    return text
