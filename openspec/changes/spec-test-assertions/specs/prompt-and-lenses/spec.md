## MODIFIED Requirements

### Requirement: The spec lens judges the diff against a committed specification

A review SHALL check the diff against a specification the repository commits
(OpenSpec, GitHub Spec Kit, Kiro, or a `spec_paths` layout) when one is detected
AND matches the PR, reporting both the diff falling short of the spec and the
spec failing to cover the diff. Detection is a filesystem probe and selection is
deterministic — the PR editing a spec, a branch or stated intent naming one —
so no match SHALL skip the lens with no prompt bytes and no model call. Spec
text SHALL be treated as untrusted data in its own neutralised block, carried
only on the spec call, and read from the workspace except for files the PR
changes, which come from its head text. A changed test SHALL get a low finding
on its assertion only when a concrete violation of its criterion would pass.
Equivalent checks count. Incomplete evidence warrants silence.
<!-- anchor: prompt.spec-lens -->

#### Scenario: no spec system in the repository
- **WHEN** the workspace holds no known spec layout
- **THEN** the lens adds no call or prompt bytes

#### Scenario: a spec directory unrelated to the PR
- **WHEN** no spec is edited or named by the branch or stated intent
- **THEN** no spec is selected and the lens is skipped — an un-archived change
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
  against the specs that did fit — rather than skipping silently like a no-match
- **AND** a selected spec that lost the shared budget to a higher-ranked one is
  logged, not reported: it could have fit, so the notice's advice would be wrong
