"""Install the agent-native server without disturbing the client's other settings."""

import json
import shutil
import subprocess
import sys

import pytest
from click.testing import CliRunner

from lgtmaybe.cli import main


@pytest.fixture
def home(tmp_path, monkeypatch):
    pytest.importorskip("mcp.server.mcpserver")
    for key in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(key, str(tmp_path))
    for key in (
        "XDG_CONFIG_HOME",
        "PI_CODING_AGENT_DIR",
        "PI_CONFIG_DIR",
        "PI_PROFILE",
        "OMP_PROFILE",
        "OPENCODE_CONFIG",
        "OPENCODE_CONFIG_DIR",
        "CLAUDE_CONFIG_DIR",
        "CODEX_HOME",
        "HERMES_HOME",
        "DSH_HOME",
        "COPILOT_HOME",
        "FLATPAK_XDG_CONFIG_HOME",
        "APPDATA",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(sys, "argv", [str(tmp_path / "bin" / "lgtmaybe")])
    return tmp_path


@pytest.mark.parametrize(
    ("client", "location", "key"),
    [
        ("pi", ".pi/agent/mcp.json", "mcpServers"),
        ("antigravity", ".gemini/config/mcp_config.json", "mcpServers"),
        ("omp", ".omp/agent/mcp.json", "mcpServers"),
        ("opencode", ".config/opencode/opencode.json", "mcp"),
    ],
)
def test_install_repeat_and_remove(home, client, location, key):
    file = home / location
    file.parent.mkdir(parents=True)
    before = {"model": "keep", key: {"other": {"command": "keep"}}}
    file.write_text(json.dumps(before), encoding="utf-8")
    runner = CliRunner()
    for _ in range(2):
        result = runner.invoke(main, ["mcp", "install", client])
        assert result.exit_code == 0, result.output
        server = json.loads(file.read_text(encoding="utf-8"))[key]["lgtmaybe-reviewer"]
        command = [sys.argv[0], "mcp", "--agent-native"]
        if client == "opencode":
            assert server == {"type": "local", "command": command, "enabled": True}
        else:
            assert [server["command"], *server["args"]] == command
        if client == "pi":
            assert server["toolExposure"] == {"*": "direct"}
    reviewer = file.parent / "agents/lens.md"
    if client == "omp":
        assert "blocking: true" in reviewer.read_text(encoding="utf-8")
    assert runner.invoke(main, ["mcp", "uninstall", client]).exit_code == 0
    assert json.loads(file.read_text(encoding="utf-8")) == before
    assert not reviewer.exists()


@pytest.mark.parametrize("original", ["{broken", "[]", '{"mcpServers":{"lgtmaybe-reviewer":{}}}'])
def test_refuses_to_overwrite_client_config(home, original):
    file = home / ".pi/agent/mcp.json"
    file.parent.mkdir(parents=True)
    file.write_text(original, encoding="utf-8")
    for action in ("install", "uninstall"):
        result = CliRunner().invoke(main, ["mcp", action, "pi"])
        assert result.exit_code == 1 and "Error" in result.output
        assert file.read_text(encoding="utf-8") == original


def test_custom_omp_reviewer_survives(home):
    reviewer = home / ".omp/agent/agents/lens.md"
    reviewer.parent.mkdir(parents=True)
    reviewer.write_text("custom", encoding="utf-8")
    result = CliRunner().invoke(main, ["mcp", "install", "omp"])
    assert result.exit_code == 1
    assert reviewer.read_text(encoding="utf-8") == "custom"
    assert not (home / ".omp/agent/mcp.json").exists()


@pytest.mark.parametrize("client", ["claude", "codex"])
def test_prompt_registers_with_client_cli(home, monkeypatch, client):
    commands = []
    executable = str(home / "client-bin" / client)
    monkeypatch.setattr(shutil, "which", lambda name: executable)

    def run(cmd, **kwargs):
        commands.append(cmd)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(subprocess, "run", run)
    result = CliRunner().invoke(main, ["mcp", "install"], input=client + "\n")
    assert result.exit_code == 0, result.output
    scope = ["--scope", "user"] if client == "claude" else []
    assert commands == [
        [
            executable,
            "mcp",
            "add",
            *scope,
            "lgtmaybe-reviewer",
            "--",
            sys.argv[0],
            "mcp",
            "--agent-native",
        ]
    ]


def test_existing_opencode_jsonc_is_not_shadowed(home):
    file = home / ".config/opencode/opencode.jsonc"
    file.parent.mkdir(parents=True)
    file.write_text("// settings\n{}", encoding="utf-8")
    result = CliRunner().invoke(main, ["mcp", "install", "opencode"])
    assert result.exit_code == 1 and "jsonc" in result.output
    assert not file.with_suffix(".json").exists()


def test_duplicate_keys_are_not_silently_lost(home):
    file = home / ".pi/agent/mcp.json"
    file.parent.mkdir(parents=True)
    original = '{"mcpServers":{"first":{}},"mcpServers":{}}'
    file.write_text(original, encoding="utf-8")
    result = CliRunner().invoke(main, ["mcp", "install", "pi"])
    assert result.exit_code == 1
    assert file.read_text(encoding="utf-8") == original


def test_uninstall_preserves_preexisting_lens(home):
    from lgtmaybe.cli.mcp_install import _LENS

    reviewer = home / ".omp/agent/agents/lens.md"
    reviewer.parent.mkdir(parents=True)
    reviewer.write_text(_LENS, encoding="utf-8")
    for action in ("install", "uninstall"):
        assert CliRunner().invoke(main, ["mcp", action, "omp"]).exit_code == 0
    assert reviewer.read_text(encoding="utf-8") == _LENS


def test_uninstall_cleans_up_orphaned_managed_reviewer(home):
    runner = CliRunner()
    assert runner.invoke(main, ["mcp", "install", "omp"]).exit_code == 0
    file = home / ".omp/agent/mcp.json"
    file.unlink()
    assert runner.invoke(main, ["mcp", "uninstall", "omp"]).exit_code == 0
    assert not (file.parent / "agents/lens.md").exists()
    assert not file.exists()


def test_relative_client_home_rejected_before_launch(home, monkeypatch):
    monkeypatch.setenv("CODEX_HOME", "relative")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("unexpected launch"))
    result = CliRunner().invoke(main, ["mcp", "install", "codex"])
    assert result.exit_code == 1 and "absolute" in result.output


