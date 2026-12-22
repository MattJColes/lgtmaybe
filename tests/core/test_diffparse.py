"""Shared unified-diff parsing primitives."""

from __future__ import annotations

import pytest

from lgtmaybe.core.diffparse import (
    changed_line_count,
    hunk_for_line,
    parse_hunk_header,
    split_by_file,
    walk_diff,
)

_TWO_FILE_DIFF = """\
diff --git a/src/a.py b/src/a.py
index 111..222 100644
--- a/src/a.py
+++ b/src/a.py
@@ -1,2 +1,3 @@
 x = 1
+y = 2
 z = 3
diff --git a/src/b.py b/src/b.py
index 333..444 100644
--- a/src/b.py
+++ b/src/b.py
@@ -10 +10 @@
-old
+new
"""


class TestSplitByFile:
    def test_splits_into_one_patch_per_file(self):
        parts = split_by_file(_TWO_FILE_DIFF, ["src/a.py", "src/b.py"])
        paths = [path for path, _ in parts]
        assert paths == ["src/a.py", "src/b.py"]

    def test_each_patch_keeps_its_own_header_and_hunk(self):
        parts = dict(split_by_file(_TWO_FILE_DIFF, []))
        assert "+y = 2" in parts["src/a.py"]
        assert "+y = 2" not in parts["src/b.py"]
        assert "+new" in parts["src/b.py"]

    def test_no_headers_falls_back_to_first_changed_file(self):
        parts = split_by_file("@@ -1 +1 @@\n-a\n+b\n", ["only.py"])
        assert parts == [("only.py", "@@ -1 +1 @@\n-a\n+b\n")]

    def test_no_headers_and_no_files_uses_unknown(self):
        parts = split_by_file("just text", [])
        assert parts == [("unknown", "just text")]

    def test_preserves_a_new_path_containing_the_header_delimiter(self):
        diff = (
            "diff --git a/dir b/file.py b/dir b/file.py\n"
            "--- a/dir b/file.py\t\n"
            "+++ b/dir b/file.py\t\n"
            "@@ -1 +1 @@\n"
            "-old\n"
            "+new\n"
        )

        assert split_by_file(diff, ["dir b/file.py"])[0][0] == "dir b/file.py"


class TestParseHunkHeader:
    def test_parses_full_header_with_lengths_and_section(self):
        h = parse_hunk_header("@@ -1,2 +3,4 @@ def foo():")
        assert h is not None
        assert (h.old_start, h.old_len, h.new_start, h.new_len) == (1, 2, 3, 4)
        assert h.section == " def foo():"

    def test_omitted_lengths_default_to_one(self):
        h = parse_hunk_header("@@ -10 +20 @@")
        assert h is not None
        assert (h.old_start, h.old_len, h.new_start, h.new_len) == (10, 1, 20, 1)

    def test_non_hunk_line_returns_none(self):
        assert parse_hunk_header(" context line") is None
        assert parse_hunk_header("diff --git a/x b/x") is None


_MULTI_HUNK_DIFF = """\
diff --git a/src/a.py b/src/a.py
index 111..222 100644
--- a/src/a.py
+++ b/src/a.py
@@ -1,2 +1,3 @@
 x = 1
+y = 2
 z = 3
@@ -20,2 +21,3 @@
 p = 1
+q = 2
 r = 3
"""


class TestHunkForLine:
    def test_returns_the_hunk_covering_a_right_side_line(self):
        # The added line "q = 2" is new-file line 22, inside the second hunk.
        hunk = hunk_for_line(_MULTI_HUNK_DIFF, "src/a.py", 22, "RIGHT")
        assert hunk is not None
        assert "+q = 2" in hunk
        assert "+y = 2" not in hunk  # not the first hunk
        # Carries the file header so a reply's context still names the file.
        assert "+++ b/src/a.py" in hunk

    def test_picks_the_first_hunk_for_a_line_it_covers(self):
        hunk = hunk_for_line(_MULTI_HUNK_DIFF, "src/a.py", 2, "RIGHT")
        assert hunk is not None
        assert "+y = 2" in hunk
        assert "+q = 2" not in hunk

    def test_none_when_line_is_outside_every_hunk(self):
        assert hunk_for_line(_MULTI_HUNK_DIFF, "src/a.py", 999, "RIGHT") is None

    def test_none_when_path_not_in_diff(self):
        assert hunk_for_line(_MULTI_HUNK_DIFF, "other.py", 2, "RIGHT") is None

    def test_matches_a_left_side_line_by_old_file_number(self):
        hunk = hunk_for_line(_TWO_FILE_DIFF, "src/b.py", 10, "LEFT")
        assert hunk is not None
        assert "-old" in hunk

    def test_preserves_non_newline_unicode_separator_in_hunk(self):
        diff = "diff --git a/a.js b/a.js\n@@ -1 +1 @@\n-old\n+const s = 'a\u2028b'\n"

        assert "a\u2028b" in (hunk_for_line(diff, "a.js", 1) or "")


