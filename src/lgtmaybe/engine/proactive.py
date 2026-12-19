"""Bounded source excerpts for an opt-in local shadow lens."""

import re
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import replace
from itertools import islice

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
from .stages import passes_path_filters

_CALL = re.compile(r"\b([A-Za-z_][A-Za-z_0-9]{4,})\s*\(")
_MAX_TOKENS = 4000


class NoSupport(Exception):
    """No evidence was available for an additional review."""


def _targets(diff: str, ctx: PRContext) -> dict[str, list[str]]:
    names = changed_symbols(diff, ctx.file_contents)
    for path, kind, _, _, text in walk_diff(diff):
        if kind == "+" and not is_test_path(path) and block_kinds_for_path(path):
            names.setdefault(path, []).extend(_CALL.findall(text))
    return names


def _sources(
    targets: dict[str, list[str]], corpus: ReferenceCorpus, cfg: ReviewConfig
) -> Iterator[tuple[str, set[str]]]:
    groups: dict[str, dict[str, None]] = defaultdict(dict)
    for path, names in targets.items():
        if kinds := block_kinds_for_path(path):
            groups[kinds[0]].update(dict.fromkeys(names))
    for language, origins in list(groups.items())[:3]:
        paths: dict[str, set[str]] = defaultdict(set)
        for name, matches in corpus.search(language, list(origins)[:24]).items():
            for path in matches:
                if (
                    is_reviewable(path)
                    and not is_test_path(path)
                    and passes_path_filters(
                        path, include=cfg.batching.include_paths, exclude=cfg.batching.exclude_paths
                    )
                ):
                    paths[path].add(name)

        def rank(item: tuple[str, set[str]]) -> tuple[bool, int, str]:
            return item[0] not in targets, -len(item[1]), item[0]

        for path, symbols in sorted(paths.items(), key=rank)[:12]:
            yield path, symbols


def _excerpts(text: str, path: str, names: set[str], changed: set[int]) -> Iterator[str]:
    lines = text.splitlines()
    refs = re.compile(r"\b(?:" + "|".join(map(re.escape, sorted(names))) + r")\b")
    defs = named_definitions(text, path)
    for _, start, end in sorted(defs, key=lambda d: (d[0] not in names, d[2] - d[1])):
        if any(start <= n <= end for n in changed):
            continue
        body = lines[start - 1 : end]
        hit = next((i for i, line in enumerate(body) if refs.search(line)), None)
        if hit is None:
            continue
        offset = max(0, hit - 8)
        yield f"Lines from {start + offset}:\n" + "\n".join(body[offset : offset + 36])


def support_lenses(
    lenses: list[_Lens],
    patches: list[tuple[str, str]],
    ctx: PRContext,
    cfg: ReviewConfig,
    corpus: ReferenceCorpus | None,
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
    files: dict[str, str] = {}
    block = ""
    for path, names in _sources(_targets(diff, ctx), corpus, cfg):
        text = corpus.read(path)
        if not text:
            continue
        for snippet in islice(_excerpts(redact(text), path, names, changed[path]), 4):
            proposal = {**files, redact(path): snippet}
            candidate = wrap_context(proposal, outlined=True)
            if count_tokens(candidate) <= budget:
                files, block = proposal, candidate
                break
    audit.emit("support", paths=list(files), tokens=count_tokens(block))
    if not block:
        raise NoSupport
    return [
        replace(lens, user_block=f"{block}\n\n{lens.user_block}")
        if lens.id == audit.shadow
        else lens
        for lens in lenses
    ]
