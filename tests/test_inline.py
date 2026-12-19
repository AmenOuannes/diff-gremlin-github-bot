import json

from diff_gremlin.review import added_lines, build_messages, split_inline

DIFF = """diff --git a/app.py b/app.py
--- a/app.py
+++ b/app.py
@@ -10,4 +10,5 @@ def f():
     keep = 1
-    old = 2
+    avg = total / count
+    other = 3
     tail = 4
diff --git a/new.py b/new.py
new file mode 100644
--- /dev/null
+++ b/new.py
@@ -0,0 +1,3 @@
+x = 1
++++ b/evil.py
+x = 1
"""


def answer(**fields):
    item = {
        "file": "app.py",
        "line": 11,
        "code": "    avg = total / count",
        "severity": "high",
        "title": "Division by zero",
        "comment": "count can be 0.",
    }
    item.update(fields)
    return f"### finding\n\nINLINE: {json.dumps(item)}"


def test_added_lines_numbers_new_file_lines_and_ignores_context_and_removed():
    added = added_lines(DIFF)
    assert added["app.py"] == {11: "    avg = total / count", 12: "    other = 3"}


def test_added_line_that_looks_like_a_file_header_does_not_start_a_new_file():
    added = added_lines(DIFF)
    assert "evil.py" not in added
    assert added["new.py"] == {1: "x = 1", 2: "+++ b/evil.py", 3: "x = 1"}


def test_valid_inline_comment_is_returned_and_line_is_removed_from_summary():
    markdown, inline = split_inline(answer(), DIFF)
    assert "INLINE" not in markdown
    assert (inline.file, inline.line) == ("app.py", 11)
    assert "Division by zero" in inline.body and "🔴" in inline.body


def test_wrong_line_number_is_fixed_when_the_code_matches_exactly_one_added_line():
    _, inline = split_inline(answer(line=99), DIFF)
    assert inline.line == 11


def test_unverifiable_inline_comments_are_dropped():
    cases = [
        answer(file="other.py"),  # file not in diff
        answer(code="    keep = 1", line=10),  # context line, not an added line
        answer(code="    old = 2", line=11),  # removed line
        answer(code="    invented = 1"),  # code not in diff
        answer(file="new.py", code="x = 1", line=7),  # ambiguous: two matches
        answer(code="  "),  # blank code
        answer(title=""),
        "text\n\nINLINE: {not json}",
    ]
    for case in cases:
        markdown, inline = split_inline(case, DIFF)
        assert inline is None and "INLINE" not in markdown


def test_no_inline_line_means_no_inline_comment():
    assert split_inline("### only a summary", DIFF) == ("### only a summary", None)


def test_inline_body_cannot_ping_users():
    _, inline = split_inline(answer(comment="ask @octocat"), DIFF)
    assert "@octocat" not in inline.body


def test_inline_prompt_is_added_only_in_inline_mode():
    assert "INLINE:" not in build_messages("d")[0]["content"]
    assert "INLINE:" in build_messages("d", inline=True)[0]["content"]
