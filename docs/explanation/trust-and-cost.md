---
description: Who can start a GitHub review, how slash commands check permissions and how to limit model costs.
---

# Trust and Cost

By default, the [GitHub workflows](../how-to/use-as-github-action.md) review
pull requests from owners, members and collaborators. For an outside
contributor's PR, a maintainer with write access can post `/review` as a new
PR comment. That lets you review one contribution without opening paid reviews
to everyone.

## Who Do You Want Reviews to Run For?

Choose who gets an automatic review by editing the
[workflow condition](#how-the-choice-is-expressed).

| Who gets a review | Which authors to allow |
|---|---|
| Repository owner only | Keep only `OWNER` for a personal repository. |
| Owners, members and collaborators (default) | Keep `OWNER`, `MEMBER` and `COLLABORATOR`. |
| Returning contributors too | Add `CONTRIBUTOR` for people who have committed to the repository before. |
| Everyone, including first-time contributors | Remove the author check from the `pull_request_target` condition. |

These labels describe a person's relationship to the repository.
`MEMBER` includes organisation members who have no admin rights.

## The Cost Angle

Hosted providers charge for the tokens a review uses. On a public repository,
automatic reviews for everyone let any contributor start a paid run.
This also applies to hosted `openai-compatible` endpoints such as DeepSeek.

With ollama or an `openai-compatible` server on your own hardware, you pay
no provider fee per call. Reviews still use your runner and model server.

### Limits per Review

| Setting | Default | What it limits |
|---|---|---|
| `max_files` | 50 | How many files lgtmaybe reviews. |
| `max_file_diff_lines` | 2,000 | How many diff lines a single file can have before lgtmaybe skips it. |
| `max_input_tokens` | 100,000 | The input budget for one call. Larger diffs split into [batches](../reference/glossary.md#batch). |
| `max_review_seconds` | 3,600 | When lgtmaybe stops starting new calls, in seconds. |
| `max_review_tokens` | Off | When lgtmaybe stops starting new calls, in tokens. |

Calls already running can finish after the budget runs out. If a call times
out or the model runs out of room for its answer, lgtmaybe may
[retry with smaller batches](architecture.md#reliability-retries-timeouts-and-concurrency).
Those calls also count towards cost.

Check the summary for "results may be incomplete". A partial review lists
any [lens](../reference/glossary.md#lens) that stopped early. It never reports
a clean review for code the model could not finish reading.

See [Reduce Review Cost](../how-to/reduce-review-cost.md) to measure token
use and choose a budget.

## How the Choice Is Expressed

The example workflow checks the
[author association](https://docs.github.com/en/graphql/reference/enums#commentauthorassociation)
of the PR author for automatic reviews and the commenter for slash commands.

```yaml
if: >-
  (github.event_name == 'pull_request_target' &&
   (github.event.action != 'edited' || github.event.changes.base) &&
   contains(fromJson('["OWNER", "MEMBER", "COLLABORATOR"]'), github.event.pull_request.author_association)) ||
  (github.event.issue.pull_request &&
   contains(fromJson('["OWNER", "MEMBER", "COLLABORATOR"]'), github.event.comment.author_association) &&
   (contains(github.event.comment.body, '/review') ||
    contains(github.event.comment.body, '/improve') ||
    contains(github.event.comment.body, '/ask') ||
    contains(github.event.comment.body, '/describe') ||
    contains(github.event.comment.body, '/diagram')))
```

### Who Can Run Slash Commands?

The workflow decides whether GitHub starts a runner. Once it starts,
lgtmaybe checks two more things before calling the model.

1. **Does the commenter have write access?** If they don't, lgtmaybe logs
   the reason and ignores the command. Adding `CONTRIBUTOR` to the workflow
   does not grant write access.
2. **Is this a new comment?** Editing or deleting an old comment can deliver
   the original command again. lgtmaybe ignores those events.

Post commands in the main PR conversation. Replies inside a review thread
do not trigger a run. The next
[incremental review](../reference/glossary.md#incremental-review) checks
any fix you push.

### Why Filter Comments in the Workflow?

GitHub sends an `issue_comment` event for ordinary comments too. Checking for
command text before starting a runner saves a container download and Python
start-up for each unrelated comment.

The workflow looks for a command anywhere in the comment and ignores case.
This broad check lets lgtmaybe's own parser decide whether to run the command.

## If You Want Extra Guardrails

- Put the provider key behind a protected GitHub Actions `environment`.
- Set a spending limit in your provider console if it supports one.

<span id="reviews-are-safe-to-run-for-anyone"></span>

## How Fork Reviews Handle Code

On GitHub, `pull_request_target` runs the workflow from the base branch.
lgtmaybe reads the diff through the API and treats it as untrusted input.
Keep the workflow free of steps that check out or run the proposed code.

On other hosts, check who can edit the pipeline that receives your secrets.
[Data and Privacy](data-and-privacy.md#fork-pull-requests) explains the
differences between hosts and how lgtmaybe
[redacts](../reference/glossary.md#redaction) sensitive data.
