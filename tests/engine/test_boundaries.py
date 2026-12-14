"""Function/class boundary detection for context expansion (P4 remainder).

``definition_spans`` uses ast-grep (already a core dependency — the same tool
symbol resolution uses, never a second AST stack) to find the 1-based start
spans of function/class definitions in a file's head text, so hunk expansion
can pad up to the enclosing signature instead of a fixed line count. Best
effort throughout: an unknown language, a missing binary, or any ast-grep
failure returns [] and the caller keeps the fixed-line pad.
"""

from __future__ import annotations

import lgtmaybe.engine.boundaries as boundaries
from lgtmaybe.engine.boundaries import definition_spans

_PY = """\
import os

CONST = 1


def outer(a, b):
    x = a + b
    if x > 0:
        for i in range(10):
            x += i
    return x


class Thing:
    def method(self):
        y = 1
        return y
"""


def test_python_definition_spans_found_with_real_ast_grep() -> None:
    spans = definition_spans(_PY, "src/sample.py")

    # def outer (6..12), class Thing (14..17), def method (15..17).
    assert [start for start, _ in spans] == [6, 14, 15]
    # Every span closes at or after it opens, and outer() ends before Thing.
    assert all(end >= start for start, end in spans)
    assert dict(spans)[6] < 14


def test_unknown_extension_returns_nothing() -> None:
    assert definition_spans("whatever", "notes.txt") == []


def test_missing_binary_returns_nothing() -> None:
    assert definition_spans(_PY, "src/sample.py", find_binary=lambda: None) == []


def test_runner_failure_returns_nothing() -> None:
    assert (
        definition_spans(_PY, "src/sample.py", runner=lambda binary, rule, path: "not json") == []
    )


