## Context
The test review and its audit use the same evidence.

## Goals / Non-Goals
Limit prompt size without adding calls or changing the trusted corpus.

## Decisions
Use the smaller of 4,000 tokens and one eighth of input. Count the wrapped manifest, lead and file headings. Keep whole files only and try smaller candidates when a file cannot fit.

## Risks / Trade-offs
The model may miss coverage gaps in large files. Treat names alone as insufficient evidence.
