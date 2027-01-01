# gitlab-posting Specification

## Purpose

The GitLab REST adapter (`gitlab/gateway.py`): the forge whose model genuinely
differs rather than renaming things. No batched review object, positions that
carry the merge request's diff refs, and thread resolution over plain REST
instead of GraphQL.

## Requirements

### Requirement: A project is addressed by its encoded path

The adapter SHALL address a project by its URL-encoded full path, so an
arbitrarily nested group path survives as a single URL segment, and SHALL preserve
the HTTP or HTTPS scheme, host and port from the merge request URL.
<!-- anchor: gitlab.project -->

#### Scenario: a nested group path is encoded
- **WHEN** the project is "group/subgroup/project"
- **THEN** requests address it as "group%2Fsubgroup%2Fproject"

### Requirement: Context comes from the API, never a checkout

`get_pr_context` SHALL fetch the diff, metadata, and head text of reviewable
files through the GitLab REST API only — merge request code is never checked out
or executed. The adapter SHALL cache the merge request's `base_sha`,
`start_sha`, and `head_sha`, because a positioned discussion cannot be created
without all three, and SHALL fail loudly when they are absent rather than
reviewing an empty diff.
<!-- anchor: gitlab.context -->

#### Scenario: metadata without diff refs is fatal
- **WHEN** the API returns a merge request payload carrying no diff refs
- **THEN** the adapter raises rather than posting positionless findings

#### Scenario: the head moves while the diff is fetched
- **WHEN** a push lands between the metadata read and the diff or file list
- **THEN** the adapter fetches them again, raising after three attempts. The diff and
  file list SHALL come from one complete MR version matching all three refs,
  even when a push is undone before the second metadata read.

### Requirement: Each finding is its own positioned discussion

GitLab has no batched review object, so every inline finding SHALL be posted as
its own discussion carrying a `position` object that names the old and new path,
the relevant old or new line translated from lgtmaybe's RIGHT/LEFT side
vocabulary, and the three cached diff refs. A rejected position SHALL be logged
and its finding included in the summary. The summary SHALL also include
findings without a confident anchor, a commentable line or known diff refs.
<!-- anchor: gitlab.positions -->

#### Scenario: one unplaceable finding does not lose the others
- **WHEN** GitLab rejects a discussion's position
- **THEN** the summary includes that finding and the remaining findings still post

### Requirement: The summary lives in an editable note

The summary SHALL be posted as a merge request note carrying the hidden
marker, upserted in place on a re-run, with disjoint marker families for the
summary, the description, and the diagram. Findings with hidden ids in
unresolved discussions SHALL NOT be posted again. Resolved discussions SHALL
NOT suppress recurring findings. System events SHALL never be used as summary,
description or diagram notes.
<!-- anchor: gitlab.upsert -->

#### Scenario: Note ownership
- **WHEN** deduplicating, reading active findings or 👎 feedback, editing or
  carrying stamps forward
- **THEN** use only notes by the token's user. Ignore copied markers and post
  fresh if none of ours exists.

#### Scenario: Preserving stamps
- **WHEN** an edit is unmarked
- **THEN** keep the stamp from the latest successful write to that note,
  including earlier in the same run

#### Scenario: a re-run edits rather than duplicates
- **WHEN** a review runs a second time on the same merge request
- **THEN** the existing summary note is edited and no second one is posted

#### Scenario: a notice follows a successful edit
- **WHEN** a run completes a previously unmarked summary and then fails to post a diagram
- **THEN** the failure notice leaves the completed summary intact

#### Scenario: someone plants a note carrying the marker
- **WHEN** another user's newer note carries the summary marker and a forged stamp
- **THEN** our own note is the one edited, and the forged stamp is not carried into it

### Requirement: Threads resolve over REST, only when validated

Resolve-on-fix SHALL reply in and then resolve only the discussions the caller
has explicitly validated as fixed, via the discussion resolve endpoint —
GitLab needs no GraphQL for this, unlike GitHub. With no validated allowlist
in the submission, or no completed head (a partial run, a failure notice),
nothing SHALL be resolved. Resolving SHALL never fail the review.
<!-- anchor: gitlab.resolve -->

