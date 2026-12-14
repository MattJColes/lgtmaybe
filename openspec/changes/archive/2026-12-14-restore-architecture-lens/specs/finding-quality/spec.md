## MODIFIED Requirements

### Requirement: Self-reflection with a keep-all safe default

After merge/dedupe the provider SHALL audit its own findings and drop the ones
it marks low-confidence, including cross-file false positives whose validity
hinges on unshown code — while gap findings (performance, complexity, intent,
spec) stay valid. Missing-test/doc and architecture findings SHALL keep that
protection only when what they rely on is shown; otherwise they are claims
about unshown code like any other. An unparseable audit keeps everything.
<!-- anchor: quality.reflect -->

#### Scenario: reflection output can't be parsed
- **WHEN** the audit reply fails to parse
- **THEN** every finding is kept — a broken audit never silently drops findings

#### Scenario: a lockfile finding backed by a scanner hint
- **WHEN** a finding sits on a lockfile the diff never shows and a scanner hint backs it
- **THEN** the audit gets that hint, redacted and wrapped, as its evidence; with
  no such finding the audit prompt is byte-identical

#### Scenario: the test a finding calls absent lives in an untouched file
- **WHEN** a finding says the change adds no test and no test file is in front of the auditor
- **THEN** the carve-out does not protect it — it is judged as a cross-file absence claim

#### Scenario: related tests are in front of the auditor
- **WHEN** `related_tests` found tests of the changed functions and a tests finding is audited
- **THEN** the audit gets that block as evidence; with no tests finding it adds zero bytes

#### Scenario: a finding flags a weak test the diff itself adds
- **WHEN** a finding says an added test covers only the success case, only checks that the code ran, or calls a private helper instead of the public entry point
- **THEN** the test is in front of the auditor, so it is judged on what it shows, never as an absence claim or a predicted test failure

#### Scenario: the lens fan-out overruns a whole-review ceiling
- **WHEN** lens calls pass `max_review_seconds` or `max_review_tokens`
- **THEN** the audit still runs, because a review that overran still needs
  pruning; only a termination signal skips it

#### Scenario: a large diff exhausts the reflection grounding budget
- **WHEN** reflection defers a finding and the full PR diff leaves no room for fetched code
- **THEN** the recheck retains patches for deferred findings and requested files, excluding unrelated patches so retrieved evidence reaches the auditor

### Requirement: Defect findings earn eligibility with causal evidence

The engine SHALL require a non-blank `failure_scenario` for security,
correctness, deprecation, and performance findings before reflection and SHALL
apply the rule regardless of model-selected severity. Tests, documentation,
complexity, intent, ponytail, architecture, and custom-lens findings SHALL
remain eligible without one. A fast-preset finding the model left unattributed
carries the `code-health` group id and SHALL be gated too, since it cannot show
it belongs to an exempt member.
<!-- anchor: quality.failure-scenario -->

#### Scenario: model lowers severity to avoid evidence
- **WHEN** a correctness finding is marked `low` with no failure scenario
- **THEN** the engine drops it before reflection and posting

#### Scenario: gap finding has no runtime failure
- **WHEN** a tests finding has `failure_scenario: null`
- **THEN** it remains eligible for reflection and posting

#### Scenario: architecture finding has no runtime failure
- **WHEN** an architecture finding has `failure_scenario: null`
- **THEN** it remains eligible for reflection and posting

### Requirement: Opposing advice is arbitrated, never posted together

Two findings that give opposite advice about the same code SHALL NOT both post.
Reflection keeps the higher-ranked of two opposite recommendations from ranked lenses; a
deterministic backstop (`resolve_conflicts`) then drops a finding from a
declared-opposed lens pair within `NEAR_LINES` of a higher-ranked one. Both rank
by `PRECEDENCE`, Ponytail 5's review order with architecture above complexity and leanness last. The backstop
SHALL run before the location merge and again after reflection, so a merge keyed
on path/line/side never collapses an opposed pair before a referee sees it.
<!-- anchor: quality.conflicts -->

#### Scenario: a cut beside a fix
- **WHEN** ponytail recommends cutting lines a security finding three lines away says to guard
- **THEN** only the security finding posts, whatever the two findings' severities

#### Scenario: a cut across a boundary
- **WHEN** ponytail recommends collapsing a port that an architecture finding on a nearby line relies on
- **THEN** only the architecture finding posts

#### Scenario: an opposed pair shares one line
- **WHEN** a medium ponytail cut and a low correctness fix land on the same line
- **THEN** the correctness finding posts alone: the merge cannot collapse the
  pair by severity first

#### Scenario: both findings can be right
- **WHEN** performance and ponytail flag the same loop with compatible advice
- **THEN** both post: the backstop never drops an undeclared pair, and
  reflection drops one only when the two actually advise opposite things

#### Scenario: reflection is off
- **WHEN** `reflect` is false
- **THEN** the deterministic backstop still drops the opposed lower-ranked finding

#### Scenario: a lens declares no opposition
- **WHEN** one finding is a group id, unattributed, a custom or pack lens, or a scanner hit
- **THEN** the backstop never drops it — only declared pairs are arbitrated, and every drop is logged
