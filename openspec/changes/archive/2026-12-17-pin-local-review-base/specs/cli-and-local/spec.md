## MODIFIED Requirements

### Requirement: Local review needs no GitHub

`lgtmaybe review` in a repo SHALL build the context from git alone: branch
diff against the resolved base (`origin/HEAD` → `origin/main` →
`origin/master` → `main` → `master`, `--base` overrides), `--working` for the
whole worktree vs the merge-base, `--uncommitted` for edits vs HEAD, with
commit subjects feeding the intent lens. Both worktree modes include untracked
files (`.gitignore` honoured) as new-file patches, since `git diff` never
reports them; branch mode reviews committed history only. Paths are resolved
against the worktree's top level, not the caller's directory. An empty diff
SHALL make no model call and print no LGTM; it exits non-zero, naming
`--base`, when no default base existed and the comparison fell back to HEAD.
<!-- anchor: cli.local-context -->

#### Scenario: developer reviews before pushing
- **WHEN** `lgtmaybe review --working` runs in a repo with no PR
- **THEN** findings print locally (human/json/agent/sarif format); nothing posts

#### Scenario: developer reviews a file they have not added yet
- **WHEN** `lgtmaybe review --uncommitted` runs and a new file is untracked
- **THEN** the file is reviewed, unless `.gitignore` excludes it

#### Scenario: developer names a base that does not exist
- **WHEN** `--base` names a ref git cannot resolve (a typo, an unfetched branch)
- **THEN** it fails naming the ref and pointing at `git fetch`, not git's output

#### Scenario: review is started from a subdirectory
- **WHEN** `lgtmaybe review` runs from a package directory, not the repo root
- **THEN** it sees the whole worktree, with each file's head text loaded

#### Scenario: the base resembles a Git option or names an annotated tag
- **WHEN** an annotated tag or a ref starting with a dash resolves to a commit
- **THEN** the comparison and commit subjects use that commit, and branch
  mode records the commit ID as its base
