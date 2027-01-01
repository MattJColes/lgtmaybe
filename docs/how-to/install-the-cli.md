---
description: Install the lgtmaybe CLI with pip (any OS), Homebrew (macOS/Linuxbrew), or winget (Windows), and add cloud extras for keyless Bedrock/Vertex/Azure.
---

# Install the CLI

For a coding agent, start with [the MCP tutorial](../tutorial/getting-started.md).
Use `pip install 'lgtmaybe[mcp]'` or Homebrew. You choose the model in
your agent and can skip provider setup below.

For the standalone CLI, choose one install method. If you need keyless access to Bedrock, Vertex or
Azure, start with the [pip extras](#cloud-providers-need-extras).

| Your system | Install method |
| --- | --- |
| Any system with Python 3.11 or later | [pip](#install-pip) |
| 64-bit Windows (x86_64) | [WinGet](#install-on-windows-winget) |
| macOS or Linux with Homebrew | [Homebrew](#install-on-macos-homebrew) |

After installation, [check the CLI](#check-the-install) and
[configure a provider](#configure-a-provider).

## Install (pip)

Run this command in your Python environment.

```bash
pip install lgtmaybe
```

Upgrade later with `pip install --upgrade lgtmaybe`.

## Install on Windows (WinGet)

The WinGet package is a portable executable for Windows x86_64 (64-bit).
Install it by its exact package identifier:

```powershell
winget install --id MattJColes.lgtmaybe --exact
```

To upgrade, run this command.

```powershell
winget upgrade --id MattJColes.lgtmaybe --exact
```

To remove the CLI, run this command.

```powershell
winget uninstall --id MattJColes.lgtmaybe --exact
```

If WinGet cannot find a newly published version, refresh its package sources
and retry:

```powershell
winget source update
```

The executable bundles ast-grep for cross-file symbol resolution. It does not
bundle the optional cloud SDKs for keyless Bedrock, Vertex, or Azure, so use
pip with the matching extra for those providers (see
[below](#cloud-providers-need-extras)). `pip install lgtmaybe` also works on
Windows.

## Install on macOS (Homebrew)

On macOS (and Linuxbrew) you can install from the project's
[Homebrew tap](https://github.com/MattJColes/homebrew-tap) instead of `pip`:

```bash
brew tap MattJColes/tap
brew trust MattJColes/tap
brew install lgtmaybe
```

If you see `Refusing to load formula … from untrusted tap`, run the
`brew trust` command above. Homebrew requires this even if you use the full
name, `brew install MattJColes/tap/lgtmaybe`. To trust only this formula,
use `brew trust --formula MattJColes/tap/lgtmaybe` in place of the tap-wide
trust command.

Upgrade later with `brew upgrade lgtmaybe`.

If you tapped the earlier `MattJColes/lgtmaybe` name, switch over once with
`brew untap MattJColes/lgtmaybe && brew tap MattJColes/tap`, then
`brew trust MattJColes/tap`. Upgrades keep working on the old tap because GitHub
redirects the renamed repo, so switching is optional tidying.

Homebrew installs prebuilt PyPI wheels in a separate Python environment.
It also installs `ast-grep` so lgtmaybe can find definitions in other files.

## Check the Install

```bash
lgtmaybe --version
lgtmaybe --help
```

You should see `lgtmaybe <version>` followed by the command list. An
uninstalled source checkout can show `lgtmaybe unknown`.

Use `lgtmaybe review --help` for everyday options and
`lgtmaybe review --help-all` for advanced settings.

## Cloud Providers Need Extras

The base pip install, Homebrew formula, and Windows executable cover every
API-key and local provider:

| Providers | Covered by base install? |
|---|---|
| `openai`, `anthropic`, `openrouter`, `zai`: set the provider's API key in your environment | ✅ Yes |
| `chatgpt`: run `lgtmaybe login chatgpt` once to sign in with a ChatGPT subscription | ✅ Yes |
| `ollama`, `openai-compatible`: point `--api-base` at the server (local, or a hosted OpenAI-compatible API) | ✅ Yes |
| `bedrock`, `vertex`, `azure`: keyless cloud (OIDC/WIF) | ❌ Needs an extra |

The keyless cloud providers need cloud SDKs that the Homebrew formula and
Windows executable do not bundle. Install the CLI from PyPI with the matching
extra:

```bash
pip install 'lgtmaybe[bedrock]'   # or [vertex] / [azure]
```

Or run them through the [GitHub Action](use-as-github-action.md), whose image
bundles all three SDKs and handles the OIDC/WIF exchange for you.

## Optional Tools

For local static analysis, run `pip install 'lgtmaybe[static-analysis]'`.
This installs ruff, bandit, mypy, semgrep and zizmor. Install gitleaks,
osv-scanner, oasdiff and buf separately if you need them. lgtmaybe skips
missing tools. The Action image includes them all.

The Homebrew formula includes the MCP SDK for `lgtmaybe mcp`. For a Python
install, use `pip install 'lgtmaybe[mcp]'`. The standalone Windows executable
does not include the SDK. See
[Use from a coding agent over MCP](use-from-a-coding-agent-over-mcp.md).

## Configure a Provider

[Choose a review model](choose-a-review-model.md), then run the setup
command to save your defaults.

```bash
lgtmaybe config init
```

1. Choose a provider. lgtmaybe suggests the first one it detects from API
   keys, cloud credentials or a running ollama. Answer `n` to pick another.
2. Confirm the suggested model or enter its name. For Azure, enter your
   deployment name.
3. Look for `OK: the model answered.` lgtmaybe sends one short request before
   it saves your settings. To skip this check offline, run
   `lgtmaybe config init --no-verify`.

lgtmaybe saves the provider, model and any custom endpoint in
`~/.config/lgtmaybe/config.yml`. API keys stay in your environment.

You can skip setup if you supply the provider and model in
[.lgtmaybe.yml](configure-lgtmaybe-yml.md) or pass `--provider` and `--model`
to `lgtmaybe review`.

## Check Your Setup

When a review fails for a reason you cannot see, run:

```bash
lgtmaybe doctor
```

It prints the provider, model and endpoint in use, and which layer (built-in
default, user config, repo config) set each one. It then checks your
credentials, whether the endpoint answers, and whether ollama has the model
pulled. Each problem names the fix, such as `ollama pull <model>`.

The endpoint probe is the only request lgtmaybe makes itself. Checking
credentials is the provider resolver's own work, and it can contact the
provider's auth service: a keyless Azure token, a ChatGPT refresh, or the
ambient Google Cloud probe. Doctor makes no model call.

## Next Steps

- Run your first local review: [Getting started](../tutorial/getting-started.md).
- Diagram what a change touches: [Generate a change overview](generate-a-change-diagram.md).
- Post reviews on real pull requests: [Use as a GitHub Action](use-as-github-action.md).
