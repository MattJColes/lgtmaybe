# github-posting Specification

## Purpose

The GitHub REST adapter (`github/rest_gateway.py`): PR context via API only,
idempotent review posting keyed by a hidden marker, fingerprint-driven
resolve-on-fix, commit-scoped incremental review, and labels — everything
best-effort where it must never fail the review.

## Requirements

### Requirement: Context comes from the API, never a checkout

`get_pr_context` SHALL fetch the diff, metadata, and head text of reviewable
files via the REST API only — PR code is never checked out or executed, which
is what makes `pull_request_target` (secrets available) safe on fork PRs.
<!-- anchor: github.context -->

#### Scenario: fork PR is reviewed
- **WHEN** the review runs with repo secrets on a fork PR
- **THEN** no PR code is fetched other than as API-returned text

#### Scenario: the host will not serve the diff
- **WHEN** GitHub answers the diff request with 406 (over 300 files or 20,000
  lines)
- **THEN** the adapter raises `DiffUnavailable` carrying GitHub's reason, and
  the CLI posts a "not reviewed" notice with a hidden
  `<!-- lgtmaybe-skipped -->` marker, stamps nothing complete, and exits zero
- **AND** a slash command that needs the diff (`/review`, `/improve`, …)
  takes the same path: the same notice, the same zero exit

### Requirement: Posting is idempotent via a hidden marker

Reviews SHALL reuse the latest matching token-authenticated actor/provider/model
summary across all pages when its native commit equals the reviewed commit.
Unknown authenticated identity SHALL fail closed. A completed different-commit
review SHALL create a fresh summary at its reviewed commit, preserving history
and one-for-one inline dedupe; its hidden markers carry the incremental watermark and the whole diff's fingerprint.
When GitHub rejects a rerun position with 422, later comments SHALL post; rejected
findings SHALL remain in the body. Other posting failures SHALL remain fatal.
<!-- anchor: github.post-review -->

#### Scenario: review re-runs on the same PR
- **WHEN** the latest matching review is already bound to the reviewed commit
- **THEN** the summary is updated in place, not duplicated

#### Scenario: the reviewed commit advances
- **WHEN** the latest matching review has a different native commit
- **THEN** one fresh review at the reviewed commit carries the summary and the
  unposted inline comments, while old summaries remain intact

#### Scenario: an incomplete run re-runs on the same PR
- **WHEN** the summary carries the hidden incomplete marker and the body update
  is an in-place edit nobody is notified about
- **THEN** the notice also posts as a PR comment, so a partial review is never
  indistinguishable from a clean one

#### Scenario: an incomplete re-run computed findings
- **WHEN** a re-run stamps no completion watermark but its calls produced new
  findings
- **THEN** findings post inline at the current head, or demote into the body if
  no head can be resolved; they are never silently dropped

#### Scenario: GitHub rejects one rerun comment position
- **WHEN** one new inline comment returns 422 and later comments remain valid
- **THEN** later comments post and the rejected finding appears in the body

#### Scenario: GitHub rejects a rerun comment for another reason
- **WHEN** an individual comment returns a non-422 error
- **THEN** the review fails without claiming that finding was delivered

### Requirement: Findings carry fingerprints

Each inline comment SHALL embed two hidden per-finding ids — a fingerprint
(path + title) and a prose-free identity (path + category + anchor, falling back
to the line when a finding has no anchor) — and re-run dedupe and resolve-on-fix
SHALL match on either. The fingerprint alone cannot key them: it hashes model
prose, and a model rewords the same finding between runs. An identity is not
unique within a file — two findings from one lens on identical source lines
share one — so re-run dedupe SHALL match candidates to posted comments
one-for-one rather than by set membership. Only comments and threads the posting
identity wrote SHALL count — the identity has no secret, so anyone can paste it —
and an unidentifiable posting identity counts none (a duplicate, never a hidden
finding); marked comments are upserted under the same rule. Every reader SHALL
take a comment's ids only from the block appended after its suggestion fence
(`core/comment.stamped_ids`): the suggestion is posted verbatim, so an id inside
it is the model's, not ours.
<!-- anchor: github.fingerprint -->

#### Scenario: same finding, next run
- **WHEN** a re-run produces a finding whose fingerprint is already posted
- **THEN** it is not posted again

