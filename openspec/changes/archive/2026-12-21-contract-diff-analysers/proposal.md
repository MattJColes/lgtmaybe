## Why
The api-design lens judges breaking changes to OpenAPI and protobuf contracts by
reading the diff. A deterministic tool can check exactly what the model guesses
at: a removed required response field or a renumbered proto field (issue #1036).

## What Changes
- Add oasdiff (`oasdiff breaking`) and buf (`buf breaking`) as static-analysis
  tools, `hint` mode by default, in the default tool list.
- Rebuild each changed contract file's base text by reverse-applying the PR's
  own patch to its head text, instead of reading the base checkout. The checkout
  is the base branch tip, so a field added to main after the branch was cut
  would read as one the PR removed. The rebuild also works on every forge.
- Tell the api-design lens to treat a contract hint as proof of a break.
- Pin both binaries by version and sha256 in the Action image.

## Capabilities
### New Capabilities
None.

### Modified Capabilities
- `static-analysis-and-triage` compares contract files with their own base.

## Impact
`engine/contract_diff.py`, `core/diff.reverse_patch`, `engine/stages.scan_files`,
the api-design pack lens, the Dockerfile (about 70 MB of binaries) and the
static_analysis how-to. No prompt bytes change when no contract file changed.
