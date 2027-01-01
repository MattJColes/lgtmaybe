"""Register the MCP server command and select how its reviews get answers."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import click

from lgtmaybe.cli import RuntimeOptions, main
from lgtmaybe.cli.commands import (
    _load_cfg,
    _load_local_cfg,
    _runtime,
    model_call_options,
    model_options,
)
from lgtmaybe.config import store
from lgtmaybe.core.models import ReviewConfig


@main.group("mcp", invoke_without_command=True)
@click.option(
    "--agent-native",
    is_flag=True,
    help="Let the coding agent answer review prompts in its session without an API key.",
)
@model_options
@model_call_options
@click.option(
    "--directory",
    "-C",
    default=None,
    type=click.Path(exists=True, file_okay=False, path_type=Path),
    help="Repository to review, as if the server started there (like `git -C`) "
    "[default: the directory the server starts in]",
)
def mcp_command(
    agent_native: bool,
    provider: str | None,
    model: str | None,
    fallback_model: str | None,
    api_key: str | None,
    api_base: str | None,
    config_path: str | None,
    timeout: int | None,
    num_ctx: int | None,
    directory: Path | None,
) -> None:
    """Serve local reviews to a coding agent over MCP (stdio).

    With --agent-native, call start_review and submit_review until complete.
    Otherwise call review_changes (findings as JSON) or review_instructions
    (fixes to apply) instead of running `lgtmaybe review` itself. The flags here
    apply to every call; config and credentials load as they do for `review`.
    Needs the MCP SDK: pip install 'lgtmaybe[mcp]'.
    """
    ctx = click.get_current_context()
    if ctx.invoked_subcommand is not None:
        return

    from lgtmaybe.cli import mcp_server

    mcp_server.require_sdk()
    if directory is not None:
        os.chdir(directory)

    if agent_native and any(
        ctx.get_parameter_source(name) == click.core.ParameterSource.COMMANDLINE
        for name in (
            "provider",
            "model",
            "fallback_model",
            "api_key",
            "api_base",
            "timeout",
            "num_ctx",
        )
    ):
        raise click.UsageError("--agent-native cannot be combined with provider or model options.")

    def load_config(**overrides: Any) -> ReviewConfig:
        if agent_native:
            # ReviewConfig requires a provider label. No adapter or credentials are built.
            cfg = _load_cfg(
                config_path,
                user_config_path=store.user_config_path(),
                provider="openai-compatible",
                model="agent-native",
                structured_output=True,
                **overrides,
            )
            # Leave room for the response schema within the client's tool output limit.
            budget = min(cfg.batching.max_input_tokens, 6000)
            template = (
                cfg.summary_template or "Findings: {count} · {model} · {risk} · lgtmaybe {version}"
            )
            return cfg.model_copy(
                update={
                    "limits": cfg.limits.model_copy(update={"max_concurrency": 1}),
                    "batching": cfg.batching.model_copy(update={"max_input_tokens": budget}),
                    "summary_template": template.replace("{provider}", "agent-native"),
                    "fallback_model": None,
                    "reflect_model": None,
                }
            )
        return _load_local_cfg(
            config_path,
            api_key=api_key,
            api_base=api_base,
            provider=provider,
            model=model,
            timeout=timeout,
            num_ctx=num_ctx,
            **overrides,
        )

    # Fail at startup on a broken config, where the client shows the error,
    # rather than on every tool call.
    load_config()
    runtime = RuntimeOptions() if agent_native else _runtime(api_key, api_base, fallback_model)
    mcp_server.serve(mcp_server.LocalReviewTools(load_config, runtime, agent_native=agent_native))


_CLIENT = click.Choice(
    [
        "claude",
        "codex",
        "omp",
        "pi",
        "opencode",
        "hermes",
        "dsh",
        "antigravity",
        "zcode",
        "zed",
        "vscode",
        "webstorm",
    ]
)


@mcp_command.command()
@click.argument("client", type=_CLIENT, required=False)
def install(client: str | None) -> None:
    """Register agent-native reviews for your user account."""
    from lgtmaybe.cli import mcp_server
    from lgtmaybe.cli.mcp_install import configure

    mcp_server.require_sdk()
    configure(client or click.prompt("Coding agent", type=_CLIENT), remove=False)


@mcp_command.command()
@click.argument("client", type=_CLIENT)
def uninstall(client: str) -> None:
    """Remove the agent-native registration from this client."""
    from lgtmaybe.cli.mcp_install import configure

    configure(client, remove=True)
