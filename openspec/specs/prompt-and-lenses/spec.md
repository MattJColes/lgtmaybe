# prompt-and-lenses Specification

## Purpose

How the review prompt is composed (`engine/prompt.py`): a lens-independent
cacheable preamble, per-lens checklists each with a worked example, the fast
preset's five-call grouping, and user-supplied custom lenses that fan out
identically to the built-ins.
## Requirements
### Requirement: Split-prefix prompt shape for caching

Every review call SHALL share a lens-independent system preamble and diff
prefix, with the lens checklist as the final uncached block, so routes with
cache breakpoints let lenses 2..N read the preamble-plus-diff from cache.
Providers without explicit cache support SHALL receive the user blocks joined
into one plain user message.
<!-- anchor: prompt.shared-preamble -->

#### Scenario: provider without cache support
- **WHEN** the model's route has no explicit cache breakpoint
- **THEN** the adapter joins the split user blocks into one plain user message

#### Scenario: output language configured
- **WHEN** `ReviewConfig.language` is set
- **THEN** the shared preamble carries a directive to write the `title`/`body`
  prose in that language while leaving structural fields and suggestion code
  unchanged

#### Scenario: output language unset
- **WHEN** `language` is unset
- **THEN** the preamble is byte-identical to the pre-language prompt

### Requirement: Every focused prompt teaches by worked example

Each lens prompt SHALL carry exactly one category-matched worked example with
a real hunk header, and the contract SHALL explain the `line`/`side`
arithmetic — the model is taught the coordinate system, not assumed to know it.
<!-- anchor: prompt.system -->

#### Scenario: security lens prompt is built
- **WHEN** the security lens call is composed
- **THEN** its prompt contains one security worked example with a real `@@`
  hunk header

### Requirement: Review findings lead with the corrective action

Review prompts SHALL require user-facing finding prose to make the correction
obvious: when a concrete fix is known, the title leads with that action; the
body then states the cause and observable impact directly, without preamble,
repetition, tangents, recap, or closing pleasantries. When no concrete action is
known, the title SHALL state the problem plainly instead of inventing one.
<!-- anchor: prompt.response-style -->

#### Scenario: Finding has a concrete correction
- **WHEN** a review lens reports a finding with a concrete fix
- **THEN** its title leads with the corrective action and its body explains the cause and observable impact

#### Scenario: Finding requires a judgement call
- **WHEN** a review lens reports a valid finding without a concrete drop-in fix
- **THEN** its title states the problem directly and its body carries the recommendation without inventing replacement code

### Requirement: Findings are written for an engineer new to the codebase

The shared review contract SHALL ask for plain words and short sentences, a
technical term explained the first time it is used, and why the finding
matters to a user, operator or maintainer. The change-overview prompts
(describe, high impact, diagram) SHALL carry the same plain-language rule, so
the overview reads like the findings beside it.
<!-- anchor: prompt.plain-language -->

#### Scenario: a finding needs a technical term
- **WHEN** a lens reports a finding that turns on a term such as a race condition
- **THEN** the prompt it ran under asks it to say what the term means the first time

#### Scenario: the change overview is composed
- **WHEN** the describe, high impact or diagram call runs
- **THEN** its system prompt carries the same plain-language rule as the review contract

### Requirement: Custom lenses are trusted config, fanned out uniformly

Users SHALL add lenses via `extra_lenses` (id + instructions, optional worked
example); the engine builds a uniform lens per built-in category and per
custom lens and fans them all through the same merge/dedupe/reflect pipeline.
Lens text enters the system prompt, so it is trusted config only — never
sourced from PR-author content.
<!-- anchor: prompt.custom-lens -->

#### Scenario: a custom lens joins a review
- **WHEN** `.lgtmaybe.yml` defines an extra lens
- **THEN** it runs as one more concurrent lens call, findings merged like any
  built-in

### Requirement: Fast preset is five distinct lenses on every provider

