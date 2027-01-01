---
description: AI code review on GitHub, GitLab, Gitea, Forgejo and Azure DevOps, or locally, with OpenAI, Claude, Bedrock, Vertex, Azure or local models. Keyless cloud auth.
---

<h1 class="hero">
  <img src="assets/readme-header.png" alt="lgtmaybe: AI code review. Your choice of model." width="100%">
</h1>

lgtmaybe reviews your Git diff. Run it in a terminal to see issues before
you push, or set it up on your code host to post inline comments and a summary.

For local changes, start with [your coding agent](tutorial/getting-started.md)
or [run the CLI with ollama](tutorial/getting-started.md#review-with-the-standalone-cli). For pull requests, set up
[GitHub Actions](how-to/use-as-github-action.md),
[GitLab CI](how-to/review-on-gitlab.md), [Gitea](how-to/review-on-gitea.md),
[Forgejo or Codeberg](how-to/review-on-forgejo.md) or
[Azure Pipelines](how-to/review-on-azure-devops.md).

## What Gets Reviewed

- **Correctness and security:** logic errors, missed `await`s, injection, auth mistakes, and leaked secrets.
- **Code health:** performance problems, needless complexity, deprecations, and risky dependencies.
- **Tests and documentation:** missing or weak tests, stale comments, and undocumented APIs.
- **Intent:** whether the change does what its title, description, and commits say.
- **Ponytail:** code you can remove or replace with a standard library function.
- **Architecture:** dependencies that cross boundaries and changes that break existing contracts.

lgtmaybe skips generated files and binaries. It treats the author's text as
untrusted and never checks out or runs pull request code. Read
[Data and Privacy](explanation/data-and-privacy.md) to see what it
[redacts](reference/glossary.md#redaction) and what reaches the model.

## Understand the Change

A [change overview](how-to/generate-a-change-diagram.md) rates risk and lists
the areas most likely to be affected. In this example, the order API now sends
events to a queue. A new worker uses them to send confirmation emails.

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

Runtime changes also get a sequence diagram. Run `lgtmaybe diagram` for text.

Where supported, comment `/review` or `/improve` to refresh the review,
`/ask` to ask a question, `/describe` for a description or `/diagram` for
an overview.

## Start here

<div class="grid cards" markdown>

-   **Review a local branch**

    [Use your coding session](tutorial/getting-started.md)
    or [run the CLI](tutorial/getting-started.md#review-with-the-standalone-cli) with a local model.

-   **Choose a model**

    [Compare models](how-to/choose-a-review-model.md) by cost and accuracy,
    then [connect your provider](#providers).

-   **Set review rules**

    [Configure your repository](how-to/configure-lgtmaybe-yml.md) or
    [look up a setting](reference/config.md).

-   **Automate reviews**

    [Check changes before you commit](how-to/review-before-you-commit.md)
    or [control who can start a GitHub review](explanation/trust-and-cost.md).

</div>

## Read a Review

Each [finding](reference/glossary.md#finding) is graded `info` to `critical`.
Inline comments point to changed lines. Findings on [unchanged files](explanation/feature-completeness.md) appear in the summary.
A clean change gets a 👍 **LGTM!**.

![Example critical SQL injection finding at 90% confidence with a parameterised fix](assets/marketplace/marketplace-screenshot-1.png){ width="720" }

[See what each check covers](explanation/what-gets-reviewed.md) or
[pass findings to a coding agent](how-to/fix-findings-with-an-ai-agent.md).

## Providers

The [provider](reference/glossary.md#provider) connects lgtmaybe to a model.
Follow the setup link for the service you use. The
[authentication guide](explanation/auth-model.md) explains how lgtmaybe
chooses credentials.

| Setup guide | What you need |
|---|---|
| [`ollama`](how-to/run-locally.md) | A local server and a downloaded model |
| [`openai-compatible`](how-to/use-a-custom-openai-compatible-endpoint.md) | An OpenAI-compatible `/v1` URL in `--api-base` and a key if the server requires one |
| [`chatgpt`](how-to/review-with-a-chatgpt-subscription.md) | Run `lgtmaybe login chatgpt` with a Plus or Pro subscription. Local reviews only |
| [`openai`](how-to/review-with-openai.md) | `OPENAI_API_KEY` |
| [`anthropic`](how-to/review-with-anthropic.md) | `ANTHROPIC_API_KEY` |
| [`openrouter`](how-to/review-with-openrouter.md) | `OPENROUTER_API_KEY` |
| [`zai`](how-to/review-with-zai.md) | `ZAI_API_KEY` for GLM. Use `--api-base` for the China or coding plan endpoint |
| [`bedrock`](how-to/review-with-bedrock-oidc.md) | AWS credentials, such as a role assumed through GitHub OIDC |
| [`vertex`](how-to/review-with-vertex-wif.md) | Google Cloud credentials, such as Workload Identity Federation |
| [`azure`](how-to/review-with-azure.md) | Your resource endpoint and either Microsoft Entra credentials or `AZURE_API_KEY` |

## What's New

<!-- whats-new -->

## How lgtmaybe Compares

Choose lgtmaybe if you want to keep the same review rules while changing
[models](how-to/choose-a-review-model.md) or code hosts. For example, run
ollama on your laptop and use Bedrock in GitHub Actions with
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

## Sister Project

lgtmaybe reads the diff. [feature-complete](https://feature-complete.coles.codes/)
checks whether the running change does what the pull request promises.
It tests each claim in a sandbox and links to the evidence.

feature-complete is still in development. You can
[compare what the two tools check](https://feature-complete.coles.codes/explanation/relation-to-lgtmaybe/)
or see [how they work together](https://feature-complete.coles.codes/how-to/run-alongside-lgtmaybe/).
