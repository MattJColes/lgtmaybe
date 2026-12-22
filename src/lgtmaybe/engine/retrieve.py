"""Bounded, read-only retrieval for deferred reflection verdicts.

When the auditor (``engine/reflect.py``) would drop a finding ONLY because it
cannot see a file or definition the finding depends on, it DEFERS instead of
dropping: it names the file path(s) it needs. The engine fetches that text
**read-only** (never a checkout, never executing PR code — fork-safe), redacts
it, and the auditor re-judges with it in context.

This module is the fetch half: ``resolve_needs`` turns a list of requested paths
into a ``{path: redacted_text}`` map, bounded by a token budget and a file count
so a malicious or runaway ``needs`` list can't pull the whole repo. The recheck
loop and its hop cap live in ``reflect.py``; the hard stops it relies on
(``MAX_HOPS``, ``MAX_FETCH_FILES``) are defined here.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from lgtmaybe.core.diffparse import walk_diff

from .astgrep import SymbolResolver, block_kinds_for_path, symbol_name
from .boundaries import definition_outline
from .compress import count_tokens
from .redact import redact
from .symbol_slice import render_slice, symbol_context

# A read-only file reader: path → file text, or None when it can't be fetched
# (missing, deleted, an API/disk error). The ONLY I/O the resolver performs — it
# is injected, so there is no checkout/exec path for an attacker diff to reach.
FileFetcher = Callable[[str], "str | None"]
# (redacted file text, repo path, symbol needs) -> the text to send for them: a
# slice holding their definitions, or the whole text when slicing doesn't pay.
# Injected so tests can pin the accounting without ast-grep.
SymbolSlicer = Callable[[str, str, Sequence[str]], str]
# (redacted file text, repo path, symbol needs) -> the text to send for a path
# need: the file's outline with those symbols' bodies kept, or the whole text
# when an outline doesn't pay (``symbol_slice.outline_context``).
Outliner = Callable[[str, str, Sequence[str]], str]
# (redacted file text, repo path) -> what to try, best first, for a file too big
# to send whole (``symbol_slice.outline_views``).
OversizeViews = Callable[[str, str], Sequence[str]]

# The coverage-map entry (``resolve_needs``'s ``sliced``) saying a path was shown
# as an outline. Neither a path nor an identifier, so it never collides with a
# symbol need.
OUTLINED = "<outline>"

# Bounded escalation. At most MAX_HOPS recheck rounds (the auditor re-judges with
# newly fetched files), and at most MAX_FETCH_FILES files pulled in total — the
# hard stops that keep a deferral from looping or fetching the whole repo.
MAX_HOPS = 2
MAX_FETCH_FILES = 5


def local_file_fetcher(root: Path) -> FileFetcher:
    """A ``FileFetcher`` reading files out of the workspace under *root*.

    Read a repository-relative path, return None when it isn't readable. Written
    once here, beside the resolver that consumes it, because two copies of a
    containment check are two places for it to drift.

    Containment is the only rule it applies: it reads ignored files and git
    metadata too. A caller that puts the text in a prompt takes one of the
    fetchers in ``engine.worktree``, which wrap this one.
    """
    resolved_root = root.resolve()

    def read(path: str) -> str | None:
        try:
            target = (resolved_root / path).resolve()
            if not target.is_relative_to(resolved_root):
                return None
            return target.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None

    return read


def split_symbol_need(need: str) -> tuple[str, str] | None:
    """``(path, name)`` for a ``path::name`` need, or None for any other need.

    The path half must look like a file: a directory part, or a source
    extension the slicer reads. A language's own ``::`` paths (Rust's
    ``std::io::Read``, C++'s ``Foo::bar``, even ``Foo.Bar::baz``) stay symbol
    needs and go to the symbol resolver.
    """
    path, sep, name = need.strip().partition("::")
    # Keep nested owners out of the file path and use the slicer's dotted form.
    name = name.replace("::", ".")
    path = path.strip()
    if not sep or not path or symbol_name(name) is None:
        return None
    if "/" not in path and "\\" not in path and block_kinds_for_path(path) is None:
        return None
    return path, name.strip()


def redacted_cost(raw: str) -> int:
    """What accepting *raw* would cost against a budget: its redacted token count.

    The same two steps ``resolve_needs`` takes before charging a file, so a caller
    asking "would this file have fit on its own?" (the spec lens, deciding whether
    to report a spec as unfit) gets exactly the number the loader charged for it.
    """
    return count_tokens(redact(raw))


def resolve_needs(
    needs: list[str],
    fetch_file: FileFetcher,
    *,
    already: set[str],
    budget_tokens: int,
    max_files: int,
    resolve_symbol: SymbolResolver | None = None,
    resolve_module: Callable[[str], str | None] | None = None,
    slicer: SymbolSlicer = symbol_context,
    sliced: dict[str, list[str]] | None = None,
    outliner: Outliner | None = None,
    oversize: OversizeViews | None = None,
    batch: Sequence[tuple[str, str]] = (),
    heads: dict[str, str] | None = None,
) -> dict[str, str]:
    """Fetch the requested *needs* read-only, redacted, within budget.

    For each requested entry not already grounded (``already``), call
    ``fetch_file`` (the one injected read-only I/O path), redact the text, and
    accept it while the running token total stays under ``budget_tokens`` and the
    accepted count stays under ``max_files``. Entries that resolve to ``None``/empty,
    that don't fit the remaining budget, or that exceed the file cap are skipped.

    A ``needs`` entry that isn't a fetchable path (the auditor named a SYMBOL, not a
    file) used to dead-end here. When ``resolve_symbol`` is supplied (ast-grep,
    ``engine/astgrep.py``), such an entry is mapped to the file(s) that DEFINE the
    symbol and those are fetched through the same ``fetch_file`` — so the symbol
    path reuses the one audited, read-only I/O boundary (and its redaction), never a
    second one. De-duplicates so a repeated path or symbol→file costs one fetch.

    Only a missing literal path can use ``resolve_module``. The inferred path
    goes through the same file reader, redaction, outline and budget checks.

    A symbol's file is not sent whole: ``slicer`` (``symbol_slice.symbol_context``)
    cuts it to the definition plus its imports, module-level lines and enclosing
    class lines, or keeps it whole when slicing can't be done or doesn't pay. The
    WHOLE file is redacted before it is sliced, so a span boundary can never split
    a secret past the patterns. Several symbols in one file share one entry (one
    file slot, re-sliced for all of them), and a later path need for that file
    upgrades it to the whole file. The budget is charged what is actually sent.
    Returns ``{path: redacted_text}``, keyed by the real repo path either way.

    ``sliced`` carries that partial coverage across calls (reflection's hops): on
    the way in, the paths already shown only as slices, each with the symbol
    needs its slice holds; on the way out, updated with what this call returns
    (a slice records its needs, a whole file drops its entry). A path in it is
    NOT blocked by ``already``, because only part of it was shown: a later
    symbol from that file re-slices it for every symbol so far, and a path need
    upgrades it to the whole file. Without this, a second symbol from a sliced
    file resolved to nothing and the finding waiting on it was dropped.

    A ``path::name`` need asks for one definition in a named file: it slices
    that file for that name, with no symbol resolver.

    ``outliner`` (reflection's first fetch hop, which has a hop after it) makes
    a path need send the file's OUTLINE: its signatures and docstrings, bodies
    cut (``symbol_slice.outline_context``), with the bodies of any symbols
    already sliced from it kept. A ``path::name`` in the same call keeps that
    body inside the outline. The coverage map records :data:`OUTLINED`, so a
    later call's ``path::name`` slices it and a later bare path need upgrades
    it to the whole file: asking again for a file shown as an outline insists
    on all of it. An outline that would not pay is the whole file, recorded as
    whole.

    ``oversize`` (mid-review retrieval, which has no further hop) is tried only
    when a path need's whole file does not fit the remaining budget: its first
    view that fits is sent instead of nothing. A file that fits is sent whole
    exactly as before.

    A lens may supply its batch and its reviewed head texts. These paths
    remain blocked for whole reads. A requested definition outside the hunks
    can use spare space after the normal cross-file requests.
    """
    out: dict[str, str] = {}
    costs: dict[str, int] = {}
    used = 0
    seen: set[str] = set()
    fetched: dict[str, str | None] = {}
    # Paths shown only as slices, with the needs each was sliced for: the
    # caller's earlier coverage, then every slice accepted here. A path need
    # accepts the whole file and drops its entry.
    slices: dict[str, list[str]] = {path: list(names) for path, names in (sliced or {}).items()}
    # Only what was shown WHOLE blocks a refetch.
    blocked = already - slices.keys()
    partial: dict[str, set[str]] = {}

    def request_hidden(path: str, name: str) -> None:
        # A dotted owner cannot be checked by matching only the last segment.
        if heads and path in heads and path in blocked and symbol_name(name) == name:
            partial.setdefault(path, set()).add(name)

    # Paths this call answered with an outline: a body asked for beside one is
    # kept inside it (see ``accept_symbol``).
    outlined_here: set[str] = set()

    def prefetch(paths: Iterable[str]) -> None:
        """Fetch *paths* concurrently into the raw cache, once each.

        Only the I/O is overlapped. Acceptance below still walks `needs` in
        order, so the token budget and file cap allocate exactly as they did
        when each fetch blocked — the same `needs` list must always resolve to
        the same files, whatever order the responses happen to land in.

        The pool is as wide as the wave, which the walks already slice to the
        remaining ``max_files`` headroom — so a long `needs` list can never open
        a connection per entry.
        """
        todo = [p for p in dict.fromkeys(paths) if p not in seen and p not in blocked]
        if not todo:
            return
        seen.update(todo)
        with ThreadPoolExecutor(max_workers=len(todo)) as pool:
            fetched.update(zip(todo, pool.map(fetch_file, todo), strict=True))

    def charge(path: str, text: str) -> bool:
        """Put *text* in as *path*'s entry if the budget allows, replacing any.

        A replacement is charged the difference, so re-slicing a file for a
        second symbol, or upgrading a slice to the whole file, costs only what
        it adds.
        """
        nonlocal used
        cost = count_tokens(text)
        delta = cost - costs.get(path, 0)
        if used + delta > budget_tokens:
            return False  # would blow the per-hop budget — keep what is there
        out[path] = text
        costs[path] = cost
        used += delta
        return True

    def accept(path: str) -> bool:
        """Take an already-fetched *path* whole into *out*, respecting the caps.

        False when it was not fetched, is already in whole, or would blow the
        budget. An entry that is only a symbol slice is upgraded: the path need
        asked for the whole file.
        """
        if path in out and path not in slices:
            return False
        if path not in out and len(out) >= max_files:
            return False  # a new entry needs a file slot
        raw = fetched.get(path)
        if not raw:
            return False
        redacted = redact(raw)
        names = slices.get(path, [])
        if outliner is not None and OUTLINED not in names:
            # A first request for the file: its outline, keeping the bodies of
            # any symbols already sliced from it.
            symbols = [name for name in names if name != OUTLINED]
            outlined = outliner(redacted, path, symbols)
            if outlined != redacted:
                if not charge(path, outlined):
                    return False
                slices[path] = [OUTLINED, *symbols]
                outlined_here.add(path)
                return True
        if charge(path, redacted):
            slices.pop(path, None)
            return True
        for view in oversize(redacted, path) if oversize is not None else ():
            if charge(path, view):
                slices[path] = [OUTLINED]
                return True
        return False

    def accept_symbol(path: str, need: str) -> bool:
        """Take *path* into *out* sliced for *need* and every earlier symbol in it."""
        if path in out and path not in slices:
            return False  # already in whole: nothing to add
        if path not in out and len(out) >= max_files:
            return False  # a new entry needs a file slot
        names = slices.get(path, [])
        if need in names:
            return True  # its slice already holds this symbol
        raw = fetched.get(path)
        if not raw:
            return False
        names = [*names, need]
        symbols = [name for name in names if name != OUTLINED]
        # Redact the WHOLE file, then slice: never the other way round.
        redacted = redact(raw)
        # An outline this same call sent keeps the body inside it: the path
        # and the body were asked for together. An outline from an earlier
        # call was already read, so the body comes as a slice.
        if path in outlined_here and outliner is not None:
            text = outliner(redacted, path, symbols)
        else:
            text = slicer(redacted, path, symbols)
        if not charge(path, text):
            return False
        if text == redacted:
            slices.pop(path, None)  # it did not pay: the whole file went
        else:
            slices[path] = names
        return True

    def take_symbol(need: str) -> None:
        """Resolve *need* to its defining files and take each sliced for it.

        A file already sliced for another symbol is re-sliced in place, which
        takes no new file slot, so it happens even at the cap. New files go in
        cap-sized waves, so a symbol with many definitions can't burst fetches
        for files that could never be accepted, and an unfetchable candidate
        doesn't end the search early.
        """
        assert resolve_symbol is not None
        # A file whose slice already holds this symbol has nothing new to give.
        paths = list(dict.fromkeys(resolve_symbol(need)))
        if len(paths) == 1:
            request_hidden(paths[0], need)
        candidates = [p for p in paths if p not in blocked and need not in slices.get(p, ())]
        for path in candidates:
            if path in slices and path in out:
                accept_symbol(path, need)
        pending = [p for p in candidates if p not in out]
        while pending and len(out) < max_files:
            width = max_files - len(out)
            wave, pending = pending[:width], pending[width:]
            prefetch(wave)
            for path in wave:
                accept_symbol(path, need)

    # Copied, not aliased: the slicing below rebinds rather than mutates, so
    # aliasing would work today — but it would make that an invariant a later
    # `pending.pop(0)` could silently break, corrupting the caller's list. The
    # lists here are bounded by the auditor's `needs`, so the copy is not worth
    # reasoning about.
    # De-duplicated too: a path named twice in one list is one request, never
    # an insistence that upgrades its outline.
    pending = list(dict.fromkeys(needs))
    while pending:
        width = max_files - len(out)
        at_cap = width <= 0
        if at_cap and not slices.keys() & out.keys():
            break
        # At the cap no new file can come in, but a later need can still add a
        # symbol to a sliced entry or upgrade it to the whole file, neither of
        # which takes a slot. Nothing new is fetched for that walk.
        wave, pending = (pending, []) if at_cap else (pending[:width], pending[width:])
        if not at_cap:
            prefetch(_fetch_path(need) for need in wave)
        for need in wave:
            drill = split_symbol_need(need)
            if drill is not None:
                if drill[0] not in blocked:
                    accept_symbol(*drill)
                else:
                    request_hidden(*drill)
                continue
            if resolve_module and need not in blocked and fetched.get(need) is None and not at_cap:
                module = resolve_module(need)
                if module is not None:
                    prefetch([module])
                    accept(module)
                    continue
            if accept(need) or resolve_symbol is None:
                continue
            # Not a fetchable path — try resolving it as a symbol to its
            # defining file(s), then fetch those through the same read-only
            # boundary. ast-grep is a local scan, so it stays on the ordered
            # walk; only its resulting fetches are batched.
            take_symbol(need)
    # Never displace a cross-file request or pay for a whole-file fallback.
    for path, names in partial.items():
        if len(out) >= max_files or used >= budget_tokens:
            break
        if heads and (source := heads.get(path)):
            text, shown_names = _hidden_slice(redact(source), path, names, batch)
            if text and charge(path, text):
                slices[path] = shown_names
    if sliced is not None:
        for path in out:
            if path in slices:
                sliced[path] = slices[path]
            else:
                sliced.pop(path, None)
    return out


def _fetch_path(need: str) -> str:
    """The file a need fetches: a ``path::name`` need's path, else the need."""
    drill = split_symbol_need(need)
    return need if drill is None else drill[0]


def _hidden_slice(
    text: str, path: str, names: set[str], batch: Sequence[tuple[str, str]]
) -> tuple[str | None, list[str]]:
    """Read a unique definition only if this batch left part of it out."""
    patches = [patch for p, patch in batch if p == path]
    if not patches or not (outline := definition_outline(text, path)):
        return None, []
    shown = {new for patch in patches for _, kind, _, new, _ in walk_diff(patch) if kind != "-"}
    hidden = []
    for name in sorted(names):
        spans = [(a, b) for n, a, b in outline.named if name == n]
        if len(spans) == 1:
            start, end = spans[0]
            if any(line not in shown for line in range(start, end + 1)):
                hidden.append(name)
    return (render_slice(text, outline, hidden) if hidden else None), hidden
