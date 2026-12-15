# Spec Delta

## ADDED Requirements

### Requirement: Sibling-site evidence is its own untrusted block
<!-- anchor: hardening.wrap-sibling-sites -->

Sibling-site evidence SHALL enter a lens or audit call only inside a wrapped
SITES block with its own neutralised marker family: the member and sibling names
come from the diff (attacker-chosen on a fork PR) and the excerpts from
repository text, so neither may close the block early or forge another family's
markers. Excerpts SHALL be redacted before they are wrapped.

#### Scenario: an excerpt forges a closer
- **WHEN** a site excerpt contains `===SITES_END===` or a `DIFF_START`
- **THEN** both are neutralised, and the block still closes exactly once

#### Scenario: a site holds a secret
- **WHEN** a site excerpt contains an AWS access key
- **THEN** the key is redacted before the block is sent