The default `fast` preset SHALL run every everyday category as FIVE lenses —
security, correctness, code health, artefacts, and architecture — one per concern. The lens set SHALL NOT vary with the number of available workers: a
single-worker configuration runs the same five calls serially. Stated intent
SHALL fold into the correctness call rather than consume its own.
<!-- anchor: prompt.groups -->

#### Scenario: cloud default
- **WHEN** `fast` uses a cloud provider with auto-concurrency
- **THEN** its five calls are security, correctness, code health, artefacts,
  and architecture, and they may overlap

#### Scenario: local single-slot default
- **WHEN** `fast` uses Ollama with auto-concurrency
- **THEN** the same five calls run within the single-worker pool, serially

#### Scenario: intent with no dedicated call
- **WHEN** the fast preset runs and the PR states an intent
- **THEN** intent findings come out of the correctness call, attributed to the
  intent category

#### Scenario: everyday review covers artefacts
- **WHEN** the fast preset runs with no category override
- **THEN** tests and documentation are reviewed by the artefacts call

### Requirement: Review instructions and context scope to a directory

Extra instructions and reference files SHALL be scopeable to part of the repo
via `ReviewConfig.directory_rules`. A rule's path globs select the files it
applies to (an empty list applies it everywhere) using the same matcher as the
path filters; its instructions and the text of its `context_files` are handed
to every lens reviewing a batch that touches a matched file, and to no other
batch.
<!-- anchor: prompt.directory-rules -->

#### Scenario: Loading scoped context
- **WHEN** a batch needs context files
- **THEN** read from the checked-out workspace (trusted base on
  `pull_request_target`, never the PR head), redact and bound by retrieval
  budget and file cap, skipping unreadable paths. Put the block in the
  per-batch cacheable prefix without changing the cross-batch system preamble.

#### Scenario: a rule matches one batch
- **WHEN** a rule scoped to `payments/**` is configured and a review batches
  `payments/` and `docs/` files separately
- **THEN** only the `payments/` batch's calls carry the rule's instructions and
  context files

#### Scenario: context file names an unreadable path
- **WHEN** a `context_files` entry is missing, or resolves outside the workspace
  root
- **THEN** it is skipped and the review proceeds

#### Scenario: no rules are configured
- **WHEN** `directory_rules` is empty
- **THEN** no workspace file is read and the prompt is byte-identical to before
  the feature

### Requirement: Every lens is told which files it cannot see

Each review call SHALL name the PR's changed files absent from the diff it is
given, and the intent rubric SHALL rule that a claim about such a file is not
shown, not undone. Nothing hidden SHALL emit no block.
<!-- anchor: prompt.intent-visibility -->

#### Scenario: Partial diff
- **WHEN** filtering, globs, file caps, triage, incremental scope or batching
  hide changed files
- **THEN** subtract batch paths from PR paths. Apply one shared cap and
  neutralise the list in the whole-PR intent and spec blocks and every lens's
  per-batch cacheable prefix.

#### Scenario: a generated file the skip filter dropped
- **WHEN** a PR states it regenerated a file that `is_reviewable` excludes
- **THEN** the intent call names it as not visible, so the kept promise is not
  reported as unfulfilled intent

#### Scenario: the PR spans several batches
- **WHEN** the diff is batched across multiple calls
- **THEN** each intent call names the files carried by the other batches

#### Scenario: the batch shows the whole PR
- **WHEN** no changed file is missing from the batch
- **THEN** no list is added and the block is byte-identical to before the feature

#### Scenario: a lens that judges code, not a promise
- **WHEN** a security or correctness call is given a batch missing a changed file
- **THEN** it too is named the hidden file, rather than left to infer absence

### Requirement: Defect prompts require a concrete failure scenario

Every built-in review prompt SHALL request a nullable `failure_scenario`.
Security, correctness, deprecation, and performance findings SHALL describe a
concrete trigger, the changed behaviour, and its observable impact regardless
of severity; tests, documentation, complexity, intent, ponytail, and
architecture findings SHALL return `null` rather than invent a causal story.
<!-- anchor: prompt.failure-scenario -->

