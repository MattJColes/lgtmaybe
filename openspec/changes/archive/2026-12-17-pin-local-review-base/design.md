## Context

The CLI and MCP share the local Git adapter. Branch review compares committed changes and working review starts at the merge base.

## Goals / Non-Goals

Keep both comparisons and commit subjects tied to one resolved base. Preserve default branch order, missing-ref advice and uncommitted mode.

## Decisions

Use Git's verified commit ID for later commands. Separating options from the input during verification keeps user input out of Git's option parser. Adding path separators alone would leave the tag ID and repeat the lookup.

## Risks / Trade-offs

An unresolved base must still name the original input. Exercise both review modes with real Git.
