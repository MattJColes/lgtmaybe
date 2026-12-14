"""Symbol slices: a deferred symbol's definition, not its whole file.

When a deferral names a SYMBOL, ``retrieve.resolve_needs`` used to send the
whole defining file. ``engine/symbol_slice.py`` cuts that down to the
definition itself plus what a bare span loses: the import block, module-level
constants, decorators and, for a method, the enclosing class's own lines. Line
numbers stay visible so the auditor can still compare findings by line, and
anything that cannot be sliced safely falls back to the whole file.

Most tests run the real ast-grep binary (a core dependency, as
``test_boundaries.py`` does); the fallback tests inject a runner.
"""

from __future__ import annotations

import re

from lgtmaybe.engine.compress import count_tokens
from lgtmaybe.engine.symbol_slice import (
    SLICE_MAX_RATIO,
    slice_symbols,
    symbol_context,
)

_PATH = "pkg/mod.py"

# Line numbers matter: the tests below name them.
_SRC = """\
\"\"\"Module docstring.\"\"\"

import os
from typing import Final

LIMIT: Final = 10
NAMES = ("a", "b")


def unrelated(x):
    y = x * 2
    z = y + 1
    w = z - 3
    return w


@register(
    "k",
)
@cached
def target(x):
    return x + LIMIT


class Box:
    capacity = 4

    def other(self):
        a = 1
        b = 2
        c = 3
        return a + b + c

    @property
    def size(self):
        return self.capacity


def another(y):
    q = y
    r = q
    s = r
    t = s
    u = t
    v = u
    w0 = v + 0
    w1 = v + 1
    w2 = v + 2
    w3 = v + 3
    w4 = v + 4
    w5 = v + 5
    w6 = v + 6
    w7 = v + 7
    w8 = v + 8
    w9 = v + 9
    w10 = v + 10
    w11 = v + 11
    w12 = v + 12
    w13 = v + 13
    w14 = v + 14
    w15 = v + 15
    w16 = v + 16
    w17 = v + 17
    w18 = v + 18
    w19 = v + 19
    return v
"""

_LINES = _SRC.splitlines()
_HEADER = re.compile(r"^\[lines (\d+)-(\d+)(?:: [^\]]+)?\]$")
_ELIDED = re.compile(r"^\[\.\.\. lines (\d+)-(\d+) not shown \.\.\.\]$")


def _pieces(rendered: str) -> list[tuple[int, int, list[str]]]:
    """``(start, end, lines)`` for every numbered piece of a rendered slice."""
    out: list[tuple[int, int, list[str]]] = []
    lines = rendered.splitlines()
    i = 0
    while i < len(lines):
        match = _HEADER.match(lines[i])
        if match:
            start, end = int(match.group(1)), int(match.group(2))
            out.append((start, end, lines[i + 1 : i + 2 + end - start]))
            i += 2 + end - start
        else:
            i += 1
    return out


def test_a_function_slice_keeps_imports_constants_and_decorators() -> None:
    rendered = slice_symbols(_SRC, _PATH, ["target"])

    assert rendered is not None
    for kept in (
        "import os",
        "from typing import Final",
        "LIMIT: Final = 10",
        'NAMES = ("a", "b")',
        "@register(",
        '    "k",',
        "@cached",
        "def target(x):",
        "    return x + LIMIT",
    ):
        assert kept in rendered.splitlines(), kept
    for elided in ("def unrelated(x):", "class Box:", "def another(y):", "    w = z - 3"):
        assert elided not in rendered.splitlines(), elided


def test_a_method_slice_keeps_the_class_header_and_its_fields() -> None:
    rendered = slice_symbols(_SRC, _PATH, ["size"])

    assert rendered is not None
    lines = rendered.splitlines()
    for kept in (
        "import os",
        "class Box:",
        "    capacity = 4",
        "    @property",
        "    def size(self):",
        "        return self.capacity",
    ):
        assert kept in lines, kept
    # The sibling method and unrelated functions are elided.
    for elided in ("    def other(self):", "        a = 1", "def target(x):", "def unrelated(x):"):
        assert elided not in lines, elided


