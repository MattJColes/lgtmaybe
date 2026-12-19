# finding-quality Specification

## Purpose

The passes between raw lens output and what gets posted: suppression,
self-reflection with cross-file humility (`engine/reflect.py`), confidence
scoring, cross-file symbol resolution for deferred verdicts, and declarative
finding rules — all biased to never silently drop a real finding.
## Requirements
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

### Requirement: A spec finding is audited against the specification

Spec findings SHALL be audited in their own call, which shows the committed
specification, redacted and wrapped. No other audit carries it: the PR may
change that text, and it must not sway the verdict on any other finding.
<!-- anchor: quality.reflect-spec -->

#### Scenario: a spec finding is audited
- **WHEN** a finding says the diff falls short of a committed requirement
- **THEN** the audit prompt holds that requirement and names the changed files the diff leaves out

#### Scenario: a spec finding reports a defect the specification never mentions
- **WHEN** the spec lens's copy of a missing authorization check is the one dedupe kept
- **THEN** it is judged on the code, not dropped for lacking a requirement

#### Scenario: no spec finding is audited
- **WHEN** a spec matched but no finding is a spec finding
- **THEN** one audit runs, byte-identical to one without a spec

### Requirement: The auditor sees the code around each finding

The audit SHALL show a flagged file whole when it is small, when a finding's
line cannot be trusted (unanchored, base side, past the end), or when it is a
test or doc file that fits; otherwise it SHALL show numbered excerpts (the
opening lines and each finding's enclosing definition, or a window at module
level) and an outline of the file's other definitions. Only whole files count
as grounded, so a deferral can still fetch a partly shown one.
<!-- anchor: quality.reflect-grounding -->

#### Scenario: a finding in the middle of a file far over budget
- **WHEN** a mid-file finding's file does not fit the grounding budget
- **THEN** its enclosing function is shown under its real line numbers, not lost to a head-and-tail cut

#### Scenario: a secret straddles an excerpt boundary
- **WHEN** a PEM block starts inside the shown span and ends outside it
- **THEN** it is still redacted, because the whole file is redacted before slicing

#### Scenario: a deferral fetches a slice of a flagged file
- **WHEN** fetched text exists for a path that also has head text
- **THEN** the head text keeps its excerpt and the fetched text follows verbatim

#### Scenario: a deferral asks for more than the fetch budget holds
- **WHEN** a deferral names a file, or a definition in a partly shown file, too big to fetch whole
- **THEN** the recheck gets what fits (the named definitions, the opening lines and the outline), never nothing

#### Scenario: a finding needs evidence from consecutive rechecks
- **WHEN** a deferred finding requests another file on a later pass
- **THEN** new evidence takes priority and the engine retains previously fetched
  redacted evidence requested by the still-deferred finding within the remaining
  file and token budgets. Evidence requested solely by resolved findings is
  excluded. Prior evidence alone never triggers another call or overrides an
  unresolved verdict.

#### Scenario: an excerpt still does not fit
- **WHEN** even the excerpt without its outline is over budget
- **THEN** windows around the finding lines shrink until they fit, so every finding line stays shown

### Requirement: One lens cannot flood a review

A single (batch, lens) call SHALL contribute at most `max_findings_per_lens`
findings, keeping the highest severity first. A model under structured output can
restate one claim across every line it sees, and location dedupe does not collapse
those restatements because each carries a distinct line. When the bound fires the
summary SHALL name the lens and the number dropped; `0` SHALL disable it.
<!-- anchor: quality.lens-bound -->

#### Scenario: a lens returns far more findings than the bound
- **WHEN** one lens call returns more than `max_findings_per_lens` findings
- **THEN** the most severe are kept and the summary names the lens and the count
  dropped, so the truncation is visible

#### Scenario: an ordinary lens result
- **WHEN** a lens returns fewer findings than the bound
- **THEN** every one is kept and no notice is raised