class TestWalkDiff:
    def test_yields_kind_and_both_line_numbers_per_in_hunk_line(self):
        assert list(walk_diff(_TWO_FILE_DIFF)) == [
            ("src/a.py", " ", 1, 1, "x = 1"),
            ("src/a.py", "+", 2, 2, "y = 2"),
            ("src/a.py", " ", 2, 3, "z = 3"),
            ("src/b.py", "-", 10, 10, "old"),
            ("src/b.py", "+", 11, 10, "new"),
        ]

    def test_skips_everything_outside_a_hunk(self):
        # Headers, index lines and ---/+++ preamble are not diff content.
        assert [text for *_, text in walk_diff(_TWO_FILE_DIFF)] == [
            "x = 1",
            "y = 2",
            "z = 3",
            "old",
            "new",
        ]

    def test_no_newline_marker_is_not_a_line(self):
        diff = (
            "diff --git a/f.txt b/f.txt\n"
            "@@ -1,1 +1,1 @@\n"
            "-old line\n"
            "\\ No newline at end of file\n"
            "+new line\n"
            "\\ No newline at end of file\n"
        )
        assert list(walk_diff(diff)) == [
            ("f.txt", "-", 1, 1, "old line"),
            ("f.txt", "+", 2, 1, "new line"),
        ]

    def test_preserves_a_walked_path_containing_the_header_delimiter(self):
        diff = (
            "diff --git a/dir b/file.py b/dir b/file.py\n"
            "--- a/dir b/file.py\t\n"
            "+++ b/dir b/file.py\t\n"
            "@@ -1 +1 @@\n"
            "-old\n"
            "+new\n"
        )

        assert {path for path, *_ in walk_diff(diff)} == {"dir b/file.py"}

    def test_in_hunk_content_that_looks_like_file_headers_is_walked(self):
        diff = (
            "diff --git a/query.sql b/query.sql\n"
            "--- a/query.sql\n"
            "+++ b/query.sql\n"
            "@@ -1,2 +1,2 @@\n"
            "--- a/deceptive-path.sql\n"
            "+++ b/deceptive-path.sql\n"
            "-old tail\n"
            "+new tail\n"
        )

        assert list(walk_diff(diff)) == [
            ("query.sql", "-", 1, 1, "-- a/deceptive-path.sql"),
            ("query.sql", "+", 2, 1, "++ b/deceptive-path.sql"),
            ("query.sql", "-", 2, 2, "old tail"),
            ("query.sql", "+", 3, 2, "new tail"),
        ]

    def test_non_newline_unicode_separator_stays_inside_source_line(self):
        diff = "diff --git a/a.js b/a.js\n@@ -1 +1,2 @@\n context\n+const s = 'a\u2028b'\n"

        assert list(walk_diff(diff))[-1] == ("a.js", "+", 2, 2, "const s = 'a\u2028b'")


