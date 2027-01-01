<p align="center">
  <img src="docs/assets/readme-header.png" alt="lgtmaybe. AI code review. Your choice of model. A lighthouse shines across a bay at dusk." width="100%">
</p>

lgtmaybe reviews your Git diff in a terminal or posts inline comments and a
summary on **GitHub, GitLab, Gitea, Forgejo and Azure DevOps**.
Each [finding](docs/reference/glossary.md#finding) describes one issue.

[Try a local review](#quick-start-local-no-api-key) · [Set up CI](#where-it-posts) · [Choose a provider](#providers) · [Full documentation](https://lgtmaybe.coles.codes/)

## Quick Start (Local, No API Key)

### Review in your coding agent

Already using a coding agent? Start with **agent-native review**. Your
agent uses its current provider. lgtmaybe prepares the diff and checks the
answers. You need no separate API key. Your usual usage limits apply.

```bash
pip install 'lgtmaybe[mcp]'
```

Run the command for your client in the repository.

```bash
# Claude Code
claude mcp add lgtmaybe-native -- lgtmaybe mcp --agent-native

# Codex
codex mcp add lgtmaybe-native -- lgtmaybe mcp --agent-native
```

For [Oh My Pi, Pi and OpenCode](docs/how-to/use-from-a-coding-agent-over-mcp.md#use-oh-my-pi-pi-or-opencode),
add the same server to your client config. Start a new session and ask:

> Review my uncommitted changes with lgtmaybe-native. Use a fresh read-only
> subagent for each task. Submit each answer until the review is complete.
> Report the findings and any gaps. Leave the files alone.

[See the full workflow](docs/how-to/use-from-a-coding-agent-over-mcp.md).
A hosted agent receives review context even when the Git diff is local.

### Review in the terminal

For a standalone review with a model on your machine, use the CLI.

[Start ollama and download a model](docs/tutorial/getting-started.md#step-2-start-ollama-and-pull-a-model).
Then run these commands from a Git branch with commits to review.
For Homebrew and WinGet, see [Install the CLI](docs/how-to/install-the-cli.md).

```bash
pip install lgtmaybe
lgtmaybe config init
lgtmaybe review
```

Choose ollama and the model you downloaded. `config init` detects local models
and provider keys in your environment. It checks your choice with one short
request and saves the provider and model. API keys stay in the environment.

`lgtmaybe review` compares your branch with the primary branch and prints the
results in your terminal. You need no GitHub token or pull request.

| To do this | Run |
|---|---|
| Review only uncommitted edits | `lgtmaybe review --uncommitted` |
| Include those edits with your branch commits | `lgtmaybe review --working` |
| Skip setup and name a model for one run | `lgtmaybe review --provider ollama --model qwen3.6:27b` |
| See a [change overview](docs/how-to/generate-a-change-diagram.md) | `lgtmaybe diagram` |
| List commands or review options | `lgtmaybe --help`, `lgtmaybe review --help` or `lgtmaybe review --help-all` |

[Compare models](docs/how-to/choose-a-review-model.md) or
[run reviews from Git hooks](docs/how-to/review-before-you-commit.md).

## What It Reviews

lgtmaybe fetches a pull or merge request's diff through the code host API, or
reads your local Git diff. It reads nearby lines for context and posts inline comments
only on changed lines. It never checks out or runs pull request code.

Each finding has a [severity](docs/reference/glossary.md#severity) from `info`
to `critical`. A [lens](docs/reference/glossary.md#lens) is one focused review
question for the model. The built-in lenses look for:

- **Correctness and security:** logic errors, missed `await`s, injection,
  broken authorisation, leaked secrets, and CI configuration risks.
- **Tests and documentation:** missing coverage for changed behaviour,
  undocumented public APIs, and docs made stale by the change.
- **Code health:** deprecated APIs, risky dependencies, performance
  regressions, and needless complexity.
- **Intent:** changes that contradict the PR title, description, or commits,
  or leave promised behaviour unimplemented.
- **Ponytail:** code that need not exist, including places where the standard
  library or a simpler approach would do.
- **Architecture:** design decisions that will be expensive to reverse: a
  dependency pointing the wrong way across a boundary the code already has, code
  reaching across that boundary, or an implementation breaking the contract it
  implements. Each finding names the change that would hurt.

[What gets reviewed](docs/explanation/what-gets-reviewed.md) has the full scope
and examples.

lgtmaybe skips generated files, lockfiles, vendored code, and binaries. It
treats the diff as untrusted input. It
[redacts](docs/reference/glossary.md#redaction) detected secrets before any
model call. See [Data and Privacy](docs/explanation/data-and-privacy.md) for
what lgtmaybe sends to a provider and how it handles
[prompt injection](docs/reference/glossary.md#prompt-injection).

### How Many Calls a Review Uses

A [preset](docs/reference/glossary.md#preset) sets how
many model calls a review spends. The `fast` preset covers all ten everyday
categories in five model calls:

- security
- correctness
- code health
- artefacts (tests and documentation)
- architecture

`--preset full` runs each category separately for a deeper audit. A committed
spec that matches the change adds one spec-review call. A change that adds a
member to a set, such as an enum value, adds one
[feature-completeness](docs/explanation/feature-completeness.md) call when
another file lists the set but not the new member. All calls share one
concurrency limit. Providers that support
[prompt caching](docs/reference/glossary.md#prompt-cache) reuse the diff prefix.
Add `--profile` to see time and token use.

### Limits for Large Changes

The main controls are:

- `max_files` (default 50) limits how many changed files are reviewed and
  reports the rest as skipped.
- `max_input_tokens` (default 100k, fitted down to the model's context window
  when left unset) splits the diff into batches.
- `recursive` (on by default) reviews an oversized file one
  [hunk](docs/reference/glossary.md#hunk) (block of changed lines) at a time.
  `--no-recursive` turns this off.
- `max_concurrency` (default 6) limits simultaneous model calls. Local server
  settings also affect how many calls can run at once.
- `categories`, `min_severity`, and path filters narrow what runs and what is
  reported. An explicit category list runs one call per selected lens.

See [Configure .lgtmaybe.yml](docs/how-to/configure-lgtmaybe-yml.md) for every
setting. For the measured recall and token cost of hunk-by-hunk review on a
small local model, see
[the recursive-review benchmark](DEVELOPMENT.md#benchmarking-the-recursive-rlm-walk).

### Review Results

Each finding has a file, line, severity, title,
explanation, and sometimes a suggested fix:

- **On a pull or merge request**, findings appear on the changed lines, with
  one summary naming the model. A re-run on the same commit updates that
  summary. A new commit gets a new summary. lgtmaybe does not repeat findings
  it already posted. A clean review gets a 👍 **LGTM!**. GitHub, GitLab, Azure
  DevOps and Gitea 1.26+ resolve a finding's conversation once a later run
  shows it fixed. See [Where It Posts](#where-it-posts).
- **On the CLI**, `lgtmaybe review` prints findings without posting them.
  Choose readable output (the default), JSON (`--json`), instructions for a
  coding agent (`--format agent`), or a SARIF log for GitHub code scanning
  (`--format sarif`).

Slash commands are comments such as `/review` that you post on a pull or merge
request:

- `/review` and `/improve` refresh the review.
- `/ask <question>` answers in the conversation.
- `/describe` posts a structured description.
- `/diagram` posts a [change overview](docs/reference/glossary.md#change-overview).

The overview covers the
[risk of change](docs/reference/glossary.md#risk-of-change),
[high impact areas](docs/reference/glossary.md#high-impact-areas), and a
Mermaid flowchart. It adds a sequence diagram when the change alters a runtime
flow. Run `lgtmaybe diagram` for a local text version. See
[Generate a change overview](docs/how-to/generate-a-change-diagram.md).

On GitHub, GitLab, Gitea, Forgejo and Codeberg, pushes default to an
[incremental review](docs/reference/glossary.md#incremental-review) of only the
new commits. Optional `triage_model` lets a cheap model skip plainly
non-substantive files. Optional `co_change` rules name files that must change
together, such as code and its tests.
`static_analysis`, on by default, runs any installed tools (ruff, bandit,
mypy, semgrep, gitleaks, zizmor, ast-grep, osv-scanner, oasdiff, buf). It
feeds their results to the model as hints to confirm or discard. See
[Reduce review cost](docs/how-to/reduce-review-cost.md).

<p align="center">
  <img src="docs/assets/marketplace/marketplace-screenshot-1.png" alt="Example GitHub review with a critical security finding at 90% confidence. The suggested fix binds the name as a SQLite parameter to prevent SQL injection." width="640">
</p>

<p align="center"><em>The inline comment shows severity, category and confidence. Here’s how a finding looks on the CLI.</em></p>

<p align="center">
  <img src="docs/assets/cli-example.png" alt="The lgtmaybe review command running in a terminal, printing a finding with its file, line, severity, and a summary line naming the model" width="640">
</p>

A fuller walkthrough with example output is in
[What gets reviewed](docs/explanation/what-gets-reviewed.md).

## Providers

Choose a hosted service, ollama or an OpenAI-compatible server. Bedrock,
Vertex and Azure support keyless cloud authentication.

| Provider | Auth | Guide |
|---|---|---|
| `openai` | `OPENAI_API_KEY` | [OpenAI](docs/how-to/review-with-openai.md) |
| `anthropic` | `ANTHROPIC_API_KEY` | [Claude](docs/how-to/review-with-anthropic.md) |
| `openrouter` | `OPENROUTER_API_KEY` | [OpenRouter](docs/how-to/review-with-openrouter.md) |
| `zai` | `ZAI_API_KEY` for GLM / Zhipu AI models (`glm-4.6`, `glm-4.7`, `glm-4.5-air`, `glm-5.x`). Optional `--api-base` for the China / coding-plan endpoint | [z.ai (GLM)](docs/how-to/review-with-zai.md) |
| `chatgpt` | A ChatGPT Plus or Pro subscription, signed in with `lgtmaybe login chatgpt`. Local reviews only, no API key | [ChatGPT subscription](docs/how-to/review-with-a-chatgpt-subscription.md) |
| `bedrock` | Ambient AWS creds via GitHub OIDC, no static key | [Bedrock](docs/how-to/review-with-bedrock-oidc.md) |
| `vertex` | Ambient GCP creds via Workload Identity Federation, no key | [Vertex](docs/how-to/review-with-vertex-wif.md) |
| `azure` | Resource endpoint, plus `AZURE_API_KEY` or keyless Entra (Azure AD) creds via GitHub OIDC | [Azure](docs/how-to/review-with-azure.md) |
| `ollama` | None: local only, zero cost | [Run locally](docs/how-to/run-locally.md) |
| `openai-compatible` | Any OpenAI `/v1` endpoint via `--api-base` (DeepSeek, llama.cpp, LM Studio, vLLM). Key optional: `--api-key` / `OPENAI_COMPATIBLE_API_KEY`, or none for local servers | [Run locally](docs/how-to/run-locally.md), [OpenAI-compatible](docs/how-to/use-a-custom-openai-compatible-endpoint.md) |

## Where It Posts

Choose your code host separately from your model. For CI, use a model the
runner can reach. The ChatGPT subscription works only on your own machine.

| Host | How it runs | Token | Guide |
|---|---|---|---|
| GitHub | GitHub Action (`MattJColes/lgtmaybe@v4`) <!-- x-release-please-major --> | `GITHUB_TOKEN` | [GitHub Action](docs/how-to/use-as-github-action.md) |
| GitLab | GitLab CI job (`lgtmaybe gitlab-ci`) | `GITLAB_TOKEN` | [Review on GitLab](docs/how-to/review-on-gitlab.md) |
| Gitea | Gitea Actions (same container) | `GITEA_TOKEN` | [Review on Gitea](docs/how-to/review-on-gitea.md) |
| Forgejo, Codeberg | Forgejo Actions (same container) | `GITEA_TOKEN` | [Review on Forgejo](docs/how-to/review-on-forgejo.md) |
| Azure DevOps | Azure Pipelines job (`lgtmaybe azure-pipelines`) | `SYSTEM_ACCESSTOKEN` or `AZURE_DEVOPS_TOKEN` | [Review on Azure DevOps](docs/how-to/review-on-azure-devops.md) |
| None | `lgtmaybe review` on your local diff | n/a | [Install the CLI](docs/how-to/install-the-cli.md) |

Each host uses the same review checks and
[reflection](docs/reference/glossary.md#reflection) step, where the model checks
its own findings. All five support inline comments and a summary.

| Feature | GitHub | GitLab | Gitea | Forgejo | Azure DevOps |
|---|---|---|---|---|---|
| Slash commands | Yes | Yes | Yes | Dedicated token | No |
| Resolve fixed findings | Yes | Yes | 1.26+ | No | Yes |
| Incremental review | Yes | Yes | Yes | Yes | No |
| Learn from negative feedback | Reactions | Award emoji | No | No | No |
| Built-in keyless cloud login | Yes | No | No | [16+ on public instances](docs/how-to/review-on-forgejo.md#keyless-bedrock-azure-and-vertex) | No |

## Documentation

Browse the rendered docs at <https://lgtmaybe.coles.codes/>, or read the
Markdown sources below. For LLM agents, a curated
[`llms.txt`](https://lgtmaybe.coles.codes/llms.txt) index and a whole-corpus
[`llms-full.txt`](https://lgtmaybe.coles.codes/llms-full.txt) are published at
the docs root.

**Tutorial:** learn by doing

- [Getting Started](docs/tutorial/getting-started.md): your first review with ollama

**How-to guides:** task recipes

- [Install the CLI](docs/how-to/install-the-cli.md)
- [Choose a review model](docs/how-to/choose-a-review-model.md)
- [Use as a GitHub Action](docs/how-to/use-as-github-action.md)
- [Post as lgtmaybe[bot]](docs/how-to/post-as-a-github-app.md)
- [Review on GitLab](docs/how-to/review-on-gitlab.md)
- [Review on Gitea](docs/how-to/review-on-gitea.md)
- [Review on Forgejo](docs/how-to/review-on-forgejo.md)
- [Review on Azure DevOps](docs/how-to/review-on-azure-devops.md)
- [Review with OpenAI](docs/how-to/review-with-openai.md)
- [Review with Claude (Anthropic)](docs/how-to/review-with-anthropic.md)
- [Review with OpenRouter](docs/how-to/review-with-openrouter.md)
- [Review with z.ai (GLM)](docs/how-to/review-with-zai.md)
- [Review with a ChatGPT subscription](docs/how-to/review-with-a-chatgpt-subscription.md)
- [Review with Bedrock OIDC](docs/how-to/review-with-bedrock-oidc.md)
- [Review with Vertex WIF](docs/how-to/review-with-vertex-wif.md)
- [Review with Azure OpenAI](docs/how-to/review-with-azure.md)
- [Run locally (ollama, llama.cpp, vLLM)](docs/how-to/run-locally.md)
- [Other OpenAI-compatible providers](docs/how-to/use-a-custom-openai-compatible-endpoint.md)
- [Configure .lgtmaybe.yml](docs/how-to/configure-lgtmaybe-yml.md)
- [Add a custom review lens](docs/how-to/add-a-custom-lens.md)
- [Scope instructions to a directory](docs/how-to/scope-review-instructions-to-a-directory.md)
- [Calibrate reviews to your project](docs/how-to/calibrate-reviews-to-your-project.md)
- [Generate a change overview](docs/how-to/generate-a-change-diagram.md)
- [Fix findings with an AI agent](docs/how-to/fix-findings-with-an-ai-agent.md)
- [Review before you commit (pre-commit hooks)](docs/how-to/review-before-you-commit.md)
- [Upload findings as SARIF](docs/how-to/upload-findings-as-sarif.md)
- [Review with your Claude Code or Codex session over MCP, without a separate API key](docs/how-to/use-from-a-coding-agent-over-mcp.md)
- [Reduce review cost](docs/how-to/reduce-review-cost.md)
- [Releasing (maintainers)](docs/how-to/releasing.md)

**Reference:** look things up

- [Configuration Reference](docs/reference/config.md): every config field and schema (generated)
- [Profile output](docs/reference/profile.md): what `--profile` prints

**Explanation:** understand the design

- [What gets reviewed](docs/explanation/what-gets-reviewed.md): scope, caps, and what the output looks like
- [Risk of change](docs/explanation/risk-of-change.md): how the low/medium/high/critical verdict is reached
- [Architecture](docs/explanation/architecture.md): ports and adapters, the review pipeline
- [Auth Model](docs/explanation/auth-model.md): why keyless cloud, how credential resolution works
- [Data and Privacy](docs/explanation/data-and-privacy.md): what is sent where, secret redaction, ollama local mode
- [Trust and Cost](docs/explanation/trust-and-cost.md): who reviews run for (everyone, trusted contributors, or admins) and what that costs

## Use as a GitHub Action

Use lgtmaybe from the
[GitHub Marketplace](https://github.com/marketplace/actions/lgtmaybe). It is a
GitHub Action, so its settings live in your workflow. In
`.github/workflows/lgtmaybe.yml`, set `provider`, `model`, and the matching
authentication input in the step's `with:` block. This complete example uses
OpenAI and runs reviews only for trusted contributors:

```yaml
name: lgtmaybe

on:
  pull_request_target:
  issue_comment:
    types: [created]

permissions:
  contents: read
  pull-requests: write

jobs:
  review:
    # Trusted authors only, and a comment starts a job only when it carries
    # one of lgtmaybe's slash commands (issue_comment fires on every comment).
    if: >-
      (github.event_name == 'pull_request_target' &&
       contains(fromJson('["OWNER", "MEMBER", "COLLABORATOR"]'), github.event.pull_request.author_association)) ||
      (github.event.issue.pull_request &&
       contains(fromJson('["OWNER", "MEMBER", "COLLABORATOR"]'), github.event.comment.author_association) &&
       (contains(github.event.comment.body, '/review') ||
        contains(github.event.comment.body, '/improve') ||
        contains(github.event.comment.body, '/ask') ||
        contains(github.event.comment.body, '/describe') ||
        contains(github.event.comment.body, '/diagram')))
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v7 # base repo only, for .lgtmaybe.yml
      - uses: MattJColes/lgtmaybe@v4 # x-release-please-major
        with:
          provider: openai
          model: gpt-5.5
          api_key: ${{ secrets.OPENAI_API_KEY }}
```

Using a different **model provider**? Copy-paste workflows for every cloud and
API-key provider live in [`examples/workflows/`](examples/workflows/). Cloud
providers (Bedrock, Vertex, Azure) are **keyless**: pass `aws_role_arn`,
`gcp_wif_provider`, or `azure_client_id` and the action does the OIDC/WIF
exchange for you (it needs `id-token: write`). See
[Use as a GitHub Action](docs/how-to/use-as-github-action.md). A local model
(ollama, llama.cpp, vLLM) runs on your own machine, so run it through the
[CLI](docs/how-to/run-locally.md) instead.

### Not on GitHub?

lgtmaybe runs the same review on GitLab, Gitea and Azure DevOps. Only the wiring
changes:

- **GitLab:** a CI job running `lgtmaybe gitlab-ci`, gated on merge request
  pipelines. See [Review on GitLab](docs/how-to/review-on-gitlab.md) and
  [`examples/gitlab/`](examples/gitlab/).
- **Gitea:** Gitea Actions runs the same container as GitHub, because it
  reimplements the same runtime. See
  [Review on Gitea](docs/how-to/review-on-gitea.md) and
  [`examples/gitea/`](examples/gitea/).
- **Forgejo and Codeberg:** Forgejo is a Gitea fork with the same API, so
  Forgejo Actions runs the same container through the Gitea adapter. See
  [Review on Forgejo](docs/how-to/review-on-forgejo.md) and
  [`examples/forgejo/`](examples/forgejo/).
- **Azure DevOps:** an Azure Pipelines job running `lgtmaybe azure-pipelines`,
  added as a build validation branch policy. See
  [Review on Azure DevOps](docs/how-to/review-on-azure-devops.md) and
  [`examples/azure-devops/`](examples/azure-devops/).

Keyless cloud auth is a GitHub Actions feature, so on the other hosts use an
API-key provider, or `ollama` against a runner-local model for zero cost.

By default, reviews post as `github-actions[bot]`. To post as
`lgtmaybe[bot]`, install the public
[lgtmaybe App](https://github.com/apps/lgtmaybe/installations/new), grant the
workflow `id-token: write`, and add `github_identity: lgtmaybe` beside the
provider settings. You never receive or manage the App's private key. lgtmaybe
still runs as the Action in your workflow; the App changes only the GitHub
author identity. See [Post as lgtmaybe[bot]](docs/how-to/post-as-a-github-app.md).

> **🔧 Choose who can trigger reviews.** Reviews can run for everyone, trusted
> contributors, or only admins. The example workflows default to trusted
> contributors (`OWNER`, `MEMBER`, `COLLABORATOR`). A one-line change opens it
> up or tightens it. With ollama this is free; on a hosted provider it also
> keeps token spend predictable. See
> [Who can trigger a review](docs/how-to/use-as-github-action.md#who-can-trigger-a-review)
> and [Trust and Cost](docs/explanation/trust-and-cost.md).

## Distribution

- **CLI (PyPI):** `pip install lgtmaybe`
- **CLI (Homebrew):** `brew tap MattJColes/tap && brew trust MattJColes/tap && brew install lgtmaybe`
  ([details](docs/how-to/install-the-cli.md); the `brew trust` step is required for third-party taps)
- **CLI (WinGet, Windows x64):** `winget install --id MattJColes.lgtmaybe --exact`
  ([details](docs/how-to/install-the-cli.md#install-on-windows-winget))
- **GitHub Action:** `uses: MattJColes/lgtmaybe@v4` <!-- x-release-please-major -->
- **Sister project:** [feature-complete](https://feature-complete.coles.codes/)
  has no release yet. It will ship as release binaries, a container image, a
  Homebrew formula in the same `MattJColes/tap`, a GitHub Action and a GitLab CI
  template.

## Sister Project: feature-complete

lgtmaybe reads the diff.
[feature-complete](https://feature-complete.coles.codes/) runs it. It restates
what a pull request claims as numbered Given, When, Then criteria, boots the
change in a sandbox with no secrets, and checks each criterion through a real
browser, HTTP and a shell. Its verdict links every criterion to its proof: a
video, a photo, a trace or a log.

The two are built to sit on the same pull request. lgtmaybe runs on every pull
request because it never runs the code. feature-complete costs more per run,
so it runs on a trigger. Each tool edits only its own comments, and both use
the same finding shape and severity scale. feature-complete is in development:
its design is settled and its code is being written now. See
[Relation to lgtmaybe](https://feature-complete.coles.codes/explanation/relation-to-lgtmaybe/)
and
[Run alongside lgtmaybe](https://feature-complete.coles.codes/how-to/run-alongside-lgtmaybe/).

## Contributing

Test-first, green CI, scope is the gate. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Licence

MIT. See `LICENSE`.
