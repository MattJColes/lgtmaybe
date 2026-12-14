"""Declared co-change rules: files a team says must change together.

``ReviewConfig.co_change`` lists rules such as "a change under ``src/billing/**``
comes with one under ``tests/billing/**`` or to ``docs/billing.md``". A rule is
broken when a changed file matches its ``when`` glob and no changed file
matches any of its ``expect`` globs. The check is deterministic and makes no
model call.

- **Trusted config only.** The rules come from the base workspace's config,
  never from PR-author content. The changed paths are untrusted, so each one is
  rendered as an inert code span.
- **The whole pull request.** Deletions are read from the diff, so the CLI
  judges the full PR before incremental scoping narrows it and carries the
  verdict on ``PRContext.co_change`` (as it does the risk verdict). A test added
  in an earlier commit still counts.
- **Deletions.** A file the PR deletes never triggers a rule, so removing the
  ``when`` files alone breaks nothing. A deleted ``expect`` file still counts
  as a change to it.
- **One finding per broken rule**, category ``scan:co-change``, its ``path``
  the rule's ``when`` glob (so its hidden ids derive from the rule), with no line:
  every gateway demotes it to the review body, the reflection auditor never
  sees it, and ``ignore_fingerprints``, ``min_severity``, ``finding_rules`` and
  ``fail_on`` apply as to any other finding.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence

from lgtmaybe.core.comment import code_span
from lgtmaybe.core.diff import is_deleted_patch
from lgtmaybe.core.diffparse import split_by_file
from lgtmaybe.core.models import (
    CO_CHANGE_CATEGORY,
    CoChangeBreak,
    CoChangeRule,
    PRContext,
    ReviewFinding,
)

from .stages import passes_path_filters

# Matched files named in a finding before the rest are only counted.
_MAX_NAMED_FILES = 5


def broken_rules(
    rules: Sequence[CoChangeRule],
    changed_files: Sequence[str],
    *,
    deleted: Collection[str] = frozenset(),
) -> list[CoChangeBreak]:
    """The rules *changed_files* break, in config order.

    *deleted* are the changed files the PR deletes: they never match ``when``
    but still satisfy ``expect``.
    """
    files = sorted(set(changed_files))
    breaks: list[CoChangeBreak] = []
    for rule in rules:
        matched = [
            path
            for path in files
            if path not in deleted and passes_path_filters(path, include=[rule.when], exclude=[])
        ]
        if matched and not any(
            passes_path_filters(path, include=rule.expect, exclude=[]) for path in files
        ):
            breaks.append(CoChangeBreak(rule=rule, matched=matched))
    return breaks


def co_change_breaks(ctx: PRContext, rules: Sequence[CoChangeRule]) -> list[CoChangeBreak]:
    """The rules *ctx* breaks. *ctx* must be the whole pull request."""
    if not rules:
        return []
    deleted = {
        path
        for path, patch in split_by_file(ctx.diff, ctx.changed_files)
        if is_deleted_patch(patch)
    }
    return broken_rules(rules, ctx.changed_files, deleted=deleted)


def co_change_findings(breaks: Sequence[CoChangeBreak]) -> list[ReviewFinding]:
    """One unanchored, deterministic finding per broken rule."""
    return [_finding(broken) for broken in breaks]


def _finding(broken: CoChangeBreak) -> ReviewFinding:
    rule = broken.rule
    named = ", ".join(code_span(path) for path in broken.matched[:_MAX_NAMED_FILES])
    more = len(broken.matched) - _MAX_NAMED_FILES
    if more > 0:
        named += f" and {more} more"
    expected = " or ".join(code_span(glob) for glob in rule.expect)
    return ReviewFinding(
        # The rule's `when` glob, never a matched file. `finding_fingerprint`
        # and `finding_identity` both hash `path`, so keying it on the rule
        # keeps `ignore_fingerprints`, 👎 feedback and dedupe working for the
        # life of the rule, however the matched files change as the PR grows.
        # The body names the files. `line` is a placeholder: `anchored=False`
        # means no gateway posts it on a line.
        path=rule.when,
        line=1,
        severity=rule.severity,
        # Names the whole rule rather than the files: the same run to run, and
        # distinct per rule, so two rules on one `when` never merge in dedupe.
        # Code spans keep a glob's `**` from closing the bold title.
        title=f"{code_span(rule.when)} changed without {expected}",
        body=(
            f"This change touches files that match {code_span(rule.when)}: {named}. "
            f"Your co-change rule expects a change to {expected} as well, "
            "and no changed file matches. "
            "Update those files too, or say in the pull request why they need no change."
        ),
        # The normalised rule (`when` plus sorted `expect`), never a diff line.
        # `finding_identity` hashes the anchor, so two rules on one `when`
        # stay distinct in dedupe, and the identity holds across matched files.
        # It matches no changed line, so the finding stays unanchored.
        anchor=_rule_key(rule),
        anchored=False,
        category=CO_CHANGE_CATEGORY,
    )


def _rule_key(rule: CoChangeRule) -> str:
    """The rule as one stable line: its ``when`` and its ``expect`` globs, sorted."""
    return f"co-change: {rule.when} -> {', '.join(sorted(set(rule.expect)))}"
