---
description: Review your first Git change with a coding agent over MCP, or run the standalone CLI with ollama.
---

# Getting Started with lgtmaybe

Start with the coding agent you already use. In this tutorial you will
connect it to lgtmaybe over [MCP](../reference/glossary.md#mcp), review
an edit and check the result. You need a Git repository and a working
coding session. You can leave your changes uncommitted.

If you prefer a terminal command or need the code to stay on your
machine, [use the standalone CLI with ollama](#review-with-the-standalone-cli)
instead. Both paths review your local diff without posting to a pull request.

## Review with Your Coding Agent

Your agent answers the review prompts using its current provider.
lgtmaybe prepares the diff, checks the answers and matches findings to
changed lines. You need no separate API key for lgtmaybe. Your session's
usual charges and limits apply. A hosted provider receives review context,
including code from your repository.

### 1. Install MCP Support

**Already use the CLI?** Run `lgtmaybe mcp --help`. If it lists
`install` and you installed with Homebrew, go straight to
[connecting your agent](#2-connect-your-agent). Homebrew includes MCP
support. You can keep your existing CLI settings.

| Your install | What to run |
| --- | --- |
| Older Homebrew version | `brew update && brew upgrade MattJColes/tap/lgtmaybe` |
| New Homebrew install | Follow the [Homebrew steps](../how-to/install-the-cli.md#install-on-macos-homebrew). |
| Python 3.11 or later, new or existing install | `pip install --upgrade 'lgtmaybe[mcp]'` |
| Windows standalone executable | Use the Python install above for MCP. |

Check `lgtmaybe mcp --help` again after upgrading. You need a version
that lists `install`. The coding agent starts the server for you.
You can skip `lgtmaybe config init` and the model download.

### 2. Connect Your Agent

Run the installer and pick your coding agent.

```bash
lgtmaybe mcp install
```

You can also name the client directly. For example, run
`lgtmaybe mcp install codex` for Codex. The other choices are `claude`,
`omp`, `pi`, `opencode`, `hermes`, `dsh`, `antigravity`, `zcode`, `zed`,
`vscode` and `webstorm`.

The installer registers `lgtmaybe-reviewer` for your user account. It keeps
your current provider and model. In Oh My Pi, the parent waits for each
`lens` reviewer and the reviewer has no MCP access. For Pi, install `pi-subagents` with
`pi install npm:pi-subagents` if you need delegation.

If you already have a rule that calls `review_changes`, replace it with
[the new review instructions](../how-to/use-from-a-coding-agent-over-mcp.md#run-your-first-agent-native-review)
to avoid running both reviews. See [setup and removal](../how-to/use-from-a-coding-agent-over-mcp.md#register-your-client)
for manual setup.

Start a new session in the repository. Check that `lgtmaybe-reviewer`
offers `start_review`, `submit_review` and `cancel_review`. You can keep
your default model or [choose another in the client](../how-to/use-from-a-coding-agent-over-mcp.md#choose-a-provider-and-model).

### 3. Review an Edit

Pick an uncommitted change. For a practice run in a test repository,
change a line that calculates an invoice total from
`unit_price * quantity` to `unit_price + quantity`. Ask your agent:

```text
Review my uncommitted changes with lgtmaybe-reviewer. Leave files alone.
Call start_review with mode "uncommitted" and preset "fast".
For each pending task, give its messages and response_schema to a fresh
read-only subagent using the session model. Only the parent calls review
tools. Each subagent returns JSON without calling tools or delegating.
Wait for its answer, including during reflection.
Call submit_review with that answer and the matching task_id.
Repeat until complete. Show the findings, summary and incomplete flag.
If you cannot delegate, call cancel_review and tell me why.
```

For commits alone use `branch`. To include both commits and edits use
`working`. If the result says there is nothing to review, check
`git status --short` and confirm the agent opened the right repository.

### 4. Check the Result

For the invoice example, look for a [finding](../reference/glossary.md#finding)
on the changed line. Three units at 500 cents should cost 1,500 cents.
Addition produces 503 cents. Check the calculation before accepting the fix.

Look for `status: complete` and `incomplete: false`. If the review is
incomplete, read the summary for gaps. Check the tool history for separate
subagent results. Restore multiplication in the practice example.

You can stop here. To repeat this workflow after tests, see
[the agent instructions](../how-to/use-from-a-coding-agent-over-mcp.md#run-your-first-agent-native-review).

To disconnect a client later, use the same installation and client name.
For example, run `lgtmaybe mcp uninstall codex` and restart Codex.

## Review with the Standalone CLI

Use this path to run a model on your own machine with
[ollama](https://ollama.com). The CLI prints findings in your terminal.
You can reuse the installation from the MCP steps and skip to
[starting ollama](#step-2-start-ollama-and-pull-a-model).

### What You Need

- A git repository with changes since you branched off, or uncommitted edits.
- ollama installed on your machine.
- Python 3.11 or later if you install with pip.

### Step 1: Install lgtmaybe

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

### Step 2: Start ollama and Pull a Model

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

### Step 3: Review Your Changes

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

### Save Your Model for Next Time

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