def test_every_piece_carries_the_files_real_line_numbers() -> None:
    """The auditor compares findings by line, so each piece's header must name
    the lines it really holds, and gaps are marked rather than silently closed."""
    rendered = slice_symbols(_SRC, _PATH, ["target"])

    assert rendered is not None
    pieces = _pieces(rendered)
    assert pieces, rendered
    for start, end, text in pieces:
        assert text == _LINES[start - 1 : end], (start, end)
    lines = rendered.splitlines()
    # The module head, trimmed of its trailing blank lines.
    assert "[lines 1-7]" in lines
    # The decorated definition starts at its first decorator (line 17).
    assert "[lines 17-22: target]" in lines
    # Everything between is marked, never silently closed up.
    assert "[... lines 8-16 not shown ...]" in lines
    assert lines[-1] == "[... lines 23-66 not shown ...]"


def test_the_slice_says_it_is_partial() -> None:
    """Codebase humility: an unshown line is unknown, not absent."""
    rendered = slice_symbols(_SRC, _PATH, ["target"])

    assert rendered is not None
    first = rendered.splitlines()[0]
    assert "not shown" in first
    assert "target" in first


def test_a_dotted_reference_slices_its_last_segment() -> None:
    rendered = slice_symbols(_SRC, _PATH, ["self.size"])

    assert rendered is not None
    assert "    def size(self):" in rendered.splitlines()


def test_several_symbols_in_one_file_render_as_one_slice() -> None:
    rendered = slice_symbols(_SRC, _PATH, ["target", "size"])

    assert rendered is not None
    lines = rendered.splitlines()
    assert "def target(x):" in lines
    assert "    def size(self):" in lines
    assert "    def other(self):" not in lines
    # One note, and imports appear once.
    assert sum("not shown" in line and "target" in line for line in lines) == 1
    assert lines.count("import os") == 1


def test_unsupported_language_cannot_be_sliced() -> None:
    assert slice_symbols("target = 1\n", "notes.txt", ["target"]) is None


def test_missing_binary_cannot_be_sliced() -> None:
    assert slice_symbols(_SRC, _PATH, ["target"], find_binary=lambda: None) is None


def test_a_failed_scan_cannot_be_sliced() -> None:
    assert (
        slice_symbols(
            _SRC,
            _PATH,
            ["target"],
            runner=lambda *_args: "not json",
            find_binary=lambda: "ast-grep",
        )
        is None
    )


def test_a_name_with_no_definition_cannot_be_sliced() -> None:
    assert slice_symbols(_SRC, _PATH, ["missing"]) is None


def test_one_unmatched_name_means_no_slice() -> None:
    """A slice that silently dropped one requested definition would be worse
    than the whole file, so every name must match."""
    assert slice_symbols(_SRC, _PATH, ["target", "missing"]) is None


def test_a_non_identifier_cannot_be_sliced() -> None:
    assert slice_symbols(_SRC, _PATH, ["pkg/mod.py"]) is None
    assert slice_symbols(_SRC, _PATH, []) is None


class TestSymbolContext:
    """The text to send: the slice when it pays, else the whole file."""

    def test_a_small_slice_is_sent(self) -> None:
        sent = symbol_context(_SRC, _PATH, ["target"])

        assert sent != _SRC
        assert count_tokens(sent) < SLICE_MAX_RATIO * count_tokens(_SRC)

    def test_a_slice_that_is_most_of_the_file_sends_the_whole_file(self) -> None:
        whole = "import os\n\n\ndef target(x):\n    return os.sep + x\n"

        assert symbol_context(whole, _PATH, ["target"]) == whole

    def test_anything_that_cannot_be_sliced_sends_the_whole_file(self) -> None:
        assert symbol_context(_SRC, _PATH, ["missing"]) == _SRC
        assert symbol_context(_SRC, "notes.txt", ["target"]) == _SRC
        assert symbol_context(_SRC, _PATH, ["target"], find_binary=lambda: None) == _SRC

    def test_the_ratio_is_a_real_fraction(self) -> None:
        assert 0 < SLICE_MAX_RATIO < 1