@pytest.mark.parametrize("client", ["claude", "codex"])
def test_uninstall_uses_client_cli(home, monkeypatch, client):
    command = json.dumps(sys.argv[0])
    if client == "claude":
        entry = {
            "command": sys.argv[0],
            "args": ["mcp", "--agent-native"],
            "type": "stdio",
            "env": {},
        }
        (home / ".claude.json").write_text(
            json.dumps({"mcpServers": {"lgtmaybe-reviewer": entry}}), encoding="utf-8"
        )
    else:
        (home / ".codex").mkdir()
        (home / ".codex/config.toml").write_text(
            f"[mcp_servers.lgtmaybe-reviewer]\ncommand = {command}\n"
            'args = ["mcp", "--agent-native"]\n',
            encoding="utf-8",
        )
    commands = []
    executable = str(home / "client-bin" / client)
    monkeypatch.setattr(shutil, "which", lambda name: executable)
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kwargs: commands.append(cmd))
    result = CliRunner().invoke(main, ["mcp", "uninstall", client])
    assert result.exit_code == 0, result.output
    scope = ["--scope", "user"] if client == "claude" else []
    assert commands == [[executable, "mcp", "remove", *scope, "lgtmaybe-reviewer"]]


def test_failed_write_leaves_no_reviewer(home, monkeypatch):
    from pathlib import Path

    def fail(*args):
        raise OSError("write failed")

    monkeypatch.setattr(Path, "replace", fail)
    result = CliRunner().invoke(main, ["mcp", "install", "omp"])
    assert result.exit_code == 1 and "write failed" in result.output
    assert not (home / ".omp/agent/agents/lens.md").exists()


def test_omp_uninstall_keeps_edited_reviewer(home):
    runner = CliRunner()
    assert runner.invoke(main, ["mcp", "install", "omp"]).exit_code == 0
    reviewer = home / ".omp/agent/agents/lens.md"
    reviewer.write_text("custom", encoding="utf-8")
    result = runner.invoke(main, ["mcp", "uninstall", "omp"])
    assert result.exit_code == 0, result.output
    assert reviewer.read_text(encoding="utf-8") == "custom"
    config = json.loads((home / ".omp/agent/mcp.json").read_text(encoding="utf-8"))
    assert "lgtmaybe-reviewer" not in config["mcpServers"]


def test_omp_failed_reviewer_write_leaves_no_partial_file(home, monkeypatch):
    import tempfile

    original = tempfile.NamedTemporaryFile

    def stage(**kwargs):
        stream = original(**kwargs)
        if kwargs["dir"].name == "agents":

            def fail(content):
                stream.file.write(content[:5])
                raise OSError("disk full")

            stream.write = fail
        return stream

    monkeypatch.setattr(tempfile, "NamedTemporaryFile", stage)
    result = CliRunner().invoke(main, ["mcp", "install", "omp"])
    assert result.exit_code == 1 and "disk full" in result.output
    assert not (home / ".omp/agent/agents/lens.md").exists()
    assert not (home / ".omp/agent/mcp.json").exists()
    lock = home / ".omp/agent/.mcp.json.lgtmaybe.lock"
    assert not any(p.is_file() and p != lock for p in home.rglob("*"))