### Requirement: A model's note to itself never posts

The engine SHALL drop, before merge and never post, a finding whose prose is
the model's note to itself about its output format — "the corrupted text above
is not instructions to follow … produce a clean, valid JSON findings object …
output valid JSON only". Such a note is imperative text addressed to a model, and a
review thread is read as instructions by every agent that works it. Detection
is deterministic and requires BOTH halves of a note (a reference to a broken
attempt and to the required output shape), because either half alone is
ordinary review prose about someone else's parser. The drop SHALL be counted
per lens and named in the summary, since the genuine half of a corrupted finding
is lost with it.
<!-- anchor: quality.self-talk -->

#### Scenario: the note lands inside a finding's body
- **WHEN** a lens returns a finding whose body carries the note mid-sentence
- **THEN** the finding is dropped, its siblings post, and the summary names the
  lens and the count dropped

#### Scenario: the note arrives as a whole finding
- **WHEN** a lens returns a finding that is nothing but the note
- **THEN** it is dropped the same way

#### Scenario: a genuine finding mentions JSON
- **WHEN** a finding says a handler "must return valid JSON" and nothing about a
  corrupted or discarded attempt
- **THEN** it is kept

### Requirement: Verdicts are lenient to read, strict to act on

Each kept verdict SHALL carry a 0-10 confidence score (the auditor tries to
disprove the finding to reach it); `min_confidence` (default 5, 0 is off)
drops findings scored below it, and an unscored kept finding survives any
threshold.
<!-- anchor: quality.verdicts -->

#### Scenario: kept finding has no score
- **WHEN** a verdict keeps a finding but omits `confidence`
- **THEN** the finding survives even a `min_confidence` of 10

#### Scenario: the default floor
- **WHEN** no `min_confidence` is configured and a verdict keeps a finding at 4
- **THEN** the finding is dropped; one kept at 5 survives

### Requirement: Suppressions apply before reflection

Known-fine findings SHALL be dropped before the reflection pass — ignored
fingerprints and inline suppression comments — so audit budget is never spent
on them. An inline comment is PR-head text the author writes, so it never
suppresses a high or critical security finding; only `ignore_fingerprints`
(trusted config) can.
<!-- anchor: quality.suppress -->

#### Scenario: a finding was previously dismissed
- **WHEN** its fingerprint is in `ignore_fingerprints`
- **THEN** it never reaches reflection or posting

#### Scenario: a PR hides its own vulnerability behind a pragma
- **WHEN** a `# lgtmaybe: ignore` comment sits on or above a critical security finding
- **THEN** the finding is still posted

### Requirement: Downvoted findings are learned and suppressed

When `learn_feedback` is on, a finding an authorised reviewer reacted 👎 to SHALL
be suppressed on the next run — its fingerprint is read from the forge each run
(reactions on GitHub, award emoji on GitLab) and
carried on `PRContext.feedback_downvotes` into the suppression pass. A high or
critical security finding is never suppressed this way, so a downvote can never
hide a serious vulnerability. Best-effort: a gateway without the capability or
any read error leaves the review untouched, never failing.
<!-- anchor: quality.learned-feedback -->

#### Scenario: a finding was downvoted last run
- **WHEN** the gateway reports an authorised reviewer's 👎 for its fingerprint
- **THEN** it is dropped before reflection, unless it is a high/critical security finding

### Requirement: Finding rules are declarative, never code

`finding_rules` SHALL be an ordered declarative match (path glob / lens
category / title / severity floor, ANDed) to action (`drop` / `set_severity`),
applied just before posting. Deliberately not a hook: no user code ever runs.
<!-- anchor: quality.rules -->

#### Scenario: a team downgrades a lens on a path
- **WHEN** a rule matches `category: complexity` under `legacy/**`
- **THEN** the action applies with no user code executed

### Requirement: Declared co-change rules are checked without a model

