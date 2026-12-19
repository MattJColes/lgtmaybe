"""Bounded source excerpts for an opt-in local shadow lens."""

import re
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import replace
from itertools import islice, zip_longest

from lgtmaybe.core.diff import is_reviewable
from lgtmaybe.core.diffparse import walk_diff
from lgtmaybe.core.models import PRContext, ReviewConfig

from .astgrep import block_kinds_for_path
from .audit import current_audit
from .boundaries import named_definitions
from .compress import count_tokens
from .injection import wrap_context
from .lenses import _Lens
from .redact import redact
from .related_tests import ReferenceCorpus, changed_symbols, is_test_path
from .stages import expand_context, passes_path_filters

_CALL = re.compile(r"\b([A-Za-z_][A-Za-z_0-9]{3,})\b\]?\s*\(")
_WORD = re.compile(r"\b[A-Za-z_][A-Za-z_0-9]{3,}\b")
_KEYWORDS = {
    "return",
    "else",
    "from",
    "import",
    "function",
    "self",
    "this",
    "with",
    "const",
    "catch",
    "while",
    "switch",
    "case",
    "true",
    "false",
    "None",
    "null",
    "async",
    "await",
}
_MAX_TOKENS = 4000


class NoSupport(Exception):
    """No evidence was available for an additional review."""


def _targets(diff: str, ctx: PRContext) -> tuple[dict[str, list[str]], set[str], set[str]]:
    names = changed_symbols(diff, ctx.file_contents)
    functions = {name for group in names.values() for name in group}
    nearby: dict[str, list[str]] = defaultdict(list)
    for path, kind, _, _, text in walk_diff(diff):
        if kind == "-" or is_test_path(path) or not block_kinds_for_path(path):
            continue
        if text.lstrip().startswith(("#", "//", "/*")):
            continue
        group = names if kind == "+" else nearby
        group.setdefault(path, []).extend(n for n in _CALL.findall(text) if n not in _KEYWORDS)
    # Only changed functions and calls on added lines receive rarity weight.
    direct = {name for group in names.values() for name in group}
    for path, calls in nearby.items():
        names.setdefault(path, []).extend(calls)
    return names, direct, functions


def _sources(
    targets: dict[str, list[str]], direct: set[str], corpus: ReferenceCorpus, cfg: ReviewConfig
) -> Iterator[tuple[str, set[str]]]:
    groups: dict[str, dict[str, None]] = defaultdict(dict)
    for path, names in targets.items():
        if kinds := block_kinds_for_path(path):
            groups[kinds[0]].update(dict.fromkeys(names))
    for language, origins in list(groups.items())[:3]:
        paths: dict[str, set[str]] = defaultdict(set)
        references = corpus.search(language, list(origins)[:24])
        for name, matches in references.items():
            for path in matches:
                if (
                    is_reviewable(path)
                    and not is_test_path(path)
                    and passes_path_filters(
                        path, include=cfg.batching.include_paths, exclude=cfg.batching.exclude_paths
                    )
                ):
                    paths[path].add(name)

        def rank(
            item: tuple[str, set[str]], refs: dict[str, list[str]] = references
        ) -> tuple[bool, float, int, str]:
            path, symbols = item
            weight = sum(1 / len(refs[name]) for name in sorted(symbols & direct))
            return path not in targets, -weight, -len(symbols), path

        for path, symbols in sorted(paths.items(), key=rank)[:12]:
            yield path, symbols


def _sites(lines: list[str], names: set[str], changed: set[int]) -> list[int]:
    # A later use of a changed value can explain the effect beyond the diff window.
    values = {
        word
        for n in changed
        if 1 <= n <= len(lines)
        for word in _WORD.findall(lines[n - 1])
        if word not in _KEYWORDS
    }
    values.update(names)
    ranked = []
    for number, line in enumerate(lines, 1):
        if number in changed or line.lstrip().startswith(("#", "//", "/*", "import ", "from ")):
            continue
        words = set(_WORD.findall(line))
        matches = words & values
        if not matches:
            continue
        calls = set(_CALL.findall(line))
        ranked.append((not bool(calls & names), not bool(calls), -len(matches), number))
    return [row[-1] for row in sorted(ranked)]