def test_typescript_decorators_ride_with_their_method() -> None:
    src = (
        'import { x } from "y";\n'  # 1
        "const LIMIT = 3;\n"  # 2
        "\n"  # 3
        "export class Box {\n"  # 4
        "  size = 1;\n"  # 5
        "\n"  # 6
        "  other(): number {\n"  # 7
        "    const a = 1;\n"  # 8
        "    const b = 2;\n"  # 9
        "    const c = 3;\n"  # 10
        "    const d = 4;\n"  # 11
        "    return a + b + c + d;\n"  # 12
        "  }\n"  # 13
        "\n"  # 14
        "  @memo()\n"  # 15
        "  target(): number {\n"  # 16
        "    return LIMIT;\n"  # 17
        "  }\n"  # 18
        "}\n"  # 19
    )

    rendered = slice_symbols(src, "src/box.ts", ["target"])

    assert rendered is not None
    lines = rendered.splitlines()
    for kept in ('import { x } from "y";', "const LIMIT = 3;", "export class Box {", "  @memo()"):
        assert kept in lines, kept
    assert "    const a = 1;" not in lines


def test_line_numbers_count_newlines_only() -> None:
    """ast-grep counts ``\\n`` lines. ``str.splitlines`` also breaks on a form
    feed or U+2028, which would shift every number after one."""
    src = _SRC.replace('NAMES = ("a", "b")', 'NAMES = ("a ", "b")  # \x0c page')

    rendered = slice_symbols(src, _PATH, ["target"])

    assert rendered is not None
    assert "[lines 17-22: target]" in rendered.split("\n")
    assert "def target(x):" in rendered.split("\n")


def test_a_name_defined_twice_in_one_piece_is_labelled_once() -> None:
    src = "import os\n\n\ndef twin():\n    return 1\ndef twin():\n    return 2\n" + "".join(
        f"\n\ndef pad_{i}(x):\n    return x + {i}\n" for i in range(12)
    )

    rendered = slice_symbols(src, _PATH, ["twin"])

    assert rendered is not None
    assert "[lines 1-7: twin]" in rendered.splitlines()


def test_a_field_decorator_is_never_attached_to_the_next_method() -> None:
    """``@Input() limit = 1;`` belongs to the field, not the method under it.
    Attached by line adjacency, it was elided with that method, and the field
    the target reads went with it."""
    src = (
        'import { Input } from "@angular/core";\n'  # 1
        "\n"  # 2
        "export class Box {\n"  # 3
        "  @Input() limit = 1;\n"  # 4
        "  other(): number {\n"  # 5
        "    const a = 1;\n"  # 6
        "    const b = 2;\n"  # 7
        "    const c = 3;\n"  # 8
        "    const d = 4;\n"  # 9
        "    const e = 5;\n"  # 10
        "    return a + b + c + d + e;\n"  # 11
        "  }\n"  # 12
        "\n"  # 13
        "  target(): number {\n"  # 14
        "    return this.limit;\n"  # 15
        "  }\n"  # 16
        "}\n"  # 17
    )

    rendered = slice_symbols(src, "src/box.ts", ["target"])

    assert rendered is not None
    lines = rendered.splitlines()
    assert "  @Input() limit = 1;" in lines
    assert "  target(): number {" in lines
    assert "    const a = 1;" not in lines


def test_a_rust_attribute_belongs_to_the_item_on_its_own_line() -> None:
    src = (
        "struct S;\n"  # 1
        "impl S {\n"  # 2
        "    #[allow(dead_code)] const A: u32 = 1;\n"  # 3
        "    fn go(&self) -> u32 {\n"  # 4
        "        let a = 1;\n"  # 5
        "        let b = 2;\n"  # 6
        "        let c = 3;\n"  # 7
        "        let d = 4;\n"  # 8
        "        a + b + c + d\n"  # 9
        "    }\n"  # 10
        "    #[inline]\n"  # 11
        "    fn two(&self) -> u32 { Self::A }\n"  # 12
        "}\n"  # 13
    )

    rendered = slice_symbols(src, "src/lib.rs", ["two"])

    assert rendered is not None
    lines = rendered.splitlines()
    assert "    #[allow(dead_code)] const A: u32 = 1;" in lines
    assert "    #[inline]" in lines
    assert "        let a = 1;" not in lines


