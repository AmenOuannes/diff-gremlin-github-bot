import json
import os
import sys
import time
import urllib.error

from gate import Request, Skip, TagRelease, evaluate, evaluate_tag, parse_allowlist, parse_version
from github import DiffTooLarge, GitHub
from llm import ProviderError
from providers import Provider, choose
from release import build_messages as release_messages
from release import format_commits, previous_tag, render_notes
from review import InlineComment, build_messages, marker, render, render_too_large, split_inline

DEFAULT_MAX_DIFF_BYTES = 100_000


def review_diff(
    diff: str, provider: Provider, inline: bool = False
) -> tuple[str, InlineComment | None]:
    """Return the summary body and, in inline mode, one verified inline comment."""
    answer = provider.complete(build_messages(diff, inline))
    markdown, comment = split_inline(answer, diff)
    return render(markdown, provider.model, provider.label), comment if inline else None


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


def post_review_once(gh: GitHub, req: Request, body: str, sha: str, inline: InlineComment) -> None:
    """Post the summary and inline comment as one review. If GitHub rejects the line, post the
    summary alone. After a network error, post again only if the review never landed."""
    tag = marker(req.comment_id)
    try:
        gh.post_review(req.repo, req.number, f"{body}\n{tag}", sha, inline)
    except urllib.error.HTTPError as err:
        if err.code != 422:
            raise
        post_once(gh, req, body)  # a 422 creates nothing, so there is no duplicate
    except (urllib.error.URLError, TimeoutError):
        if gh.has_review_with(req.repo, req.number, tag):
            return
        gh.post_review(req.repo, req.number, f"{body}\n{tag}", sha, inline)


def post_release_once(
    gh: GitHub, rel: TagRelease, body: str, draft: bool, prerelease: bool
) -> None:
    """Create the release once. A race or a timeout must not create a second one."""
    try:
        gh.create_release(rel.repo, rel.tag, body, draft, prerelease)
    except urllib.error.HTTPError as err:
        # 422 "already_exists": another run won the race. Anything else is a real failure.
        if err.code == 422 and gh.release_exists(rel.repo, rel.tag):
            return
        raise
    except (urllib.error.URLError, TimeoutError):
        if gh.release_exists(rel.repo, rel.tag):
            return
        gh.create_release(rel.repo, rel.tag, body, draft, prerelease)


def run_release(env: dict[str, str], event: dict) -> int:
    """A version tag was pushed: draft release notes from the commits since the last release."""
    try:
        rel = evaluate_tag(env["GITHUB_EVENT_NAME"], event, env["GITHUB_REPOSITORY"])
    except Skip as reason:
        print(f"Skipped: {reason}")
        return 0

    gh = GitHub(env["GH_TOKEN"])
    # Never overwrite a release that exists, whether a person or an earlier run made it.
    if gh.release_exists(rel.repo, rel.tag):
        print("Skipped: this tag already has a release")
        return 0

    previous = previous_tag(rel.tag, gh.list_tag_names(rel.repo))
    commits, total = gh.commits_between(rel.repo, previous, rel.tag)
    if not commits:
        print("Skipped: no commits since the previous release")
        return 0
    text, omitted = format_commits(commits, total)

    start = time.monotonic()
    try:
        provider = choose(env)
        answer = provider.complete(release_messages(rel.tag, previous, text, omitted))
    except ProviderError as err:
        print(f"Release notes failed: {err}", file=sys.stderr)
        return 1

    body = render_notes(
        answer,
        repo=rel.repo,
        tag=rel.tag,
        previous=previous,
        model=provider.model,
        provider=provider.label,
        server=env.get("GITHUB_SERVER_URL") or "https://github.com",
    )
    draft = (env.get("RELEASE_DRAFT") or "").strip().lower() == "true"
    prerelease = not parse_version(rel.tag)[3]
    post_release_once(gh, rel, body, draft, prerelease)
    # Metadata only. Never log commit messages or the notes.
    print(
        f"Created release {rel.tag}: provider={provider.label} model={provider.model} "
        f"commits={len(commits)} draft={draft} prerelease={prerelease} "
        f"seconds={time.monotonic() - start:.1f}"
    )
    return 0


def run(env: dict[str, str]) -> int:
    with open(env["GITHUB_EVENT_PATH"], encoding="utf-8") as f:
        event = json.load(f)

    if env.get("GITHUB_EVENT_NAME") == "push":
        return run_release(env, event)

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
    tag = marker(req.comment_id)
    if gh.has_comment_with(req.repo, req.number, tag) or gh.has_review_with(
        req.repo, req.number, tag
    ):
        print("Skipped: this command already has a review")
        return 0

    # Inline mode: note the head commit before reading the diff, so line numbers match it.
    sha = gh.head_sha(req.repo, req.number) if req.inline else ""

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
    start = time.monotonic()
    try:
        provider = choose(env)
        body, inline = review_diff(diff, provider, req.inline)
    except ProviderError as err:
        print(f"Review failed: {err}", file=sys.stderr)
        return 1

    # A push during the review makes the line numbers stale. Then post the summary only.
    if inline and gh.head_sha(req.repo, req.number) == sha:
        post_review_once(gh, req, body, sha, inline)
    else:
        post_once(gh, req, body)
    # Metadata only. Never log the diff or the review text.
    print(
        f"Posted review on PR #{req.number}: provider={provider.label} model={provider.model} "
        f"diff_bytes={len(diff.encode())} "
        f"review_chars={len(body)} inline={bool(inline)} seconds={time.monotonic() - start:.1f}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(run(dict(os.environ)))
