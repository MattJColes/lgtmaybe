# risk-of-change Specification

## Purpose

Gives every review a single, deterministic answer to "how far could this change
reach?" - a risk level with its reasons - so a reviewer can size their attention
before reading a line, and a merge gate can act on it without a model call.
## Requirements
### Requirement: Every review carries a deterministic risk verdict

With `risk.enabled` on (the default), every review SHALL assess the change's
risk as one of `low`, `medium`, `high` or `critical`, together with the
reasons that produced it. The assessment MUST NOT call the model: it derives
only from the changed paths, the diff, and a read-only scan of the workspace,
so the same PR and workspace always yield the same verdict. With
`risk.enabled` off, no verdict, marker, section or label is produced.
<!-- anchor: risk.assess -->

#### Scenario: Risk assessment failure
- **WHEN** assessment fails
- **THEN** report an unavailable verdict without failing the review

#### Scenario: default configuration
- **WHEN** a review runs with no risk configuration
- **THEN** the review summary carries a risk level and at least one reason

#### Scenario: assessment disabled
- **WHEN** `risk.enabled` is false
- **THEN** the summary, overview and labels carry no risk verdict

#### Scenario: assessment raises
- **WHEN** the workspace scan fails unexpectedly
- **THEN** the review still posts, the summary line reads `risk unavailable`, and no risk marker is carried

### Requirement: Blast radius counts the importers of each changed file

The assessment SHALL count, for each changed file in a supported language
(Python, TypeScript, JavaScript), the distinct non-test workspace files that
import it, excluding the file itself and any file the pull request adds or
changes. Five or more importers SHALL raise the verdict to at least `medium`,
and twenty or more to at least `high`. Each file that raises the level SHALL
be named with its count.
<!-- anchor: risk.blast-radius -->

#### Scenario: New file
- **WHEN** the PR adds a file
- **THEN** record a measured zero existing importers because new dependencies
  are visible in the diff

#### Scenario: Core paths
- **WHEN** a changed file outside tests and documentation matches any
  `risk.core_paths` glob
- **THEN** raise the verdict to at least `high` regardless of importer count,
  also when its importers cannot be counted. Render paths as one-line inline
  code with backticks stripped.

#### Scenario: a widely imported module changes
- **WHEN** a changed Python module is imported by 84 files in the workspace
- **THEN** the verdict is at least `high` and names that module as imported by 84 files

#### Scenario: a configured core path changes
- **WHEN** `risk.core_paths` is `["src/shared/**"]` and `src/shared/clock.py` changes with two importers
- **THEN** the verdict is at least `high` and names `src/shared/clock.py` as a core path

#### Scenario: a new file
- **WHEN** the pull request adds `src/new_core.py` and ten new files that import it
- **THEN** it contributes no importers and is not reported as unassessed, whether
  the workspace is the base checkout or the PR head

### Requirement: Unmeasured blast radius is named, never scored low

The verdict SHALL name a changed code file as "blast radius not assessed" when
its blast radius cannot be measured - no workspace available, the scan
exceeded its time limit, or the file's language is not supported - and SHALL
still apply every other factor.
<!-- anchor: risk.unassessed -->

#### Scenario: Displaying low risk
- **WHEN** a low verdict includes unassessed code
- **THEN** show the caveat alongside the level wherever rendered including
  summary and overview, excluding marker consumers