def test_a_class_header_sharing_a_line_with_an_elided_method_is_kept() -> None:
    """The class header and a field share line 2 with ``other``'s opening. Eliding
    ``other`` by whole lines erased the class and its field with it."""
    src = (
        'import { x } from "y";\n'  # 1
        "export class Box { limit = 1; other(): number {\n"  # 2
        "    const a = 1;\n"  # 3
        "    const b = 2;\n"  # 4
        "    const c = 3;\n"  # 5
        "    const d = 4;\n"  # 6
        "    const e = 5;\n"  # 7
        "    const f = 6;\n"  # 8
        "    return a + b + c + d + e + f;\n"  # 9
        "  }\n"  # 10
        "  target(): number { return this.limit; }\n"  # 11
        "}\n"  # 12
    )

    rendered = slice_symbols(src, "src/box.ts", ["target"])

    assert rendered is not None
    lines = rendered.splitlines()
    assert "export class Box { limit = 1; other(): number {" in lines
    assert "  target(): number { return this.limit; }" in lines
    assert "    const a = 1;" not in lines


def test_module_code_sharing_a_line_with_an_elided_function_is_kept() -> None:
    src = (
        "function other() {\n"  # 1
        + "".join(f"  const v{i} = {i};\n" for i in range(8))  # 2-9
        + "  return 0;\n"  # 10
        "} const LIMIT = 2;\n"  # 11
        "\n"  # 12
        "function target() {\n"  # 13
        "  return LIMIT;\n"  # 14
        "}\n"  # 15
    )

    rendered = slice_symbols(src, "src/a.js", ["target"])

    assert rendered is not None
    lines = rendered.splitlines()
    assert "} const LIMIT = 2;" in lines
    assert "  const v3 = 3;" not in lines


def test_a_decorated_blocks_own_opening_line_is_never_shared() -> None:
    """The decorator rule only matches when everything between a decorator and
    its owner is more decorators or comments, so text before the owner on its
    own line always belongs to the block. Checking that line for leading code
    would keep ``/* why */ other() {`` and leak a slice of an elided body."""
    src = (
        'import { A } from "a";\n'  # 1
        "export class Box {\n"  # 2
        "  @A()\n"  # 3
        "  /* why */ other(): number {\n"  # 4
        + "".join(f"    const v{i} = {i};\n" for i in range(8))  # 5-12
        + "    return 0;\n"  # 13
        "  }\n"  # 14
        "  target(): number { return 1; }\n"  # 15
        "}\n"  # 16
    )

    rendered = slice_symbols(src, "src/box.ts", ["target"])

    assert rendered is not None
    lines = rendered.splitlines()
    assert "  @A()" not in lines
    assert "  /* why */ other(): number {" not in lines
    assert "export class Box {" in lines
    assert "  target(): number { return 1; }" in lines


# ---------------------------------------------------------------------------
# File outlines: a whole-file request answered with signatures, not bodies
# ---------------------------------------------------------------------------

_OUTLINE_PATH = "pkg/service.py"


def _service_source(functions: int = 14, body_lines: int = 12) -> str:
    """A Python module well over the outline threshold, its bulk in bodies."""
    head = (
        '"""Service module."""\n'
        "\n"
        "import os\n"
        "from typing import Final\n"
        "\n"
        "LIMIT: Final = 10\n"
        "\n"
        "\n"
        "class Store:\n"
        '    """Holds rows."""\n'
        "\n"
        "    capacity = 4\n"
        "\n"
        "    def put(self,\n"
        "            row):\n"
        '        """Store one row.\n'
        "\n"
        "        Rows past capacity are refused.\n"
        '        """\n'
        + "".join(f"        step_{i} = row + {i}\n" for i in range(body_lines))
        + "        return row\n"
    )
    body = "".join(
        f"\n\ndef handler_{n}(request, limit=LIMIT):\n"
        f'    """Handle request kind {n}."""\n'
        + "".join(
            f"    value_{i} = request.get('field_{i}', {i}) * {n}\n" for i in range(body_lines)
        )
        + "    return value_0\n"
        for n in range(functions)
    )
    return head + body


