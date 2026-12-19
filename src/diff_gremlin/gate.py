"""Decide whether a GitHub event is a valid review request. No network calls."""

from dataclasses import dataclass

COMMAND = "@diff-gremlin review"
INLINE_COMMAND = "@diff-gremlin review inline"


class Skip(Exception):
    """The event is not a review request. Exit quietly."""


@dataclass(frozen=True)
class Request:
    repo: str
    number: int
    comment_id: int
    actor: str
    inline: bool = False


def parse_allowlist(raw: str) -> set[str]:
    return {name.strip().lower() for name in raw.split(",") if name.strip()}


def evaluate(event_name: str, event: dict, repo: str, allowed: set[str]) -> Request:
    """Return the request, or raise Skip with the reason."""
    if event_name != "issue_comment" or event.get("action") != "created":
        raise Skip("not a new issue comment")
    if "pull_request" not in event.get("issue", {}):
        raise Skip("comment is on an issue, not a pull request")

    comment = event.get("comment", {})
    body = comment.get("body", "").strip()
    if body not in (COMMAND, INLINE_COMMAND):
        raise Skip("comment is not the review command")

    actor = comment.get("user", {}).get("login", "")
    if actor.lower() not in allowed:
        raise Skip("commenter is not in the allowlist")

    return Request(
        repo=repo,
        number=event["issue"]["number"],
        comment_id=comment["id"],
        actor=actor,
        inline=body == INLINE_COMMAND,
    )
