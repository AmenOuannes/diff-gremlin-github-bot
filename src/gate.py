"""Decide whether a GitHub event is a valid review request. No network calls."""

import re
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


# --- Tag events: a pushed version tag asks for release notes ---

_VERSION = re.compile(r"v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?")
MAX_TAG_CHARS = 64


@dataclass(frozen=True)
class TagRelease:
    repo: str
    tag: str


def parse_version(tag: str) -> tuple | None:
    """Sortable key for tags like v1.2.3 or v1.2.3-rc.1. None for anything else.
    A stable release sorts above its own pre-releases."""
    m = _VERSION.fullmatch(tag) if len(tag) <= MAX_TAG_CHARS else None
    if not m:
        return None
    pre = m[4]
    parts = (
        tuple((0, int(p), "") if p.isdigit() else (1, 0, p) for p in pre.split(".")) if pre else ()
    )
    return (int(m[1]), int(m[2]), int(m[3]), pre is None, parts)


def evaluate_tag(event_name: str, event: dict, repo: str) -> TagRelease:
    """Return the tag to document, or raise Skip with the reason.

    Pushing a tag needs write access, so no allowlist applies. The tag name must be a plain
    version, so it is safe to place in API paths."""
    if event_name != "push":
        raise Skip("not a push event")
    ref = event.get("ref", "")
    if not ref.startswith("refs/tags/"):
        raise Skip("push is not a tag")
    if event.get("deleted"):
        raise Skip("tag was deleted")
    tag = ref.removeprefix("refs/tags/")
    if parse_version(tag) is None:
        raise Skip("tag is not a version like v1.2.3")
    return TagRelease(repo=repo, tag=tag)
