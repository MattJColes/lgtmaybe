"""Related-test discovery: existing tests that reference the functions a diff changes.

Reflection keeps a "missing test" finding only when the test file is in front of
it, because coverage usually lives in a file the diff never touched. So a real
coverage gap ("``parse`` now strips its input, and nothing pins that") is pruned
as an unverifiable absence claim. With ``related_tests`` on (the default), the
engine finds those files itself and shows them to the tests lens and the auditor:

1. :func:`changed_symbols`: the names of the functions whose bodies the diff
   changes, from ast-grep over the head text (``boundaries.named_definitions``,
   the one language table in ``astgrep.py``; never a second AST stack).
2. :func:`discover_related_tests`: a name search over the corpus
   (``astgrep.build_reference_search``) narrowed to test files by
   :func:`is_test_path`, then a bounded, redacted read of the unchanged ones,
   wrapped as its own untrusted block (``injection.wrap_related_tests``).

The corpus is the trusted base checkout on GitHub (``SupportsBaseCheckout``) or
the local worktree for ``lgtmaybe review``: parsed and read, never executed, and
never the PR head. A forge with no base checkout wires no corpus, so nothing is
searched and the prompt is unchanged. The model still decides what a test means:
a refactor leaves an unchanged test correct, a behaviour change leaves it pinning
the old behaviour. Best-effort end to end: any failure yields no block.
"""

from __future__ import annotations

import functools
from collections import Counter
from collections.abc import Callable, Collection, Mapping, Sequence
from pathlib import PurePosixPath
from typing import NamedTuple

from lgtmaybe.core.diffparse import split_by_file, walk_diff
from lgtmaybe.core.logging import get_logger

from .astgrep import (
    AstGrepRunner,
    ReferenceSearch,
    RootProvider,
    _find_binary,
    block_kinds_for_path,
    build_reference_search,
)
from .boundaries import BoundaryRunner, named_definitions
from .compress import count_tokens
from .injection import wrap_related_tests
from .redact import redact
from .retrieve import FileFetcher
from .worktree import worktree_file_fetcher

_log = get_logger(__name__)

# How many changed functions one review searches for. Each is a name in one
# regex per language, so the cap bounds the prompt lines, not the scans.
MAX_CHANGED_SYMBOLS = 8
# How many related test files are read into the block, mirroring
# `retrieve.MAX_FETCH_FILES`: enough for the tests that pin a function, too few
# to drag a test suite into every tests-lens call.
MAX_RELATED_TEST_FILES = 3
_MAX_RELATED_TEST_TOKENS = 4_000
# Reads attempted before giving up: a file over the budget is skipped, but a
# common name can match hundreds of tests, and each skip is a disk read.
_MAX_READ_ATTEMPTS = MAX_RELATED_TEST_FILES * 3
# Paths named per symbol line before summarising the rest.
_MAX_LISTED = 5

# The test-file heuristics, in one place. A path is a test when any directory on
# it is a conventional test root, or its file name follows a language's test
# naming convention.
_TEST_DIRS = frozenset({"test", "tests", "__tests__", "spec", "testing"})
_TEST_PREFIXES = ("test_",)  # pytest
_TEST_SUFFIXES = (
    "_test.py",  # pytest
    "_test.go",  # go test
    "_test.rb",  # minitest
    "_spec.rb",  # rspec
    "test.java",  # JUnit: FooTest.java
    "tests.java",  # JUnit: FooTests.java
)
# Jest / Vitest / Mocha: foo.test.ts, foo.spec.tsx, ...
_TEST_INFIXES = (".test.", ".spec.")


def is_test_path(path: str) -> bool:
    """Whether *path* looks like a test file, by directory or file-name convention."""
    pure = PurePosixPath(path.replace("\\", "/"))
    if any(part in _TEST_DIRS for part in pure.parts[:-1]):
        return True
    name = pure.name.lower()
    return (
        (name.startswith(_TEST_PREFIXES) and name.endswith(".py"))
        or name.endswith(_TEST_SUFFIXES)
        or any(infix in name for infix in _TEST_INFIXES)
    )