class TestFileOutline:
    """``outline_context``: the outline of a file asked for by path, or the
    whole file when an outline would not pay."""

    def test_an_outline_keeps_signatures_docstrings_imports_and_constants(self) -> None:
        from lgtmaybe.engine.symbol_slice import outline_context

        src = _service_source()
        sent = outline_context(src, _OUTLINE_PATH)

        lines = sent.splitlines()
        for kept in (
            "import os",
            "from typing import Final",
            "LIMIT: Final = 10",
            "class Store:",
            '    """Holds rows."""',
            "    capacity = 4",
            "    def put(self,",
            "            row):",
            '        """Store one row.',
            "        Rows past capacity are refused.",
            "def handler_3(request, limit=LIMIT):",
            '    """Handle request kind 3."""',
        ):
            assert kept in lines, kept
        for cut in ("        step_0 = row + 0", "    value_5 = request.get('field_5', 5) * 3"):
            assert cut not in lines, cut

    def test_every_kept_line_carries_its_real_number_and_cuts_are_marked(self) -> None:
        from lgtmaybe.engine.symbol_slice import outline_context

        src = _service_source()
        sent = outline_context(src, _OUTLINE_PATH)
        source_lines = src.splitlines()

        pieces = _pieces(sent)
        assert pieces
        for start, end, text in pieces:
            assert text == source_lines[start - 1 : end], (start, end)
        # The bodies are cut to markers stating the lines they hide.
        signature = source_lines.index("def handler_3(request, limit=LIMIT):") + 1
        body_first = signature + 2  # past the one-line docstring
        body_last = body_first + 12  # twelve assignments and the return
        markers = [
            match.groups()
            for match in map(_ELIDED.match, sent.splitlines())
            if match and int(match.group(1)) == body_first
        ]
        # The cut runs to the body's end, plus the blank lines before the next
        # definition, which are never worth a piece of their own.
        assert len(markers) == 1
        assert body_last <= int(markers[0][1]) <= body_last + 2

    def test_the_outline_says_it_is_partial_and_how_to_read_a_body(self) -> None:
        from lgtmaybe.engine.symbol_slice import outline_context

        lead = outline_context(_service_source(), _OUTLINE_PATH).splitlines()[0]

        assert lead.startswith("[Outline of pkg/service.py")
        assert "not shown" in lead
        assert "do not assume" in lead
        assert "pkg/service.py::" in lead

    def test_an_outline_without_a_further_round_names_no_drill_down(self) -> None:
        from lgtmaybe.engine.symbol_slice import outline_context

        lead = outline_context(_service_source(), _OUTLINE_PATH, drill_down=False).splitlines()[0]

        assert "::" not in lead

    def test_a_requested_body_is_shown_in_full(self) -> None:
        from lgtmaybe.engine.symbol_slice import outline_context

        sent = outline_context(_service_source(), _OUTLINE_PATH, ["handler_3"])

        lines = sent.splitlines()
        assert "    value_5 = request.get('field_5', 5) * 3" in lines
        assert "    value_5 = request.get('field_5', 5) * 4" not in lines
        assert "handler_3" in lines[0]

    def test_a_small_file_is_sent_whole(self) -> None:
        from lgtmaybe.engine.symbol_slice import OUTLINE_MIN_TOKENS, outline_context

        assert count_tokens(_SRC) <= OUTLINE_MIN_TOKENS
        assert outline_context(_SRC, _PATH) == _SRC

    def test_an_outline_that_saves_too_little_sends_the_whole_file(self) -> None:
        """Short bodies leave little to cut: the outline would be most of the
        file, so the whole file is sent and no hop is spent drilling down."""
        from lgtmaybe.engine.symbol_slice import OUTLINE_MIN_TOKENS, outline_context

        src = _service_source(functions=60, body_lines=1)
        assert count_tokens(src) > OUTLINE_MIN_TOKENS

        assert outline_context(src, _OUTLINE_PATH) == src

    def test_anything_that_cannot_be_outlined_is_sent_whole(self) -> None:
        from lgtmaybe.engine.symbol_slice import outline_context

        src = _service_source()
        assert outline_context(src, "pkg/service.txt") == src
        assert outline_context(src, _OUTLINE_PATH, find_binary=lambda: None) == src
        assert (
            outline_context(
                src,
                _OUTLINE_PATH,
                runner=lambda *_args: "not json",
                find_binary=lambda: "ast-grep",
            )
            == src
        )
        # A requested body with no definition here: never a silent loss.
        assert outline_context(src, _OUTLINE_PATH, ["missing"]) == src

    def test_a_typescript_outline_cuts_bodies_and_keeps_braces(self) -> None:
        from lgtmaybe.engine.symbol_slice import outline_context

        src = 'import { db } from "./db";\n\nexport const LIMIT = 10;\n' + "".join(
            f"\n/** Handle kind {n}. */\nexport function handle{n}(req: Request): number {{\n"
            + "".join(f"  const v{i} = req.field{i} * {n};\n" for i in range(12))
            + "  return v0;\n}\n"
            for n in range(24)
        )

        sent = outline_context(src, "src/handlers.ts")

        lines = sent.splitlines()
        for kept in (
            'import { db } from "./db";',
            "export const LIMIT = 10;",
            "/** Handle kind 3. */",
            "export function handle3(req: Request): number {",
            "}",
        ):
            assert kept in lines, kept
        assert "  const v4 = req.field4 * 3;" not in lines
        for start, end, text in _pieces(sent):
            assert text == src.splitlines()[start - 1 : end]

    def test_a_go_outline_keeps_doc_comments_and_signatures(self) -> None:
        from lgtmaybe.engine.symbol_slice import outline_context

        src = 'package svc\n\nimport "fmt"\n' + "".join(
            f"\n// Handle{n} handles kind {n}.\nfunc Handle{n}(r Request) int {{\n"
            + "".join(f"\tv{i} := r.Field{i} * {n}\n" for i in range(12))
            + '\tfmt.Println("done")\n\treturn v0\n}\n'
            for n in range(24)
        )

        sent = outline_context(src, "svc/handlers.go")

        lines = sent.splitlines()
        for kept in ('import "fmt"', "// Handle3 handles kind 3.", "func Handle3(r Request) int {"):
            assert kept in lines, kept
        assert "\tv4 := r.Field4 * 3" not in lines