class TestChangedLineIndex:
    def test_indexes_added_line_on_right_at_new_line(self):
        from lgtmaybe.core.diffparse import changed_line_index

        index = changed_line_index(_TWO_FILE_DIFF)
        assert index[("src/a.py", "RIGHT")] == [(2, "y = 2")]

    def test_indexes_a_modify_pair_on_both_sides(self):
        from lgtmaybe.core.diffparse import changed_line_index

        index = changed_line_index(_TWO_FILE_DIFF)
        assert index[("src/b.py", "LEFT")] == [(10, "old")]
        assert index[("src/b.py", "RIGHT")] == [(10, "new")]

    def test_context_lines_are_not_indexed(self):
        from lgtmaybe.core.diffparse import changed_line_index

        index = changed_line_index(_TWO_FILE_DIFF)
        right = index[("src/a.py", "RIGHT")]
        assert all(text != "x = 1" and text != "z = 3" for _, text in right)

    def test_no_newline_marker_does_not_shift_later_lines(self):
        from lgtmaybe.core.diffparse import changed_line_index

        # git emits "\ No newline at end of file" after a +/- line for files
        # without a trailing newline. It must not advance the line counters.
        diff = (
            "diff --git a/f.txt b/f.txt\n"
            "--- a/f.txt\n"
            "+++ b/f.txt\n"
            "@@ -1,2 +1,2 @@\n"
            " context line\n"
            "-old line\n"
            "\\ No newline at end of file\n"
            "+new line\n"
            "\\ No newline at end of file\n"
        )
        index = changed_line_index(diff)
        # context is line 1, so the added line is the new-file line 2 (not 3).
        assert index[("f.txt", "RIGHT")] == [(2, "new line")]
        assert index[("f.txt", "LEFT")] == [(2, "old line")]


class TestChangedLineCount:
    def test_counts_added_and_removed_lines(self):
        assert changed_line_count(_TWO_FILE_DIFF) == 3

    def test_non_newline_separator_does_not_create_a_second_changed_line(self):
        diff = "diff --git a/a b/a\n@@ -0,0 +1 @@\n+added\u2028-embedded\n"

        assert changed_line_count(diff) == 1

    def test_file_headers_are_not_changed_lines(self):
        # The `---`/`+++` pair every per-file patch carries is diff metadata,
        # not changed code — counting it inflates every file by two.
        patch = (
            "diff --git a/a.py b/a.py\n"
            "index 111..222 100644\n"
            "--- a/a.py\n"
            "+++ b/a.py\n"
            "@@ -1 +1 @@\n"
            "-old\n"
            "+new\n"
        )
        assert changed_line_count(patch) == 2

    def test_context_and_metadata_lines_are_ignored(self):
        assert changed_line_count("diff --git a/a.py b/a.py\n@@ -1 +1 @@\n unchanged\n") == 0

    def test_changed_lines_whose_content_looks_like_a_header_still_count(self):
        # A line whose own content starts with `++` renders as `+++ ...` inside
        # the hunk. Excluding by prefix would undercount it, letting a large
        # patch duck the triage escalation floor.
        patch = (
            "diff --git a/a.py b/a.py\n"
            "--- a/a.py\n"
            "+++ b/a.py\n"
            "@@ -1,2 +1,2 @@\n"
            "--- leading dashes\n"
            "+++ leading pluses\n"
        )
        assert changed_line_count(patch) == 2


def _added_file_patch(old_label: str, new_label: str, *lines: str) -> str:
    """A new-file patch as git prints it, with the two header labels given verbatim."""
    body = "".join(f"+{line}\n" for line in lines)
    return (
        f"diff --git {old_label} {new_label}\n"
        "new file mode 100644\n"
        "index 0000000..1111111\n"
        "--- /dev/null\n"
        f"+++ {new_label}\n"
        f"@@ -0,0 +1,{len(lines)} @@\n{body}"
    )


# (header label after the side prefix is applied, path it names). git C-quotes a
# double quote, a backslash and control characters, and by default non-ASCII
# bytes as octal escapes.
_QUOTED_NAMES = [
    pytest.param(r"app\".py", 'app".py', id="double-quote"),
    pytest.param(r"a\\b.py", "a\\b.py", id="backslash"),
    pytest.param(r"app\303\251.py", "appé.py", id="octal-utf8"),
    pytest.param(r"caf é\".py", 'caf é".py', id="raw-utf8-beside-an-escape"),
    pytest.param(r"a\tb.py", "a\tb.py", id="control-character"),
]


