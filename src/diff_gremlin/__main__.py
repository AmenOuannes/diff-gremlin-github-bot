import json
import os
import sys

from .gate import Request, Skip, evaluate, parse_allowlist
from .github import DiffTooLarge, GitHub

DEFAULT_MAX_DIFF_BYTES = 100_000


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

    max_bytes = int(env.get("MAX_DIFF_BYTES") or DEFAULT_MAX_DIFF_BYTES)
    try:
        diff = gh.fetch_diff(req.repo, req.number, max_bytes)
    except DiffTooLarge as err:
        print(f"Diff too large: {err}")  # step 5 posts the skip notice
        return 0

    # Never print the diff. Step 5 sends it to the AI provider.
    print(f"Ready: PR #{req.number}, diff is {len(diff.encode())} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(run(dict(os.environ)))