class TestOutlineViews:
    """What a file too big for the retrieval budget can still send: its
    outline with the bodies the diff names, else the bare outline."""

    def test_the_bodies_the_diff_references_come_first(self) -> None:
        from lgtmaybe.engine.symbol_slice import outline_views

        views = outline_views(_service_source(), _OUTLINE_PATH, {"handler_3", "unknown"})

        assert len(views) == 2
        rich, bare = views
        assert "    value_5 = request.get('field_5', 5) * 3" in rich.splitlines()
        assert "    value_5 = request.get('field_5', 5) * 3" not in bare.splitlines()
        assert count_tokens(bare) < count_tokens(rich)

    def test_no_referenced_definition_gives_the_bare_outline_alone(self) -> None:
        from lgtmaybe.engine.symbol_slice import outline_views

        views = outline_views(_service_source(), _OUTLINE_PATH, {"unknown"})

        assert len(views) == 1
        assert "::" not in views[0].splitlines()[0]

    def test_nothing_when_the_file_cannot_be_outlined(self) -> None:
        from lgtmaybe.engine.symbol_slice import outline_views

        assert outline_views(_service_source(), "pkg/service.txt", {"handler_3"}) == []


def test_a_scan_that_times_out_sends_the_whole_file(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """The outline scan runs under the ast-grep timeout. A scan that times out
    or errors must degrade to the whole file, never raise into the hop."""
    import subprocess

    from lgtmaybe.engine import astgrep
    from lgtmaybe.engine.symbol_slice import outline_context

    def timeout(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise subprocess.TimeoutExpired(cmd="ast-grep", timeout=60)

    monkeypatch.setattr(astgrep.subprocess, "run", timeout)
    src = _service_source()

    assert outline_context(src, _OUTLINE_PATH) == src
    assert outline_context(src, _OUTLINE_PATH, runner=lambda *_args: "") == src