#### Scenario: correctness lens finds a low-severity defect
- **WHEN** the correctness lens reports a defect as `low`
- **THEN** it still returns a concrete `failure_scenario`

#### Scenario: tests lens reports missing coverage
- **WHEN** the tests lens reports a real coverage gap
- **THEN** it returns `failure_scenario: null`

#### Scenario: architecture lens reports a dependency crossing
- **WHEN** the architecture lens reports domain code importing an adapter
- **THEN** it returns `failure_scenario: null` and states the change scenario in `body`

### Requirement: The model is not asked what a scanner answers better

The review prompt SHALL drop an ask whenever a deterministic scanner is
configured to report that class of finding itself. Claims no scanner answers
(deprecated APIs, end-of-life runtimes, typosquats, licence conflicts; secrets
reaching a log) MUST remain. The decision SHALL derive from configuration, not
from which binaries happen to be installed, so prompts stay reproducible.
<!-- anchor: prompt.dependency-health -->

#### Scenario: Scanner coverage
- **WHEN** a vulnerability scanner reports known advisories or abandonment
- **THEN** omit those post-training dependency asks from focused and merged
  lenses

#### Scenario: Redacted secrets
- **WHEN** a scanner reports committed secrets
- **THEN** drop the corresponding ask because redaction replaces matches with
  the reviewer's own marker

#### Scenario: a vulnerability scanner posts findings
- **WHEN** a scanner is configured to report dependency advisories directly
- **THEN** neither lens asks the model for advisory or abandonment claims

#### Scenario: a secret scanner posts findings
- **WHEN** a scanner is configured to report committed secrets directly
- **THEN** the security lens drops the hardcoded-secret ask, keeping the rest

#### Scenario: no scanner covers the class
- **WHEN** no such scanner will run
- **THEN** the prompt is unchanged and the model reports them as before

### Requirement: The spec lens judges the diff against a committed specification

The spec lens SHALL report unmet requirements and uncovered behaviour for matching
OpenSpec, Spec Kit, Kiro and `spec_paths` specs. Probe the root and, for OpenSpec,
up to 128 ancestor directories of changed files, shallowest first. Rank edits and
branch or intent mentions deterministically. Without a match
or a linked issue, skip the call and prompt bytes.
<!-- anchor: prompt.spec-lens -->

#### Scenario: Evaluating a matched spec
- **WHEN** the spec lens runs
- **THEN** only this call gets the neutralised untrusted block from workspace files
  and changed files' head text. Flag changed assertions at low only if a concrete
  violation passes. Accept equivalent checks and skip incomplete evidence.

#### Scenario: no spec system in the repository
- **WHEN** the workspace holds no known spec layout and no issue is linked
- **THEN** the lens adds no call or prompt bytes

#### Scenario: a spec directory unrelated to the PR
- **WHEN** no spec is edited or named by the branch or stated intent
- **THEN** no spec is selected and, with no linked issue, the lens is skipped — an un-archived change
  proposal is not evidence on its own; being in flight only ranks it above a
  living spec the PR also names

#### Scenario: the PR commits the spec it implements
- **WHEN** a selected spec file is among the PR's changed files
- **THEN** its head text is used, not the base branch's copy

#### Scenario: a task the PR ticked off
- **WHEN** the diff flips a `tasks.md` checkbox from unticked to ticked
- **THEN** that entry is carried into the spec block as a claim to verify

#### Scenario: a matched spec exceeds the spec budget
- **WHEN** a selected spec has no file that fits `max_input_tokens // 8` on its own
- **THEN** the summary names it and the budget — the lens was skipped, or ran
  against the specs that did fit or the linked issues — rather than skipping silently like a no-match
- **AND** a selected spec that lost the shared budget to a higher-ranked one is
  logged, not reported: it could have fit, so the notice's advice would be wrong

### Requirement: The spec lens judges the diff against linked issues

The spec lens SHALL trace each behaviour and example that a linked issue expects
through the changed code, and report a changed line whose result differs. It SHALL
NOT report another way to the expected result, a part the PR leaves for later, a
request no shown line decides, or behaviour the issue does not name. The committed
specification wins a conflict.
<!-- anchor: prompt.work-items -->

