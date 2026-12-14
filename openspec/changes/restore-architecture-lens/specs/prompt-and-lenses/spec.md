## ADDED Requirements

### Requirement: Architecture findings rest on a boundary the diff shows

The architecture lens SHALL flag only a decision the diff introduces that is
expensive to reverse: a dependency pointing outward across an existing boundary,
an import cycle the diff closes, code reaching across an existing boundary, or
an override that breaks a shown base contract. Both ends SHALL be shown, each
`body` SHALL open with a one-sentence change scenario, and severity SHALL NOT
exceed `medium`.
<!-- anchor: prompt.architecture -->

#### Scenario: domain code imports an adapter
- **WHEN** a domain module adds an import of a module under an existing adapters package
- **THEN** the lens reports it, opening the body with the change it makes costly

#### Scenario: the other end is not shown
- **WHEN** a finding would rest on a base class or module the model cannot see
- **THEN** the lens omits it rather than hedging it

#### Scenario: a seam for a single caller
- **WHEN** a private helper has one caller and no existing boundary is crossed
- **THEN** the lens proposes no new interface, layer or abstraction

#### Scenario: a matter of design taste
- **WHEN** the only available comment is about naming, responsibility placement or API ergonomics
- **THEN** the lens returns `{"findings": []}`

#### Scenario: a recorded trade-off
- **WHEN** the crossing carries a `shortcut:` comment or a comment stating a deliberate trade-off
- **THEN** the lens does not report it

## RENAMED Requirements

- FROM: `### Requirement: Fast preset is four distinct lenses on every provider`
- TO: `### Requirement: Fast preset is five distinct lenses on every provider`

## MODIFIED Requirements

### Requirement: Fast preset is five distinct lenses on every provider

The default `fast` preset SHALL run every everyday category as FIVE lenses —
security, correctness, code health, artefacts, and architecture — one per concern. The lens set SHALL NOT vary with the number of available workers: a
single-worker configuration runs the same five calls serially. Stated intent
SHALL fold into the correctness call rather than consume its own.
<!-- anchor: prompt.groups -->

#### Scenario: cloud default
- **WHEN** `fast` uses a cloud provider with auto-concurrency
- **THEN** its five calls are security, correctness, code health, artefacts,
  and architecture, and they may overlap

#### Scenario: local single-slot default
- **WHEN** `fast` uses Ollama with auto-concurrency
- **THEN** the same five calls run within the single-worker pool, serially

#### Scenario: intent with no dedicated call
- **WHEN** the fast preset runs and the PR states an intent
- **THEN** intent findings come out of the correctness call, attributed to the
  intent category

#### Scenario: everyday review covers artefacts
- **WHEN** the fast preset runs with no category override
- **THEN** tests and documentation are reviewed by the artefacts call

### Requirement: Defect prompts require a concrete failure scenario

Every built-in review prompt SHALL request a nullable `failure_scenario`.
Security, correctness, deprecation, and performance findings SHALL describe a
concrete trigger, the changed behaviour, and its observable impact regardless
of severity; tests, documentation, complexity, intent, ponytail, and
architecture findings SHALL return `null` rather than invent a causal story.
<!-- anchor: prompt.failure-scenario -->

#### Scenario: correctness lens finds a low-severity defect
- **WHEN** the correctness lens reports a defect as `low`
- **THEN** it still returns a concrete `failure_scenario`

#### Scenario: tests lens reports missing coverage
- **WHEN** the tests lens reports a real coverage gap
- **THEN** it returns `failure_scenario: null`

#### Scenario: architecture lens reports a dependency crossing
- **WHEN** the architecture lens reports domain code importing an adapter
- **THEN** it returns `failure_scenario: null` and states the change scenario in `body`
