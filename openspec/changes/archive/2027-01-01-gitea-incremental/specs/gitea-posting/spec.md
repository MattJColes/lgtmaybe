## MODIFIED Requirements

### Requirement: Unavailable capabilities are not claimed

The adapter SHALL support incremental review. It SHALL NOT claim validated
thread resolution because Gitea cannot reply in a review thread.
<!-- anchor: gitea.capabilities -->

#### Scenario: validated thread resolution is absent
- **WHEN** a caller probes the adapter for thread resolution
- **THEN** the check fails and the validation step is skipped

### Requirement: Fixed findings' comments are resolved

The adapter SHALL resolve its own open finding comment, after a complete run
with `resolve_fixed` on, only when the run no longer produced either hidden id
and the comment's new-file line was replaced or removed between its `commit_id`
and the head (or the file is gone). Gitea has no "outdated" flag, so the file is
read at both commits. An unreadable side, an old-file comment, or a partial run
SHALL resolve nothing, and no resolve failure SHALL fail the review.
<!-- anchor: gitea.resolve -->

#### Scenario: an untouched file
- **WHEN** a comment belongs to a file outside the increment
- **THEN** leave it open even if its line is outdated

#### Scenario: a fixed finding's comment is resolved
- **WHEN** a complete run no longer produces a finding and its line changed
- **THEN** the adapter posts to `/pulls/comments/{id}/resolve`

#### Scenario: a server without the endpoint
- **WHEN** the first resolve call answers 404 (Forgejo, Gitea before 1.26) or
  401/403
- **THEN** no further resolve is attempted and the review still posts

#### Scenario: Forgejo offers no resolve API either
- **WHEN** the adapter serves a Forgejo pull request
- **THEN** thread resolution is still not claimed, because Forgejo resolves a
  conversation only through a browser-session web route

## ADDED Requirements

### Requirement: Review pushes since the last completed head

The adapter SHALL compare complete trees at the last completed commit and
the new head only after proving a continuous single-parent chain between them.
The adapter SHALL fall back to full review if it cannot verify the comparison.
<!-- anchor: gitea.incremental -->

#### Scenario: a follow-up push on Gitea, Forgejo or Codeberg
- **WHEN** the new head descends directly or through linear commits from a completed review
- **THEN** only the changes since that review are returned for incremental review

#### Scenario: completion is uncertain
- **WHEN** no trusted summary exists or a required overview has no trusted stamp
- **THEN** use a full review

#### Scenario: an incomplete run
- **WHEN** a summary or overview update lacks a completion SHA
- **THEN** keep its prior stamp only from the posting identity's own footer
- **AND** use the overview stamp when the overview is required

#### Scenario: comparison is unsafe
- **WHEN** a merge, rewritten history, incomplete response or failed lookup prevents verification
- **THEN** return no increment and review the whole pull request
