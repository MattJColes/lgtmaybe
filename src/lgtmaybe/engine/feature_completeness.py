"""Feature completeness: the side changes a feature needs that the PR never made.

A pull request that adds a member to a set (a provider to an enum, a constant to
a group, a key to a mapping) often has to touch every place that lists the set's
members one by one: a factory map, a ``match``, a docs table, an Action input's
options. Code that handles the set generically (``for p in Provider``) names no
member and needs no change, so the signal is sibling co-occurrence: a file that
names most of the existing members but never the new one. With
``feature_completeness`` on (the default) the engine finds those files itself,
without a model call:

1. :func:`new_members`: the names the diff adds to a member container (ast-grep
   over the head text, the one language table in ``astgrep.py``), with the
   container's other members as siblings.
2. :func:`find_sites`: a bounded walk of the trusted corpus for unchanged,
   reviewable, non-test files that name at least three quarters of the
   siblings (and at least three) in any spelling and the member in none.
3. :func:`render_evidence`: numbered, redacted excerpts of each site's sibling
   lines inside an eighth of ``max_input_tokens``, wrapped as its own untrusted
   SITES block (``injection.wrap_sibling_sites``).

One focused call judges the evidence, and :func:`gate_findings` keeps only a
finding whose path is a shown site and whose anchor is a shown line. The corpus
is the base checkout on GitHub (``SupportsBaseCheckout``) or the local worktree:
read, never executed, never the PR head. A forge with no base checkout wires no
corpus, so nothing is searched and the prompt is unchanged. Best-effort end to
end: any failure yields no evidence, never a failed review.
"""

from __future__ import annotations

import functools
import math
import os
import re
import time
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from pathlib import Path, PurePosixPath
from typing import NamedTuple

from lgtmaybe.core.diff import is_reviewable
from lgtmaybe.core.diffparse import split_by_file, walk_diff
from lgtmaybe.core.logging import get_logger
from lgtmaybe.core.models import ReviewCategory, ReviewFinding

from .astgrep import RootProvider, _find_binary, iter_matches, member_rule
from .boundaries import BoundaryRunner, _scan_text
from .compress import count_tokens
from .injection import wrap_sibling_sites
from .redact import redact
from .related_tests import is_test_path
from .worktree import readable_filter

_log = get_logger(__name__)

_CATEGORY = ReviewCategory.feature_completeness.value

# A set needs at least this many existing members, so a pair is never a "set".
MIN_SIBLINGS = 3
# New members taken per review, in diff order. Each costs one corpus match.
MAX_NEW_MEMBERS = 4
# Siblings shorter than this are too generic to search for (`id`, `x`).
MIN_NAME_LENGTH = 3
# Siblings considered per member, in source order: enough for any real registry.
MAX_SIBLINGS = 24
# A site must name this share of the siblings (and at least MIN_SIBLINGS).
SITE_SHARE = 0.75
# More qualifying files than this means the siblings are common words
# (`low`/`medium`/`high`), not a registry: the member is skipped.
MAX_QUALIFYING_FILES = 25
# Sites kept per member and per review, by coverage then path.
MAX_SITES_PER_MEMBER = 4
MAX_SITES = 8
# Corpus walk bounds. Hitting one stops the scan with what it has: fewer sites
# is the safe failure.
MAX_FILE_BYTES = 256 * 1024
MAX_SCAN_FILES = 5_000
MAX_SCAN_BYTES = 64 * 1024 * 1024
MAX_SCAN_SECONDS = 5.0
# Lines shown either side of a sibling line.
EXCERPT_RADIUS = 2
# Findings posted per review, most severe first; the summary names the rest.
MAX_FEATURE_COMPLETENESS_FINDINGS = 3
# Reflection's floor for a scored feature-completeness finding, whatever
# `min_confidence` says: the user asked for this lens to stay quiet unless sure.
FEATURE_COMPLETENESS_MIN_CONFIDENCE = 7

