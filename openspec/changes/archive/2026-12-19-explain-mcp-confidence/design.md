## Context

The review engine assigns confidence from 0 to 10 or leaves a finding unscored.

## Goals / Non-Goals

Give consumers the denominator without changing scoring or the CLI JSON format.

## Decisions

Reuse one explanation in the tool description and a top-level `confidence_scale` field. Clients that see only the result still receive the scale. The instruction tool has no numeric score.

## Risks / Trade-offs

Strict consumers of the envelope will see one additional field. Individual findings retain their existing shape.