def _excerpts(
    text: str, path: str, names: set[str], changed: set[int]
) -> Iterator[tuple[int, list[str]]]:
    lines = text.splitlines()
    defs = named_definitions(text, path)
    # Include decorators and signatures. Keep unchanged parts of edited functions eligible.
    definitions = [start for name, start, _ in defs if name.strip("[]") in names]
    selected: list[tuple[int, int]] = []
    for site in definitions + _sites(lines, names, changed):
        start, end = max(1, site - 10), min(len(lines), site + 15)
        if any(lo <= site <= hi for lo, hi in selected):
            continue
        for lo, hi in selected:
            if hi < site:
                start = max(start, hi + 1)
            else:
                end = min(end, lo - 1)
        if all(n in changed for n in range(start, end + 1)):
            continue
        selected.append((start, end))
        yield start, lines[start - 1 : end]


_Window = tuple[int, list[str]]


def _windows(text: str, path: str, names: set[str], changed: set[int]) -> list[_Window]:
    snippets = _excerpts(text, path, names, changed)
    # Preserve the first four rounds exactly. Only spend what remains on later uses.
    primary = list(islice(snippets, 4))
    words = set(names)
    for n, line in enumerate(text.splitlines(), 1):
        if n in changed:
            words.update(_WORD.findall(line))
    words.difference_update(_KEYWORDS)

    def relevance(item: tuple[int, list[str]]) -> int:
        return len(words.intersection(_WORD.findall("\n".join(item[1]))))

    extra = sorted(islice(snippets, 20), key=relevance, reverse=True)[:2]
    return primary + extra


_ASSIGN = re.compile(r"\b([A-Za-z_]\w{3,})\s*:?=(?!=|>)")
_BINDING = re.compile(r"^(?:export\s+)?(?:async\s+)?(?:def|function|const|let|func)\s+(\w+)")


def _relations(ctx: PRContext, changed: dict[str, set[int]]) -> dict[str, set[str]]:
    # Bound lookup to existing source files and one hop. Names are hints, not resolved types.
    result: dict[str, set[str]] = defaultdict(set)
    for path, edits in changed.items():
        kinds = block_kinds_for_path(path)
        if not kinds or is_test_path(path):
            continue
        names = result[kinds[0]]
        lines = ctx.file_contents.get(path, "").splitlines()
        for n in sorted(edits)[:64]:
            if not 1 <= n <= len(lines) or len(names) >= 24:
                continue
            if lines[n - 1].lstrip().startswith(("#", "//", "/*")):
                continue
            if match := _ASSIGN.search(lines[n - 1]):
                names.add(match[1])
            for line in reversed(lines[max(0, n - 80) : n]):
                if len(names) < 24 and (binding := _BINDING.match(line)):
                    names.add(binding[1])
                    break
    return result


def _linked_sites(lines: list[str], names: set[str], edits: set[int]) -> Iterator[int]:
    aliases: set[str] = set()
    arguments: set[str] = set()
    for n, line in enumerate(lines, 1):
        if n in edits or line.lstrip().startswith(("#", "//", "/*")):
            continue
        if match := _ASSIGN.search(line):
            if match[1] in names:
                yield n
            elif len(aliases) < 12 and names.intersection(_WORD.findall(line[match.end() :])):
                aliases.add(match[1])
        if names.intersection(_CALL.findall(line)):
            yield n
            if len(arguments) < 24:
                args = _WORD.findall(line.partition("(")[2].partition(")")[0])
                arguments.update(args[: min(8, 24 - len(arguments))])
        elif aliases and _CALL.search(line) and aliases.intersection(_WORD.findall(line)):
            yield n
    for n, line in enumerate(lines, 1):
        binding = _BINDING.match(line.lstrip())
        if binding and binding[1] in arguments:
            yield n


def _linked_windows(
    text: str, names: set[str], edits: set[int], existing: list[_Window]
) -> list[_Window]:
    if not names:
        return []
    lines = text.splitlines()
    occupied = {i for start, body in existing for i in range(start, start + len(body))}
    extra = []
    for site in _linked_sites(lines, names, edits):
        if site in occupied:
            continue
        start, end = max(1, site - 14), min(len(lines), site + 10)
        if not occupied.isdisjoint(range(start, end + 1)):
            continue
        extra.append((start, lines[start - 1 : end]))
        occupied.update(range(start, end + 1))
        if len(extra) == 3:
            break
    return extra


def _trim(window: _Window, visible: set[int]) -> _Window:
    start, lines = window
    # Keep the interior intact so that every source line number stays accurate.
    end = start + len(lines)
    first = start
    while first < end and first in visible:
        first += 1
    while end > first and end - 1 in visible:
        end -= 1
    return first, lines[first - start : end - start]


