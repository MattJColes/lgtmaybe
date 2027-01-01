"""The linked issues, and what the change says about itself, as capped, redacted text.

Both go in one block for the spec lens and its audit.
"""

from __future__ import annotations

import re
from bisect import bisect_right
from collections.abc import Sequence

from lgtmaybe.core.comment import strip_html_comments
from lgtmaybe.core.models import WorkItem

from .compress import count_tokens
from .injection import neutralise
from .redact import redact

# Every linked issue together, for the whole change. Sent again with every batch.
MAX_WORK_ITEM_TOKENS = 2000
# The change's own title and description, sent beside the issues.
MAX_STATED_TOKENS = 1000

_CUT_MARK = "[cut to fit]"


def work_items_block(items: Sequence[WorkItem], limit: int = MAX_WORK_ITEM_TOKENS) -> str:
    """The text between the delimiters: every item under its number and title, or "".

    Each item gets an equal share of *limit*. The joined text is counted once
    more, because tokens do not add up exactly across a join, and is then trimmed
    from its end.
    """
    if not items:
        return ""
    share = limit // len(items)
    kept = [(item, text) for item in items if (text := _render(item, share))]
    budget = share
    while kept and (over := count_tokens(_join(kept)) - limit) > 0:
        item, _ = kept.pop()
        budget -= over
        if text := _render(item, budget):
            kept.append((item, text))
        else:
            budget = share
    return _join(kept)


def stated_block(title: str, description: str, limit: int = MAX_STATED_TOKENS) -> str:
    """The change's own title and description under a heading, or "" when it has none.

    It is what shows that a change leaves part of an issue for later. Only the
    description is Markdown, so a ``<!--`` in the title opens no comment.
    """
    stated = f"{title}\n\n{strip_html_comments(description)}".strip()
    if not stated:
        return ""
    heading = "The change, as its author describes it:"
    block = _fit(heading, stated, limit)
    if not block.endswith(_CUT_MARK):
        return block
    return _scope_excerpt(heading, neutralise(redact(stated)), block, limit)


_DEFERRED_HEADING = (
    r"#{2,6} (?:Follow[- ]ups?|Out of scope|Deferred|Later|Future work|"
    r"Next milestone|Not in this PR|Not included)\b"
)
_DEFERRED_TEXT = re.compile(
    r"\b(?:explicitly deferred|deferred to (?:a |the )?(?:next|future|later|separate|v\d+)"
    r"|out of scope for this PR)\b",
    re.I,
)


def _is_deferral(section: str) -> bool:
    if re.match(_DEFERRED_HEADING, section, re.I):
        return True
    # A passing mention in later implementation notes should not displace the PR summary.
    body = section.partition("\n")[2].lstrip()
    opening = re.split(r"\n[ \t]*\r?\n", body, maxsplit=1)[0]
    return bool(_DEFERRED_TEXT.search(opening))


def _scope_excerpt(heading: str, stated: str, prefix: str, limit: int) -> str:
    """Shorten deferred sections only after dropping unrelated sections."""
    # Keep ordinary subheadings with their parent, especially under acceptance criteria.
    intro, *sections = re.split(rf"(?im)(?=^(?:## |{_DEFERRED_HEADING}))", stated)
    kept = [f"{heading}\n\n{intro}"]
    deferred: dict[int, list[str]] = {}
    missing_scope = False
    for section in sections:
        if re.match(r"## (?:Summary|Acceptance criteria|Done when)\b", section, re.I):
            kept.append(section)
        elif _is_deferral(section):
            missing_scope |= section.strip() not in prefix
            deferred[len(kept)] = section.rstrip().split("\n")
            kept.append(section)
        elif kept[-1] != _CUT_MARK:
            kept.append(_CUT_MARK)
    if not missing_scope:
        return prefix
    whole = "\n".join(kept).strip()
    if _cost(whole) <= limit:
        return whole
    return _trim_deferred(kept, deferred, limit) or prefix


def _trim_deferred(kept: list[str], deferred: dict[int, list[str]], limit: int) -> str:
    """Share the available lines so one long deferral cannot hide a later one."""

    # Blank lines below a heading must not use up that section's share.
    minimum = {
        index: next((i + 1 for i, line in enumerate(lines[1:], 1) if line.strip()), len(lines))
        for index, lines in deferred.items()
    }

    def excerpt(n: int) -> str:
        for index, lines in deferred.items():
            end = max(n, minimum[index])
            kept[index] = "\n".join(lines[:end] + ([_CUT_MARK] if len(lines) > end else []))
        return "\n".join(kept).strip()

    def cost(size: int) -> int:
        # Include the newline after the opening work-item marker.
        return _cost("\n" + excerpt(size))

    longest = max(map(len, deferred.values()))
    n = bisect_right(range(1, longest + 1), limit, key=cost)
    if not n:
        return ""
    text = excerpt(n)
    return text if _cost(text) <= limit else ""


def _join(rendered: Sequence[tuple[WorkItem, str]]) -> str:
    return "\n\n".join(text for _, text in rendered)


def _render(item: WorkItem, budget: int) -> str:
    title = " ".join(item.title.split())
    heading = f"Issue #{item.number}: {title}"
    body = strip_html_comments(item.body)
    prefix = _fit(heading, body, budget)
    if not prefix.endswith(_CUT_MARK):
        return prefix
    # Keep the closing criteria and any later amendments together.
    clean = neutralise(redact(body)).strip()
    match = re.search(r"(?im)^(?:#{1,6} +)?Acceptance criteria:?[ \t]*\r?\n", clean)
    if not match or not match.start():
        return prefix
    tail = clean[match.start() :]
    if _cost(tail) > budget // 2:
        return prefix
    lead = _fit(heading, clean[: match.start()], budget - _cost(tail))
    combined = f"{lead}\n\n{tail}"
    return combined if lead and _cost(combined) <= budget else prefix


def _fit(heading: str, body: str, budget: int) -> str:
    """*heading* and *body* within *budget* tokens, or "" when the heading does not fit.

    Cut at a line end, or between words when that would waste half the budget:
    many issues hold a whole paragraph on one line.

    Redacted before it is cut, so a secret cannot survive as a half the redactor
    no longer matches; neutralised before it is counted, because that can make it
    longer.
    """

    def clean(text: str) -> str:
        return neutralise(redact(text)).strip()

    heading, body = clean(heading), clean(body)
    whole = f"{heading}\n\n{body}".strip()
    if _cost(whole) <= budget:
        return whole
    text = _longest_cut(heading, body.split("\n"), "\n", budget)
    if _cost(text) * 2 < budget:
        text = _longest_cut(heading, body.split(" "), " ", budget) or text
    bare = f"{heading}\n\n{_CUT_MARK}"
    return text or (bare if _cost(bare) <= budget else "")


def _cost(text: str) -> int:
    """The tokens of one rendered text and the blank line that parts it from the next."""
    return count_tokens(f"{text}\n\n")


def _longest_cut(heading: str, parts: Sequence[str], separator: str, budget: int) -> str:
    """*heading* and the most leading *parts* that fit *budget* with the cut mark, or ""."""

    def cut(count: int) -> str:
        return f"{heading}\n\n{separator.join(parts[:count]).rstrip()}\n{_CUT_MARK}"

    count = bisect_right(range(1, len(parts) + 1), budget, key=lambda n: _cost(cut(n)))
    # The cost can dip as text grows, so the search may stop one part too far.
    while count and _cost(cut(count)) > budget:
        count -= 1
    return cut(count) if count else ""
