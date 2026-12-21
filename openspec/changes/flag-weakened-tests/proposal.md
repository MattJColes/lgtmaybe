## Why

The tests lens only flags weak tests that the diff adds. It says nothing when a
PR weakens or removes a test that already exists. That is how a coding agent
most often games a suite: it loosens an assertion, skips the test or edits the
expected value until the test goes green (issue #1035).

## What Changes

- The tests lens and the fast preset's artefacts group flag an existing test
  the diff weakens or removes: `weakened_assertion`, `skipped` and
  `deleted_test`, read from the removed lines beside the added ones. A rename,
  a move with the same assertions, or a test deleted with its code is spared.
- The intent rubric flags `expectation_rewritten`: an expected value edited to
  match new output while the stated intent never says that behaviour changes.
  It lives there because intent rides the intent call alone. With no stated
  intent the intent lens does not run, so the pattern stays quiet.
- Reflection judges these findings from both sides of the diff and drops the
  rename, move and deleted-with-code cases.
- The added-test patterns gain `snapshot_only` and name `mocks_unit`, and every
  id lives once in `engine/weak_tests.py`, matching feature-complete's
  test-audit enum.
- Eval fixtures: one per pattern and three silent controls. Eval manifests can
  carry a stated intent (`title`, `description`).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `prompt-and-lenses`: tests the diff weakens, rewritten expectations, shared ids.
- `finding-quality`: reflection judges a weakened test from both sides.

## Impact

Prompt text only: the tests guidance, the intent rubric and the reflection
system prompt. No new model call and no new config. A new benchmark suite in
lgtmaybe-benchmarks measures recall on the new targets and false positives on
the controls.
