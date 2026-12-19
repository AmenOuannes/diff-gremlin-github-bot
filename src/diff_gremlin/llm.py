"""Shared pieces for AI providers. Standard library only."""

import json
import urllib.error
import urllib.request


class ProviderError(Exception):
    """The AI provider call failed or returned an unusable answer."""


def post_json(url: str, headers: dict[str, str], payload: dict, label: str) -> dict:
    """POST JSON and return the JSON answer. Errors name the status only, never the body:
    an error body can echo part of the API key."""
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={**headers, "Content-Type": "application/json", "User-Agent": "diff-gremlin"},
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as err:
        raise ProviderError(f"{label} returned HTTP {err.code}") from err
    except (urllib.error.URLError, TimeoutError) as err:
        raise ProviderError(f"{label} request failed: {type(err).__name__}") from err
    except ValueError as err:
        raise ProviderError(f"{label} returned invalid JSON") from err
