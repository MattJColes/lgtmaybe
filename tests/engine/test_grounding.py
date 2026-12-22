"""Tests for grounding.py: excerpts of a file around the lines a finding sits on.

The reflection auditor gets, for a large file, the enclosing definition of each
finding's line (or a fixed window), the file's opening lines, and an outline of
its other definitions, every line under its original number. These tests pin
the pure slicing helpers; the reflection-level behaviour is in test_reflect.py.
"""

from __future__ import annotations

from lgtmaybe.engine.grounding import (
    enclosing_definition,
    excerpt,
    excerpt_ranges,
    merge_ranges,
    outline,
    render_excerpts,
)

_DEFS = [
    ("Thing", 10, 30),
    ("method", 12, 20),
    ("other", 22, 30),
    ("helper", 40, 45),
]


def test_enclosing_definition_is_the_innermost_containing_span() -> None:
    assert enclosing_definition(_DEFS, 15) == (12, 20)  # the method, not its class
    assert enclosing_definition(_DEFS, 21) == (10, 30)  # between methods: the class
    assert enclosing_definition(_DEFS, 35) is None  # module level
    assert enclosing_definition([], 5) is None


def test_merge_ranges_joins_overlapping_and_near_ranges_in_line_order() -> None:
    assert merge_ranges([(30, 40), (1, 5), (4, 8)]) == [(1, 8), (30, 40)]
    # A one-line gap costs no more than the marker that would replace it.
    assert merge_ranges([(1, 5), (7, 9)]) == [(1, 9)]
    assert merge_ranges([(1, 5), (20, 25)]) == [(1, 5), (20, 25)]


def test_excerpt_ranges_take_the_prologue_and_each_enclosing_span() -> None:
    ranges = excerpt_ranges([15, 42], _DEFS, total=100, window=3)
    # Lines 1..9 are the prologue (everything before the first definition).
    assert ranges == [(1, 9), (12, 20), (40, 45)]


def test_excerpt_ranges_clamp_the_prologue_to_a_short_file() -> None:
    """A file shorter than the prologue with no definitions must not be read
    past its end: the audit would fail and keep every finding unchecked."""
    assert excerpt_ranges([3], [], total=5, window=20) == [(1, 5)]
    assert excerpt("a\nb\nc\n", [2], [], window=20).body.splitlines()[-1].endswith("c")


def test_excerpt_ranges_use_a_window_for_a_module_level_line() -> None:
    ranges = excerpt_ranges([35], _DEFS, total=100, window=3)
    assert (32, 38) in ranges


def test_excerpt_ranges_clip_a_huge_enclosing_span_around_the_line() -> None:
    defs = [("giant", 1, 2000)]
    ranges = excerpt_ranges([1000], defs, total=2000, window=3)
    start, end = ranges[-1]
    assert start <= 1000 <= end
    assert end - start < 400


def test_render_excerpts_numbers_lines_and_marks_every_elision() -> None:
    lines = [f"l{i}" for i in range(1, 21)]
    text = render_excerpts(lines, [(3, 4), (10, 10)])
    assert text.splitlines() == [
        "... [lines 1-2 not shown]",
        " 3 | l3",
        " 4 | l4",
        "... [lines 5-9 not shown]",
        "10 | l10",
        "... [lines 11-20 not shown]",
    ]


def test_outline_lists_definitions_outside_the_shown_ranges() -> None:
    lines = [f"line {i}" for i in range(1, 51)]
    lines[39] = "def helper(x):   "
    entries = outline(lines, _DEFS, shown=[(10, 30)])
    assert entries == ["40 | def helper(x):"]


def test_outline_is_capped_and_says_how_many_it_left_out() -> None:
    lines = [f"def f{i}():" for i in range(1, 501)]
    defs = [(f"f{i}", i, i) for i in range(1, 501)]
    entries = outline(lines, defs, limit=10)
    assert len(entries) == 11
    assert entries[-1] == "... and 490 more definitions"


def test_excerpt_carries_body_and_outline() -> None:
    text = "\n".join(f"line {i}" for i in range(1, 51)) + "\n"
    shown = excerpt(text, [15], _DEFS, window=3)
    assert "15 | line 15" in shown.body
    assert "... [lines 21-50 not shown]" in shown.body
    # Only the method around line 15 is shown, so the outline names its class
    # (line 10) and the two definitions that start outside the excerpt.
    assert shown.outline == ["10 | line 10", "22 | line 22", "40 | line 40"]
