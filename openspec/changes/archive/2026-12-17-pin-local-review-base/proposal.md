## Why

Local review verifies a base commit, discards the result and asks Git to interpret the same input again. Git can mistake a ref for an option, and an annotated tag can supply the tag ID as the base SHA.

## What Changes

- Resolve a supplied base once as a commit and reuse its ID for the comparison and commit subjects.
- Treat the CLI or MCP base as data when passing it to Git.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `cli-and-local` defines the base as a commit even for annotated tags and names that resemble options.

## Impact

Local Git adapter and real Git tests. No changes to CLI flags, providers or dependencies.
