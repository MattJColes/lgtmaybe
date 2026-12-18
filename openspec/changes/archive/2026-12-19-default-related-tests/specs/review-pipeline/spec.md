## RENAMED Requirements
- FROM: `### Requirement: Related tests ride the tests lens and reflection, opt-in`
- TO: `### Requirement: Related tests ride the tests lens and reflection by default`

## MODIFIED Requirements

### Requirement: Related tests ride the tests lens and reflection by default

With `related_tests` enabled by default and a corpus wired, the engine SHALL name the functions
whose bodies the diff changes (ast-grep over head text, at most
`MAX_CHANGED_SYMBOLS`), find the test files in the corpus that use those names,
and prepend one wrapped TESTS block to the uncached block of the call carrying
the `tests` category, never the shared prefix. The block names one line per
function and the redacted text of at most `MAX_RELATED_TEST_FILES` unchanged
test files. Each insertion including instructions SHALL fit within 4,000 tokens
and one eighth of `max_input_tokens`. Reflection gets the same
block when it judges a tests finding, and zero bytes otherwise. The corpus is
the trusted base checkout (GitHub) or the local worktree, parsed, never run.
<!-- anchor: engine.related-tests -->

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
