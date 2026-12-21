## ADDED Requirements

### Requirement: Contract diff tools compare a spec with its own base

oasdiff and buf SHALL compare each changed OpenAPI or protobuf file with its
base text, rebuilt by reverse-applying the PR's own patch to the head text, and
report each break as a tool finding. A new file, or a patch that does not fit
the head text, MUST NOT be compared. Neither tool MAY follow an external
reference or adopt a PR-authored config.
<!-- anchor: engine.contract-diff -->

#### Scenario: a PR removes a required response field
- **WHEN** a changed OpenAPI spec drops a required property from a response
- **THEN** oasdiff reports a hint on that spec's head file, which the
  api-design lens treats as proof of a break

#### Scenario: a PR adds an optional field
- **WHEN** a spec or proto change only adds an optional field
- **THEN** no contract tool reports anything

#### Scenario: a PR renumbers a proto field
- **WHEN** a changed proto gives an existing field a new number
- **THEN** buf reports a hint on that proto's head file

#### Scenario: a proto imports an unchanged file
- **WHEN** buf cannot compile a changed proto because an import is absent
- **THEN** the run yields no hints and the review continues

#### Scenario: main moved on after the branch was cut
- **WHEN** the base branch added a field the PR's branch never had
- **THEN** the comparison uses the PR's merge base, so no break is reported
