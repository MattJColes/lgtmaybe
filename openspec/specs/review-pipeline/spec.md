# review-pipeline Specification

## Purpose

The engine (`engine/engine.py`, its preparation stages in
`engine/stages.py`) that turns a PR context into findings: a
composable pipeline — redact → split → cap → static-analysis → triage →
expand → batch → fan-out per lens → parse → merge/dedupe → snap → reflect →
filter — with budget behaviors that degrade loudly, never silently. The
budget and truncation ladder live in `budget-and-truncation`; static analysis
and triage in `static-analysis-and-triage`.

## Requirements

### Requirement: The pipeline degrades loudly, never silently

`LLMReviewEngine.review` SHALL run stages in order. Failed or skipped lens
calls yield partial results with a notice and hidden incomplete marker. This
includes calls past soft limits (`max_review_seconds` or billable
`max_review_tokens`, off by default). Surface stage failures and reviewable
code no configured lens can review (e.g. `categories: [spec]` without a
matching spec or linked issue).
<!-- anchor: engine.review -->

#### Scenario: a lens call fails
- **WHEN** a lens call raises (timeout, provider error) or returns unparseable
  output while others succeed
- **THEN** the summary carries the "N of M review calls failed" notice and the
  hidden incomplete marker the posting step keys on

#### Scenario: deadline passes mid-review
- **WHEN** lens calls are still queued after `max_review_seconds`
- **THEN** they are skipped and the summary carries the same partial-results notice

#### Scenario: token budget is exhausted mid-review
- **WHEN** the review's own billable tokens (never another review's on the same
  engine or process) reach `max_review_tokens` with calls queued
- **THEN** they are skipped and the summary names the budget alongside the
  partial-results notice, so a spend stop is never read as a clean review

