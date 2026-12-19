import io
import json
import urllib.error

from diff_gremlin.__main__ import post_once
from diff_gremlin.gate import Request
from diff_gremlin.github import GitHub
from diff_gremlin.review import marker

REQ = Request(repo="o/r", number=7, comment_id=99, actor="alice")
TAG = marker(99)


def comment(body, kind="Bot"):
    return {"user": {"type": kind}, "body": body}


class FakeGitHub(GitHub):
    """Serves comment pages from memory."""

    def __init__(self, pages):
        super().__init__("token")
        self.pages = pages

    def _open(self, path, accept):
        page = int(path.rsplit("page=", 1)[1])
        data = self.pages[page - 1] if page <= len(self.pages) else []
        return io.BytesIO(json.dumps(data).encode())


def test_marker_found_on_a_later_page():
    page1 = [comment("x")] * 100
    gh = FakeGitHub([page1, [comment(f"review {TAG}")]])
    assert gh.has_comment_with("o/r", 7, TAG)


def test_marker_from_a_human_is_ignored():
    gh = FakeGitHub([[comment(f"fake {TAG}", kind="User")]])
    assert not gh.has_comment_with("o/r", 7, TAG)


def test_marker_for_another_command_is_ignored():
    gh = FakeGitHub([[comment(f"review {marker(100)}")]])
    assert not gh.has_comment_with("o/r", 7, TAG)


class FlakyGitHub:
    """First POST times out. `landed` says whether GitHub kept the comment anyway."""

    def __init__(self, landed):
        self.landed = landed
        self.posts = []

    def post_comment(self, repo, number, body):
        self.posts.append(body)
        if len(self.posts) == 1:
            raise urllib.error.URLError("timeout")

    def has_comment_with(self, repo, number, marker_):
        return self.landed


def test_timeout_after_comment_landed_does_not_post_again():
    gh = FlakyGitHub(landed=True)
    post_once(gh, REQ, "review")
    assert len(gh.posts) == 1 and TAG in gh.posts[0]


def test_timeout_before_comment_landed_posts_again():
    gh = FlakyGitHub(landed=False)
    post_once(gh, REQ, "review")
    assert len(gh.posts) == 2