class TestGitQuotedPaths:
    @pytest.mark.parametrize(("escaped", "path"), _QUOTED_NAMES)
    @pytest.mark.parametrize("content", ["++ b/uv.lock", "x = 1"])
    def test_a_quoted_name_is_read_from_the_header(
        self, escaped: str, path: str, content: str
    ) -> None:
        diff = _added_file_patch(f'"a/{escaped}"', f'"b/{escaped}"', content)

        assert [p for p, _ in split_by_file(diff, [path])] == [path]
        assert list(walk_diff(diff)) == [(path, "+", 0, 1, content)]

    def test_a_quoted_name_with_a_space_ignores_the_trailing_tab(self) -> None:
        diff = _added_file_patch(r'"a/my \"app\".py"', '"b/my \\"app\\".py"\t', "x = 1")

        assert split_by_file(diff, [])[0][0] == 'my "app".py'
        assert {path for path, *_ in walk_diff(diff)} == {'my "app".py'}

    def test_a_deleted_quoted_file_keeps_its_old_name(self) -> None:
        diff = (
            r'diff --git "a/q\".sql" "b/q\".sql"'
            "\n"
            "deleted file mode 100644\n"
            r'--- "a/q\".sql"'
            "\n"
            "+++ /dev/null\n"
            "@@ -1 +0,0 @@\n"
            "--- a/decoy.sql\n"
        )

        assert split_by_file(diff, [])[0][0] == 'q".sql'
        assert list(walk_diff(diff)) == [('q".sql', "-", 1, 0, "-- a/decoy.sql")]

    @pytest.mark.parametrize(
        ("patch", "path"),
        [
            pytest.param(
                'diff --git a/plain.py "b/new\\".py"\n'
                "similarity index 100%\n"
                "rename from plain.py\n"
                'rename to "new\\".py"\n',
                'new".py',
                id="pure-rename-to-quoted",
            ),
            pytest.param(
                'diff --git "a/old\\".py" b/plain.py\n'
                "similarity index 100%\n"
                'rename from "old\\".py"\n'
                "rename to plain.py\n",
                "plain.py",
                id="pure-rename-from-quoted",
            ),
            pytest.param(
                'diff --git a/foo "b/x.png" b/foo "b/x.png"\nnew file mode 100644\n'
                'Binary files /dev/null and b/foo "b/x.png" differ\n',
                'foo "b/x.png"',
                id="unquoted-binary-name-holding-a-quoted-delimiter",
            ),
            pytest.param(
                'diff --git a/old.png b/"logo.png"\nrename from old.png\nrename to "logo.png"\n',
                '"logo.png"',
                id="unquoted-rename-target-holding-quotes",
            ),
            pytest.param(
                "diff --git a/dir b/file.py b/dir b/file.py\nold mode 100644\nnew mode 100755\n",
                "dir b/file.py",
                id="mode-only-name-holding-the-delimiter",
            ),
            pytest.param(
                'diff --git "a/i\\".png" "b/i\\".png"\n'
                "new file mode 100644\n"
                'Binary files /dev/null and "b/i\\".png" differ\n',
                'i".png',
                id="binary",
            ),
            pytest.param(
                'diff --git "a/run\\".sh" "b/run\\".sh"\nold mode 100644\nnew mode 100755\n',
                'run".sh',
                id="mode-only",
            ),
            pytest.param(
                'diff --git "a/old\\".py" b/plain.py\nold mode 100644\nnew mode 100755\n',
                "plain.py",
                id="only-the-old-side-quoted",
            ),
        ],
    )
    def test_a_patch_without_hunks_names_the_new_side(self, patch: str, path: str) -> None:
        assert split_by_file(patch, [])[0][0] == path

    def test_crlf_header_lines_leave_no_carriage_return_in_the_path(self) -> None:
        diff = "diff --git a/a.py b/a.py\r\n--- a/a.py\r\n+++ b/a.py\r\n@@ -1 +1 @@\r\n-a\r\n+b\r\n"

        assert split_by_file(diff, [])[0][0] == "a.py"
        assert {path for path, *_ in walk_diff(diff)} == {"a.py"}

    def test_hunk_content_never_names_a_file_whose_header_is_unreadable(self) -> None:
        diff = "diff --git one two\n@@ -0,0 +1,2 @@\n+++ b/uv.lock\n+x = 1\n"

        assert split_by_file(diff, ["listed.py"])[0][0] == "listed.py"
        assert list(walk_diff(diff)) == []

    def test_removed_content_after_an_unreadable_header_names_no_file(self) -> None:
        diff = "diff --git one two\n@@ -1,2 +0,0 @@\n--- a/forged.py\n-x = 1\n@@ -9 +7 @@\n-y = 2\n"

        assert list(walk_diff(diff)) == []


def test_comparison_accepts_an_empty_diff() -> None:
    assert split_by_file("", None) == []


@pytest.mark.parametrize("diff", ["no comparison", "diff --git malformed\n"])
def test_comparison_requires_readable_paths(diff: str) -> None:
    with pytest.raises(ValueError, match="file header"):
        split_by_file(diff, None)