@pytest.mark.parametrize("nested", [True, False, "symlink"])
def test_rejects_project_client_on_path(home, monkeypatch, nested):
    repo = home / "repo"
    (repo / ".git").mkdir(parents=True)
    (repo / "src").mkdir()
    if nested:
        (repo / "src/.git").touch()
    monkeypatch.chdir(repo / "src")
    executable = repo / "bin" / "codex"
    if nested == "symlink":
        executable.parent.mkdir()
        executable.touch()
        link = home / "external"
        try:
            link.symlink_to(executable)
        except OSError as exc:
            pytest.skip(f"Symlinks unavailable: {exc}")
        executable = link
    monkeypatch.setattr(shutil, "which", lambda name: str(executable))
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("unexpected launch"))
    result = CliRunner().invoke(main, ["mcp", "install", "codex"])
    assert result.exit_code == 1 and "PATH" in result.output


def test_concurrent_omp_uninstall_cannot_remove_new_reviewer(home, monkeypatch):
    from pathlib import Path

    original = Path.replace
    results = []

    def replace(path, target):
        results.append(CliRunner().invoke(main, ["mcp", "uninstall", "omp"]))
        return original(path, target)

    monkeypatch.setattr(Path, "replace", replace)
    result = CliRunner().invoke(main, ["mcp", "install", "omp"])
    assert result.exit_code == 0, result.output
    assert results[0].exit_code == 1 and "Setup in progress" in results[0].output
    assert (home / ".omp/agent/agents/lens.md").exists()


@pytest.mark.parametrize(
    ("client", "variable", "suffix"),
    [
        ("pi", "PI_CODING_AGENT_DIR", "mcp.json"),
        ("omp", "PI_CODING_AGENT_DIR", "mcp.json"),
        ("opencode", "OPENCODE_CONFIG", ""),
        ("opencode", "OPENCODE_CONFIG_DIR", "opencode.json"),
        ("opencode", "XDG_CONFIG_HOME", "opencode/opencode.json"),
    ],
)
def test_custom_paths(home, monkeypatch, client, variable, suffix):
    root = home / "custom settings" if suffix else home / "custom file.json"
    if client == "opencode":
        monkeypatch.setenv("XDG_CONFIG_HOME", str(home / "lower priority"))
        if variable == "OPENCODE_CONFIG":
            monkeypatch.setenv("OPENCODE_CONFIG_DIR", str(home / "other directory"))
    monkeypatch.setenv(variable, str(root))
    command = str(home / "my tools" / "lgtmaybe")
    monkeypatch.setattr(sys, "argv", [command])
    runner = CliRunner()
    config = root / suffix
    assert runner.invoke(main, ["mcp", "install", client]).exit_code == 0
    data = json.loads(config.read_text(encoding="utf-8"))
    if client == "opencode":
        assert data["mcp"]["lgtmaybe-reviewer"]["command"][0] == command
    else:
        assert data["mcpServers"]["lgtmaybe-reviewer"]["command"] == command
    assert runner.invoke(main, ["mcp", "uninstall", client]).exit_code == 0
    assert "lgtmaybe-reviewer" not in config.read_text(encoding="utf-8")
    assert not (home / "lower priority").exists()
    assert not (home / "other directory").exists()


def test_omp_profile(home, monkeypatch):
    monkeypatch.setenv("PI_CONFIG_DIR", ".custom")
    monkeypatch.setenv("PI_PROFILE", "work")
    result = CliRunner().invoke(main, ["mcp", "install", "omp"])
    assert result.exit_code == 0, result.output
    assert (home / ".custom/profiles/work/agent/agents/lens.md").exists()


@pytest.mark.parametrize("variable", ["PI_CONFIG_DIR", "PI_PROFILE", "OMP_PROFILE"])
def test_invalid_omp_paths_leave_home_untouched(home, monkeypatch, variable):
    monkeypatch.setenv(variable, "../outside")
    result = CliRunner().invoke(main, ["mcp", "install", "omp"])
    assert result.exit_code == 1
    assert not list(home.iterdir())


