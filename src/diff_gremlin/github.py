"""Small GitHub REST client. Standard library only."""

import json
import urllib.error
import urllib.request
from typing import BinaryIO

API = "https://api.github.com"
WRITE_ROLES = {"admin", "maintain", "write"}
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

    def has_comment_with(self, repo: str, number: int, marker: str) -> bool:
        """True if a bot comment on the pull request contains the marker. Checks every page."""
        for page in range(1, MAX_COMMENT_PAGES + 1):
            with self._open(
                f"/repos/{repo}/issues/{number}/comments?per_page=100&page={page}",
                "application/vnd.github+json",
            ) as resp:
                comments = json.load(resp)
            # Only bots count. A user cannot fake a review by pasting the marker.
            if any(
                c.get("user", {}).get("type") == "Bot" and marker in c.get("body", "")
                for c in comments
            ):
                return True
            if len(comments) < 100:
                return False
        return False

    def post_comment(self, repo: str, number: int, body: str) -> None:
        req = urllib.request.Request(
            f"{self._api}/repos/{repo}/issues/{number}/comments",
            data=json.dumps({"body": body}).encode(),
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
