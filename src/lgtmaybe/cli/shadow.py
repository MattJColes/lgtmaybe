"""Run opt-in local experiments separately from the delivered review."""

from enum import StrEnum

import click

from lgtmaybe.core.models import CustomLens, PRContext, ReviewConfig, ReviewFinding, Severity
from lgtmaybe.core.ports import ProviderClient, ReviewEngine
from lgtmaybe.engine import INCOMPLETE_MARKER
from lgtmaybe.engine.audit import CandidateAudit, current_audit
from lgtmaybe.engine.proactive import NoSupport
from lgtmaybe.engine.review_pairs import compare_reports


class ShadowCheck(StrEnum):
    cross_file_duplicates = "cross-file-duplicates"
    doc_duplicates = "doc-duplicates"
    optional = "optional"
    proactive_context = "proactive-context"
    edit_base = "edit-base"
    event_order = "event-order"
    loop_scan = "loop-scan"


_INSTRUCTIONS = {
    ShadowCheck.proactive_context: """Trace changed behavior through the supplied definitions,
callers and sibling implementations. Check concrete inputs, ordering, failure paths and
resource use against the actual contract. Show a reachable trigger and observable consequence
introduced by this change. Anchor only on a changed line. Supporting excerpts may be partial
or unrelated. Do not infer a missing behavior from omitted code, assume similar names are the
same symbol, or request more tests or documentation. Omit speculative findings.""",
    ShadowCheck.edit_base: """Trace optimistic concurrency across files. Follow the expected
version from the original read through intermediate writes to the conditional update.
Compare alternate save paths. Can an intervening write by a second author be silently
overwritten because a refresh, retry or later timestamp advances the expected version
without incorporating that author's content? Show the exact interleaving, how the
wrong token is derived and why the guard accepts it. Anchor at the changed derivation
or use. Omit if the original token survives, the content is rebased, another guard
prevents the overwrite, or any link is unshown. A timestamp alone is not evidence.""",
    ShadowCheck.event_order: """Trace a first or last selection back through grouping,
sorting and event creation. When the caller promises chronological order, check
whether a helper silently switches to a different key. Give two reachable events
whose sequence and sort keys disagree, show how both reach the selector, and name
the wrong user-visible result. Anchor at a changed selection or order transformation.
Omit if callers want key order, explicitly restore chronology, cannot generate the
reversal, or if the required order or data flow is unshown. Do not flag sorting alone.""",
    ShadowCheck.loop_scan: """Trace calls inside loops through up to two shown helper
definitions. Look for a full scan of the same underlying collection on each iteration,
even when each call asks for a different range or key. Show the loop, call chain,
actual scan and aggregate cost in terms of iterations and collection size. Respect
bounds. For a loop in a helper, trace one shown caller whose arguments both allow
multiple iterations and select the full scan. Never combine different callers or
mutually exclusive branches. Show a feasible indexed or batched alternative that preserves
filtering and ordering. Anchor at the changed loop call or scan. Omit indexed lookups, disjoint
partitions, tiny fixed collections, speculative costs and unshown implementations.""",
}


def run_shadow_checks(
    engine: ReviewEngine,
    provider: ProviderClient,
    ctx: PRContext,
    cfg: ReviewConfig,
    checks: tuple[ShadowCheck, ...],
    normal: list[ReviewFinding],
) -> None:
    """Record each experiment in the active trace without returning its findings.

    A failed review gets a failed record. If the trace itself cannot be written,
    the write error still reaches the caller.
    """
    audit = current_audit.get()
    if audit is None:
        raise ValueError("--shadow-check requires --audit-jsonl")
    projections = set(checks).difference(_INSTRUCTIONS)
    if projections:
        _project(projections, normal, audit, cfg, provider)
    prior = list(normal)
    for check in dict.fromkeys(checks):
        if check not in _INSTRUCTIONS:
            continue
        lens = CustomLens(id=check.value, instructions=_INSTRUCTIONS[check])
        isolated = cfg.model_copy(
            update={
                "categories": [],
                "extra_lenses": [lens],
                "co_change": [],
                # Only the delivered summary shows risk, and each scan reads the workspace.
                "risk": cfg.risk.model_copy(update={"enabled": False}),
                "static_analysis": cfg.static_analysis.model_copy(update={"enabled": False}),
            }
        )
        if check == ShadowCheck.proactive_context:
            isolated = isolated.model_copy(update={"mid_review_retrieval": False})
        shadow = CandidateAudit(audit.stream, shadow=check.value, prior=tuple(prior))
        token = current_audit.set(shadow)
        try:
            added, summary = engine.review(ctx, isolated)
        except NoSupport:
            shadow.emit("run_finished", status="skipped", reason="no_support")
        except Exception as exc:  # noqa: BLE001 — an experiment cannot suppress the real review
            shadow.emit("run_finished", status="failed", error=type(exc).__name__)
            click.echo(f"Shadow check {check} failed ({type(exc).__name__})", err=True)
        else:
            status = "partial" if INCOMPLETE_MARKER in summary else "completed"
            if status == "completed":
                prior.extend(added)
            shadow.emit("run_finished", status=status)
        finally:
            current_audit.reset(token)


def _project(
    checks: set[ShadowCheck],
    normal: list[ReviewFinding],
    audit: CandidateAudit,
    cfg: ReviewConfig,
    provider: ProviderClient,
) -> None:
    optional = audit.optional_positions(normal)
    if ShadowCheck.optional in checks:
        shadow = CandidateAudit(audit.stream, shadow=ShadowCheck.optional.value)
        shadow.emit("projection", omit=optional)
        shadow.emit("run_finished", status="completed")
    docs = {i for i, f in enumerate(normal) if f.category == "documentation"}
    fixes = {i for i, f in enumerate(normal) if f.category in ("correctness", "security")}
    code = {
        i
        for i, f in enumerate(normal)
        if f.category in ("correctness", "security", "complexity", "performance")
    }
    status = "completed"
    pairs: dict[int, int] = {}
    if (ShadowCheck.doc_duplicates in checks and docs and fixes) or (
        ShadowCheck.cross_file_duplicates in checks and len(code) > 1
    ):
        try:
            pairs = compare_reports(normal, cfg, provider)
        except Exception:
            status = "failed"
            click.echo("Shadow comparison failed; keeping all reports.", err=True)
    removable = {
        i
        for i in code
        if normal[i].category != "security" and normal[i].severity != Severity.critical
    }
    for check, candidates, keepers in (
        (ShadowCheck.doc_duplicates, docs, fixes),
        (ShadowCheck.cross_file_duplicates, removable, code),
    ):
        if check in checks:
            shadow = CandidateAudit(audit.stream, shadow=check.value)
            matches = {d: k for d, k in pairs.items() if d in candidates and k in keepers}
            shadow.emit("projection", omit=list(matches), matches=matches)
            shadow.emit("run_finished", status=status)