def _changed_head_lines(patch: str) -> list[int]:
    """The head-file lines *patch* changes: added lines, and the line above a cut.

    A deleted line has no head line of its own. The head line just above the cut
    is the one that sits inside the same function, unless the cut removed the
    function's first line, which changes the function anyway.
    """
    lines: list[int] = []
    for _path, kind, _old, new, _text in walk_diff(patch):
        if kind == "+":
            lines.append(new)
        elif kind == "-":
            lines.append(max(1, new - 1))
    return lines


def _enclosing_names(lines: Sequence[int], defs: Sequence[tuple[str, int, int]]) -> list[str]:
    """The innermost definition around each changed line, in file order.

    A dunder method (``__init__``) gives way to the definition around it: tests
    name the class, never ``__init__``.
    """
    hits: dict[str, int] = {}
    for line in lines:
        around = sorted(
            (d for d in defs if d[1] <= line <= d[2]), key=lambda d: (d[1], -d[2]), reverse=True
        )
        named = next((d for d in around if not d[0].startswith("__")), None)
        if named is not None:
            hits.setdefault(named[0], named[1])
    return sorted(hits, key=lambda name: hits[name])


def changed_symbols(
    diff: str,
    file_contents: Mapping[str, str],
    *,
    runner: BoundaryRunner | None = None,
    find_binary: Callable[[], str | None] = _find_binary,
) -> dict[str, list[str]]:
    """``{path: [function names]}`` for the functions whose bodies *diff* changes.

    Only non-test files with head text in a language ast-grep's table supports;
    capped at :data:`MAX_CHANGED_SYMBOLS` names in diff order. ``{}`` when nothing
    qualifies or ast-grep is missing.
    """
    out: dict[str, list[str]] = {}
    total = 0
    for path, patch in split_by_file(diff, []):
        if total >= MAX_CHANGED_SYMBOLS:
            break
        text = file_contents.get(path)
        if not text or is_test_path(path) or block_kinds_for_path(path) is None:
            continue
        defs = named_definitions(text, path, runner=runner, find_binary=find_binary)
        names = _enclosing_names(_changed_head_lines(patch), defs)[: MAX_CHANGED_SYMBOLS - total]
        if names:
            out[path] = names
            total += len(names)
    return out


class ReferenceCorpus(NamedTuple):
    """Where related tests are searched for and read from: one trusted tree."""

    #: ``(language, names) -> {name: [paths using it]}``.
    search: ReferenceSearch
    #: Read-only text of one repository-relative path, or None.
    read: FileFetcher


def build_reference_corpus(
    get_root: RootProvider,
    *,
    runner: AstGrepRunner | None = None,
    find_binary: Callable[[], str | None] = _find_binary,
) -> ReferenceCorpus | None:
    """The corpus rooted at ``get_root()`` (resolved once, lazily), or None.

    None when ast-grep is not installed, so the engine searches nothing. The root
    is the trusted base checkout (GitHub) or the local worktree: never the PR head.
    """
    root_once = functools.cache(get_root)
    search = build_reference_search(root_once, runner=runner, find_binary=find_binary)
    if search is None:
        return None

    @functools.cache
    def reader() -> FileFetcher | None:
        root = root_once()
        return worktree_file_fetcher(root) if root is not None else None

    def read(path: str) -> str | None:
        fetch = reader()
        return fetch(path) if fetch is not None else None

    return ReferenceCorpus(search=search, read=read)


def _plural(count: int) -> str:
    return f"{count} test file" if count == 1 else f"{count} test files"


def _listed(paths: Sequence[str]) -> str:
    shown = ", ".join(paths[:_MAX_LISTED])
    rest = len(paths) - _MAX_LISTED
    return f"{shown}, and {rest} more" if rest > 0 else shown


def _symbol_line(name: str, source: str, tests: Sequence[str], changed: Collection[str]) -> str:
    """One manifest line: which test files reference *name*, and which changed."""
    if not tests:
        return f"- `{name}` ({source}) is referenced by no test file."
    touched = [path for path in tests if path in changed]
    if not touched:
        status = "none changed in this PR"
    else:
        status = f"{len(touched)} changed in this PR ({_listed(touched)})"
    count = _plural(len(tests))
    return f"- `{name}` ({source}) is referenced by {count}, {status}: {_listed(tests)}"


