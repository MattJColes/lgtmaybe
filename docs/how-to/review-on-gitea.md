---
description: Post lgtmaybe reviews to Gitea pull requests from Gitea Actions - token scopes, the workflow, and which GitHub features Gitea cannot serve.
---

# Review Pull Requests on Gitea

Use Gitea Actions to post inline comments and a summary on pull requests.
For Codeberg, follow the [Forgejo guide](review-on-forgejo.md) instead.

## Set It Up

Use Gitea 1.21 or later for `pull_request_target`. This trigger reads the
workflow from the base branch. Anyone with write access can still use another
workflow to read repository secrets. [Check who has access](#security-who-can-change-the-workflow)
before adding tokens.

1. **Create a token.** Sign in as a dedicated account with write access to the
   reviewed repository only. In Gitea, go to *Settings → Applications → Access
   Tokens*. Create a token with the `write:repository`, `write:issue` and
   `read:user` scopes (`read:user` lets lgtmaybe tell its own comments apart).
   Add it to your repository as a secret named `LGTMAYBE_GITEA_TOKEN`. Gitea
   refuses secret names that start with `GITEA_` or `GITHUB_`. The example maps
   this secret to the `GITEA_TOKEN` variable lgtmaybe reads.

2. **Add the model key.** The example uses Anthropic. Add
   `ANTHROPIC_API_KEY` as a second repository secret. Use a key with a spend
   limit because a pull request from a fork can start a paid review.

3. **Add the workflow.** Copy
   [`examples/gitea/lgtmaybe.yml`](https://github.com/MattJColes/lgtmaybe/blob/main/examples/gitea/lgtmaybe.yml)
   into your repository at `.gitea/workflows/lgtmaybe.yml`.

4. **Check the review.** Once the workflow is on the base branch, open a pull
   request. Look for the `review` job in Actions and a summary on the pull
   request. Later runs update that summary in place.

### Why the Token Needs Three Scopes

| Scope | What lgtmaybe Uses It For |
|---|---|
| `write:repository` | Read the change, post inline reviews (`POST /pulls/{index}/reviews`), set commit status and resolve fixed comments. Read access alone cannot post a review. |
| `write:issue` | Post the summary and apply pull request labels. |
| `read:user` | Identify the token owner with `GET /user` so lgtmaybe recognises its own comments. |

Without `read:user`, lgtmaybe cannot tell who wrote an earlier summary.
It posts a fresh summary and repeats findings to avoid trusting someone
else's hidden IDs.

## Configure Options

The workflow runs the same `action` command as GitHub. Gitea sets
`GITHUB_SERVER_URL` to your instance so lgtmaybe knows where to post.

Use the [Action inputs](use-as-github-action.md#action-inputs) to choose
where a setting goes.

- **Listed inputs** such as `preset` and `max_files` go in the Review step's
  `env:` block. Use uppercase and prefix the name with `INPUT_`, for example
  `INPUT_MAX_FILES: "200"`.
- **Other settings** such as `min_severity` and path filters go in
  [`.lgtmaybe.yml`](configure-lgtmaybe-yml.md). Setting `INPUT_MIN_SEVERITY`
  fails the run with a message pointing to the config file.

The workflow reads the file from the base branch. A `/review` comment has no
base branch in its event, so the workflow uses the default branch instead.

## Review Only New Commits

The example workflow uses [incremental review](../reference/glossary.md#incremental-review)
on pushes by default. If you pin the container to an older release, update it
to a version that includes this feature. You need no new token scopes.
Leave `incremental` unset for the default behaviour.

1. Open a PR or push to one that has an old summary. The first full review
   records the commit in the existing summary.
2. Push another commit. Look for “Incremental review of the changes since”
   and the previous commit ID in the summary.

If the server cannot read the old review or prove which commits changed,
lgtmaybe reviews the whole PR. This also covers merges and rewritten history.
We tested two pushes on Gitea 1.25.5 and 29.0.0.

For one full review, comment `/review full` with write access. To keep the old
behaviour on every push, set this in [`.lgtmaybe.yml`](configure-lgtmaybe-yml.md#incremental)
on the base branch:

```yaml
incremental: false
```

If the Review step sets `INPUT_INCREMENTAL`, it overrides the file. Remove
that input for auto mode or set it to `"false"` for full reviews.
A [`fail_on`](../reference/glossary.md#fail-on) gate always checks the whole PR.

## Try It Locally First

To preview findings without posting, [install the CLI](install-the-cli.md)
and run it on your branch. It compares the branch with the remote primary
branch and prints the findings in your terminal.

```bash
git switch my-feature-branch
export ANTHROPIC_API_KEY=...
lgtmaybe review --provider anthropic --model claude-sonnet-4-6
```

## What Works, and What Does Not

Gitea supports these review features:

- every [lens](../reference/glossary.md#lens) and the
  [reflection](../reference/glossary.md#reflection) pass;
- secret [redaction](../reference/glossary.md#redaction) and
  [prompt-injection](../reference/glossary.md#prompt-injection) hardening;
- [static-analysis fusion](../reference/glossary.md#static-analysis-fusion);
- path filters and finding rules;
- the [change overview](../reference/glossary.md#change-overview) comment;
- PR labels (only labels that already exist in the repository; lgtmaybe does
  not create them);
- the [`fail_on`](../reference/glossary.md#fail-on) merge gate (as a commit
  status);
- the `/review`, `/improve`, `/ask`, `/describe` and `/diagram` slash commands;
- the check against [linked issues](./configure-lgtmaybe-yml.md#spec_review),
  which are read from the description (`Closes #12`);
- resolve-on-fix, on Gitea 1.26 or later (see below).

A slash command runs only for a commenter with write access to the repository.
Gitea's workflow `if:` cannot read the commenter's role the way GitHub's
`author_association` does. So lgtmaybe checks it itself through the collaborator
permission API. Anyone else's command is ignored with a log line, exits
successfully, and makes no model call.

These are unavailable on Gitea, and lgtmaybe skips them rather than failing:

| Not available | Why | What happens instead |
|---|---|---|
| Resolve-on-fix before Gitea 1.26 | The resolve-comment endpoint arrived in 1.26 | Fixed findings' comments stay open |
| 👎 feedback (`learn_feedback`) | Not implemented in the Gitea adapter | A downvoted finding can be posted again on a later run |
| Symbol resolution | No base-branch clone in the Gitea adapter | Reflection judges cross-file findings without the symbol's definition |
| Keyless cloud auth | The OIDC/WIF exchange is built into the GitHub composite action | Use an API key, or `ollama` for a local model |

A submitted Gitea review cannot be edited. So lgtmaybe reads the hidden finding
IDs already on the pull request, and does not post the same finding twice. The
summary lives in an ordinary comment, which is editable, so it updates in place
on each run.

On Gitea 1.26 or later, lgtmaybe also resolves its own comment once a finding is
fixed. Gitea has no "outdated" flag, so lgtmaybe reads the file at the commit
the comment was posted on and at the new head. It resolves the comment only when
the finding is no longer reported **and** the flagged line changed. It never does
so after a run that failed or finished only partly. Gitea cannot reply in a
review thread, so no "looks resolved" reply is posted. An older server answers
the resolve call with a 404: lgtmaybe logs it once, and the comments stay open.
Set `resolve_fixed: false` to leave every comment for a person to resolve.

## Security: Who Can Change the Workflow

A `pull_request` run in Gitea Actions takes its workflow file from the pull
request's own head commit. A pull request from a branch in the same repository
runs whatever workflow it contains, with the repository's secrets. So anyone who
can push a branch could rewrite the review job. They could then send the model
key and the token to a server of their choosing.

A pull request from a fork also runs its own workflow. But Gitea passes it no
repository or organisation secrets, only the automatic job token, so lgtmaybe
cannot review it.

`pull_request_target`, available from Gitea 1.21, takes the workflow from the
base branch instead, as on GitHub. It gives that workflow the repository's
secrets for pull requests from forks too. That is why the example uses it, and
why it is the same trade-off as on GitHub. lgtmaybe never checks out or executes
pull-request code. It reads the diff through the API and treats every byte of it
as untrusted input.

The `issue_comment` arm always runs the workflow from the default branch, so a
pull request cannot change that either. Gitea still treats a comment on a fork's
pull request as a fork run, and passes it no secrets. So slash commands work
only on pull requests from branches in the repository.

What `pull_request_target` does not cover:

- **Anyone with write access can still read the secrets.** Repository and
  organisation secrets reach every workflow run in the repository. That
  includes a `push` workflow on a branch someone has just pushed, with no pull
  request involved. Give write access only to people trusted with the secrets,
  and take other contributions as pull requests from forks.
- **Gitea before 1.21 has no `pull_request_target`.** There, switch the example
  to `pull_request` only if everyone who can push a branch is trusted with the
  secrets. Pull requests from forks are not reviewed, because their runs get no
  secrets.
- **A fork's pull request starts a paid review without approval.** On an
  instance with open registration, anyone can open one. Use a model key with a
  spend limit.

Keep the token narrow too. A Gitea access token works on every repository its
owner can reach. That is why step 1 creates it on a dedicated account with
write access to the reviewed repository only. It also gives the token only the
three scopes lgtmaybe needs. Do not use `secrets.GITEA_TOKEN` in its place: that
name always resolves to the automatic job token, because Gitea refuses a secret
of your own with that name.
