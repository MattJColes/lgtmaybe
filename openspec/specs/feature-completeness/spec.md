# feature-completeness Specification

## Purpose

Catches the side changes a feature needs but a pull request never made: places
in the repository that list a set's members one by one but not the member the
pull request adds. It reports only gaps it can show evidence for, so it stays
quiet unless the evidence is strong.

## Requirements

### Requirement: New set members are detected deterministically

With `feature_completeness` on (the default), the engine SHALL find, without a model
call, each name the reviewed diff adds to a member container (an enum body, a
constant group, a class body's assignments, a literal mapping's keys) that
holds at least three other members in the head text. A name the diff also
removes from that container is a modification, not an addition. At most four
members are taken per review, in diff order.
<!-- anchor: feature-completeness.members -->

#### Scenario: a variant is added to an enum
- **WHEN** the diff adds `zai = "zai"` to a `Provider` enum that already has five members
- **THEN** `zai` is a new member and the other five are its siblings

#### Scenario: a container too small to be a set
- **WHEN** the diff adds a member to a container with two other members
- **THEN** no member is detected and the lens does not run

#### Scenario: an existing member's value changes
- **WHEN** the diff removes `zai = "glm"` and adds `zai = "zai"` in the same container
- **THEN** `zai` is not a new member

#### Scenario: test files and unsupported languages
- **WHEN** the container lives in a test file or a language the ast-grep table does not cover
- **THEN** no member is detected from it

### Requirement: Sibling sites are unchanged files that name most siblings but not the member

A sibling site SHALL be an unchanged, reviewable, non-test file in the trusted
corpus that names at least `max(3, ceil(0.75 x siblings))` of a member's
siblings and names the member in no spelling (as written, `snake_case`,
`kebab-case`, `SCREAMING_SNAKE`, `camelCase`, `PascalCase`, or its string
value). Files the whole pull request changes, the member's own file and
changelog files are never sites.
<!-- anchor: feature-completeness.sites -->

#### Scenario: a factory map missing the new provider
- **WHEN** `factory.py` maps all five existing providers and never names `zai`
- **THEN** `factory.py` is a sibling site for `zai`

#### Scenario: a generic loop
- **WHEN** a file iterates over `Provider` without naming any member
- **THEN** it is not a site, because it needs no change

#### Scenario: an Action input written in kebab case
- **WHEN** the diff adds a `retry_model` field beside `fallback_model` and its siblings, and `action.yml` lists `fallback-model` and the siblings in kebab case but no `retry-model`
- **THEN** the kebab spellings count as naming the siblings, and `action.yml` is a sibling site for `retry_model`

#### Scenario: a site fixed in an earlier commit
- **WHEN** an incremental run reviews a commit that adds the member, and an earlier commit of the same pull request updated `factory.py`
- **THEN** `factory.py` is a changed file of the pull request and is not a site

### Requirement: Discovery is bounded and degrades to silence

Discovery SHALL keep at most four sites per member and eight per review, by
sibling coverage then path. A member with more than 25 qualifying files SHALL
be skipped as too generic to judge. The corpus scan SHALL be bounded in files,
bytes and time. Any failure, no corpus or no ast-grep SHALL yield no evidence,
no call and a byte-identical prompt, never a failed review.
<!-- anchor: feature-completeness.bounds -->

#### Scenario: siblings that are common words
- **WHEN** a member's siblings are `low`, `medium` and `high`, and 40 files name them all
- **THEN** that member is skipped and logged, and no site is sent for it

#### Scenario: a forge with no base checkout
- **WHEN** the review runs on GitLab, Gitea or Azure DevOps
- **THEN** no corpus is wired, the lens never runs, and every prompt is byte-identical

#### Scenario: the scan raises
- **WHEN** reading the corpus fails part way through
- **THEN** the review completes with no feature-completeness evidence and the failure is logged

### Requirement: The feature-completeness lens judges only the sites it is shown

When discovery finds sites, a `feature-completeness` lens SHALL run as its own call,
under every preset, only on batches that hold a file adding a member. Its
evidence (each member, its siblings, and numbered redacted excerpts of each
site within an eighth of `max_input_tokens`) rides its own uncached block,
never the shared prefix. A site whose excerpt cannot fit is left out.
<!-- anchor: feature-completeness.lens -->

#### Scenario: a batch without the member's file
- **WHEN** a review has two batches and only the second holds the enum change
- **THEN** the feature-completeness call runs on the second batch only

#### Scenario: nothing discovered
- **WHEN** no member is added or no site qualifies
- **THEN** no feature-completeness call is made and the lenses marker omits it

#### Scenario: the switch is off
- **WHEN** `feature_completeness` is false, or an explicit `categories` list leaves it out
- **THEN** discovery does not run and no call is made

### Requirement: Feature-completeness findings pass a deterministic gate

A feature-completeness finding SHALL be kept only when its path is a site in the
evidence and its anchor matches a shown excerpt line verbatim; its line is set
from that excerpt. A kept finding SHALL post in the review body, be exempt from
the unanchored floor, and have its severity capped at `medium`. At most three
post per review, most severe first; the summary SHALL name any cut.
<!-- anchor: feature-completeness.gate -->

#### Scenario: the model names a file it was not shown
- **WHEN** the lens reports `auth.py`, which is not a discovered site
- **THEN** the finding is dropped and logged

#### Scenario: an anchor that matches no excerpt line
- **WHEN** the finding's anchor is not one of the shown lines of its site
- **THEN** the finding is dropped rather than placed on a guessed line

#### Scenario: a high severity claim
- **WHEN** the lens grades a confirmed site `high`
- **THEN** it posts at `medium`

#### Scenario: five confirmed sites
- **WHEN** five feature-completeness findings survive the gate and reflection
- **THEN** the three most severe post and the summary names the two cut

### Requirement: Reflection audits feature-completeness findings with the evidence

Reflection SHALL receive the sibling-site evidence when it judges a feature-completeness
finding, and zero bytes of it otherwise. It SHALL NOT treat these findings as
gap findings it must protect: it keeps one only when the excerpt shows the site
handles each sibling explicitly and the member is required there. A scored
feature-completeness finding below confidence 7 SHALL be dropped.
<!-- anchor: feature-completeness.reflect -->

#### Scenario: the site is a deliberate subset
- **WHEN** the site lists only the providers that need an API key and the new provider is keyless
- **THEN** reflection drops the finding

#### Scenario: a low confidence verdict
- **WHEN** reflection keeps a feature-completeness finding at confidence 6
- **THEN** the finding does not post

#### Scenario: reflection is off
- **WHEN** the review runs with `--no-reflect`
- **THEN** the deterministic gate, severity cap and review cap still apply