def _search_all(
    symbols: Mapping[str, Sequence[str]], corpus: ReferenceCorpus
) -> dict[tuple[str, str], list[str]]:
    """``{(source path, name): [test paths]}``, one search per language."""
    by_language: dict[str, list[str]] = {}
    for path, names in symbols.items():
        spec = block_kinds_for_path(path)
        if spec is not None:
            by_language.setdefault(spec[0], []).extend(names)
    found: dict[str, dict[str, list[str]]] = {
        language: corpus.search(language, list(dict.fromkeys(names)))
        for language, names in by_language.items()
    }
    out: dict[tuple[str, str], list[str]] = {}
    for path, names in symbols.items():
        spec = block_kinds_for_path(path)
        refs = found.get(spec[0], {}) if spec is not None else {}
        for name in names:
            out[(path, name)] = [p for p in refs.get(name, []) if is_test_path(p)]
    return out


def _read_tests(
    candidates: Sequence[str],
    corpus: ReferenceCorpus,
    lines: Sequence[str],
    budget_tokens: int,
    max_files: int,
) -> tuple[str, list[str]] | None:
    """Count the final wrapped text so paths and escaped markers also fit."""
    manifest = redact(
        "Changed functions, and the test files that reference them by name:\n" + "\n".join(lines)
    )
    block = wrap_related_tests(manifest)
    if count_tokens(lens_block(block, "")) > budget_tokens:
        return None
    shown: list[str] = []
    body = manifest
    for path in candidates[:_MAX_READ_ATTEMPTS]:
        if len(shown) >= max_files:
            break
        raw = corpus.read(path)
        if not raw:
            continue
        text = redact(raw)
        if count_tokens(text) > budget_tokens:
            continue
        candidate = f"{body}\n\n--- {redact(path)} ---\n{text}"
        wrapped = wrap_related_tests(candidate)
        if count_tokens(lens_block(wrapped, "")) <= budget_tokens:
            body, block = candidate, wrapped
            shown.append(path)
    _log.info("related tests found", extra={"symbols": len(lines), "shown": sorted(shown)})
    return block, shown


def discover_related_tests(
    symbols: Mapping[str, Sequence[str]],
    corpus: ReferenceCorpus,
    *,
    changed_files: Collection[str],
    budget_tokens: int,
    max_files: int = MAX_RELATED_TEST_FILES,
    shown_sources: set[str] | None = None,
) -> str | None:
    """The wrapped related-tests block for *symbols*, or None when there is none.

    One manifest line per symbol, then the redacted text of the unchanged test
    files that reference the most symbols, within *budget_tokens* and
    *max_files*. A changed test file is named but not read: its head text is
    already in the diff, and the base copy would be stale. None when no test file
    references any symbol (zero bytes), or on any failure.
    """
    if not symbols:
        return None
    try:
        refs = _search_all(symbols, corpus)
        if not any(refs.values()):
            return None
        changed = set(changed_files)
        lines = [_symbol_line(name, path, tests, changed) for (path, name), tests in refs.items()]
        weight = Counter(p for tests in refs.values() for p in set(tests) if p not in changed)
        candidates = sorted(weight, key=lambda p: (-weight[p], p))
        result = _read_tests(
            candidates, corpus, lines, min(budget_tokens, _MAX_RELATED_TEST_TOKENS), max_files
        )
        if result is None:
            return None
        block, shown = result
        if shown_sources is not None:
            shown_sources.update(
                path for (path, _), paths in refs.items() if set(shown).intersection(paths)
            )
        return block
    except Exception:
        # Best-effort: a broken corpus must never fail or change the review.
        _log.warning("related-test discovery failed; reviewing without it", exc_info=True)
        return None


# Trusted lead-in, outside the wrapper, on the tests lens's own block. It frames
# the evidence the same way reflection's rule (c) does: say what is not pinned,
# never predict that a test passes or fails.
LENS_LEAD = (
    "Existing tests that reference the functions this change modifies are listed "
    "below. A filename alone cannot establish coverage or a gap. Use shown tests instead "
    "of guessing: if the change keeps behaviour (a refactor), those tests still pin "
    "it and need no finding; if it changes behaviour and no test shown here or in "
    "the diff asserts the new behaviour, that is a coverage gap. Report it on the "
    "changed line, naming the test file that should pin it. Say what is not pinned; "
    "never claim a test will pass or fail when run."
)


def lens_block(block: str, user_block: str) -> str:
    """*user_block* with the related-tests evidence ahead of it."""
    return f"{LENS_LEAD}\n\n{block}\n\n{user_block}"
