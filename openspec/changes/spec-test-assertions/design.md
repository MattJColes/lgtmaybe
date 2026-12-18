## Context
The spec call already sees the diff and matched requirements.

## Goals / Non-Goals
Check changed assertions without expanding retrieval or adding calls.

## Decisions
Require a counterexample and anchor on the test. Score a test-file line so spotting the implementation bug alone cannot pass the benchmark.

## Risks / Trade-offs
Accept equivalent checks and skip ambiguous evidence to limit false positives.
