import pytest

from diff_gremlin.gate import Skip, evaluate, parse_allowlist

ALLOWED = parse_allowlist("Alice, bob")


def make_event(body="@diff-gremlin review", user="alice", pr=True, action="created"):
    issue = {"number": 7}
    if pr:
        issue["pull_request"] = {}
    return {
        "action": action,
        "issue": issue,
        "comment": {"id": 99, "body": body, "user": {"login": user}},
    }


def test_valid_command_returns_request():
    req = evaluate("issue_comment", make_event(user="Alice"), "o/r", ALLOWED)
    assert (req.repo, req.number, req.comment_id, req.actor) == ("o/r", 7, 99, "Alice")


def test_command_with_surrounding_whitespace_is_accepted():
    evaluate("issue_comment", make_event(body="  @diff-gremlin review\n"), "o/r", ALLOWED)


@pytest.mark.parametrize(
    "event_name, event",
    [
        ("issue_comment", make_event(body="looks good")),
        ("issue_comment", make_event(body="@diff-gremlin review please")),
        ("issue_comment", make_event(pr=False)),
        ("issue_comment", make_event(user="mallory")),
        ("issue_comment", make_event(action="edited")),
        ("pull_request", make_event()),
    ],
)
def test_other_events_are_skipped(event_name, event):
    with pytest.raises(Skip):
        evaluate(event_name, event, "o/r", ALLOWED)