#### Scenario: findings were suppressed
- **WHEN** a run suppresses findings (ignored fingerprint, inline pragma, or a
  previous run's 👎) and posts no others
- **THEN** the summary discloses the suppressed count instead of claiming LGTM

#### Scenario: earlier conversations are still open
- **WHEN** the PR carries unresolved conversations lgtmaybe opened on an earlier
  run and this run finds nothing
- **THEN** the summary says so instead of claiming LGTM — this run's count covers
  what it reviewed now, which an incremental run may not include

### Requirement: The summary names the lenses that completed

Every summary SHALL carry a hidden `<!-- lgtmaybe-lenses:… -->` marker listing,
sorted and comma-separated, the lenses that completed every call they were
given. A gate that wants "every lens ran" needs a positive list: a lens that
never ran leaves no failure notice to find. A lens with any failed or skipped
call is left out — the failure notice already names it — and the marker family
is disjoint from the summary, finding, reviewed and incomplete markers.
<!-- anchor: engine.lenses-marker -->

#### Scenario: a clean fast-preset round
- **WHEN** all four fast-preset calls succeed and no spec matched
- **THEN** the summary ends with `lgtmaybe-lenses:artefacts,code-health,correctness,security`

#### Scenario: one lens fails
- **WHEN** the security lens's call raises and the others succeed
- **THEN** the marker lists the other three and the incomplete notice names security

### Requirement: Per-lens fan-out through one bounded executor

Every `(batch, lens)` call SHALL run through one global bounded executor sized
by `max_concurrency` (auto: six, every provider). The executor size SHALL
determine only how the preset's calls are scheduled, never how many there are.
<!-- anchor: engine.fan-out -->

#### Scenario: Avoiding saturated pool deadlock
- **WHEN** rescuing calls after fan-out closes or splitting an oversized batch
  from a blocked worker
- **THEN** each uses a separate pool so no worker waits for work queued to its
  own pool

#### Scenario: parallel-capable default review
- **WHEN** a fast review uses cloud auto-concurrency
- **THEN** the security, correctness, code-health, artefacts, and architecture calls share the bounded executor and may overlap

#### Scenario: single-worker review
- **WHEN** a review sets `max_concurrency: 1` — a very slow local model, or a
  server whose own parallelism is one and whose calls must not queue
- **THEN** the same five calls run within the single-worker pool, serially

#### Scenario: deep audit
- **WHEN** a review uses the `full` preset
- **THEN** every built-in category runs, including tests and documentation

### Requirement: A transiently-failed call is re-run once

A `(batch, lens)` call that failed on the provider SHALL be re-run exactly once
after the fan-out drains, so one flaky call does not void the round's verdict.
Failures the reviewer's own request caused, and ceilings the user set, SHALL NOT
be re-run. Every rescue SHALL re-check the deadline, the token budget and the
interrupt first, and a run with no failures SHALL cost no extra calls.
<!-- anchor: engine.rescue -->

#### Scenario: one lens hits a transient provider failure
- **WHEN** a lens call fails on a rate limit, a 5xx or a stalled connection while
  its siblings succeed
- **THEN** it runs once more after the wave drains, and a review that recovers
  posts as complete instead of partial

#### Scenario: the failure would repeat identically
- **WHEN** a call returns unparseable output, hits the `max_tokens` ceiling,
  fails after the oversized-batch split already retried it smaller, or fails on
  a condition that cannot change mid-run — a spent quota, a dead credential
- **THEN** the identical request is not re-issued: it fails the same way, at
  cost. A reply that could not be parsed may still be reformatted once by a
  DIFFERENT request (see "An unparseable reply is reformatted once")

#### Scenario: a split piece fails on the provider
- **WHEN** an oversized batch was split and a piece failed on the provider
- **THEN** the rescue re-runs only the pieces that failed that way, never the
  oversized whole batch nor the pieces that answered

#### Scenario: the re-run fails too
- **WHEN** the rescue attempt fails as well
- **THEN** the round reports itself incomplete, naming the lens it lost, and no
  further attempt is made

### Requirement: An unparseable reply is reformatted once

A review reply that could not be parsed into findings SHALL be sent back to
the model exactly once — carrying the reply and the output schema, and no diff
— asking for it in the required shape. This is a different request from the
one that failed, which is why it is not the identical re-run the rescue wave
forbids. A reformatted lens SHALL count as complete and SHALL be named in the
summary, since a model that needs this is not honouring the schema.
<!-- anchor: engine.repair -->

#### Scenario: Guarding the reformat
- **WHEN** considering repair
- **THEN** skip truncated or empty replies, recheck all ceilings first and
  never reformat a repair. Only add findings and preserve the original failure
  reason on any failure.

#### Scenario: the model answers in prose
- **WHEN** a lens returns a complete review in the wrong wrapper
- **THEN** it is reformatted into findings, and the lens posts as complete
  rather than reporting nothing

#### Scenario: the reply was cut off
- **WHEN** a reply hit the output ceiling mid-container
- **THEN** it is not reformatted — its complete findings are already salvaged,
  and asking a model to finish a cut-off answer invites it to invent the tail

#### Scenario: the reformat fails too
- **WHEN** the reformatted reply is itself unparseable, or the call raises
- **THEN** no findings are added and the original failure reason stands, unless
  the schema-less re-run below recovers the lens

### Requirement: A schema-bound parse failure is re-asked without the schema

A parse failure on a call that sent the provider's JSON schema SHALL be
re-asked once with the schema omitted, when the reformat above could not
recover it. This is the last of three structured-output fallbacks and the only
one the adapter cannot detect for itself: a reply that is non-empty and
well-formed on the wire, but is not findings, looks like a clean success from
there.
<!-- anchor: engine.schemaless-retry -->

#### Scenario: Retry safeguards
- **WHEN** a reformat (an order of magnitude cheaper) has failed and all
  ceilings are rechecked
- **THEN** never re-ask a retry's own output. If the retry parses, mark that
  model to skip schema later and name the retry in the summary. Failure marks
  nothing because one bad reply cannot prove broken schema mode.

#### Scenario: the model's JSON mode produces unreadable replies
- **WHEN** a lens returns non-empty prose under `response_format` and the
  reformat cannot recover it
- **THEN** the lens is re-run without the schema and its findings post as
  complete

#### Scenario: no schema was ever sent
- **WHEN** the same failure happens with structured output off
- **THEN** nothing is re-asked, because the re-run would be the identical
  request the rescue wave forbids

#### Scenario: the re-run fails too
- **WHEN** the schema-less reply is unparseable as well
- **THEN** the original reason stands, no further call is made, and the model is
  not marked

### Requirement: Findings merge and dedupe across lenses

After the fan-out, findings SHALL be merged and de-duplicated keyed on
path/line/side, so overlapping lenses never post the same comment twice. The
merge SHALL run after suppression and the evidence gate, so a copy those drop
never displaces its location's surviving finding. At a shared key the merge
SHALL prefer an anchored finding over an unanchored one, because an unanchored
line is the model's guess.
<!-- anchor: engine.dedupe -->

#### Scenario: Separate tool hits
- **WHEN** merging scan findings
- **THEN** also key on title so distinct hits never merge with one another or
  with model findings

#### Scenario: two lenses flag the same line
- **WHEN** security and correctness both return a finding on one line
- **THEN** a single finding survives the merge

#### Scenario: the winning copy is gated
- **WHEN** a critical finding with no failure scenario and an evidenced medium
  finding share a line
- **THEN** the evidenced finding survives, and the review is not reported clean

#### Scenario: an unanchored copy would win the location
- **WHEN** an anchored medium finding and an unanchored medium finding with a
  longer body share a line
- **THEN** the anchored finding survives, so the unanchored severity floor
  cannot empty the review into a false clean verdict

#### Scenario: two advisories at one lockfile line
- **WHEN** osv-scanner reports two advisories, both at line 1 of `uv.lock`
- **THEN** both findings survive the merge

### Requirement: Line anchoring never trusts model arithmetic

The engine SHALL match by exact text, whitespace or unique substring, nearest
on ties. Only unmatched single-line defect anchors (32+ trimmed characters,
reviewed file) may move to a same-extension sibling on a unique exact side
match. Demote misses except non-scan RIGHT anchors quoting deletions verbatim,
which are dropped. Retain diagnoses without unsafe JS/TS edits. Drop redundant
copy advice on proven temporary arrays.
<!-- anchor: engine.snap -->

#### Scenario: miscount
- **WHEN** the anchor matches a different changed line
- **THEN** snap to that line

### Requirement: Path filters apply after the skip filter

The user's `include_paths` allowlist and `exclude_paths` denylist SHALL apply
right after generated/binary skipping; exclude wins, `**/`-prefixed patterns
also match at the repo root, and matching repository paths is case-sensitive
on every host.
<!-- anchor: engine.path-filters -->

#### Scenario: a file is both included and excluded
- **WHEN** a path matches `include_paths` and `exclude_paths`
- **THEN** it is excluded

#### Scenario: path case differs from the configured glob
- **WHEN** a repository path differs from a configured include or exclude glob
  only by letter case
- **THEN** the path does not match on Windows or POSIX hosts

### Requirement: Oversized single files are skipped and named

A patch over `max_file_diff_lines` SHALL be dropped with skip and path filters
before batching so no model call or recursive walk sees it. Name every dropped
path in the summary notice to disclose incomplete coverage. Like a lockfile
skip it does not count towards `max_files`. This catches generated content
missed by name filters. Set `0` to disable the cap.
<!-- anchor: engine.size-cap -->

#### Scenario: a hand-named generated data blob
- **WHEN** the PR changes a 154,000-line `clause_index.json` and one source file
- **THEN** only the source file is reviewed and the summary names the skipped blob

#### Scenario: the cap is disabled
- **WHEN** `max_file_diff_lines` is `0`
- **THEN** no file is skipped for size and no size notice is posted

### Requirement: A lens may defer once for bounded read-only context

With `mid_review_retrieval` on, a lens answering `needs` SHALL rerun once with
read-only paths/symbols (redacted, capped at `MAX_FETCH_FILES` and a quarter
of `max_input_tokens`) appended to its uncached block, never the shared
prefix. Report only what fetched code changes and deduplicate repeats.
Off by default, it leaves prompts byte-identical and never parses `needs`.
<!-- anchor: engine.mid-review-retrieval -->

#### Scenario: a lens asks to read a file
- **WHEN** a lens requests an unseen file
- **THEN** rerun with that file and keep prior findings unless validly withdrawn

#### Scenario: a requested definition is outside a shown hunk
- **WHEN** an unqualified name resolves to one batch file or is requested as `path::name`
- **THEN** include the unique, partly or fully hidden head definition only if the rerun fits
  with framing, preserving other requests

#### Scenario: the re-run asks again
- **WHEN** the re-run also answers with `needs`
- **THEN** it is ignored — one hop per (batch, lens), so at most one extra call

#### Scenario: a requested file is too big for the budget
- **WHEN** a file does not fit what is left of the budget
- **THEN** its outline is sent instead, with the bodies of the definitions the
  diff names when those fit too; a file that fits is sent whole, as before

#### Scenario: nothing readable comes back
- **WHEN** nothing resolves or even an outline exceeds the budget
- **THEN** the first call's findings stand, and the call is not a failure

#### Scenario: the deferral arrives past a ceiling
- **WHEN** the wall-clock deadline or token budget has passed when a lens defers
- **THEN** nothing is fetched, the first call's findings stand, and the run
  reports the existing incomplete-results notice

#### Scenario: retrieval is off or nothing can fetch
- **WHEN** `mid_review_retrieval` is off, or no read-only reader is injected
- **THEN** no lens is asked for `needs` and none is ever re-run

### Requirement: The retrieval re-run reports only what the fetched code changes

The re-run SHALL be shown the first call's findings as a numbered, redacted
EARLIER block on its own uncached block, told they are kept, and asked (schema
`RerunResult`) for new findings plus `withdraw` entries (`index`, non-blank
`reason`) for earlier findings the fetched code proves wrong. The result is
the first call's findings minus valid withdrawals, plus the new ones.
<!-- anchor: engine.retrieval-withdraw -->

#### Scenario: Validating withdrawals
- **WHEN** a rerun requests withdrawals
- **THEN** read only the findings envelope, none with two envelopes. Honour
  only if the primary answered the first request. Ignore out-of-range indices
  and refuse to remove `security` or `critical` findings. Log honoured and
  refused withdrawals (indices and counts only) and count both in the summary.

#### Scenario: the fetched code disproves an earlier finding
- **WHEN** the re-run answers `{"findings": [], "withdraw": [{"index": 0, "reason": "…"}]}`
  for a `correctness` finding rated `high`
- **THEN** that finding is dropped and the summary counts it as withdrawn

#### Scenario: fetched text tries to withdraw a security finding
- **WHEN** the re-run withdraws a `security` (or `critical`) finding
- **THEN** the finding is kept and the summary names the refused withdrawal

#### Scenario: the re-run does not parse, or not on the first try
- **WHEN** the re-run is unparseable, cut off, answered by a recovery rung, or
  answered after an adapter retry or by a fallback model
- **THEN** every first-call finding is kept

#### Scenario: an example object precedes the answer
- **WHEN** a `{"withdraw": [...]}` example comes before the real envelope,
  which says `"withdraw": []`
- **THEN** nothing is withdrawn

### Requirement: Related tests ride the tests lens and reflection by default

With `related_tests` enabled by default and a corpus wired, the engine SHALL name
the functions whose bodies the diff changes (ast-grep over head text, at most
`MAX_CHANGED_SYMBOLS`), find the test files in the corpus that use those names, and
prepend one wrapped TESTS block to the uncached block of the call carrying the
`tests` category, never the shared prefix.
<!-- anchor: engine.related-tests -->

#### Scenario: Bounding test evidence
- **WHEN** building a TESTS block from the trusted base checkout (GitHub) or local
  worktree
- **THEN** parse without execution. Include one line per function and redacted text
  of up to `MAX_RELATED_TEST_FILES` unchanged files. Limit each insertion with
  instructions to 4,000 tokens and one eighth of `max_input_tokens`. Reflection gets
  the same block only for tests findings, otherwise zero bytes.

#### Scenario: large diff (8,192+ tokens)
- **WHEN** linked patches fit half the diff, 8,192 tokens and the batch budget
- **THEN** also recheck sources with shown tests (tests lens) and changed tests
  referencing backtick identifiers (spec lens), once each
- **AND** audit those categories separately before merging same-line findings

#### Scenario: a changed function has an existing test
- **WHEN** the diff changes `parse` and `tests/test_parser.py` calls it
- **THEN** the tests call shows that test, and every other call is unchanged

#### Scenario: off, no corpus, or nothing found
- **WHEN** the switch is off, the forge has no base checkout (GitLab, Gitea,
  Azure DevOps), ast-grep fails, or no test references a changed function
- **THEN** no block is sent and every prompt is byte-identical

#### Scenario: a test file the PR changes
- **WHEN** a referencing test file is in the PR's changed files
- **THEN** it is named as changed but not read, because the diff shows it

#### Scenario: an unchanged test exceeds the budget
- **WHEN** a test file cannot fit
- **THEN** omit its text and try smaller files, skipping the block if even the manifest cannot fit

### Requirement: Context expansion is asymmetric and bounded

Hunks SHALL be padded with surrounding file content, budget-scaled and capped
by `context_lines`: the full budget before the hunk, a quarter (floored at one
line) after — the enclosing signature explains a change better than what
follows. Inline positions stay bound to the real diff, so context-only lines
never carry comments. A definition widens the leading pad only while it still
CONTAINS the hunk — one that closed above it encloses nothing.
<!-- anchor: engine.context-expansion -->

#### Scenario: Spare room in multiple intact batches
- **WHEN** padding found no room, with retrieval and review token caps off
- **THEN** retry enabled padding per batch only if all active prompts fit with
  framing. Preserve file and batch boundaries.

#### Scenario: Touching windows
- **WHEN** padded windows meet
- **THEN** merge the hunks and fill gaps with context so the patch stays
  monotonic and each line appears once

#### Scenario: context lines never take comments
- **WHEN** a finding lands on an expansion-only line
- **THEN** it maps to nothing in the real diff and is dropped, never mis-posted

#### Scenario: two nearby hunks are padded into each other
- **WHEN** a hunk's leading pad reaches the previous hunk's trailing pad
- **THEN** both are emitted as one hunk whose header describes what it holds

#### Scenario: the change sits below a closed definition
- **WHEN** a hunk is on module-level code after a function has ended
- **THEN** the pad does not reach back into that function's body

### Requirement: Profile traces finding flow

The opt-in review profile SHALL report the parsed finding count for every
successful review-lens call and SHALL compare their total with the count
returned after the pipeline. A valid empty findings payload MUST render as
zero, a parse failure MUST render as an error rather than zero, and calls that
do not produce review findings MUST remain uncounted.
<!-- anchor: engine.profile-findings -->

#### Scenario: model returns valid empty findings
- **WHEN** every review lens returns a valid empty findings payload
- **THEN** each review call reports zero parsed findings and the profile reports zero parsed and zero returned

#### Scenario: response cannot be parsed
- **WHEN** a provider call succeeds but its response is not valid findings JSON
- **THEN** that call's profile row reports the parse failure and does not report zero parsed findings

#### Scenario: downstream stages remove findings
- **WHEN** review calls parse one or more findings that dedupe, suppression,
  reflection, or filtering later removes
- **THEN** the profile's parsed total exceeds its returned total so the loss is
  distinguishable from an empty model response
