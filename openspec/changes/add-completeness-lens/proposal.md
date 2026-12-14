# Proposal

## Why

A pull request can be correct line by line and still not deliver its feature,
because a side change it needed never happened. A new provider is added to the
`Provider` enum but not to the factory map, the auth resolver, the docs table
or the Action's input choices. No lens catches this today. The intent and spec
lenses only judge the diff they are shown, and the codebase humility rule tells
every lens not to claim something is missing from a file it cannot see. That
rule is right: unevidenced cross-file claims are our biggest false-positive
source (`cross-file-fp`, `unshown-code-fp`). So the gap can only be closed by
showing the model the evidence, not by asking it to guess.

## What Changes

- New **feature completeness** check, **on by default**. It answers one narrow
  question: "this PR adds a new member to a set (an enum variant, a constant
  group, a registry key); which places in the repository list that set's other
  members one by one, but not the new one?"
- **Deterministic discovery, no model call.** The engine finds each member the
  diff adds to a container with at least three siblings, then scans the trusted
  base checkout (GitHub) or local worktree for unchanged files that name most
  of those siblings and never name the new member in any spelling (`snake`,
  `kebab`, `SCREAMING`, `camel`, the member's string value). Those files are
  the candidate **sibling sites**.
- **The model confirms, never invents.** The candidates and numbered excerpts
  go to a new `feature-completeness` lens in their own untrusted `SITES` block. The
  lens may only report sites from that block. Its prompt sets a high bar: report
  only when the excerpt shows the site handles each sibling explicitly and the
  new member would fail, fall into a wrong default, or be missing from
  something a user reads to use the feature. An empty answer is expected.
- **Conservative by construction.** A deterministic gate drops any finding
  whose path is not a discovered site or whose anchor matches no shown excerpt
  line. Severity is capped at `medium`. At most three feature-completeness findings
  post per review. Reflection audits each one with the same evidence and keeps
  it only at confidence 7 or above. A member whose siblings are common words
  (too many files qualify) is skipped rather than flooding the lens.
- **Zero cost when there is nothing to check.** No added member, no corpus
  (GitLab, Gitea, Azure DevOps have no base checkout) or no candidate site
  means no call and a byte-identical prompt. When it runs, it is one extra call
  per batch that holds an added member, outside the shared prefix.
- Findings land in the review body (the site is not in the diff), like co-change
  rules, so "what else must change" reads in one place.
- Config: `feature_completeness` (default `true`); CLI `--feature-completeness/--no-feature-completeness`;
  Action input `feature_completeness`. New `ReviewCategory.feature_completeness`, so
  `finding_rules`, `min_severity`, `ignore_fingerprints` and the lenses marker
  apply as to any lens.

## Capabilities

### New Capabilities

- `feature-completeness`: discovering the sibling sites a pull request's new
  set members leave untouched, the lens that judges them, and the deterministic
  gate, caps and reflection rule that keep it conservative.

### Modified Capabilities

- `hardening`: a new requirement that sibling-site evidence is its own
  neutralised untrusted block (`SITES`).

## Impact

- New `src/lgtmaybe/engine/feature_completeness.py` (member detection, corpus scan,
  evidence block, gate). Touches `engine/astgrep.py` (container kinds in the one
  language table), `engine/injection.py` (`SITES` family), `engine/prompt.py`
  (lens section and worked example), `engine/lenses.py` (gated lens),
  `engine/stages.py` and `engine/engine.py` (stage, per-batch gating, snap and
  gate), `engine/reflect.py` (evidence and rule), `engine/notices.py` (cap
  notice), `core/models.py` (`ReviewCategory.feature_completeness`,
  `ReviewConfig.feature_completeness`), `cli/` and `action.yml` (switch and corpus
  wiring).
- No new dependency: ast-grep is already a core dependency.
- Docs: `docs/explanation/what-gets-reviewed.md`, a new
  `docs/explanation/feature-completeness.md`, regenerated config reference and
  `llms*.txt`, AGENTS.md pointer.
- Evals: new `incomplete-feature` and `complete-feature` fixtures; existing
  `clean-change`, `cross-file-fp` and `unshown-code-fp` must stay clean.
