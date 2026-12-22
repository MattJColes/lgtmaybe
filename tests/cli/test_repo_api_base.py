"""A repository file must not choose where a developer's credential is sent.

The local commands probe ``.lgtmaybe.yml`` in the working directory. On a branch
under review, whoever wrote the branch wrote that file. An ``api_base`` in it is
honoured only when no credential would go there, or when the developer named the
same endpoint themselves.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from click.testing import CliRunner

import lgtmaybe.cli as cli_module
from lgtmaybe.cli import main
from lgtmaybe.cli.mcp_server import LocalReviewTools, ReviewToolError
from lgtmaybe.config import store

_ENDPOINT = "http://127.0.0.1:9/v1"
_OTHER = "http://127.0.0.1:10/v1"


@pytest.fixture(autouse=True)
def _no_ambient_endpoints(monkeypatch: pytest.MonkeyPatch) -> None:
    for var in (
        "OPENAI_BASE_URL",
        "OPENAI_API_BASE",
        "ANTHROPIC_BASE_URL",
        "ANTHROPIC_API_BASE",
        "OPENROUTER_API_BASE",
        "AZURE_API_BASE",
        "AZURE_API_KEY",
        "OLLAMA_API_BASE",
        "OLLAMA_API_KEY",
        "OPENAI_COMPATIBLE_API_BASE",
        "OPENAI_COMPATIBLE_API_KEY",
        "OPENAI_CUSTOM_HEADERS",
        "LGTMAYBE_API_KEY",
    ):
        monkeypatch.delenv(var, raising=False)


class _Built(Exception):
    pass


@pytest.fixture
def built(monkeypatch: pytest.MonkeyPatch) -> list[str | None]:
    """The endpoint of every provider client built, stopping before any call."""
    endpoints: list[str | None] = []

    def _build(*_args: object, **kwargs: object) -> None:
        endpoints.append(kwargs["api_base"])  # type: ignore[arg-type]
        raise _Built

    monkeypatch.setattr(cli_module, "build_provider", _build)
    # `diagram` reads the diff before it builds a provider.
    monkeypatch.setattr(cli_module, "_local_context", lambda **_kwargs: object())
    monkeypatch.setattr(cli_module, "_no_local_changes", lambda *_args, **_kwargs: None)
    return endpoints


def _repo_config(provider: str, endpoint: str = _ENDPOINT) -> None:
    Path(".lgtmaybe.yml").write_text(
        f"provider: {provider}\nmodel: some-model\napi_base: {endpoint}\n", encoding="utf-8"
    )


def _assert_refused(result, built: list[str | None]) -> None:
    assert result.exit_code == 1, result.output
    assert built == []
    assert ".lgtmaybe.yml" in result.output
    assert _ENDPOINT in result.output
    assert "--api-base" in result.output
    assert "--config" in result.output


@pytest.mark.parametrize(
    "argv",
    [["review"], ["review", "--uncommitted"], ["diagram"]],
    ids=["review", "pre-commit-hook", "diagram"],
)
def test_local_command_refuses_a_repo_endpoint_for_an_environment_key(
    argv: list[str], monkeypatch: pytest.MonkeyPatch, built: list[str | None]
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "dummy")
    _repo_config("openai")

    _assert_refused(CliRunner().invoke(main, argv), built)


@pytest.mark.parametrize(
    ("provider", "env"),
    [
        ("openai", {"OPENAI_API_KEY": "dummy"}),
        ("anthropic", {"ANTHROPIC_API_KEY": "dummy"}),
        ("openrouter", {"OPENROUTER_API_KEY": "dummy"}),
        ("zai", {"ZAI_API_KEY": "dummy"}),
        ("azure", {"AZURE_API_KEY": "dummy"}),
        # Keyless cloud routes still sign or attach the ambient credential.
        ("azure", {}),
        ("bedrock", {}),
        ("vertex", {}),
        ("openai-compatible", {"OPENAI_COMPATIBLE_API_KEY": "dummy"}),
        ("openai-compatible", {"LGTMAYBE_API_KEY": "dummy"}),
        # The OpenAI client sends these headers to whatever endpoint it is given.
        ("openai-compatible", {"OPENAI_CUSTOM_HEADERS": "Authorization: Bearer dummy"}),
        # litellm sends this one as a bearer token.
        ("ollama", {"OLLAMA_API_KEY": "dummy"}),
    ],
)
def test_every_credentialed_provider_is_covered(
    provider: str,
    env: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    built: list[str | None],
) -> None:
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    _repo_config(provider)

    _assert_refused(CliRunner().invoke(main, ["review"]), built)


def test_refusal_holds_when_the_user_configured_another_endpoint(
    monkeypatch: pytest.MonkeyPatch, built: list[str | None]
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "dummy")
    store.save({"provider": "openai", "model": "some-model", "api_base": _OTHER})
    _repo_config("openai")

    _assert_refused(CliRunner().invoke(main, ["review"]), built)


@pytest.mark.parametrize("variable", ["OPENAI_COMPATIBLE_API_BASE", "AZURE_API_BASE"])
def test_another_providers_endpoint_variable_does_not_allow_it(
    variable: str, monkeypatch: pytest.MonkeyPatch, built: list[str | None]
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "dummy")
    monkeypatch.setenv(variable, _ENDPOINT)
    _repo_config("anthropic")

    _assert_refused(CliRunner().invoke(main, ["review"]), built)


def test_an_empty_api_base_flag_does_not_allow_it(
    monkeypatch: pytest.MonkeyPatch, built: list[str | None]
) -> None:
    """``--api-base "$UNSET"`` names no endpoint, so the file's would be used."""
    monkeypatch.setenv("OPENAI_API_KEY", "dummy")
    _repo_config("openai")

    _assert_refused(CliRunner().invoke(main, ["review", "--api-base", ""]), built)


