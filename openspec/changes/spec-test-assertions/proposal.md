## Why
A test can exercise a requirement and still pass when the implementation violates it.

## What Changes
- Ask the spec lens to check what changed tests actually assert.
- Benchmark a plausible weak assertion and a sufficient control.

## Capabilities
### New Capabilities
None.

### Modified Capabilities
- `prompt-and-lenses` checks assertions against acceptance criteria.

## Impact
Only the existing spec prompt and its evaluation change. Discovery remains opt-in.