# Changelog-like files list every member ever added, which is history, not a site.
# A changelog is a file whose name, before any extension, is one of these words:
# `HISTORY.rst` is one, `history_service.py` is not.
_CHANGELOG_STEMS = frozenset(
    {"changelog", "changes", "history", "news", "release_notes", "release-notes", "releases"}
)
# A name boundary: a spelling matches only with none of these on either side.
_EDGE_BEFORE = r"(?<![A-Za-z0-9_])"
_EDGE_AFTER = r"(?![A-Za-z0-9_])"
# Words of an identifier: an acronym run, a capitalised or lower word, digits.
_WORD = re.compile(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|[0-9]+")
# A string value worth a spelling of its own: identifier-like, kebab allowed.
_VALUE_LIKE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")
# A model sometimes copies an excerpt line with its number; strip it.
_LINE_PREFIX = re.compile(r"^\s*\d+\s*\|\s?")


class Member(NamedTuple):
    """One member of a set: its name as written, and its string value if any."""

    name: str
    value: str | None = None


class NewMember(NamedTuple):
    """A member the diff adds, where, and the container's existing members."""

    member: Member
    path: str
    line: int
    siblings: tuple[Member, ...]


class Site(NamedTuple):
    """An unchanged file naming most of a member's siblings but not the member."""

    member: NewMember
    path: str
    #: The siblings it names, in the member's sibling order.
    named: tuple[str, ...]
    text: str


class SiteEvidence(NamedTuple):
    """What the lens was shown: the wrapped block and every line it can cite."""

    block: str
    #: ``{site path: {line number: redacted line text}}`` for the shown lines.
    shown: dict[str, dict[int, str]]
    #: The files that add a member: the batches the lens runs on.
    member_paths: frozenset[str]


class SiteCorpus(NamedTuple):
    """Where sibling sites are searched: one trusted tree, resolved once."""

    root: RootProvider


def build_site_corpus(get_root: RootProvider) -> SiteCorpus:
    """The corpus rooted at ``get_root()``, resolved lazily and at most once.

    The root is the trusted base checkout (GitHub) or the local worktree: never
    the PR head.
    """
    return SiteCorpus(root=functools.cache(get_root))


# ---------------------------------------------------------------------------
# Spellings
# ---------------------------------------------------------------------------


def spellings(name: str, value: str | None = None) -> frozenset[str]:
    """Every spelling a file may use for *name*: each case style, and its value.

    As written, ``snake_case``, ``kebab-case``, ``SCREAMING_SNAKE``,
    ``camelCase`` and ``PascalCase``, plus the member's string value when it is
    identifier-like (``zai = "zai"``, ``Kind = "charge"``).
    """
    words = [w.lower() for part in re.split(r"[_\-\s]+", name) for w in _WORD.findall(part)]
    out = {name}
    if words:
        out |= {
            "_".join(words),
            "-".join(words),
            "_".join(words).upper(),
            words[0] + "".join(w.capitalize() for w in words[1:]),
            "".join(w.capitalize() for w in words),
        }
    if value and value != name and _VALUE_LIKE.match(value):
        out.add(value)
    return frozenset(s for s in out if s)


def _alternation(names: Collection[str]) -> re.Pattern[str]:
    """One pattern matching any of *names* on a name boundary, longest first."""
    ordered = sorted(names, key=lambda s: (-len(s), s))
    return re.compile(f"{_EDGE_BEFORE}(?:{'|'.join(map(re.escape, ordered))}){_EDGE_AFTER}")


# ---------------------------------------------------------------------------
# New members
# ---------------------------------------------------------------------------


def _clean_name(raw: str) -> str:
    """A member name without its quotes (string keys) or ``:`` (Ruby symbols)."""
    name = raw.strip()
    if name.startswith(":"):
        name = name[1:]
    if len(name) >= 2 and name[0] == name[-1] and name[0] in "\"'`":
        name = name[1:-1]
    return name


def _value_of(raw_name: str, text: str) -> str | None:
    """The string a member is assigned (``zai = "zai"``), or None."""
    match = re.match(
        rf"\s*{re.escape(raw_name)}(?![A-Za-z0-9_])[^=\n]*=(?!>)\s*[\"'`]([^\"'`\n]+)[\"'`]",
        text,
    )
    return match.group(1) if match else None


class _Found(NamedTuple):
    member: Member
    line: int
    start: int
    end: int


def _containers(
    text: str, path: str, runner: BoundaryRunner | None, find_binary: Callable[[], str | None]
) -> list[list[_Found]]:
    """The members of each container in *text*, in source order."""
    rule = member_rule(path)
    if rule is None:
        return []
    members: list[_Found] = []
    boxes: list[tuple[int, int]] = []
    for match in iter_matches(_scan_text(text, path, rule, runner, find_binary)):
        offsets = match.get("range", {}).get("byteOffset", {})
        start, end = offsets.get("start"), offsets.get("end")
        if not isinstance(start, int) or not isinstance(end, int):
            continue
        if match.get("ruleId") == "lgtmaybe-containers":
            boxes.append((start, end))
            continue
        raw = match.get("metaVariables", {}).get("single", {}).get("NAME", {}).get("text")
        line = match.get("range", {}).get("start", {}).get("line")
        if not isinstance(raw, str) or not isinstance(line, int):
            continue
        name = _clean_name(raw)
        if name:
            value = _value_of(raw, str(match.get("text", "")))
            members.append(_Found(Member(name, value), line + 1, start, end))
    grouped: dict[tuple[int, int], list[_Found]] = {}
    for found in members:
        around = [b for b in boxes if b[0] <= found.start and found.end <= b[1]]
        if around:
            box = min(around, key=lambda b: b[1] - b[0])
            grouped.setdefault(box, []).append(found)
    return [sorted(group, key=lambda f: f.start) for _, group in sorted(grouped.items())]


def _diff_lines(patch: str) -> tuple[set[int], list[str]]:
    """The head lines *patch* adds, and the text of the lines it removes."""
    added: set[int] = set()
    removed: list[str] = []
    for _path, kind, _old, new, text in walk_diff(patch):
        if kind == "+":
            added.add(new)
        elif kind == "-":
            removed.append(text)
    return added, removed


def new_members(
    diff: str,
    file_contents: Mapping[str, str],
    *,
    runner: BoundaryRunner | None = None,
    find_binary: Callable[[], str | None] = _find_binary,
) -> list[NewMember]:
    """The members *diff* adds to a container of at least three others.

    A name the diff also removes is a modification, not an addition. Test
    files, files with no head text and languages with no member rule add
    nothing. At most :data:`MAX_NEW_MEMBERS`, in diff order; ``[]`` when
    ast-grep is missing.
    """
    out: list[NewMember] = []
    for path, patch in split_by_file(diff, []):
        text = file_contents.get(path)
        if not text or is_test_path(path) or member_rule(path) is None:
            continue
        added, removed = _diff_lines(patch)
        if not added:
            continue
        candidates: list[tuple[_Found, tuple[Member, ...]]] = []
        for group in _containers(text, path, runner, find_binary):
            fresh = [f for f in group if f.line in added]
            if not fresh:
                continue
            siblings = tuple(
                dict.fromkeys(
                    f.member
                    for f in group
                    if f.line not in added and len(f.member.name) >= MIN_NAME_LENGTH
                )
            )[:MAX_SIBLINGS]
            if len(siblings) < MIN_SIBLINGS:
                continue
            candidates.extend((f, siblings) for f in fresh)
        # A nested container may add a member before a later addition to its parent.
        for found, siblings in sorted(candidates, key=lambda pair: pair[0].start):
            pattern = _alternation({found.member.name})
            if any(pattern.search(line) for line in removed):
                continue  # changed, not added
            if any(m.member.name == found.member.name and m.path == path for m in out):
                continue
            out.append(NewMember(found.member, path, found.line, siblings))
            if len(out) >= MAX_NEW_MEMBERS:
                return out
    return out


# ---------------------------------------------------------------------------
# Sites
# ---------------------------------------------------------------------------


def _is_changelog(path: str) -> bool:
    return PurePosixPath(path).name.lower().split(".", 1)[0] in _CHANGELOG_STEMS


def _walk(
    root: Path,
    *,
    excluded: Callable[[str], bool],
    max_files: int,
    max_bytes: int,
    max_seconds: float,
    clock: Callable[[], float],
) -> Iterator[tuple[str, str]]:
    """``(relative path, text)`` of each candidate file, sorted, within the caps.

    Ignored files are skipped: a local review walks the developer's own
    checkout, and the excerpts go to the model.
    """
    root = root.resolve()
    deadline = clock() + max_seconds

    def remaining() -> float:
        return deadline - clock()

    readable = readable_filter(root, remaining=remaining)
    files = 0
    read = 0
    for current, dirs, names in os.walk(root):
        rel_dir = Path(current).relative_to(root).as_posix()
        prefix = "" if rel_dir == "." else f"{rel_dir}/"
        dirs[:] = sorted(
            d
            for d in dirs
            if d != ".git"
            and is_reviewable(f"{prefix}{d}/")
            and not os.path.islink(Path(current) / d)
        )
        for name in sorted(names):
            rel = f"{prefix}{name}"
            if not is_reviewable(rel) or is_test_path(rel) or _is_changelog(rel) or excluded(rel):
                continue
            # Before the visibility check, so ignored files use up the time too.
            if files >= max_files or read >= max_bytes or remaining() <= 0:
                _log.info(
                    "feature-completeness scan stopped at its cap",
                    extra={"files": files, "bytes": read},
                )
                return
            if not readable(root / rel):
                continue
            path = Path(current) / name
            try:
                size = path.stat().st_size
                if size > MAX_FILE_BYTES or path.is_symlink():
                    continue
                raw = path.read_bytes()
            except OSError:
                continue
            files += 1
            read += len(raw)
            if b"\x00" in raw:
                continue  # binary
            yield rel, raw.decode("utf-8", errors="replace")


def _threshold(siblings: int) -> int:
    return max(MIN_SIBLINGS, math.ceil(SITE_SHARE * siblings))


def find_sites(
    members: Sequence[NewMember],
    root: Path,
    *,
    changed_files: Collection[str],
    skip: Callable[[str], bool] = lambda _path: False,
    max_files: int = MAX_SCAN_FILES,
    max_bytes: int = MAX_SCAN_BYTES,
    max_seconds: float = MAX_SCAN_SECONDS,
    clock: Callable[[], float] = time.monotonic,
) -> list[Site]:
    """The sibling sites of *members* under *root*, best first.

    A site is an unchanged, reviewable, non-test, non-changelog file that names
    at least ``max(3, ceil(0.75 * k))`` of a member's ``k`` siblings and never
    the member. *changed_files* is the WHOLE PR's list (under incremental review
    too), so a site an earlier commit already updated is never one. *skip* holds
    the config's ``exclude_paths``. A member with more than
    :data:`MAX_QUALIFYING_FILES` sites is skipped as too generic. Keeps
    :data:`MAX_SITES_PER_MEMBER` per member and :data:`MAX_SITES` in all,
    ranked by coverage, then path.
    """
    if not members:
        return []
    changed = set(changed_files) | {m.path for m in members}
    probes = []
    for member in members:
        # Two siblings can share a spelling (`fooBar`, `foo_bar`): a hit names both.
        sibling_of: dict[str, set[int]] = {}
        for i, sib in enumerate(member.siblings):
            for s in spellings(*sib):
                sibling_of.setdefault(s, set()).add(i)
        own = spellings(*member.member)
        probes.append((member, _alternation(set(sibling_of) | own), sibling_of, own))
    qualifying: dict[int, list[Site]] = {i: [] for i in range(len(members))}
    for rel, text in _walk(
        root,
        excluded=lambda path: path in changed or skip(path),
        max_files=max_files,
        max_bytes=max_bytes,
        max_seconds=max_seconds,
        clock=clock,
    ):
        for index, (member, pattern, sibling_of, own) in enumerate(probes):
            hits = set(pattern.findall(text))
            if not hits or hits & own:
                continue
            named = sorted({i for h in hits for i in sibling_of.get(h, ())})
            if len(named) >= _threshold(len(member.siblings)):
                qualifying[index].append(
                    Site(member, rel, tuple(member.siblings[i].name for i in named), text)
                )
    chosen: list[Site] = []
    for index, sites in qualifying.items():
        if len(sites) > MAX_QUALIFYING_FILES:
            _log.info(
                "feature-completeness member skipped: its siblings are too common",
                extra={"member": members[index].member.name, "files": len(sites)},
            )
            continue
        chosen += sorted(sites, key=_rank)[:MAX_SITES_PER_MEMBER]
    return sorted(chosen, key=_rank)[:MAX_SITES]


def _rank(site: Site) -> tuple[float, str]:
    return (-len(site.named) / len(site.member.siblings), site.path)


# ---------------------------------------------------------------------------
# Evidence
# ---------------------------------------------------------------------------


def _windows(lines: Sequence[int], radius: int, total: int) -> list[tuple[int, int]]:
    """Merged 1-based ``(first, last)`` windows of *radius* around *lines*."""
    out: list[tuple[int, int]] = []
    for line in sorted(set(lines)):
        first, last = max(1, line - radius), min(total, line + radius)
        if out and first <= out[-1][1] + 1:
            out[-1] = (out[-1][0], max(out[-1][1], last))
        else:
            out.append((first, last))
    return out


def _excerpt(site: Site, radius: int) -> tuple[str, dict[int, str]]:
    """Numbered, redacted excerpt of *site*'s sibling lines, and the lines shown."""
    lines = redact(site.text).splitlines()
    names = {s for sib in site.member.siblings for s in spellings(*sib)}
    pattern = _alternation(names)
    hits = [n for n, text in enumerate(lines, start=1) if pattern.search(text)]
    shown: dict[int, str] = {}
    parts: list[str] = []
    for first, last in _windows(hits, radius, len(lines)):
        if parts:
            parts.append("...")
        for n in range(first, last + 1):
            shown[n] = lines[n - 1]
            parts.append(f"{n} | {lines[n - 1]}")
    return "\n".join(parts), shown


def _member_header(member: NewMember) -> str:
    siblings = ", ".join(f"`{s.name}`" for s in member.siblings)
    return (
        f"New member `{member.member.name}`, added at {member.path} line {member.line}. "
        f"Its existing siblings: {siblings}."
    )


def _site_header(site: Site) -> str:
    return (
        f"--- {site.path} (names {len(site.named)} of {len(site.member.siblings)} siblings, "
        f"never `{site.member.member.name}`) ---"
    )


def render_evidence(sites: Sequence[Site], *, budget_tokens: int) -> SiteEvidence | None:
    """The wrapped SITES block for *sites* within *budget_tokens*, or None.

    Each site is shown as numbered excerpts of its sibling lines with
    :data:`EXCERPT_RADIUS` lines either side. A site over the remaining budget
    shrinks to its sibling lines alone; one that still cannot fit is left out,
    so the model is never asked to judge a site it cannot see. None when no site
    fits.
    """
    used = 0
    sections: dict[NewMember, list[str]] = {}
    shown: dict[str, dict[int, str]] = {}
    for site in sites:
        header = "" if site.member in sections else _member_header(site.member) + "\n"
        for radius in (EXCERPT_RADIUS, 0):
            body, lines = _excerpt(site, radius)
            section = f"{header}{_site_header(site)}\n{body}"
            cost = count_tokens(section)
            if used + cost <= budget_tokens:
                break
        else:
            _log.info("feature-completeness site over budget, left out", extra={"path": site.path})
            continue
        used += cost
        sections.setdefault(site.member, []).append(section)
        shown.setdefault(site.path, {}).update(lines)
    if not sections:
        return None
    body = "\n\n".join("\n\n".join(parts) for parts in sections.values())
    return SiteEvidence(
        block=wrap_sibling_sites(body),
        shown=shown,
        member_paths=frozenset(m.path for m in sections),
    )


def discover_sibling_sites(
    diff: str,
    file_contents: Mapping[str, str],
    corpus: SiteCorpus,
    *,
    changed_files: Collection[str],
    budget_tokens: int,
    skip: Callable[[str], bool] = lambda _path: False,
    runner: BoundaryRunner | None = None,
    find_binary: Callable[[], str | None] = _find_binary,
) -> SiteEvidence | None:
    """The evidence for the members *diff* adds, or None when there is none.

    None (and zero prompt bytes) when no member is added, no corpus root
    resolves, no site qualifies or fits, or anything fails: discovery never
    fails or changes a review beyond adding its one call.
    """
    try:
        members = new_members(diff, file_contents, runner=runner, find_binary=find_binary)
        if not members:
            return None
        root = corpus.root()
        if root is None:
            return None
        sites = find_sites(members, root, changed_files=changed_files, skip=skip)
        evidence = render_evidence(sites, budget_tokens=budget_tokens) if sites else None
    except Exception:
        _log.warning("feature-completeness discovery failed; reviewing without it", exc_info=True)
        return None
    _log.info(
        "feature-completeness sites found",
        extra={
            "members": [m.member.name for m in members],
            "sites": sorted(evidence.shown) if evidence else [],
        },
    )
    return evidence


# Trusted lead-in, outside the wrapper, on the lens's own block.
LENS_LEAD = (
    "The change adds a member to a set. The files below are unchanged files that name "
    "most of that set's existing members but never the new one, with numbered excerpts "
    "of the lines that name them. Judge each file only from its excerpt: report it "
    "when the excerpt shows it handles the members one by one and the new member is "
    "required there. Set `path` to that file and `anchor` to the excerpt line, copied "
    "without its number, nearest where the new member belongs."
)


def lens_block(evidence: SiteEvidence, user_block: str) -> str:
    """*user_block* with the sibling-site evidence ahead of it."""
    return f"{LENS_LEAD}\n\n{evidence.block}\n\n{user_block}"


# ---------------------------------------------------------------------------
# The gate and the cap
# ---------------------------------------------------------------------------


def is_feature_completeness(finding: ReviewFinding) -> bool:
    return finding.category == _CATEGORY


def gate_findings(
    findings: Sequence[ReviewFinding], evidence: SiteEvidence | None
) -> list[ReviewFinding]:
    """Keep a finding only on a shown site, at a shown line, unanchored.

    A path that is not a site, or an anchor that matches no shown line of it, is
    a model invention: dropped and logged, never placed on a guessed line. A
    kept finding takes its line from the excerpt and ``anchored=False``, so every
    gateway posts it in the review body. Severity is capped by the category
    ceiling (``severity.CATEGORY_SEVERITY_CEILING``).
    """
    from .engine import _match_anchor  # the one anchor matcher; engine imports us

    kept: list[ReviewFinding] = []
    for finding in findings:
        shown = evidence.shown.get(finding.path) if evidence is not None else None
        anchor = _LINE_PREFIX.sub("", finding.anchor or "", count=1)
        lines: list[int] = []
        if shown and anchor.strip():
            candidates = [
                (n, text, text.strip(), " ".join(text.split())) for n, text in shown.items()
            ]
            lines = _match_anchor(anchor, candidates)
        if not lines:
            _log.info(
                "feature-completeness finding dropped: not on a shown site line",
                extra={"path": finding.path, "is_site": shown is not None},
            )
            continue
        kept.append(finding.model_copy(update={"line": lines[0], "anchored": False}))
    return kept


def cap_findings(
    findings: Sequence[ReviewFinding],
) -> tuple[list[ReviewFinding], list[ReviewFinding]]:
    """``(kept, cut)``: at most :data:`MAX_FEATURE_COMPLETENESS_FINDINGS` of the
    category, most severe first; every other finding is kept in place."""
    ours = [f for f in findings if is_feature_completeness(f)]
    if len(ours) <= MAX_FEATURE_COMPLETENESS_FINDINGS:
        return list(findings), []
    ranked = sorted(ours, key=lambda f: -f.severity.rank)  # stable: ties keep order
    keep = {id(f) for f in ranked[:MAX_FEATURE_COMPLETENESS_FINDINGS]}
    cut = [f for f in ours if id(f) not in keep]
    return [f for f in findings if not is_feature_completeness(f) or id(f) in keep], cut
