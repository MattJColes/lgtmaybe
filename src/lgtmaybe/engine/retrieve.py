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

from .astgrep import SymbolResolver
from .compress import count_tokens
from .redact import redact
from .symbol_slice import symbol_context

# A read-only file reader: path → file text, or None when it can't be fetched
# (missing, deleted, an API/disk error). The ONLY I/O the resolver performs — it
# is injected, so there is no checkout/exec path for an attacker diff to reach.
FileFetcher = Callable[[str], "str | None"]
# (redacted file text, repo path, symbol needs) -> the text to send for them: a
# slice holding their definitions, or the whole text when slicing doesn't pay.
# Injected so tests can pin the accounting without ast-grep.
SymbolSlicer = Callable[[str, str, Sequence[str]], str]

# Bounded escalation. At most MAX_HOPS recheck rounds (the auditor re-judges with
# newly fetched files), and at most MAX_FETCH_FILES files pulled in total — the
# hard stops that keep a deferral from looping or fetching the whole repo.
MAX_HOPS = 2
MAX_FETCH_FILES = 5


def local_file_fetcher(root: Path) -> FileFetcher:
    """A ``FileFetcher`` reading files out of the workspace under *root*.

    The lenses that read committed context rather than PR content — directory
    rules and the spec lens — both need exactly this: read a repository-relative
    path, return None when it isn't readable. Written once here, beside the
    resolver that consumes it, because two copies of a containment check are two
    places for it to drift.

    Config naming these paths is trusted, so the containment check is defence in
    depth: two cheap lines that keep a stray ``../`` from ever reaching outside
    the repository being reviewed.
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
    slicer: SymbolSlicer = symbol_context,
    sliced: dict[str, list[str]] | None = None,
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
        if not raw or not charge(path, redact(raw)):
            return False
        slices.pop(path, None)
        return True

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
        # Redact the WHOLE file, then slice: never the other way round.
        if not charge(path, slicer(redact(raw), path, names)):
            return False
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
        candidates = [
            p
            for p in dict.fromkeys(resolve_symbol(need))
            if p not in blocked and need not in slices.get(p, ())
        ]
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
    pending = list(needs)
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
            prefetch(wave)
        for need in wave:
            if accept(need) or resolve_symbol is None:
                continue
            # Not a fetchable path — try resolving it as a symbol to its
            # defining file(s), then fetch those through the same read-only
            # boundary. ast-grep is a local scan, so it stays on the ordered
            # walk; only its resulting fetches are batched.
            take_symbol(need)
    if sliced is not None:
        for path in out:
            if path in slices:
                sliced[path] = slices[path]
            else:
                sliced.pop(path, None)
    return out