#### Scenario: Classifying failures
- **WHEN** a scan exceeds its time limit or exits with error
- **THEN** discard partial output and mark every supported changed file
  unassessed. Unsupported language affects only that file. Other failures make
  the whole assessment unavailable (see "Every review carries a deterministic
  risk verdict").

#### Scenario: scan times out part-way
- **WHEN** the scan exceeds its time limit after parsing some files
- **THEN** every supported changed file is listed as not assessed and the other factors still set the level

#### Scenario: no workspace checkout
- **WHEN** the review runs with an empty workspace and changes `src/app.py`
- **THEN** the verdict lists `src/app.py` under blast radius not assessed

#### Scenario: unsupported language
- **WHEN** only `lib/billing.rb` changes
- **THEN** the verdict names `lib/billing.rb` as not assessed and does not claim the change is low risk without that caveat

### Requirement: Factors combine into a level by fixed rules

The level SHALL be the highest level any factor raises it to, and SHALL be
`critical` when two or more distinct factors each raise it to `high`. A change
touching only documentation and test files SHALL be `low` with that stated as
its reason, whatever the project stage. Distinct means a different factor or a
different High Impact area; two files in one area count once.
<!-- anchor: risk.level -->

#### Scenario: High Impact paths
- **WHEN** a signal applies outside tests and documentation
- **THEN** raise to high for infrastructure, security, data migration or
  backup and recovery, otherwise medium

#### Scenario: Additional medium factors
- **WHEN** the change reaches 500 lines or touches at least 50 non-test code
  lines without test file changes
- **THEN** raise to medium. A `regulated` project stage also raises to medium
  with reason "regulated workload", subject to the documentation and tests
  exception.

#### Scenario: core module and infrastructure together
- **WHEN** a module with 30 importers and a Terraform file both change
- **THEN** the verdict is `critical`

#### Scenario: two Terraform files
- **WHEN** only two Terraform files change
- **THEN** the verdict is `high`, not `critical`

#### Scenario: docs and tests only
- **WHEN** only `README.md` and `tests/test_api.py` change
- **THEN** the verdict is `low` with the reason "docs and tests only"

#### Scenario: a regulated project
- **WHEN** `project.stage` is `regulated` and a small code change has no other signal
- **THEN** the verdict is `medium`, and a configured core path alongside it is `high`, not `critical`

### Requirement: The verdict covers the whole pull request

The verdict SHALL be assessed over every file and line the pull request changes,
before any incremental, triage or file-cap scoping narrows what the lenses
review, so a re-review after a small push reports the same level as a full
review of the same head.
<!-- anchor: risk.whole-pr -->

#### Scenario: incremental re-review
- **WHEN** a PR whose full change is `high` gets a one-line follow-up commit reviewed incrementally
- **THEN** the summary still reports `high` with the same reasons

### Requirement: The summary carries the verdict and a hidden marker

Every review summary SHALL name the level and its highest-ranked reason on the
summary line, and SHALL carry a hidden `<!-- lgtmaybe-risk:<level> -->` marker
whose family is disjoint from the summary, finding, reviewed, incomplete and
lenses markers. `summary_template` SHALL accept a `{risk}` placeholder; a
template without it renders no visible verdict, but the marker is still
carried. A clean review's `LGTM` summary carries the verdict too.
<!-- anchor: risk.summary -->

#### Scenario: Unknown risk
- **WHEN** assessment is unavailable
- **THEN** render `risk unavailable` and omit the marker so gates see unknown

#### Scenario: default summary line
- **WHEN** a review finds three issues on a `high` change
- **THEN** the summary line reads with a `risk high` segment and its top reason, and the summary ends with `<!-- lgtmaybe-risk:high -->`

#### Scenario: custom template without the placeholder
- **WHEN** `summary_template` is `"{count} findings"`
- **THEN** the visible line shows no risk segment and the hidden marker is still present

### Requirement: The overview explains the verdict

When the change overview posts and risk is enabled, it SHALL carry a
`Risk of Change` section, headed with the level, placed directly above High
Impact Areas and listing every reason. The section MUST agree with the summary's
level for the same head. The local `lgtmaybe diagram` command SHALL print the
same section.
<!-- anchor: risk.overview -->

#### Scenario: overview with a high-risk change
- **WHEN** the overview posts for a `high` change with two reasons
- **THEN** a `Risk of Change: High` section above High Impact Areas lists both reasons

#### Scenario: overview stood down
- **WHEN** the PR already carries its own diagram and the overview is skipped
- **THEN** the verdict still appears in the review summary