def test_install_recovers_after_abrupt_exit(home):
    # Stop at publication, while setup holds the lock, bypassing Python cleanup.
    script = """
import os
from pathlib import Path
from click.testing import CliRunner
from lgtmaybe.cli import main
Path.replace = lambda *args: os._exit(42)
CliRunner().invoke(main, ["mcp", "install", "pi"])
"""
    child = subprocess.run([sys.executable, "-c", script], timeout=30, check=False)
    assert child.returncode == 42
    result = CliRunner().invoke(main, ["mcp", "install", "pi"])
    assert result.exit_code == 0, result.output
    assert "lgtmaybe-reviewer" in (home / ".pi/agent/mcp.json").read_text(encoding="utf-8")


@pytest.mark.parametrize("client", ["hermes", "dsh"])
@pytest.mark.parametrize("newline", ["\n", "\r\n"])
def test_yaml_client_lifecycle(home, monkeypatch, client, newline):
    import yaml

    root = home / "custom settings"
    root.mkdir()
    monkeypatch.setenv(client.upper() + "_HOME", str(root))
    file = root / ("config.yaml" if client == "hermes" else "cordis.patch.yml")
    original = (
        "model: keep\nmcp_servers:\n  other: {command: keep}\n"
        if client == "hermes"
        else "- id: other\n  config: {value: keep}\n"
    ) + "# keep comments\n"
    before = original.replace("\n", newline).encode("utf-8")
    file.write_bytes(before)
    runner = CliRunner()
    for _ in range(2):
        result = runner.invoke(main, ["mcp", "install"], input=client + "\n")
        assert result.exit_code == 0, result.output
        data = yaml.safe_load(file.read_text(encoding="utf-8"))
        entry = {"command": sys.argv[0], "args": ["mcp", "--agent-native"]}
        if client == "hermes":
            assert data["mcp_servers"]["lgtmaybe-reviewer"] == entry
        else:
            assert len(data) == 2
            assert data[0]["insert"] == [
                {
                    "id": "lgtmaybe-reviewer",
                    "name": "@deepseek-ai/dsh-mcp-client",
                    "config": {"serverName": "lgtmaybe-reviewer", "transport": "stdio", **entry},
                }
            ]
    for _ in range(2):
        result = runner.invoke(main, ["mcp", "uninstall", client])
        assert result.exit_code == 0, result.output
        assert file.read_bytes() == before


@pytest.mark.parametrize(
    ("client", "location", "initial"),
    [
        ("hermes", ".hermes/config.yaml", ""),
        ("hermes", ".hermes/config.yaml", "mcp_servers: {}\n"),
        ("dsh", ".dsh/cordis.patch.yml", "# patches\n[]\n"),
    ],
)
def test_yaml_install_keeps_edited_entry(home, client, location, initial):
    file = home / location
    if initial:
        file.parent.mkdir()
        file.write_text(initial, encoding="utf-8")
    runner = CliRunner()
    result = runner.invoke(main, ["mcp", "install", client])
    assert result.exit_code == 0, result.output
    edited = file.read_text(encoding="utf-8").replace("--agent-native", "--custom")
    file.write_text(edited, encoding="utf-8")
    for action in ("install", "uninstall"):
        result = runner.invoke(main, ["mcp", action, client])
        assert result.exit_code == 1, result.output
        assert file.read_text(encoding="utf-8") == edited


@pytest.mark.parametrize(
    ("client", "location", "original"),
    [
        ("hermes", ".hermes/config.yaml", "mcp_servers: {}\nmcp_servers: {}\n"),
        ("hermes", ".hermes/config.yaml", "other: &shared {}\nmcp_servers: *shared\n"),
        ("dsh", ".dsh/cordis.patch.yml", "- insert: [{config: {serverName: lgtmaybe-reviewer}}]\n"),
        (
            "dsh",
            ".dsh/cordis.patch.yml",
            "- id: mcp-manager\n  config: {servers: {lgtmaybe-reviewer: {}}}\n",
        ),
        ("dsh", ".dsh/cordis.patch.yml", "- insert: broken\n"),
    ],
)
def test_unsafe_yaml_stays_unchanged(home, client, location, original):
    file = home / location
    file.parent.mkdir()
    file.write_text(original, encoding="utf-8")
    for action in ("install", "uninstall"):
        result = CliRunner().invoke(main, ["mcp", action, client])
        assert result.exit_code == 1 and "Error" in result.output
        assert file.read_text(encoding="utf-8") == original


_ZED = (
    "AppData/Roaming/Zed/settings.json" if sys.platform == "win32" else ".config/zed/settings.json"
)