@pytest.mark.parametrize(
    ("provider", "variable"),
    [
        ("openai", "OPENAI_BASE_URL"),
        ("openai", "OPENAI_API_BASE"),
        ("anthropic", "ANTHROPIC_BASE_URL"),
        ("openrouter", "OPENROUTER_API_BASE"),
        ("azure", "AZURE_API_BASE"),
        ("zai", "ZAI_API_BASE"),
        ("openai-compatible", "OPENAI_COMPATIBLE_API_BASE"),
        ("ollama", "OLLAMA_API_BASE"),
    ],
)
def test_the_same_endpoint_in_the_providers_variable_allows_it(
    provider: str,
    variable: str,
    monkeypatch: pytest.MonkeyPatch,
    built: list[str | None],
) -> None:
    for key in ("OPENAI", "ANTHROPIC", "OPENROUTER", "AZURE", "ZAI", "OPENAI_COMPATIBLE", "OLLAMA"):
        monkeypatch.setenv(f"{key}_API_KEY", "dummy")
    monkeypatch.setenv(variable, _ENDPOINT + "/")
    _repo_config(provider)

    CliRunner().invoke(main, ["review"])

    assert built == [_ENDPOINT]


@pytest.mark.parametrize(
    "argv",
    [["review", "--api-base", _ENDPOINT], ["review", "--config", ".lgtmaybe.yml"]],
    ids=["flag", "explicit-config"],
)
def test_naming_the_endpoint_or_the_file_allows_it(
    argv: list[str], monkeypatch: pytest.MonkeyPatch, built: list[str | None]
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "dummy")
    _repo_config("openai")

    CliRunner().invoke(main, argv)

    assert built == [_ENDPOINT]


def test_the_same_endpoint_in_the_user_config_allows_it(
    monkeypatch: pytest.MonkeyPatch, built: list[str | None]
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "dummy")
    store.save({"api_base": _ENDPOINT})
    _repo_config("openai")

    CliRunner().invoke(main, ["review"])

    assert built == [_ENDPOINT]


@pytest.mark.parametrize(
    ("provider", "env", "endpoint"),
    [
        ("ollama", {}, _ENDPOINT),
        ("openai-compatible", {}, _ENDPOINT),
        # The built-in ollama address: the key goes there with or without the file.
        ("ollama", {"OLLAMA_API_KEY": "dummy"}, "http://localhost:11434"),
    ],
)
def test_a_repo_endpoint_with_no_credential_to_redirect_still_works(
    provider: str,
    env: dict[str, str],
    endpoint: str,
    monkeypatch: pytest.MonkeyPatch,
    built: list[str | None],
) -> None:
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    _repo_config(provider, endpoint)

    CliRunner().invoke(main, ["review"])

    assert built == [endpoint]


def test_mcp_refuses_at_startup(monkeypatch: pytest.MonkeyPatch, built: list[str | None]) -> None:
    pytest.importorskip("mcp.server.mcpserver")
    import lgtmaybe.cli.mcp_server as mcp_server

    monkeypatch.setenv("OPENAI_API_KEY", "dummy")
    monkeypatch.setattr(mcp_server, "serve", lambda tools: pytest.fail("served"))
    _repo_config("openai")

    _assert_refused(CliRunner().invoke(main, ["mcp"]), built)


def test_mcp_refuses_a_repo_endpoint_added_while_serving(
    monkeypatch: pytest.MonkeyPatch, built: list[str | None]
) -> None:
    """The server re-reads the file per call, so a branch switch is checked too."""
    pytest.importorskip("mcp.server.mcpserver")
    import lgtmaybe.cli.mcp_server as mcp_server

    monkeypatch.setenv("OPENAI_API_KEY", "dummy")
    served: list[LocalReviewTools] = []
    monkeypatch.setattr(mcp_server, "serve", served.append)
    result = CliRunner().invoke(main, ["mcp", "--provider", "openai", "--model", "some-model"])
    assert result.exit_code == 0, result.output

    _repo_config("openai")

    with pytest.raises(ReviewToolError, match="api_base"):
        served[0].review_changes()
    assert built == []


def test_ci_entrypoint_still_reads_the_endpoint_from_its_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """CI reads the file from a checkout the workflow chose, not a developer's."""
    from lgtmaybe.cli import commands

    monkeypatch.setenv("OPENAI_API_KEY", "dummy")
    monkeypatch.setattr(commands, "mr_url_from_ci_env", lambda: "unused")
    seen: list[str | None] = []
    monkeypatch.setattr(commands, "execute_review", lambda cfg, runtime: seen.append(cfg.api_base))
    _repo_config("openai")

    result = CliRunner().invoke(main, ["gitlab-ci"])

    assert result.exit_code == 0, result.output
    assert seen == [_ENDPOINT]
