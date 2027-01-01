## Why

Issue #1140 asks for follow-up pushes to avoid repeating a full review on Gitea. Forgejo and Codeberg use the same adapter.

## What Changes

- Track successful reviews and required overviews in owned comments.
- Verify ancestry and compare pinned trees. Limit resolution to reviewed files.

## Impact

The Gitea gateway implements the existing incremental protocol. No new configuration or dependencies.
