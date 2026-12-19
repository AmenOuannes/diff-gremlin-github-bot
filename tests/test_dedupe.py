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


# --- inline review posting ---

from diff_gremlin.__main__ import post_review_once  # noqa: E402
from diff_gremlin.review import InlineComment  # noqa: E402

INLINE = InlineComment(file="app.py", line=11, body="problem")


class ReviewGitHub:
    """Records posts. `first_error` is raised by the first review POST only."""

    def __init__(self, first_error=None, landed=False):
        self.first_error = first_error
        self.landed = landed
        self.reviews = []
        self.comments = []

    def post_review(self, repo, number, body, commit_id, inline):
        self.reviews.append((body, commit_id, inline))
        if len(self.reviews) == 1 and self.first_error:
            raise self.first_error

    def post_comment(self, repo, number, body):
        self.comments.append(body)

    def has_review_with(self, repo, number, marker_):
        return self.landed


def http_error(code):
    return urllib.error.HTTPError("u", code, "err", {}, None)


def test_review_posts_summary_and_inline_together_with_marker():
    gh = ReviewGitHub()
    post_review_once(gh, REQ, "summary", "abc123", INLINE)
    body, sha, inline = gh.reviews[0]
    assert TAG in body and sha == "abc123" and inline is INLINE
    assert gh.comments == []


def test_rejected_line_falls_back_to_summary_comment_only():
    gh = ReviewGitHub(first_error=http_error(422))
    post_review_once(gh, REQ, "summary", "abc123", INLINE)
    assert len(gh.reviews) == 1 and len(gh.comments) == 1 and TAG in gh.comments[0]


def test_other_http_errors_are_not_swallowed():
    gh = ReviewGitHub(first_error=http_error(500))
    try:
        post_review_once(gh, REQ, "summary", "abc123", INLINE)
    except urllib.error.HTTPError:
        pass
    else:
        raise AssertionError("expected HTTPError")
    assert gh.comments == []


def test_review_timeout_after_it_landed_does_not_post_again():
    gh = ReviewGitHub(first_error=urllib.error.URLError("timeout"), landed=True)
    post_review_once(gh, REQ, "summary", "abc123", INLINE)
    assert len(gh.reviews) == 1 and gh.comments == []


def test_review_timeout_before_it_landed_posts_again():
    gh = ReviewGitHub(first_error=urllib.error.URLError("timeout"), landed=False)
    post_review_once(gh, REQ, "summary", "abc123", INLINE)
    assert len(gh.reviews) == 2
