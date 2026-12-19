## Why

Claude Code read a maximum confidence score of 10 as 10 out of 100 and advised caution about a correct finding.

## What Changes

Explain the confidence scale in the MCP tool description and each structured review result.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `cli-and-local` explains how agents should interpret confidence.

## Impact

Only the MCP response envelope and tool metadata change. Existing finding fields keep their types.