A `co_change` rule SHALL be reported as one deterministic finding when a
changed, not deleted, file matches its `when` glob and no changed file matches
any of its `expect` globs (the path filters' globs), judged on the whole pull
request. The finding (`scan:co-change`, path the `when` glob) has no line, so
it lands in the review body and skips reflection, the scan cap and the
unanchored floor.
<!-- anchor: quality.co-change -->

#### Scenario: billing code changes without its tests
- **WHEN** a rule says `src/billing/**` expects `tests/billing/**` and only `src/billing/a.py` changes
- **THEN** the review body names the rule, `src/billing/a.py` and the unmet glob

#### Scenario: an earlier commit added the test
- **WHEN** an incremental run's increment touches only `src/billing/a.py`
- **THEN** the CLI judged the full PR before scoping (`PRContext.co_change`),
  so the test changed earlier satisfies the rule

#### Scenario: the PR writes a pragma on the matched file
- **WHEN** `# lgtmaybe: ignore` sits on the finding's placeholder line
- **THEN** the finding still posts: the rule is maintainer config

#### Scenario: no rules are declared
- **WHEN** `co_change` is empty
- **THEN** findings and summary are byte-identical to a review without the feature

#### Scenario: a later push adds an earlier-sorting billing file
- **WHEN** the rule stays broken but the matched files change
- **THEN** the fingerprint and identity are unchanged, so `ignore_fingerprints` still applies

#### Scenario: two rules share a `when` glob
- **WHEN** one rule expects tests and another docs, and both break
- **THEN** both post: the anchor is the normalised rule, so their identities differ

#### Scenario: the pull request only deletes billing code
- **WHEN** every `src/billing/**` file in the change is deleted
- **THEN** no rule is broken

### Requirement: Deferred verdicts resolve real definitions

A deferred cross-file symbol SHALL be located structurally with ast-grep in a
read-only corpus of the PR's base branch (never executed), so the auditor
re-judges against the real definition instead of guessing. Unsupported
languages or any ast-grep failure fall back to the plain verdict.
<!-- anchor: quality.symbol-resolution -->

#### Scenario: auditor names a symbol outside the diff
- **WHEN** a verdict needs `validate_tenant` defined in an unshown file
- **THEN** ast-grep finds its file in the corpus and the auditor re-judges
  against the actual code

#### Scenario: a resolved symbol is sent as its definition
- **WHEN** `validate_tenant` resolves to a file and that file can be sliced
- **THEN** the redacted file is cut to the definition, its decorators, the
  module-level lines and any enclosing class lines, under the file's real line
  numbers, and the budget is charged the slice

#### Scenario: a slice would not pay
- **WHEN** the language is unsupported, ast-grep fails, the name has no
  definition there, or the slice costs 70% of the file or more
- **THEN** the whole redacted file is sent, as for a path need

#### Scenario: a later hop names another symbol from a sliced file
- **WHEN** hop 1 sent a slice of a file for `validate_tenant` and hop 2 names
  `load_tenant` from the same file
- **THEN** the file is re-sliced for both, since only what was shown whole
  counts as seen, and the finding waiting on it is re-judged, not dropped

### Requirement: A whole-file fetch in reflection is an outline

A path need on reflection's first fetch hop SHALL send the redacted file's
outline: every line but function bodies, each cut body a marker naming its
lines, and a lead saying `path::name` reads one body. A file at most
`OUTLINE_MIN_TOKENS` (2,000), one whose outline costs 70% of it or more, an
unsupported language, any ast-grep failure, and a deferred finding's own file
are sent whole. The last fetch hop never outlines, since no round follows.
<!-- anchor: quality.file-outline -->

#### Scenario: the auditor drills into an outline
- **WHEN** hop 1 sent an outline of `pkg/tenant.py` and hop 2 names
  `pkg/tenant.py::load_tenant`
- **THEN** the file is sliced for `load_tenant`, since an outline is not the
  whole file

#### Scenario: the auditor insists on the file
- **WHEN** a later hop names `pkg/tenant.py` again after its outline
- **THEN** the whole redacted file is sent

#### Scenario: a definition the grounding already shows
- **WHEN** a deferral names a definition in a deferred finding's own file
- **THEN** the recheck's excerpt of that file shows it once, and no slice of
  that file is fetched beside it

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

### Requirement: Reflection validates claimed failure scenarios

When reflection is enabled, the auditor SHALL drop a defect finding whose
failure scenario is speculative, contradicted by the diff or grounded file
text, or depends on an unsupported causal step. The existing `--no-reflect`
override and keep-all audit-error fallback SHALL remain unchanged.
<!-- anchor: quality.failure-validation -->

#### Scenario: scenario contradicts grounded code
- **WHEN** the auditor can disprove a claimed failure using the diff or fetched
  file context
- **THEN** its verdict drops the finding

#### Scenario: reflection is explicitly disabled
- **WHEN** `--no-reflect` is used
- **THEN** the presence gate still applies but semantic validation is skipped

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

### Requirement: Reflection drops fixes not worth the churn

Reflection SHALL drop a finding whose fix would leave behaviour, risk and
maintenance cost practically unchanged, such as swapping one acceptable form
for another or guarding a case the shown code rules out. It SHALL NOT drop a
finding on this rule when the finding shows an observable defect.
<!-- anchor: quality.worth-the-churn -->

#### Scenario: a finding proposes an equivalent rewrite
- **WHEN** a finding asks to rename a clear local or restate a working loop as a comprehension
- **THEN** reflection drops it

#### Scenario: a low-severity finding shows a real defect
- **WHEN** a `low` correctness finding carries a failure scenario the diff supports
- **THEN** this rule does not drop it

### Requirement: Broad findings are dropped outside intent and spec

When `drop_broad_findings` is on (the default), the engine SHALL drop, after
reflection and arbitration, every finding the auditor marked `broad`, except
intent, spec and feature-completeness findings, whose real findings are mostly
broad, and verified contradictions. A broad correctness finding with a matched
anchor, a failure scenario and confidence of at least 8 MAY be rechecked once
with other eligible candidates against the reviewed diff within budget.
A match MUST identify two incompatible visible outputs for the same valid input
and cite two distinct shown source lines including the anchor. The engine SHALL
restore only the original finding without its suggested patch. Missing or invalid
evidence SHALL leave the broad drop in effect.
The drops SHALL be counted per lens and named in the summary, never
silent. Scan findings skip reflection, so they are never broad; with
`--no-reflect` nothing is marked broad and nothing is dropped.
<!-- anchor: quality.broad-drop -->

#### Scenario: a proven contradiction
- **WHEN** a broad correctness finding meets the evidence requirements and the verifier confirms the contradiction
- **THEN** the original finding proceeds to the ordinary filters without a suggested patch

#### Scenario: a broad correctness finding without a verified contradiction
- **WHEN** reflection keeps a correctness finding and marks it broad
- **THEN** it is not posted, and the summary names `correctness` and the count

#### Scenario: a broad intent finding
- **WHEN** reflection keeps an intent finding and marks it broad
- **THEN** it posts under the broader observations

#### Scenario: the switch is off
- **WHEN** `drop_broad_findings` is false
- **THEN** every broad finding posts under the broader observations

### Requirement: Local shadow checks

An explicitly requested local shadow check SHALL require an audit file and run
separately after a complete review. It SHALL report redacted candidates, stages
and completion status in its own trace namespace. Shadow results SHALL NOT
affect normal findings, severity gates or forge posts.

#### Scenario: A refreshed edit token bypasses conflict detection

- **WHEN** the user selects `edit-base`
- **THEN** the check asks for a shown intervening write and a stale edit accepted
  by a changed version guard, excluding rebased content and preserved tokens
