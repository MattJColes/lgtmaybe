"""Finding suppression: drop findings a team has marked known-fine.

Three suppression channels, all deterministic and applied before reflection so a
suppressed finding costs no reflection tokens:

- **Config fingerprint** — ``ReviewConfig.ignore_fingerprints`` lists
  ``finding_fingerprint(path, title)`` ids a team has permanently dismissed.
- **Inline pragma** — a ``# lgtmaybe: ignore`` comment on the flagged line (or
  the line immediately above it) in the file's head text suppresses that finding,
  so a developer can silence a known-fine pattern at the source.
- **Feedback learning** — fingerprints an authorised reviewer reacted 👎 to on a
  previous run (``PRContext.feedback_downvotes``).

The pragma and feedback channels **never** suppress a high/critical security
finding: the pragma is written by the PR's author and a 👎 by whoever left it, so
neither can be used to hide a serious vulnerability. Only the config fingerprint,
a maintainer's decision in trusted config, can.
"""

from __future__ import annotations

import re

from lgtmaybe.core.findings import finding_fingerprint
from lgtmaybe.core.models import (
    CO_CHANGE_CATEGORY,
    SCAN_CATEGORY_PREFIX,
    ReviewCategory,
    ReviewConfig,
    ReviewFinding,
    Severity,
    StaticAnalysisTool,
)

# A `# lgtmaybe: ignore` pragma anywhere in a line (after a `#` comment marker).
# Case-insensitive so `# LGTMAYBE: IGNORE` works too.
_PRAGMA = re.compile(r"#\s*lgtmaybe:\s*ignore\b", re.IGNORECASE)


# Scanner categories whose findings are security findings by nature. Listed
# rather than inferred: a type checker or a linter also carries a `scan:`
# category, and a mypy error is not a security issue.
_SECURITY_SCAN_CATEGORIES: frozenset[str] = frozenset(
    f"{SCAN_CATEGORY_PREFIX}{tool.value}"
    for tool in (
        StaticAnalysisTool.gitleaks,
        StaticAnalysisTool.bandit,
        StaticAnalysisTool.semgrep,
        # Workflow template injection and known-vulnerable dependencies.
        StaticAnalysisTool.zizmor,
        StaticAnalysisTool.osv_scanner,
    )
)


def is_security_finding(finding: ReviewFinding) -> bool:
    """Whether *finding* is a security finding, from the lens or from a scanner.

    A secret scanner's finding is the most label-worthy thing this reviewer
    produces, and it never carries the literal ``security`` lens category — so
    matching on that alone silently skipped exactly the case the label is for.
    """
    category = finding.category or ""
    return category == ReviewCategory.security.value or category in _SECURITY_SCAN_CATEGORIES


def _is_protected_security(finding: ReviewFinding) -> bool:
    """A high/critical security finding is never suppressed by feedback or pragma.

    On a public repo a 👎 reaction is only as trustworthy as who left it, and an
    inline pragma is PR-head text a fork's author controls, so neither must be
    able to hide a serious vulnerability. An explicit config
    ``ignore_fingerprints`` dismissal is a deliberate maintainer decision and
    still applies.
    """
    return is_security_finding(finding) and finding.severity >= Severity.high


def _is_suppressed(
    finding: ReviewFinding,
    cfg: ReviewConfig,
    lines: list[str] | None,
    feedback_downvotes: frozenset[str],
) -> bool:
    """Whether *finding* is suppressed, against a file's already-split lines (None if no text).

    Split out so ``apply_suppressions`` can split each file's head text once and
    reuse it across every finding on that file, rather than re-splitting per
    finding (the file's text is unchanged within a run).
    """
    fingerprint = finding_fingerprint(finding.path, finding.title)
    # Config dismissal — unconditional (a maintainer's explicit decision).
    if fingerprint in cfg.ignore_fingerprints:
        return True
    # Neither remaining channel may hide a high/critical security finding: a 👎 is
    # only as trustworthy as who left it, and the pragma is read from the PR head,
    # which a fork PR's author writes.
    if _is_protected_security(finding):
        return False
    # Feedback learning — an authorised reviewer's 👎.
    if fingerprint in feedback_downvotes:
        return True
    # A broken co-change rule is the maintainers' config, and its line is a
    # placeholder: a pragma the PR writes on that line must not dismiss it.
    if not lines or finding.category == CO_CHANGE_CATEGORY:
        return False
    # The finding's own line and the one just above it (1-based -> 0-based index).
    for idx in (finding.line - 1, finding.line - 2):
        if 0 <= idx < len(lines) and _PRAGMA.search(lines[idx]):
            return True
    return False


def apply_suppressions(
    findings: list[ReviewFinding],
    cfg: ReviewConfig,
    file_contents: dict[str, str],
    feedback_downvotes: frozenset[str] = frozenset(),
) -> list[ReviewFinding]:
    """Return *findings* with the suppressed ones removed (order preserved).

    Each file's head text is split into lines once (lazily, only for paths a
    finding actually lands on) and reused across that file's findings.
    ``feedback_downvotes`` is the set of finding fingerprints an authorised
    reviewer reacted 👎 to (see ``_is_suppressed``); empty when off.
    """
    lines_cache: dict[str, list[str]] = {}

    def lines_for(path: str) -> list[str]:
        cached = lines_cache.get(path)
        if cached is None:
            text = file_contents.get(path)
            cached = text.split("\n") if text else []
            lines_cache[path] = cached
        return cached

    return [
        f for f in findings if not _is_suppressed(f, cfg, lines_for(f.path), feedback_downvotes)
    ]