def test_boundaries_temp_directory_ignores_cleanup_errors(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    captured: dict[str, object] = {}
    temporary_directory = boundaries.tempfile.TemporaryDirectory

    def recording_temp_directory(*args: object, **kwargs: object):  # type: ignore[no-untyped-def]
        captured.update(kwargs)
        return temporary_directory(*args, **kwargs)

    monkeypatch.setattr(boundaries.tempfile, "TemporaryDirectory", recording_temp_directory)

    definition_spans(
        _PY,
        "src/sample.py",
        runner=lambda *_args: "[]",
        find_binary=lambda: "ast-grep",
    )

    assert captured["ignore_cleanup_errors"] is True


# ---------------------------------------------------------------------------
# spans: a definition that has already ENDED does not enclose a later hunk
# ---------------------------------------------------------------------------

_PY_TRAILING_MODULE_CODE = """\
import os


def helper(a):
    x = a + 1
    y = x * 2
    return y


CONFIG = {
    "alpha": 1,
    "beta": 2,
}
"""


def test_definition_spans_report_where_a_definition_ends() -> None:
    """Only the start line was captured, so a caller could not tell whether a
    definition still contained a given line — ast-grep reports the end too."""
    spans = definition_spans(_PY_TRAILING_MODULE_CODE, "src/sample.py")

    assert spans, "expected at least the helper() definition"
    start, end = spans[0]
    assert start == 4  # def helper(a)
    # helper() ends at `return y` (line 7) — well before the module-level dict.
    assert end == 7


def test_module_level_code_is_enclosed_by_nothing() -> None:
    """A hunk on module-level code after a function is inside no definition.

    Deliberately white-box: pairing the real ast-grep spans with the consumer
    pins down which line the lookup resolves to, which the behavioural test in
    test_compress.py (through the public ``expand_hunks``) can only show
    indirectly. Both exist on purpose — this one names the cause.
    """
    from lgtmaybe.engine.compress import _enclosing_boundary

    spans = definition_spans(_PY_TRAILING_MODULE_CODE, "src/sample.py")

    # Line 12 is `"beta": 2,` in the module-level CONFIG dict.
    assert _enclosing_boundary(spans, 12) is None


def test_a_line_inside_a_definition_still_resolves() -> None:
    from lgtmaybe.engine.compress import _enclosing_boundary

    spans = definition_spans(_PY_TRAILING_MODULE_CODE, "src/sample.py")

    # Line 6 is `y = x * 2`, inside helper().
    assert _enclosing_boundary(spans, 6) == 4


# ---------------------------------------------------------------------------
# definition_outline: one scan, the shape a symbol slice is cut from
# ---------------------------------------------------------------------------

_PY_DECORATED = """\
import os

LIMIT = 3


@register(
    "k",
)
@cached
def target(x):
    return x + LIMIT


class Box:
    size = 1

    @property
    def area(self):
        return self.size
"""


def test_outline_names_every_definition_with_its_decorators() -> None:
    from lgtmaybe.engine.boundaries import definition_outline

    outline = definition_outline(_PY_DECORATED, "src/sample.py")

    # A decorated definition starts at its first decorator, so a slice cut from
    # it carries the decorators the body depends on.
    assert ("target", 6, 11) in outline.named
    assert ("Box", 14, 19) in outline.named
    assert ("area", 17, 19) in outline.named
    assert (6, 11) in outline.blocks
    assert (17, 19) in outline.blocks


def test_outline_names_non_block_definitions_too() -> None:
    """A symbol can be a constant, type or interface, not only a function, so
    the named list holds every kind symbol resolution matches; the blocks list
    holds the body-opening kinds alone, so a constant is never elided."""
    from lgtmaybe.engine.boundaries import definition_outline

    src = 'import { a } from "b";\nexport const LIMIT = 3;\ninterface Shape {\n  w: number;\n}\n'
    outline = definition_outline(src, "src/shape.ts")

    names = {name for name, _, _ in outline.named}
    assert {"LIMIT", "Shape"} <= names
    assert outline.blocks == []


def test_outline_is_empty_when_it_cannot_scan() -> None:
    from lgtmaybe.engine.boundaries import definition_outline

    assert definition_outline("x", "notes.txt") is None
    assert definition_outline(_PY_DECORATED, "src/sample.py", find_binary=lambda: None) is None


def test_outline_rule_is_valid_for_every_supported_language() -> None:
    """The outline is one multi-rule scan, and a node kind the language does
    not know fails the whole scan. Every language must still name its one
    function, or slicing would silently fall back for that language."""
    from lgtmaybe.engine.boundaries import definition_outline

    samples = {
        "a.py": "def target():\n    return 1\n",
        "a.js": "function target() {\n  return 1;\n}\n",
        "a.ts": "function target(): number {\n  return 1;\n}\n",
        "a.tsx": "function target(): number {\n  return 1;\n}\n",
        "a.go": "package a\n\nfunc target() int {\n\treturn 1\n}\n",
        "A.java": "class A {\n  int target() {\n    return 1;\n  }\n}\n",
        "a.rs": "#[inline]\nfn target() -> u32 {\n    1\n}\n",
        "a.rb": "def target\n  1\nend\n",
    }
    for path, src in samples.items():
        outline = definition_outline(src, path)
        assert outline is not None, path
        assert "target" in {name for name, _, _ in outline.named}, path
        # The body rule rides the same scan, so each language must report the
        # one-line body too, or outlines would silently never cut there.
        assert len(outline.bodies) == 1, path


def test_outline_attaches_a_decorator_only_to_the_definition_that_owns_it() -> None:
    from lgtmaybe.engine.boundaries import definition_outline

    src = (
        "export class Box {\n"  # 1
        "  @Input() limit = 1;\n"  # 2
        "  method(): number { return this.limit; }\n"  # 3
        "  @A()\n"  # 4
        "  // why B\n"  # 5
        "  @B()\n"  # 6
        "  other(): number { return 2; }\n"  # 7
        "}\n"  # 8
    )

    outline = definition_outline(src, "src/box.ts")

    assert outline is not None
    assert ("method", 3, 3) in outline.named  # the field's decorator stays with the field
    assert ("other", 4, 7) in outline.named  # its own stack, comment included


# ---------------------------------------------------------------------------
# definition_outline bodies: what a file outline may cut
# ---------------------------------------------------------------------------


def test_outline_bodies_are_function_interiors_not_signatures_or_classes() -> None:
    """A file outline keeps every signature and cuts function bodies, so the
    outline reports each function's body lines: past the signature, and never a
    class body, whose own lines (fields, method signatures) are the outline."""
    from lgtmaybe.engine.boundaries import definition_outline

    src = (
        "import os\n"  # 1
        "\n"  # 2
        "def f(x,\n"  # 3
        "      y):\n"  # 4
        '    """Doc."""\n'  # 5
        "    z = x + y\n"  # 6
        "    return z\n"  # 7
        "\n"  # 8
        "def g(x): return x\n"  # 9
        "\n"  # 10
        "class Box:\n"  # 11
        "    size = 1\n"  # 12
        "\n"  # 13
        "    def area(self):\n"  # 14
        "        return self.size\n"  # 15
    )

    outline = definition_outline(src, "src/sample.py")

    assert outline is not None
    # Python bodies start on their own line and run to the definition's end.
    # A one-line function has no body to cut, and the class is never cut.
    assert outline.bodies == [(5, 7), (15, 15)]


def test_outline_bodies_keep_the_braces_of_a_braced_language() -> None:
    from lgtmaybe.engine.boundaries import definition_outline

    ts = (
        'import { x } from "y";\n'  # 1
        "export function f(a: number): number {\n"  # 2
        "  const b = 1;\n"  # 3
        "  return a + b;\n"  # 4
        "}\n"  # 5
        "export class Box {\n"  # 6
        "  size = 1;\n"  # 7
        "  m(): number {\n"  # 8
        "    return 1;\n"  # 9
        "  }\n"  # 10
        "}\n"  # 11
    )
    go = (
        "package main\n"  # 1
        "\n"  # 2
        "// F does things.\n"  # 3
        "func F(a int) int {\n"  # 4
        "\tb := 1\n"  # 5
        "\treturn a + b\n"  # 6
        "}\n"  # 7
    )
    ruby = "class C\n  def m(a)\n    b = 1\n    b\n  end\nend\n"

    ts_outline = definition_outline(ts, "src/box.ts")
    go_outline = definition_outline(go, "main.go")
    ruby_outline = definition_outline(ruby, "c.rb")

    assert ts_outline is not None and go_outline is not None and ruby_outline is not None
    # The opening brace stays on the signature line and the closing brace
    # keeps its own line, so only the interior is reported.
    assert ts_outline.bodies == [(3, 4), (9, 9)]
    assert go_outline.bodies == [(5, 6)]
    assert ruby_outline.bodies == [(3, 4)]
