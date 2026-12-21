## ADDED Requirements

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