@pytest.mark.parametrize(
    ("client", "location", "keys", "extra"),
    [
        ("zcode", ".zcode/cli/config.json", ("mcp", "servers"), {"type": "stdio", "enabled": True}),
        ("webstorm", ".jetbrains/mcp/mcp.json", ("mcpServers",), {}),
        ("vscode", ".copilot/mcp-config.json", ("mcpServers",), {"type": "stdio", "tools": ["*"]}),
        ("zed", _ZED, ("context_servers",), {}),
    ],
)
def test_editor_install_and_remove(home, client, location, keys, extra):
    file = home / location
    file.parent.mkdir(parents=True)
    before = {"other": {"command": "keep"}}
    for key in reversed(keys):
        before = {key: before, "keep": "value"}
    file.write_text(json.dumps(before), encoding="utf-8")
    runner = CliRunner()
    for _ in range(2):
        result = runner.invoke(main, ["mcp", "install"], input=client + "\n")
        assert result.exit_code == 0, result.output
        servers = json.loads(file.read_text(encoding="utf-8"))
        for key in keys:
            servers = servers[key]
        assert servers["lgtmaybe-reviewer"] == {
            "command": sys.argv[0],
            "args": ["mcp", "--agent-native"],
            **extra,
        }
    assert runner.invoke(main, ["mcp", "uninstall", client]).exit_code == 0
    assert json.loads(file.read_text(encoding="utf-8")) == before


@pytest.mark.parametrize(
    "settings",
    [
        '// Zed settings\n{"theme":"Light",}',
        '{"context_servers":{/* keep */ "other":{"url":"https://example.org"},},}',
        '{"context_servers":{}}',
    ],
)
def test_zed_preserves_comments_and_trailing_commas(home, settings):
    file = home / _ZED
    file.parent.mkdir(parents=True)
    file.write_text(settings, encoding="utf-8")
    for action in ("install", "install", "uninstall"):
        result = CliRunner().invoke(main, ["mcp", action, "zed"])
        assert result.exit_code == 0, result.output
        expected = 1 if action == "install" else 0
        assert file.read_text(encoding="utf-8").count('"lgtmaybe-reviewer"') == expected
    assert file.read_text(encoding="utf-8") == settings


@pytest.mark.parametrize(
    "settings",
    [
        '{"theme": undefined}',
        '{"context_servers":[]}',
        '{"context_servers":{}, "context_servers":{}}',
        '{"context_servers":{"lgtmaybe-reviewer":{"command":"custom"}}}',
    ],
)
def test_zed_rejects_invalid_or_conflicting_settings(home, settings):
    file = home / _ZED
    file.parent.mkdir(parents=True)
    file.write_text(settings, encoding="utf-8")
    for action in ("install", "uninstall"):
        result = CliRunner().invoke(main, ["mcp", action, "zed"])
        assert result.exit_code == 1 and "Error" in result.output
        assert file.read_text(encoding="utf-8") == settings


def test_copilot_home(home, monkeypatch):
    root = home / "custom profile"
    monkeypatch.setenv("COPILOT_HOME", str(root))
    result = CliRunner().invoke(main, ["mcp", "install", "vscode"])
    assert result.exit_code == 0, result.output
    assert (
        "lgtmaybe-reviewer"
        in json.loads((root / "mcp-config.json").read_text(encoding="utf-8"))["mcpServers"]
    )


@pytest.mark.parametrize(
    ("platform", "variable", "location"),
    [
        ("win32", "APPDATA", "custom/Zed/settings.json"),
        ("linux", "XDG_CONFIG_HOME", "custom/zed/settings.json"),
        ("darwin", "XDG_CONFIG_HOME", ".config/zed/settings.json"),
    ],
)
def test_zed_user_directory(home, monkeypatch, platform, variable, location):
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setenv(variable, str(home / "custom"))
    result = CliRunner().invoke(main, ["mcp", "install", "zed"])
    assert result.exit_code == 0, result.output
    assert "lgtmaybe-reviewer" in json.loads((home / location).read_bytes())["context_servers"]


@pytest.mark.parametrize(
    "mcp", [[], {"servers": False}, {"servers": {"lgtmaybe-reviewer": {"command": "custom"}}}]
)
def test_zcode_refuses_invalid_or_conflicting_servers(home, mcp):
    file = home / ".zcode/cli/config.json"
    file.parent.mkdir(parents=True)
    original = json.dumps({"mcp": mcp})
    file.write_text(original, encoding="utf-8")
    for action in ("install", "uninstall"):
        result = CliRunner().invoke(main, ["mcp", action, "zcode"])
        assert result.exit_code == 1 and "Error" in result.output
        assert file.read_text(encoding="utf-8") == original