def _pack(
    items: list[tuple[str, _Window]],
    budget: int,
    prior: dict[str, str] | None = None,
    *,
    compact: bool = False,
) -> tuple[dict[str, str], str, list[tuple[str, _Window]]]:
    files: dict[str, str] = dict(prior or {})
    block = ""
    accepted = []
    for key, window in items:
        start, lines = window
        if not lines:
            continue
        snippet = f"Lines from {start}:\n" + "\n".join(lines)
        content = f"{files[key]}\n\n{snippet}" if key in files else snippet
        updated = {**files, key: content}
        candidate = wrap_context(updated, outlined=not compact, excerpts=compact)
        if count_tokens(candidate) <= budget:
            files[key], block = content, candidate
            accepted.append((key, window))
    return files, block, accepted


def _reclaim(
    windows: dict[str, list[_Window]], visible: dict[str, set[int]], budget: int
) -> tuple[dict[str, str], str, list[tuple[str, _Window]]]:
    items = [
        (key, w)
        for row in zip_longest(*windows.values())
        for key, w in zip(windows, row, strict=True)
        if w is not None
    ]
    files, block, accepted = _pack(items, budget)
    # Give existing evidence priority over newly affordable excerpts.
    ordered = accepted + [item for item in items if item not in accepted]
    trimmed = [(key, _trim(w, visible.get(key, set()))) for key, w in ordered]
    if trimmed != ordered:
        new_files, new_block, kept = _pack(trimmed, budget)
        if all(not item[1][1] or item in kept for item in trimmed[: len(accepted)]):
            return new_files, new_block, [item for item in trimmed if item not in kept]
    return files, block, trimmed[len(accepted) :]


def _call_excerpts(
    missed: list[tuple[str, _Window]], files: dict[str, str], functions: set[str]
) -> list[tuple[str, _Window]]:
    # Recover a call and its immediate context without evicting any allocated lines.
    result = []
    for key, (start, lines) in missed:
        if key not in files:
            continue
        for i, line in enumerate(lines):
            binding = _BINDING.match(line.lstrip())
            if line.lstrip().startswith(("#", "//", "/*")) or (binding and binding[1] in functions):
                continue
            if functions.intersection(_CALL.findall(line)):
                offset = max(0, i - 3)
                result.append((key, (start + offset, lines[offset : i + 4])))
                break
    return result


def support_lenses(
    lenses: list[_Lens],
    patches: list[tuple[str, str]],
    ctx: PRContext,
    cfg: ReviewConfig,
    corpus: ReferenceCorpus | None,
    expanded: list[tuple[str, str]] | None = None,
) -> list[_Lens]:
    audit = current_audit.get()
    if audit is None or audit.shadow != "proactive-context":
        return lenses
    if not corpus:
        raise NoSupport
    diff = "\n".join(patch for _, patch in patches)
    changed: dict[str, set[int]] = defaultdict(set)
    for path, kind, _, line, _ in walk_diff(diff):
        if kind == "+":
            changed[path].add(line)
    budget = min(_MAX_TOKENS, cfg.batching.max_input_tokens // 8)
    windows: dict[str, list[_Window]] = {}
    links = _relations(ctx, changed)
    extras: list[tuple[str, _Window]] = []
    targets, direct, functions = _targets(diff, ctx)
    for path, names in _sources(targets, direct, corpus, cfg):
        text = ctx.file_contents.get(path) or corpus.read(path)
        if text:
            key, source = redact(path), redact(text)
            windows[key] = _windows(source, path, names, changed[path])
            if kinds := block_kinds_for_path(path):
                extra = _linked_windows(source, links[kinds[0]], changed[path], windows[key])
                extras.extend((key, w) for w in extra)

    if expanded is None:
        expanded = expand_context(patches, ctx, cfg)
    visible: dict[str, set[int]] = defaultdict(set)
    for path, kind, _, line, _ in walk_diff("\n".join(patch for _, patch in expanded)):
        if kind != "-":
            visible[redact(path)].add(line)
    files, block, missed = _reclaim(windows, visible, budget)
    # Preserve all prior selections, including those admitted after trimming.
    if extras and count_tokens(block) < budget:
        additions = [(key, _trim(w, visible.get(key, set()))) for key, w in extras]
        files, extended, _ = _pack(additions, budget, files)
        block = extended or block
    if functions and (calls := _call_excerpts(missed, files, functions)):
        files, extended, _ = _pack(calls, budget, files, compact=True)
        block = extended or block
    audit.emit("support", paths=list(files), tokens=count_tokens(block))
    if not block:
        raise NoSupport
    return [
        replace(lens, user_block=f"{block}\n\n{lens.user_block}")
        if lens.id == audit.shadow
        else lens
        for lens in lenses
    ]