#### Scenario: same finding, reworded
- **WHEN** a re-run reports the same code and concern in different words
- **THEN** its identity still matches, so it is neither posted again nor
  treated as fixed

#### Scenario: a second occurrence of an identical line
- **WHEN** a re-run flags one more occurrence than is already posted
- **THEN** the extra occurrence posts rather than being absorbed by its twin

#### Scenario: someone else posts our id first
- **WHEN** a PR author's comment carries the identity of a finding not yet made
- **THEN** the finding still posts, and their comment is never edited

#### Scenario: a suggestion carries a forged finding id
- **WHEN** a posted comment's suggestion carries another finding's ids
- **THEN** that finding still posts, its thread is not kept open by them, and
  a 👎 on the comment suppresses only the comment's own finding

### Requirement: Unanchored findings are demoted, never guessed

A finding whose anchor matched nothing (`anchored=False`) SHALL be rendered
into the review body instead of posted inline — a wrong-line comment breaks
trust faster than a finding without a precise line. `unanchored_min_severity`
floors what is worth demoting.
<!-- anchor: github.demote -->

#### Scenario: anchor text matches no changed line
- **WHEN** a finding's line is a guess
- **THEN** it appears in the review body, not as an inline comment

### Requirement: A posted finding names its lens and confidence

Every posted finding SHALL carry the lens that raised it and the reflection
auditor's confidence in its title line — the 0-10 score rendered as a
percentage — so a GitHub reader can weigh it without leaving the PR. Both halves
are omitted when absent — no category renders no badge at all, and no score
renders the lens alone — and the badge is visible prose only, never part of the
hidden fingerprint/identity markers that key re-run dedupe and resolve-on-fix.
Inline, demoted, and broad findings SHALL render it identically.
<!-- anchor: github.finding-badge -->

#### Scenario: a scored finding from a lens
- **WHEN** a finding carries a category and a confidence score
- **THEN** its title line reads `**[HIGH · security · 80%] Title**`

#### Scenario: reflection is off
- **WHEN** a finding has a category but no score
- **THEN** the confidence half is omitted rather than rendered empty

#### Scenario: a comment posted before badges existed
- **WHEN** a re-run reports a finding already posted with an unbadged title
- **THEN** it is still recognised and not posted again

### Requirement: Incremental review is commit-scoped and safe

A follow-up run with a completed-head watermark SHALL review only the linear, merge-free compare-API diff since that head and explicitly validate earlier open findings against the new head. The completed watermark SHALL move only after a non-partial review result and, when automatic diagrams are enabled, the current-head diagram have posted; force-push, missing marker, merge commit in the comparison, compare failure, and incomplete attempts SHALL fall back to a full review. Completion summaries and diagrams SHALL belong to the authenticated token's GitHub viewer. A run whose head already equals the completed head SHALL make no model calls or duplicate posts. LEFT-side new findings SHALL be dropped and resolution scope SHALL remain limited to findings actually validated. Completion stamps SHALL be read as the last match in a body. Every hidden lgtmaybe marker SHALL be stripped from finding titles, bodies and rendered paths, and the watermark family from the whole summary (which keeps the engine's own lenses and risk markers), so a prompt-injected finding cannot forge a watermark, lenses list, or risk level.
<!-- anchor: github.incremental -->

#### Scenario: a later push follows a complete review
- **WHEN** the current head is ahead of the completed head without a merge
- **THEN** only the compare diff is scanned for new problems and prior open findings are classified against the new head

#### Scenario: validation clears a thread outside the increment
- **WHEN** validation says `fixed` for a thread on a file the increment did not re-review
- **THEN** the thread stays open: the increment carries no fresh evidence about it

#### Scenario: the completed head runs again
- **WHEN** a run starts on the same head recorded as complete
- **THEN** it succeeds without model calls or GitHub writes

#### Scenario: a review attempt is incomplete
- **WHEN** review calls fail, are interrupted, exceed a configured budget, or a required diagram fails
- **THEN** the completed watermark does not move, so the next run retries from the last complete head

#### Scenario: a review run fails
- **WHEN** posting fails after review
- **THEN** the watermark does not move, so nothing is skipped next run
- **AND** a completed summary is left intact — the failure notice posts only as
  a PR comment rather than overwriting it

