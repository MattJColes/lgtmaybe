---
description: AI code review on GitHub, GitLab, Gitea and Azure DevOps, or locally, with OpenAI, Claude, Bedrock, Vertex, Azure or local models. Keyless cloud auth.
---

<h1 class="hero">
  <img src="assets/readme-header.png" alt="lgtmaybe: AI code review. Your choice of model." width="100%">
</h1>

lgtmaybe reviews pull and merge requests on **GitHub, GitLab, Gitea, and Azure
DevOps**, posting inline comments and one summary. Choose a hosted model,
ollama, or another OpenAI-compatible endpoint.

It works before a pull request exists. Run `lgtmaybe review` on your
branch, add a [pre-commit hook](how-to/review-before-you-commit.md), or
[hand its findings to your coding agent](how-to/fix-findings-with-an-ai-agent.md)
to fix. With a local model, your code stays local.

It comments inline only on changed lines.
It never checks out or runs the change, skips generated files and
binaries, [redacts](reference/glossary.md#redaction) secrets, and treats
author-supplied text as untrusted.

It checks for:

- **Correctness and security:** logic errors, missed `await`s, injection, auth mistakes, and leaked secrets.
- **Code health:** performance problems, needless complexity, deprecations, and risky dependencies.
- **Tests and documentation:** missing or weak tests, stale comments, and undocumented APIs.
- **Intent:** whether the change does what its title, description, and commits say.
- **Ponytail:** code you don't need, and simpler or standard-library ways to do the job.
- **Architecture:** wrong-way dependencies and broken contracts that will be hard to undo.

Each [finding](reference/glossary.md#finding) is graded `info` to `critical`.
Findings on [unchanged files](explanation/feature-completeness.md) appear in the summary.
A clean change gets a 👍 **LGTM!**.

![Example critical SQL injection finding at 90% confidence with a parameterised fix](assets/marketplace/marketplace-screenshot-1.png){ width="720" }

Slash commands refresh a review (`/review`, `/improve`), answer a question
(`/ask`), or post a description (`/describe`) or
[change overview](how-to/generate-a-change-diagram.md) (`/diagram`). The
overview rates the risk of change, lists high-impact areas, and draws a
flowchart, plus a sequence diagram when the change alters a runtime flow.
`lgtmaybe diagram` prints a text version locally.

```mermaid
flowchart LR
    web["Storefront<br/>React<br/>places orders"]
    api["Order API<br/>Python<br/>creates orders (changed)"]
    db["Order database<br/>PostgreSQL<br/>stores orders"]
    queue["Order events<br/>SQS<br/>buffers events (new)"]
    worker["Notification worker<br/>Python<br/>sends confirmations (new)"]
    email["Email provider<br/>delivers messages"]
    web -->|calls| api
    api -->|stores in| db
    api -->|publishes to| queue
    queue -->|delivers to| worker
    worker -->|sends via| email
```

## Start here

<div class="grid cards" markdown>

- **Tutorial:** [Getting started](tutorial/getting-started.md): your first review with ollama, locally and free.
- **How-to:** [install the CLI](how-to/install-the-cli.md), [choose a review model](how-to/choose-a-review-model.md), [run locally](how-to/run-locally.md), [Bedrock OIDC](how-to/review-with-bedrock-oidc.md), [Vertex WIF](how-to/review-with-vertex-wif.md), [Azure OpenAI](how-to/review-with-azure.md), [GitHub Action](how-to/use-as-github-action.md), [GitLab](how-to/review-on-gitlab.md), [Gitea](how-to/review-on-gitea.md), [Forgejo](how-to/review-on-forgejo.md), [Azure DevOps](how-to/review-on-azure-devops.md).
- **Reference:** [Configuration](reference/config.md): every config field and schema.
- **Explanation:** [What gets reviewed](explanation/what-gets-reviewed.md), [Architecture](explanation/architecture.md), [Auth model](explanation/auth-model.md), [Data & privacy](explanation/data-and-privacy.md).

</div>

## What's New

<!-- whats-new -->

## How lgtmaybe compares

Choose lgtmaybe if you want to keep the same review rules while changing
[models](how-to/choose-a-review-model.md) or code hosts. For example, run
Ollama on your laptop and use Bedrock in GitHub Actions with
[keyless authentication](explanation/auth-model.md). You configure the
provider and CI job. lgtmaybe posts findings and leaves approval to your team.

| Reviewer | When it fits |
| --- | --- |
| [Greptile](https://www.greptile.com/docs/introduction) | You want reviews to follow dependencies through an indexed graph of your repository. |
| [CodeRabbit](https://docs.coderabbit.ai/knowledge-base/learnings) | You want to teach the reviewer team conventions through feedback in PR conversations. |
| [Claude Ship](https://claude.com/product/claude-ship) | You want Claude to review PRs, make fixes and apply your team's approval policy. You can enable each step separately. |
| [Codex](https://developers.openai.com/codex/integrations/github/) | You already keep review rules in `AGENTS.md` and want GitHub reviews automatically or on demand with `@codex review`. |

To compare review quality, try the same PRs with each tool. Include a known
bug and a clean change so you can check both missed bugs and false alarms.

## Providers

| Provider | Auth |
|---|---|
| `openai` | `OPENAI_API_KEY` |
| `anthropic` | `ANTHROPIC_API_KEY` |
| `openrouter` | `OPENROUTER_API_KEY` |
| `zai` | `ZAI_API_KEY` for GLM / Zhipu AI; optional `--api-base` for the China / coding-plan endpoint |
| `chatgpt` | A ChatGPT Plus or Pro subscription, signed in with `lgtmaybe login chatgpt`; local reviews only |
| `bedrock` | Ambient AWS creds via GitHub OIDC, no static key |
| `vertex` | Ambient GCP creds via Workload Identity Federation, no key |
| `azure` | Resource endpoint, plus `AZURE_API_KEY` or keyless Entra (Azure AD) creds via GitHub OIDC |
| `ollama` | None: local only, zero cost |
| `openai-compatible` | `--api-base` to any OpenAI `/v1` endpoint; key optional (placeholder for keyless local servers) |

## Sister Project

lgtmaybe reads the diff.
[feature-complete](https://feature-complete.coles.codes/) runs it. It restates
what a pull request claims as numbered Given, When, Then criteria, boots the
change in a sandbox with no secrets, and checks each criterion through a real
browser, HTTP and a shell. Every criterion links to its proof, and a rule
decides whether that proof is enough, not the model.

The two are built to sit on the same pull request. lgtmaybe runs on every pull
request because it never runs the code. feature-complete costs more per run,
so it runs on a trigger. Each tool edits only its own comments, and both use
the same finding shape and severity scale. feature-complete is in development:
its design is settled and its code is being written now.

feature-complete has no release yet. It will ship as release binaries, a
container image, a Homebrew formula in the same `MattJColes/tap`, a GitHub
Action and a GitLab CI template.

- [Relation to lgtmaybe](https://feature-complete.coles.codes/explanation/relation-to-lgtmaybe/): what each tool catches that the other cannot.
- [Run alongside lgtmaybe](https://feature-complete.coles.codes/how-to/run-alongside-lgtmaybe/): both tools on one repository without clashing.
