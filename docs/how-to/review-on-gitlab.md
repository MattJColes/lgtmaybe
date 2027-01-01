---
description: Post lgtmaybe reviews to GitLab merge requests from GitLab CI with the gitlab-ci command - token, job setup, and how it differs from GitHub.
---

# Review Merge Requests on GitLab

Run lgtmaybe in a GitLab merge request pipeline. It posts a discussion for
each finding and updates one summary note on the merge request.

## Set It Up

**Choose where to keep the job before you add secrets.** By default, GitLab
reads the pipeline from the source branch. Anyone who can push a branch
can change a job to read unprotected variables, even if you mask them.

- If everyone who can push may read both secrets, use the project's
  `.gitlab-ci.yml`.
- Otherwise, [keep the pipeline in a protected project](#keep-the-pipeline-configuration-outside-the-project)
  or [restrict reviews to protected branches](#protected-variables).
- For [merge requests from forks](#merge-requests-from-forks), keep the
  pipeline in the fork. It has no access to the parent project's secrets.

### Add the Credentials and Job

1. **Create a token.** In your project, go to *Settings → Access Tokens*.
   Create a project access token with the `api` scope, the Developer role and an
   expiry date. Add it under *Settings → CI/CD → Variables* as `GITLAB_TOKEN`.
   Make it masked, with **Environment scope** set to `lgtmaybe`.
   If you chose [protected branches](#protected-variables), mark both
   variables **Protected** when you create them.

2. **Add the model key.** The example uses Anthropic. Add
   `ANTHROPIC_API_KEY` as a second masked variable scoped to `lgtmaybe`.
   Use a key with a spend limit.

3. **Add the job.** Copy the `lgtmaybe` job from
   [the example pipeline](https://github.com/MattJColes/lgtmaybe/blob/main/examples/gitlab/.gitlab-ci.yml)
   into the CI configuration you chose above.

4. **Check the review.** Open a merge request between branches that can use
   both variables. Check that the `lgtmaybe` job runs in the merge request
   pipeline and look for the summary note.

### How the Job Finds the Merge Request

The job names the environment `lgtmaybe` with `action: access`. That lets it
read the variables scoped to that environment without recording a deployment.
Jobs that do not name this environment cannot read these variables.

The job runs `python -m lgtmaybe gitlab-ci`. It finds the merge request from
these GitLab predefined variables:

- `CI_SERVER_URL` or `CI_SERVER_HOST`;
- `CI_MERGE_REQUEST_PROJECT_PATH` or `CI_PROJECT_PATH`;
- `CI_MERGE_REQUEST_IID`.

It must therefore run on merge request pipelines:

```yaml
rules:
  - if: $CI_PIPELINE_SOURCE == "merge_request_event"
```

A branch pipeline has no merge request to review. There, lgtmaybe fails with an
error naming the missing `CI_MERGE_REQUEST_IID` rather than guessing.

A GitLab served under a sub-path is not supported. Its `CI_SERVER_URL` looks
like `https://example.com/gitlab`, which the job cannot tell apart from a
nested group, so it fails with an error naming the sub-path. Serve GitLab at
the host root instead.

The example job does not clone the repository (`GIT_STRATEGY: none`), so there
is no `.lgtmaybe.yml` to read. Configure the review with the command's flags:
`--provider`, `--model`, `--fallback-model`, `--api-key`, `--api-base`,
`--config` and `--no-incremental`.

## Try It Locally First

To preview findings without posting, [install the CLI](install-the-cli.md)
and run it on your branch. It compares the branch with the remote primary
branch and prints the findings in your terminal.

```bash
git switch my-feature-branch
export ANTHROPIC_API_KEY=...
lgtmaybe review --provider anthropic --model claude-sonnet-4-6
```

## How It Differs from GitHub

GitLab has no batched review. It links each discussion to the old or new line in the merge request diff.
On an [incremental review](../reference/glossary.md#incremental-review),
lgtmaybe checks earlier findings again. It resolves a discussion only after
confirming the fix. A finding that disappears from the next review may still
need attention. GitLab uses REST to resolve discussions. GitHub uses GraphQL.

GitHub also requires the thread to be marked outdated (the code under it
changed). GitLab's API has no such flag, so lgtmaybe works it out. A discussion
counts as outdated if a later change replaces or removes the flagged line or
deletes the file. Edits to nearby lines leave the discussion open.

The GitLab adapter also supports PR labels and the
[`fail_on`](../reference/glossary.md#fail-on) merge gate (reported as a commit
status). Both are config-file settings, so they need a job that provides a file
for `--config`.

lgtmaybe also checks the change against the
[issues it closes](./configure-lgtmaybe-yml.md#spec_review), which it reads with
the same `GITLAB_TOKEN`. It skips confidential issues. It reads none at all when
only project members can see the project's issues, because everyone who can see
the merge request could read what the review quotes.

### Incremental Re-review

The first pipeline on a merge request reviews the whole change. Every later
pipeline reviews only the commits pushed since the last completed review. It
reads where to start from a hidden
[watermark](../reference/glossary.md#watermark) in lgtmaybe's summary note.
lgtmaybe trusts that watermark only in a note written by its own token's user.
Another user's note therefore cannot skip a review.

It falls back to a full review whenever the increment can't be trusted:

- the branch was rebased or force-pushed (the new commits don't build on the
  last reviewed one);
- the new commits include a merge;
- GitLab no longer knows the last reviewed commit, timed out, or left part of
  the diff out because it is too large;
- any API call fails.

A rebase that only moved the merge request onto a new base changes nothing a
reviewer would read, and lgtmaybe skips it. A fingerprint of the whole diff
rides beside the watermark, and a new head whose fingerprint matches the last
reviewed one posts nothing. A rebase that changed the diff falls back as above.

A failed or partial run leaves the watermark where it was. The next run then
still covers the commits it missed. Running a pipeline again on a head that was
already reviewed completely posts nothing, unless a merge gate is set.

With the [`fail_on`](../reference/glossary.md#fail-on) merge gate set, every
pipeline reviews the whole merge request, and a repeated pipeline reviews it
again. The commit status is then never based on the newest commits alone.
Earlier findings are still checked against the new commits.

GitLab has no `/review full`. To force a full re-review, do one of these:

- run the pipeline with the CI/CD variable `LGTMAYBE_INCREMENTAL` set to `false`;
- pass `--no-incremental`;
- set `incremental: false` in the config file.

### 👎 Feedback

Award a 👎 (`thumbsdown`) emoji to the first note of one of lgtmaybe's finding
discussions. Later runs then stop raising that finding on the merge request.
Only a 👎 from a member with the Developer role or above counts, because anyone
can award an emoji on a public project. A high or critical security finding is
never hidden this way. Set `learn_feedback: false` to turn it off.

### Unsupported Features

| Not available | Why | What happens instead |
|---|---|---|
| Slash commands (`/review`, `/ask`, …) | `gitlab-ci` reviews the merge request; nothing routes MR comments to it | Re-run the pipeline to review again |
| Change overview comment | `gitlab-ci` runs the review only | No description or diagram comment is posted |
| Symbol resolution | No base-branch clone in the GitLab adapter | Reflection judges cross-file findings without the symbol's definition |
| Keyless cloud auth | The OIDC/WIF exchange is built into the GitHub composite action | Use an API key, or `ollama` |

## Security: Who Can Change the Pipeline

A merge request pipeline runs the `.gitlab-ci.yml` from the merge request's
source branch, not from the target branch. This is the opposite of GitHub's
`pull_request_target`, where the base branch's workflow runs. GitLab has no
equivalent.

So anyone who can push a branch to the project (the Developer role and above)
can edit the `lgtmaybe` job. They can keep its variables and send the model key
and `GITLAB_TOKEN` to a server of their choosing. A branch pipeline gives them
the same access without opening a merge request at all. `GIT_STRATEGY: none`
does not help: the YAML itself is the part they control.

A job in the reviewed project's own CI configuration is only safe when everyone
who can push a branch there is already trusted with both secrets. For a team
where that holds, the setup above is enough. Otherwise, choose one of the setups
below. Each has a cost, and none of them is as simple as `pull_request_target`.

Scoping the variables to the `lgtmaybe` environment is worth doing either way,
but it is not a defence against this. It keeps the secrets away from jobs that
never ask for them, such as a compromised test tool. A job the merge request
controls can still name the environment.

### Merge Requests from Forks

By default, a [fork pipeline](https://docs.gitlab.com/ci/pipelines/merge_request_pipelines/#use-with-forked-projects)
uses the fork's CI configuration and variables. It cannot read the parent
project's variables. Keep it that way:

- Do not use **Run pipeline** on a fork's merge request in the parent project.
  That runs the fork's CI configuration with the parent project's resources.
  A job the fork author controls can read unprotected secrets available to it.
- To remove the option, disable `ci_allow_fork_pipelines_to_run_in_parent_project`
  with the [projects API](https://docs.gitlab.com/api/projects/#update-a-project).

The cost is that lgtmaybe does not review fork merge requests: their pipelines
have no key.

### Protected Variables

Mark `GITLAB_TOKEN` and the model key **Protected**. That keeps them out of
every pipeline on an unprotected branch, so pushing a branch no longer reveals
them. A merge request pipeline receives protected variables only when all of
these hold (the setting below arrived in GitLab 18.1):

- the project allows it, under *Settings → CI/CD → Variables → Access protected
  resources in merge request pipelines*;
- both the source and target branches are protected, and in the same project;
- the user who starts the pipeline can push or merge to the target branch.

A merge request pipeline from a fork never receives them.

The cost: lgtmaybe then reviews only merge requests between protected branches,
opened by people who could already change the pipeline there. A merge request
from an ordinary feature branch gets no token and the job fails. To skip the job
there instead, extend its rule:

```yaml
rules:
  - if: $CI_PIPELINE_SOURCE == "merge_request_event" && $CI_MERGE_REQUEST_SOURCE_BRANCH_PROTECTED == "true"
```

### Keep the Pipeline Configuration Outside the Project

This works on every GitLab tier. In the reviewed project, set *Settings → CI/CD →
General pipelines → CI/CD configuration file* to a file in a separate project.
For example, `.gitlab-ci.yml@my-group/ci-config` (append `:branch-name` to pin a
branch). Every pipeline in the reviewed project then runs that file, merge
request and branch pipelines alike. No commit to the reviewed project can change
a job. Changing the setting needs the Maintainer role. Protect the configuration
project's default branch, and give write access only to people trusted with the
secrets.

The variables stay unprotected, so merge requests from feature branches are
reviewed. What it costs:

- That file is now the project's whole pipeline, so the project's build and test
  jobs must live there too. Do not `include` the reviewed project's own CI files
  from it. A file read at the merge request's commit is the merge request's to
  edit, and its jobs could name the `lgtmaybe` environment.
- Those build and test jobs still run the merge request's code. Keep both
  variables scoped to the `lgtmaybe` environment so those jobs never receive
  them. Keep that environment out of every job but the review.
- Do not let a job that runs merge request code share a shell-executor runner
  with the review job. There, jobs run as the same user on the same host, and
  one can read another's environment.
- Keep *Settings → CI/CD → Variables → Minimum role to use pipeline variables*
  at Maintainer or above (the self-managed default), or `no_one_allowed` (the
  default for new projects on GitLab.com). A pipeline variable outranks a
  project variable, so anyone who can set one can change the review job's
  environment. `AZURE_API_BASE`, for example, tells lgtmaybe where to send the
  key when the job passes no `--api-base`.

### Pipeline Execution Policies

A [pipeline execution policy](https://docs.gitlab.com/user/application_security/policies/pipeline_execution_policies/)
(GitLab Ultimate) can add the `lgtmaybe` job to every pipeline from a separate
security policy project. A merge request then cannot change that job. On its own
it does not keep the secrets safe.

If the policy does not replace the project's configuration entirely
(`override_project_ci`), the project's own `.gitlab-ci.yml` still runs from the
merge request's branch. Its jobs receive the same project and group
variables, or can name the `lgtmaybe` environment to get them. A policy that
does replace the configuration has the same costs as the previous section.

### Tokens and Keys

Whichever setup you choose, assume a secret can leak and limit what it is worth:

- Make `GITLAB_TOKEN` a project access token on this project only, with:
    - the `api` scope (posting discussions needs it; `read_api` cannot);
    - the Developer role and nothing higher;
    - a short expiry.

    On GitLab.com, project access tokens need Premium or Ultimate. On the Free
    tier, use a personal access token of a dedicated account that is a Developer
    of this project alone. A leaked token can post as lgtmaybe. That includes a
    summary note whose watermark makes the next incremental run skip the commits
    before it.
- Use a model key with a spend limit, so a leaked key has a ceiling.

lgtmaybe itself never checks out or executes merge request code. It reads the
diff through the API and treats every byte of it as untrusted input. That is
why the example job sets `GIT_STRATEGY: none` and does not clone the repository
at all.