#### Scenario: a finding body carries a forged watermark
- **WHEN** a demoted or broad finding's text contains `<!-- lgtmaybe-reviewed:<sha> -->`
- **THEN** the marker is stripped before posting, and the next run reads only the stamp the adapter appended

### Requirement: Resolving threads is best-effort GraphQL

A follow-up run SHALL classify each earlier active finding as `fixed`, `still_open`, or `uncertain` from structured model output. A finding SHALL be resolved via GraphQL only when the model returns `fixed` and GitHub independently marks its anchored thread outdated; every other or invalid verdict SHALL remain open without repetitive replies. Before resolve, the opening comment's stamped fingerprint and identity markers SHALL be rewritten into disjoint resolved families, leaving the suggestion's text as posted; a failed resolve SHALL restore the active body, and only a successful resolve may receive one cosmetic reply. Threads remain independently best-effort and identity-wide permission refusal SHALL stop that wave without failing the review.
<!-- anchor: github.resolve-fixed -->

#### Scenario: a prior finding is explicitly fixed
- **WHEN** validation returns `fixed` for its active identity and GitHub marks its anchor outdated
- **THEN** its thread is resolved, its active markers are rewritten, and one fixed reply is attempted

#### Scenario: validation cannot prove a fix
- **WHEN** validation is invalid, inconclusive, or says `fixed` for a thread whose anchor is not outdated
- **THEN** the thread remains open and receives no repetitive reply

#### Scenario: GraphQL call errors
- **WHEN** the marker rewrite or `resolveReviewThread` fails
- **THEN** the thread stays open with active markers retained or restored, receives no reply, and the review still completes

#### Scenario: one thread of several fails
- **WHEN** several threads are fixed and one errors mid-resolve
- **THEN** the remaining threads are still replied to and resolved

#### Scenario: the run did not complete
- **WHEN** the run stamped no completion watermark (an interrupted or failed run, or a failure notice)
- **THEN** no thread is resolved: findings the run never produced are not evidence of fixes

#### Scenario: the identity may not resolve threads
- **WHEN** `resolveReviewThread` is refused for the configured identity
- **THEN** no reply is posted and no marker is rewritten, so the step is a no-op
  that cannot accumulate a reply on every subsequent run, and threads not yet
  started are skipped — a refusal belongs to the identity, not the thread, so it
  is retried at most once per concurrent wave rather than once per thread

#### Scenario: the reply fails after a successful resolve
- **WHEN** the thread resolves but its reply errors
- **THEN** the fingerprint marker is still rewritten — a resolved thread is never
  revisited, so leaving an active marker would suppress the finding forever

### Requirement: Downvoted findings are read from 👎 reactions

`list_downvoted_fingerprints` SHALL return the fingerprints of our findings an
authorised reviewer reacted 👎 (THUMBS_DOWN) to — read via GraphQL from each
review thread's first comment (its stamped fingerprint plus the reacting
users), with each reactor's repo permission checked and failing closed, never
persisted locally. A write-access thumbs-down is the only suppress signal; an unprivileged
reaction and a resolved thread are not.
<!-- anchor: github.feedback -->

#### Scenario: an authorised reviewer downvotes a finding comment
- **WHEN** the opening comment carries our finding marker and a write-access user's 👎
- **THEN** its fingerprint is returned, to be suppressed next run

### Requirement: Resolved findings receive a GraphQL reply

`reply_in_thread` SHALL post a reply on a known review thread via the GraphQL
`addPullRequestReviewThreadReply` mutation. It SHALL be used only after
resolve-on-fix has verified that a finding disappeared and resolved the thread;
human comments SHALL NOT invoke it.
<!-- anchor: github.reply-in-thread -->

#### Scenario: a verified fix resolves a finding
- **WHEN** resolve-on-fix resolves a thread whose finding disappeared
- **THEN** `reply_in_thread` posts `✅ Looks resolved.` to that thread via GraphQL

### Requirement: Generated and binary files are skipped

Lockfiles, minified bundles, vendored trees, binary files, code-generator output (protobuf, Dart `build_runner`), snapshot corpora, and generated LLM-index corpora (`llms.txt` / `llms-full.txt`) SHALL be excluded from review
before any path filter or cap applies. Lockfiles SHALL stay scannable, so a new
lockfile joins the lockfile set rather than the generated-path patterns.
<!-- anchor: github.reviewable -->

