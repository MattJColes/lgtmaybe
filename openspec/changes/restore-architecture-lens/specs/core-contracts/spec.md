## MODIFIED Requirements

### Requirement: Built-in lenses and preset fan-out

`ReviewCategory` SHALL enumerate the built-in lenses: ten everyday categories
(security, correctness, deprecation, tests, documentation, performance,
complexity, intent, ponytail, architecture) plus `spec`. `ReviewPreset` SHALL
shape their fan-out: `fast` covers the everyday categories in five calls on
every provider; `full` runs one call per selected built-in category.
<!-- anchor: core.lenses -->

#### Scenario: fast default
- **WHEN** a review runs the `fast` preset with the default categories
- **THEN** it makes five calls (security, correctness, code health, artefacts,
  architecture) whatever the worker count

#### Scenario: full preset
- **WHEN** a review runs with `preset: full`
- **THEN** each selected built-in category runs as its own call

#### Scenario: config still lists the removed architecture lens
- **WHEN** a configuration written for 2.x lists `architecture` under `categories`
- **THEN** the config loads and the architecture lens runs again, with no warning

#### Scenario: a custom lens reuses the architecture id
- **WHEN** configuration defines a custom lens with id `architecture`
- **THEN** validation fails, naming the collision with the built-in category
