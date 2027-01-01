---
description: Run your first lgtmaybe review locally with ollama, with no API keys, no GitHub token, and no pull request.
---

# Getting Started with lgtmaybe

Already use a coding agent? Start with [agent-native review](../how-to/use-from-a-coding-agent-over-mcp.md)
to use your current provider. Follow this tutorial for a standalone CLI review.

Run your first review in a git repository on your machine. The model runs
locally with [ollama](https://ollama.com), so you need no API key, GitHub
token or pull request.

## What You Need

- A git repository with changes since you branched off, or uncommitted edits.
- ollama installed on your machine.
- Python 3.11 or later if you install with pip.

## Step 1: Install lgtmaybe

```bash
pip install lgtmaybe
```

On macOS you can install from the Homebrew tap instead:

```bash
brew tap MattJColes/tap
brew trust MattJColes/tap   # current Homebrew requires trusting third-party taps
brew install lgtmaybe
```

For Windows or help with `brew trust`, see
[Install the CLI](../how-to/install-the-cli.md).

Check that you can see the command list.

```bash
lgtmaybe --help
```

## Step 2: Start ollama and Pull a Model

```bash
ollama list
```

If you see a list, even an empty one, the server is running. If the command
cannot connect, run `ollama serve` in a separate terminal and leave it open.

Back in your first terminal, download a model. The example uses a model that
needs about 32 GB of memory. For a smaller machine, see
[Which model, and will it fit?](../how-to/run-locally.md#which-model-and-will-it-fit)
and use your chosen model name in both commands below.

```bash
ollama pull qwen3.6:27b
```

<span id="step-4-review-your-changes"></span>

## Step 3: Review Your Changes

In your repository, run this command to review the commits on your branch.

```bash
lgtmaybe review --provider ollama --model qwen3.6:27b
```

If you see `nothing to review`, check which changes you wanted to include.
For each case below, add the matching option to the command above.

| What you want to review | Option |
| --- | --- |
| Only uncommitted edits, including new files that git does not ignore | `--uncommitted` |
| Your branch commits and uncommitted edits together | `--working` |
| Your branch commits compared with a specific branch, such as `main` | `--base main` |

<span id="what-happened-under-the-hood"></span>

By default, lgtmaybe looks for `origin/HEAD`, then `origin/main` or
`origin/master`, then a local `main` or `master`. It sends the changes and
surrounding lines to ollama.

### Read the Result

A [finding](../reference/glossary.md#finding) describes one potential problem.
For example, this review found a missing check on line 14 of `src/app.py`.

```console
src/app.py:14  [MEDIUM] Missing None check before use (confidence 8/10)
  find_user() returns None for an unknown id, so user.email raises AttributeError.

1 finding · risk low (no risk signals) · provider ollama · model qwen3.6:27b · lgtmaybe 2.11.1
```

Check the line in your editor. Here, a caller tries to read `user.email`
even when the lookup returns `None`. The [severity](../reference/glossary.md#severity)
tells you how serious the problem is. The confidence score tells you how
sure the reviewer is.

The summary counts findings, rates the
[risk of the change](../reference/glossary.md#risk-of-change) and names the
provider, model and lgtmaybe version. A completed review with no findings
can show the summary alone.

<span id="step-3-point-lgtmaybe-at-ollama"></span>

## Save Your Model for Next Time

To run `lgtmaybe review` without the provider and model flags, save your
defaults.

```bash
lgtmaybe config init
```

Accept `ollama` if prompted. If you see a different provider, answer `n`
and choose `ollama` from the list. Select the model you just used.

```console
Found ollama running at http://localhost:11434 (1 model pulled) - use ollama? [Y/n]:
Pulled models: qwen3.6:27b
Model [qwen3.6:27b]:
Checking ollama / qwen3.6:27b with one short request...
OK: the model answered.
Wrote /home/you/.config/lgtmaybe/config.yml
Next: lgtmaybe review
```

lgtmaybe checks that the model answers before saving your settings.
API keys stay in your environment. To use a server on another machine, see
[Use a remote server](../how-to/run-locally.md#use-a-remote-server).

<span id="step-5-change-the-output-format"></span>

## Next Steps

| To do this | Use |
| --- | --- |
| List common or advanced options | `lgtmaybe review --help` or `lgtmaybe review --help-all` |
| Send a JSON array to another tool | `lgtmaybe review --json` (short for `--format json`) |
| [Fix findings with an AI agent](../how-to/fix-findings-with-an-ai-agent.md) | `lgtmaybe review --format agent` |
| [Upload findings to code scanning](../how-to/upload-findings-as-sarif.md) | `lgtmaybe review --format sarif` |

<span id="step-6-see-the-whole-change"></span>

Run `lgtmaybe diagram` with the same branch or working tree options to
[see a description, risks and diagrams](../how-to/generate-a-change-diagram.md).

To change which files or issues appear, [configure .lgtmaybe.yml](../how-to/configure-lgtmaybe-yml.md).
For a closer look at the checks, read [What gets reviewed](../explanation/what-gets-reviewed.md).

<span id="step-7-post-reviews-on-real-pull-requests"></span>

### Post Reviews on Pull Requests

Choose your code host to set up inline comments and a summary.

- **GitHub:** add the Action to your repo.
  See [Use as a GitHub Action](../how-to/use-as-github-action.md).
- **GitLab:** add a CI job.
  See [Review on GitLab](../how-to/review-on-gitlab.md).
- **Gitea:** add a Gitea Actions workflow.
  See [Review on Gitea](../how-to/review-on-gitea.md).
- **Forgejo or Codeberg:** add a Forgejo Actions workflow.
  See [Review on Forgejo](../how-to/review-on-forgejo.md).
- **Azure DevOps:** add an Azure Pipelines build validation policy.
  See [Review on Azure DevOps](../how-to/review-on-azure-devops.md).