#### Scenario: lockfile in the diff
- **WHEN** the PR changes `uv.lock`
- **THEN** it is skipped and never counts against `max_files`

### Requirement: Labels touch only our own families

Labels SHALL derive from data the review already computed — with `pr_labels`
on: `review-effort/1-5`, `possible-security-issue`, `consider-splitting`, and,
when risk assessment is enabled, `risk/<level>` — and reconciliation SHALL touch
only lgtmaybe's own label families — best-effort, never failing the review. The
`risk/` family carries exactly one label, so a change of level replaces the
previous one, and a run that reports no level removes a stale one rather than
leave an outdated claim on the PR.
<!-- anchor: github.labels -->

#### Scenario: repo has unrelated labels
- **WHEN** labels are reconciled
- **THEN** labels outside lgtmaybe's families are never added or removed

#### Scenario: risk level changes between pushes
- **WHEN** a PR labelled `risk/medium` is re-reviewed and assessed `high`
- **THEN** `risk/medium` is removed and `risk/high` is added

#### Scenario: risk assessment disabled
- **WHEN** `pr_labels` is on, `risk.enabled` is false, and the PR carries `risk/high` from an earlier run
- **THEN** no `risk/` label is added and `risk/high` is removed

### Requirement: Merge-gate rides a Check Run, never approval state

With `fail_on` set, after posting the review the adapter SHALL create a
completed Check Run on the PR head SHA whose conclusion is `failure` when any
surviving finding is at or above `fail_on`, else `success` — so teams can make
it a required check in branch protection. Enforcement rides the Check Run;
approval state is never set. `fail_on` unset (default) creates no check run.
<!-- anchor: github.check-run -->

#### Scenario: a blocking finding is present
- **WHEN** `fail_on` is `high` and a finding is `high` or above
- **THEN** the Check Run is created with conclusion `failure`

#### Scenario: no finding meets the threshold
- **WHEN** `fail_on` is set and no surviving finding reaches it
- **THEN** the Check Run is created with conclusion `success`

### Requirement: App-authenticated activity carries one identity

The GitHub adapter SHALL use the selected credential uniformly for review and
summary comments, slash-command replies, thread resolution, labels,
descriptions, and diagrams. Public branded mode SHALL reject `fail_on` because
the least-privilege public App does not hold `checks: write`.
<!-- anchor: github.app-attribution -->

#### Scenario: Branded review completes
- **WHEN** a review uses a brokered lgtmaybe App installation token
- **THEN** GitHub attributes every supported write in that run to `lgtmaybe[bot]`

#### Scenario: Public branded review requests a merge gate
- **WHEN** `github_identity` is `lgtmaybe` and `fail_on` is set
- **THEN** the Action fails before token exchange with guidance to use Actions identity or a self-managed App

#### Scenario: Default review completes
- **WHEN** a review uses the built-in workflow token
- **THEN** existing `github-actions[bot]` posting behavior remains unchanged

### Requirement: lgtmaybe's own comments cannot preempt active reviews

Every workflow lgtmaybe ships or runs SHALL key its per-PR concurrency group on
the event name as well as the PR, and the dogfood workflow SHALL additionally
apply that group only to an event passing the review job's eligibility guard.
Runs of the same event for the same PR MUST retain newest-run-wins cancellation.
Posting SHALL be ordered so the review lands before any comment lgtmaybe emits.
<!-- anchor: github.workflow-concurrency -->

#### Scenario: lgtmaybe posts an automatic diagram

- **WHEN** the GitHub App comment emits an `issue_comment` workflow run
- **THEN** that run's concurrency group differs from the active
  `pull_request_target` review's, and at job scope an author failing the guard
  does not enter a group at all

#### Scenario: a title or description edit arrives mid-review

- **WHEN** an `edited` event that leaves the base branch alone starts a run
- **THEN** it starts no job, and at workflow scope its group is its own, so it
  cancels no review

#### Scenario: a newer push arrives mid-review

- **WHEN** a newer `pull_request_target` event passes the review job guard for
  the same PR
- **THEN** the newer job cancels the older review job for that PR

#### Scenario: a review is cancelled by a mis-scoped consumer group

- **WHEN** a consumer's group is not event-discriminated and lgtmaybe's own
  comment cancels the run
- **THEN** the review was already posted, because comments follow it
