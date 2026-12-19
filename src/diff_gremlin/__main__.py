import json
import os
import sys
import time
import urllib.error

from .gate import Request, Skip, evaluate, parse_allowlist
from .github import DiffTooLarge, GitHub
from .openai import ProviderError, complete
from .review import build_messages, marker, render, render_too_large

DEFAULT_MAX_DIFF_BYTES = 100_000
DEFAULT_MODEL = "gpt-6-luna"


def review_diff(diff: str, api_key: str, model: str) -> str:
    """Return the comment body for a diff."""
    answer = complete(api_key, model, build_messages(diff))
    return render(answer, model)


def post_once(gh: GitHub, req: Request, body: str) -> None:
    """Post with a marker. After a network error, post again only if it never landed."""
    tag = marker(req.comment_id)
    body = f"{body}\n{tag}"
    try:
        gh.post_comment(req.repo, req.number, body)
    except (urllib.error.URLError, TimeoutError):
        if gh.has_comment_with(req.repo, req.number, tag):
            return
        gh.post_comment(req.repo, req.number, body)


def run(env: dict[str, str]) -> int:
    with open(env["GITHUB_EVENT_PATH"], encoding="utf-8") as f:
        event = json.load(f)

    try:
        req: Request = evaluate(
            env["GITHUB_EVENT_NAME"],
            event,
            env["GITHUB_REPOSITORY"],
            parse_allowlist(env.get("ALLOWED_USERS", "")),
        )
    except Skip as reason:
        print(f"Skipped: {reason}")
        return 0

    gh = GitHub(env["GH_TOKEN"])
    if not gh.has_write_access(req.repo, req.actor):
        print("Skipped: commenter no longer has write access")
        return 0

    # Same event retried: a review for this command comment already exists. Spend nothing.
    if gh.has_comment_with(req.repo, req.number, marker(req.comment_id)):
        print("Skipped: this command already has a review")
        return 0

    max_bytes = int(env.get("MAX_DIFF_BYTES") or DEFAULT_MAX_DIFF_BYTES)
    try:
        diff = gh.fetch_diff(req.repo, req.number, max_bytes)
    except DiffTooLarge as err:
        print(f"Diff too large: {err}")
        post_once(gh, req, render_too_large(max_bytes))
        return 0

    if not diff.strip():
        print("Skipped: diff is empty")
        return 0

    # Never print the diff. A provider failure fails the job and posts nothing.
    model = env.get("OPENAI_MODEL") or DEFAULT_MODEL
    start = time.monotonic()
    try:
        body = review_diff(diff, env["OPENAI_API_KEY"], model)
    except ProviderError as err:
        print(f"Review failed: {err}", file=sys.stderr)
        return 1

    post_once(gh, req, body)
    # Metadata only. Never log the diff or the review text.
    print(
        f"Posted review on PR #{req.number}: model={model} diff_bytes={len(diff.encode())} "
        f"review_chars={len(body)} seconds={time.monotonic() - start:.1f}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(run(dict(os.environ)))