#### Scenario: no committed specification matches
- **WHEN** an issue is linked and no spec is selected
- **THEN** the lens runs with its own section and example for issues, and no
  other lens carries them; batching reserves room for the block
- **AND** the engine caps issue-only findings at medium before filtering

#### Scenario: a committed specification also matches
- **WHEN** a spec is selected and an issue is linked
- **THEN** one spec call carries both blocks and keeps the specification's section
- **AND** the issue-only ceiling does not lower committed-spec findings

#### Scenario: the PR leaves part of an issue for later
- **WHEN** an issue is linked
- **THEN** the lens and the audit of its findings get the same block, which opens
  with the PR's own title and description
- **AND** if a prefix cut loses a marked deferral, prefer the introduction,
  summary, acceptance criteria and deferred work when they fit together
- **AND** recognise a next-milestone heading or an explicit deferral on
  the first nonblank line under a custom level-two heading
- **AND** if the deferred sections are too large, keep their opening lines
  and mark each cut. Keep the original prefix if even one complete line of
  deferred work per section cannot fit alongside the other retained text.

#### Scenario: an issue the token may not read
- **WHEN** a linked issue is confidential, missing or refused
- **THEN** it is skipped; any other failed lookup is named in the summary, and the
  review still completes

#### Scenario: nothing linked, or `spec_review` is off
- **WHEN** no issue is read
- **THEN** every request is byte-identical to one without the feature

### Requirement: A project profile calibrates the review

A configured `project` profile SHALL render one trusted paragraph at the end of
the shared preamble: fixed guidance for its `stage` (prototype, production,
regulated), its `domain`, and its `notes` with delimiters neutralised. An empty
profile SHALL add nothing. A `prototype` stage SHALL raise the `min_severity`
default to `medium`, and a floor the user configured SHALL win over it.
<!-- anchor: prompt.project-profile -->

#### Scenario: no profile configured
- **WHEN** `project` is left out of the config
- **THEN** the shared preamble is byte-identical to a build without the feature

#### Scenario: a regulated payments service
- **WHEN** `project` sets `stage: regulated` and `domain: payments`
- **THEN** every lens call's system prompt carries the same paragraph naming both

#### Scenario: a prototype with an explicit floor
- **WHEN** `stage` is `prototype` and `min_severity: low` is configured
- **THEN** the floor stays `low`

### Requirement: No lens recommends cutting protective code

The shared preamble SHALL forbid every lens — built-in, pack, or custom — from
recommending the removal or weakening of trust-boundary validation, data-loss
error handling, security controls, or accessibility support, and SHALL require a
shorter replacement to keep every edge case and error path (Ponytail 5's
never-cut list). A `shortcut:` comment is a recorded decision for the advisory
lenses only.
<!-- anchor: prompt.never-cut -->

#### Scenario: a custom lens is built
- **WHEN** a review runs a custom or pack lens
- **THEN** its system prompt carries the never-cut rule, because the rule lives in the shared preamble

#### Scenario: a shortcut comment sits on a vulnerable line
- **WHEN** the diff marks an unsafe call with a `shortcut:` comment
- **THEN** only the advisory lens prompts treat it as a recorded decision; the security prompt has no such rule

### Requirement: An empty review is the expected outcome

The shared review rules SHALL state that an empty result is the expected answer
when a change has nothing worth raising, and SHALL hold every lens to one bar: a
finding is something a competent engineer would change before merging. No lens
SHALL raise a change that only swaps one acceptable form for another. The rule
SHALL NOT weaken a security or correctness finding that shows a concrete defect.
<!-- anchor: prompt.worth-raising -->

#### Scenario: a correct change with a matter-of-taste alternative
- **WHEN** a change is correct and the only available comment is a preference
- **THEN** the lens returns `{"findings": []}`

#### Scenario: a small change with a real bug
- **WHEN** a one-line change introduces a concrete defect
- **THEN** the bar does not stop the lens reporting it

