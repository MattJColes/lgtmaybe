## Why
Unchanged tests let reviewers verify missing coverage. Large files can double input.

## What Changes
- Enable discovery by default and cap each related-test block at 4,000 tokens.
- Keep explicit opt-outs and compare the same benchmark cases.

## Capabilities
### Modified Capabilities
- `review-pipeline` changes the default and budget.

## Impact
GitHub and local reviews may send redacted test files to the configured model. Update privacy and configuration docs.
