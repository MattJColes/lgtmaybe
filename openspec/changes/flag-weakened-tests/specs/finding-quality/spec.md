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

#### Scenario: a finding flags a weak test the diff adds or weakens
- **WHEN** a finding says an added test covers only the success case, only checks that the code ran, or calls a private helper, or the diff loosens, skips or deletes a test
- **THEN** it is judged on both sides of the diff, never as an absence claim or predicted failure; a rename, move or deletion with its code is dropped

#### Scenario: the lens fan-out overruns a whole-review ceiling
- **WHEN** lens calls pass `max_review_seconds` or `max_review_tokens`
- **THEN** the audit still runs, because a review that overran still needs
  pruning; only a termination signal skips it

#### Scenario: a large diff exhausts the reflection grounding budget
- **WHEN** reflection defers a finding and the full PR diff leaves no room for fetched code
- **THEN** the recheck retains patches for deferred findings and requested files, excluding unrelated patches so retrieved evidence reaches the auditor
