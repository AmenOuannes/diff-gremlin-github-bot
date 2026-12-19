"""Small GitHub REST client. Standard library only."""

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import BinaryIO

API = "https://api.github.com"
WRITE_ROLES = {"admin", "maintain", "write"}
MAX_TAG_PAGES = 5  # 500 tags
MAX_COMPARE_PAGES = 3  # 300 commits
MAX_COMMENT_PAGES = 50  # 5,000 comments. Stops a runaway loop.


class DiffTooLarge(Exception):
    """The pull request diff is over the size limit."""


def read_bounded(stream: BinaryIO, max_bytes: int) -> bytes:
    """Read at most max_bytes. Raise DiffTooLarge if there is more."""
    data = stream.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise DiffTooLarge(f"diff is larger than {max_bytes} bytes")
    return data


class GitHub:
    def __init__(self, token: str, api: str = API):
        self._token = token
        self._api = api

    def _open(self, path: str, accept: str):
        req = urllib.request.Request(
            f"{self._api}{path}",
            headers={
                "Authorization": f"Bearer {self._token}",
                "Accept": accept,
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "diff-gremlin",
            },
        )
        return urllib.request.urlopen(req, timeout=30)

    def has_write_access(self, repo: str, user: str) -> bool:
        """True if the user still has write access. Any API error means no."""
        try:
            with self._open(
                f"/repos/{repo}/collaborators/{user}/permission", "application/vnd.github+json"
            ) as resp:
                data = json.load(resp)
        except urllib.error.HTTPError:
            return False
        return data.get("permission") in WRITE_ROLES or data.get("role_name") in WRITE_ROLES

    def _marker_in(self, path: str, marker: str) -> bool:
        """True if a bot item on any page of a list endpoint contains the marker."""
        for page in range(1, MAX_COMMENT_PAGES + 1):
            with self._open(
                f"{path}?per_page=100&page={page}", "application/vnd.github+json"
            ) as resp:
                items = json.load(resp)
            # Only bots count. A user cannot fake a review by pasting the marker.
            if any(
                i.get("user", {}).get("type") == "Bot" and marker in (i.get("body") or "")
                for i in items
            ):
                return True
            if len(items) < 100:
                return False
        return False

    def has_comment_with(self, repo: str, number: int, marker: str) -> bool:
        """True if a bot comment on the pull request contains the marker. Checks every page."""
        return self._marker_in(f"/repos/{repo}/issues/{number}/comments", marker)

    def has_review_with(self, repo: str, number: int, marker: str) -> bool:
        """True if a bot review on the pull request contains the marker. Checks every page."""
        return self._marker_in(f"/repos/{repo}/pulls/{number}/reviews", marker)

    def head_sha(self, repo: str, number: int) -> str:
        with self._open(f"/repos/{repo}/pulls/{number}", "application/vnd.github+json") as resp:
            return json.load(resp)["head"]["sha"]

    def post_review(self, repo: str, number: int, body: str, commit_id: str, inline) -> None:
        """One review: the summary plus one inline comment on an added line."""
        payload = {
            "commit_id": commit_id,
            "event": "COMMENT",
            "body": body,
            "comments": [
                {"path": inline.file, "line": inline.line, "side": "RIGHT", "body": inline.body}
            ],
        }
        self._post(f"/repos/{repo}/pulls/{number}/reviews", payload)

    def _post(self, path: str, payload: dict) -> None:
        req = urllib.request.Request(
            f"{self._api}{path}",
            data=json.dumps(payload).encode(),
            method="POST",
            headers={
                "Authorization": f"Bearer {self._token}",
                "Accept": "application/vnd.github+json",
                "Content-Type": "application/json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "diff-gremlin",
            },
        )
        urllib.request.urlopen(req, timeout=30).close()

    def post_comment(self, repo: str, number: int, body: str) -> None:
        self._post(f"/repos/{repo}/issues/{number}/comments", {"body": body})

    def fetch_diff(self, repo: str, number: int, max_bytes: int) -> str:
        """Return the pull request diff. Raise DiffTooLarge over the limit."""
        try:
            with self._open(f"/repos/{repo}/pulls/{number}", "application/vnd.github.diff") as resp:
                length = resp.headers.get("Content-Length")
                if length and int(length) > max_bytes:
                    raise DiffTooLarge(f"diff is {length} bytes, limit is {max_bytes}")
                return read_bounded(resp, max_bytes).decode("utf-8", errors="replace")
        except urllib.error.HTTPError as err:
            if err.code == 406:  # GitHub refuses to render very large diffs
                raise DiffTooLarge("GitHub cannot render this diff") from err
            raise

    # --- Release notes ---

    def list_tag_names(self, repo: str) -> list[str]:
        names: list[str] = []
        for page in range(1, MAX_TAG_PAGES + 1):
            with self._open(
                f"/repos/{repo}/tags?per_page=100&page={page}", "application/vnd.github+json"
            ) as resp:
                tags = json.load(resp)
            names += [t["name"] for t in tags]
            if len(tags) < 100:
                break
        return names

    def commits_between(self, repo: str, base: str | None, head: str) -> tuple[list[dict], int]:
        """Commits after `base` up to `head`, oldest first, and the real total.
        With no base (first release) this is the latest 100 commits of `head`."""
        head = urllib.parse.quote(head, safe="")
        if base is None:
            with self._open(
                f"/repos/{repo}/commits?sha={head}&per_page=100", "application/vnd.github+json"
            ) as resp:
                commits = json.load(resp)
            return commits[::-1], len(commits)
        base = urllib.parse.quote(base, safe="")
        commits, total = [], 0
        for page in range(1, MAX_COMPARE_PAGES + 1):
            with self._open(
                f"/repos/{repo}/compare/{base}...{head}?per_page=100&page={page}",
                "application/vnd.github+json",
            ) as resp:
                data = json.load(resp)
            total = data.get("total_commits", 0)
            commits += data.get("commits", [])
            if len(data.get("commits", [])) < 100:
                break
        return commits, max(total, len(commits))

    def release_exists(self, repo: str, tag: str) -> bool:
        try:
            with self._open(
                f"/repos/{repo}/releases/tags/{urllib.parse.quote(tag, safe='')}",
                "application/vnd.github+json",
            ):
                return True
        except urllib.error.HTTPError as err:
            if err.code == 404:
                return False
            raise

    def create_release(
        self, repo: str, tag: str, body: str, draft: bool = False, prerelease: bool = False
    ) -> None:
        self._post(
            f"/repos/{repo}/releases",
            {
                "tag_name": tag,
                "name": tag,
                "body": body,
                "draft": draft,
                "prerelease": prerelease,
                "generate_release_notes": False,
            },
        )