#### Scenario: Detecting outdated discussions
- **WHEN** checking a note for resolution without a native moved-lines flag
- **THEN** require a straight diff from the note's head to the current head
  removing its line or deleting its file. Match both sides of a rename.
  Unknown heads, LEFT notes and failed comparisons stay current. Incremental
  runs may only resolve discussions on re-reviewed files.

#### Scenario: a nearby edit leaves the flagged line unchanged
- **WHEN** the line appears only as context in a later hunk
- **THEN** the discussion stays open

#### Scenario: an unvalidated thread stays open
- **WHEN** a review completes with an empty validated allowlist
- **THEN** no discussion is resolved

#### Scenario: an incomplete run names validated threads
- **WHEN** a submission carries an allowlist but no completed head
- **THEN** no discussion is resolved

#### Scenario: a validated thread on a file the increment never touched
- **WHEN** an incremental run's allowlist names a discussion outside its files
- **THEN** that discussion stays open

### Requirement: Incremental review is commit-scoped and safe

A follow-up run SHALL review only the repository compare diff since the head
recorded in the summary note's watermark, reassembled into a unified diff. The
watermark SHALL be read only from a note the token's own user wrote, SHALL be
written only on the success path, and an unmarked post (a failure notice or a
partial run) SHALL keep the previous watermark rather than move it.
<!-- anchor: gitlab.incremental -->

#### Scenario: Verifying ancestry without ahead status
- **WHEN** the compare API returns commits
- **THEN** require a single-parent chain from head back to watermark. Return
  no increment and review in full on force-push, rebase, merge, unknown SHA,
  timeout, truncation (withheld patch or file list at GitLab's smallest diff
  limit), unsafe path or API failure.

#### Scenario: a plain push after a complete review
- **WHEN** `fail_on` is unset and the head descends linearly from the watermark
- **THEN** only the commits since it are reviewed and the new head is stamped

#### Scenario: a merge gate is set
- **WHEN** `fail_on` is set
- **THEN** the whole merge request is reviewed, and the compare diff only
  validates and scopes the resolution of earlier findings

#### Scenario: the branch was rebased
- **WHEN** the commit chain from the head does not reach the watermark
- **THEN** the whole merge request is reviewed, unless its whole diff
  fingerprints the same as the watermark's, which skips the review

#### Scenario: a forged watermark
- **WHEN** a note by another user carries the summary marker and a watermark
- **THEN** it is ignored

### Requirement: An unchanged diff skips a rebased head

A completed review SHALL stamp the whole merge request's diff fingerprint
beside its watermark. With no merge gate, a head whose whole diff
fingerprints the same SHALL skip the review; `fail_on` set reviews the whole
merge request. The fingerprint SHALL be read from the token's own note only
after the watermark, and SHALL count only for the head that watermark
names; a missing one never skips.
<!-- anchor: gitlab.diff-fingerprint -->

#### Scenario: a rebase that only moved the merge request
- **WHEN** a new head's whole diff fingerprints the same as the stamped one
- **THEN** the review is skipped and the existing summary stays untouched

#### Scenario: a merge gate is set
- **WHEN** `fail_on` is set and the rebase leaves the diff unchanged
- **THEN** the whole merge request is reviewed, so the new head gets its status

#### Scenario: the fingerprint without its watermark
- **WHEN** the note carries a fingerprint but no watermark
- **THEN** nothing is skipped, because no head it describes is known

### Requirement: Downvoted findings are read from award emoji

The adapter SHALL report the stamped fingerprint (never one inside a
suggestion) of each of its finding discussions whose first note carries a
`thumbsdown` award emoji from a member with Developer access or above. Any other reactor, and one whose membership cannot
be read, SHALL NOT count, and a note whose awards cannot be read SHALL be
skipped rather than fail the review.
<!-- anchor: gitlab.feedback -->

#### Scenario: a Reporter downvotes a finding
- **WHEN** the only 👎 comes from a member below Developer
- **THEN** the finding is not suppressed