### Requirement: Architecture findings rest on a boundary the diff shows

The architecture lens SHALL flag only a decision the diff introduces that is
expensive to reverse: a dependency pointing outward across an existing boundary,
an import cycle the diff closes, code reaching across an existing boundary, or
an override that breaks a shown base contract. Both ends SHALL be shown, each
`body` SHALL open with a one-sentence change scenario, and severity SHALL NOT
exceed `medium`.
<!-- anchor: prompt.architecture -->

#### Scenario: domain code imports an adapter
- **WHEN** a domain module adds an import of a module under an existing adapters package
- **THEN** the lens reports it, opening the body with the change it makes costly

#### Scenario: the other end is not shown
- **WHEN** a finding would rest on a base class or module the model cannot see
- **THEN** the lens omits it rather than hedging it

#### Scenario: a seam for a single caller
- **WHEN** a private helper has one caller and no existing boundary is crossed
- **THEN** the lens proposes no new interface, layer or abstraction

#### Scenario: a matter of design taste
- **WHEN** the only available comment is about naming, responsibility placement or API ergonomics
- **THEN** the lens returns `{"findings": []}`

#### Scenario: a recorded trade-off
- **WHEN** the crossing carries a `shortcut:` comment or a comment stating a deliberate trade-off
- **THEN** the lens does not report it

### Requirement: The tests lens flags tests the diff weakens, skips or deletes

The tests guidance SHALL flag an existing test the diff weakens or removes,
judged from its removed and added lines: `weakened_assertion`, `skipped` and
`deleted_test`. A test renamed or moved with the same assertions, or deleted
with the code it covered, SHALL NOT be flagged. Grades are `low`, or `medium`
for a skipped or deleted test over code the diff also changes.
<!-- anchor: prompt.weakened-tests -->

#### Scenario: an exact assertion loosened
- **WHEN** the diff turns `assert format_total(-250) == "-$2.50"` into `assert "2.50" in format_total(-250)`
- **THEN** the tests lens reports a weakened assertion on that line

#### Scenario: a test skipped beside the code it covers
- **WHEN** the diff adds `it.skip` to a test of a function the same diff changes
- **THEN** the tests lens reports it, at up to `medium`

#### Scenario: a test moved into a nested class
- **WHEN** a test is renamed and moved with its assertion unchanged
- **THEN** the tests lens raises nothing about it

#### Scenario: a test deleted with its code
- **WHEN** the diff removes a function and the only test that calls it
- **THEN** the tests lens raises nothing about the deleted test

### Requirement: A rewritten test expectation is judged by the stated intent

The intent rubric SHALL flag an existing test's expected value edited to match
new output when the stated intent never says that behaviour should change,
graded `low` to `medium` (`expectation_rewritten`). The tests guidance SHALL
leave such edits to it, because the intent rides the intent call alone.
<!-- anchor: prompt.rewritten-expectation -->

#### Scenario: a refactor moves an expected value
- **WHEN** a PR stating "no behaviour change" edits a test to expect a fee of 599 where it expected 0
- **THEN** the intent check reports a rewritten expectation on the edited line

#### Scenario: the PR states the new behaviour
- **WHEN** the PR description says orders of exactly $50 now pay the flat fee
- **THEN** the same edit is the intent being met and nothing is raised

#### Scenario: the PR states no intent
- **WHEN** the PR has no title, description or commit messages
- **THEN** the intent check does not run and no lens raises the edit

### Requirement: One weak-test pattern list serves lgtmaybe and feature-complete

The weak-test pattern ids SHALL be defined once, in `engine/weak_tests.py`,
matching feature-complete's test-audit enum (`assertion_free`, `mocks_unit`,
`flaky`, `happy_path_only`, `smoke_only`, `bypass`, `snapshot_only`) plus the
changed-test ids. Every id SHALL appear in the prompt surface that owns it.
<!-- anchor: prompt.weak-test-ids -->

#### Scenario: a pattern is renamed
- **WHEN** an id in `weak_tests.py` changes
- **THEN** the prompt test fails until both tools and the prompt agree
