"""Contract diff analysers: oasdiff and buf breaking as grounding for api-design.

Each changed OpenAPI or protobuf file is compared with its base text, rebuilt by
reverse-applying the PR's own patch to the head text (``core.diff.reverse_patch``),
so the comparison is exactly the PR's change, on every forge, with no checkout.
Contracts:

- a breaking change (a removed required response field, a renumbered proto
  field) becomes a hint on the head file; an additive change produces nothing;
- a tool that is missing, a file with no base (new, or a patch that does not
  apply) and a disabled feature all run nothing;
- the sandbox holds only the spec files, never a PR-authored tool config, and
  oasdiff never follows an external ``$ref`` (SSRF) or uploads anything;
- a tool that fails (a proto import it cannot resolve) degrades to no hints.

The fixture pairs run the real binaries when installed and are skipped
otherwise; everything else fakes the subprocess.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import threading
import time
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace

import pytest

from lgtmaybe.core.models import (
    PRContext,
    Provider,
    ReviewConfig,
    Severity,
    StaticAnalysisConfig,
    StaticAnalysisTool,
)
from lgtmaybe.engine import contract_diff, stages
from lgtmaybe.engine.contract_diff import (
    contract_bases,
    head_line,
    is_contract_file,
    run_contract_analysis,
)
from lgtmaybe.engine.static_analysis import ToolFinding

_OAS = StaticAnalysisTool.oasdiff
_BUF = StaticAnalysisTool.buf

_SPEC_HEAD = """\
openapi: 3.0.3
info:
  title: Users
  version: "1.0"
paths:
  /users/{id}:
    get:
      operationId: getUser
      parameters:
        - name: id
          in: path
          required: true
          schema:
            type: string
      responses:
        "200":
          description: A user
          content:
            application/json:
              schema:
                type: object
                required:
                  - id
"""

# The base adds a required `email` property the head removes.
SPEC_BASE = _SPEC_HEAD + "                  - email\n"
SPEC_BASE += (
    "                properties:\n                  id:\n                    type: string\n"
)
SPEC_BASE += "                  email:\n                    type: string\n"
SPEC_REMOVED_FIELD = (
    _SPEC_HEAD
    + "                properties:\n                  id:\n                    type: string\n"
)
# The control keeps `email` and adds an optional `nickname`.
SPEC_ADDED_OPTIONAL = SPEC_BASE + "                  nickname:\n                    type: string\n"

PROTO_BASE = """\
syntax = "proto3";

package acme.users.v1;

message User {
  string id = 1;
  string email = 2;
}
"""
PROTO_RENUMBERED = PROTO_BASE.replace("email = 2", "email = 3")
PROTO_ADDED_FIELD = PROTO_BASE.replace(
    "  string email = 2;\n", "  string email = 2;\n  string nickname = 3;\n"
)


def _cfg(**sa: object) -> ReviewConfig:
    cfg = ReviewConfig(provider=Provider.ollama, model="llama3")
    return cfg.model_copy(
        update={"static_analysis": cfg.static_analysis.model_copy(update={"enabled": True, **sa})}
    )


class _FakeRun:
    """Stand-in for subprocess.run: records each call, serves canned output."""

    def __init__(self, stdout: str = "", returncode: int = 0) -> None:
        self.calls: list[dict[str, object]] = []
        self._stdout = stdout
        self._returncode = returncode

    def __call__(self, argv: list[str], **kwargs: object) -> SimpleNamespace:
        cwd = Path(str(kwargs["cwd"]))
        args = [str(a) for a in argv]
        # The sandbox is gone once the runner returns: list it while it exists.
        against = Path(args[args.index("--against") + 1]) if "--against" in args else None
        self.calls.append(
            {
                "argv": argv,
                "files": sorted(p.relative_to(cwd).as_posix() for p in cwd.rglob("*")),
                "against": sorted(p.name for p in against.rglob("*.proto")) if against else [],
                **kwargs,
            }
        )
        return SimpleNamespace(stdout=self._stdout, stderr="", returncode=self._returncode)


def _patch_tools(monkeypatch: pytest.MonkeyPatch, run: _FakeRun, present: set[str]) -> None:
    monkeypatch.setattr(
        shutil, "which", lambda name: f"/usr/bin/{name}" if name in present else None
    )
    monkeypatch.setattr(subprocess, "run", run)


# ---------------------------------------------------------------------------
# Which files are contracts
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    ["openapi.yaml", "api/openapi.yml", "docs/OpenAPI.json", "openapi-v2.yaml", "a/b/user.proto"],
)
def test_contract_files_are_recognised(path: str) -> None:
    assert is_contract_file(path)


@pytest.mark.parametrize(
    "path", ["swagger.txt", "openapi.py", "config.yaml", "proto/README.md", "my-openapi.yaml"]
)
def test_other_files_are_not_contracts(path: str) -> None:
    assert not is_contract_file(path)


# ---------------------------------------------------------------------------
# Base text, rebuilt from the PR's own diff
# ---------------------------------------------------------------------------


def _modified(path: str, old: str, new: str) -> str:
    """A one-hunk patch replacing the whole of *old* with *new* (test-only shape)."""
    old_lines = old.removesuffix("\n").split("\n")
    new_lines = new.removesuffix("\n").split("\n")
    body = "".join(f"-{line}\n" for line in old_lines) + "".join(f"+{line}\n" for line in new_lines)
    return (
        f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n"
        f"@@ -1,{len(old_lines)} +1,{len(new_lines)} @@\n{body}"
    )


def test_contract_bases_rebuild_each_changed_contract_from_the_diff() -> None:
    diff = _modified("api/openapi.yaml", SPEC_BASE, SPEC_REMOVED_FIELD) + _modified(
        "app.py", "x = 1\n", "x = 2\n"
    )
    corpus = {"api/openapi.yaml": SPEC_REMOVED_FIELD, "app.py": "x = 2\n"}

    assert contract_bases(corpus, diff, ["api/openapi.yaml", "app.py"]) == {
        "api/openapi.yaml": SPEC_BASE
    }


def test_a_new_contract_file_has_no_base() -> None:
    """Nothing existed to break, so nothing is compared."""
    diff = (
        "diff --git a/user.proto b/user.proto\nnew file mode 100644\n--- /dev/null\n"
        '+++ b/user.proto\n@@ -0,0 +1 @@\n+syntax = "proto3";\n'
    )
    assert contract_bases({"user.proto": 'syntax = "proto3";\n'}, diff, ["user.proto"]) == {}


# ---------------------------------------------------------------------------
# Line mapping: a base-only location lands on the head's changed region
# ---------------------------------------------------------------------------


def test_head_line_follows_an_unchanged_line_across_an_insertion() -> None:
    assert head_line("a\nb\nc\n", "a\nnew\nb\nc\n", 3) == 4


def test_head_line_maps_a_removed_line_to_where_it_was_removed() -> None:
    assert head_line("a\ngone\nb\n", "a\nb\n", 2) == 2


def test_head_line_clamps_a_removal_at_the_end_of_the_file() -> None:
    assert head_line("a\nb\ngone\n", "a\nb\n", 3) == 2


# ---------------------------------------------------------------------------
# The fixture pairs, against the real binaries
# ---------------------------------------------------------------------------


@pytest.mark.skipif(shutil.which("oasdiff") is None, reason="oasdiff not installed")
def test_oasdiff_really_flags_a_removed_required_response_field() -> None:
    found = run_contract_analysis(
        {"api/openapi.yaml": SPEC_REMOVED_FIELD}, {"api/openapi.yaml": SPEC_BASE}, _cfg()
    )

    assert [(f.tool, f.path, f.rule) for f in found] == [
        ("oasdiff", "api/openapi.yaml", "response-required-property-removed")
    ]
    assert found[0].severity is Severity.high
    assert "email" in found[0].message
    assert "GET /users/{id}" in found[0].message
    # On the head file, inside the region the PR changed (base lines 23-29).
    assert 23 <= found[0].line <= len(SPEC_REMOVED_FIELD.splitlines())


@pytest.mark.skipif(shutil.which("oasdiff") is None, reason="oasdiff not installed")
def test_oasdiff_is_silent_on_an_added_optional_field() -> None:
    assert (
        run_contract_analysis(
            {"openapi.yaml": SPEC_ADDED_OPTIONAL}, {"openapi.yaml": SPEC_BASE}, _cfg()
        )
        == []
    )


@pytest.mark.skipif(shutil.which("oasdiff") is None, reason="oasdiff not installed")
def test_oasdiff_never_follows_an_external_ref() -> None:
    """A PR-authored `$ref` to a URL must not make the runner fetch it (SSRF)."""
    hostile = SPEC_REMOVED_FIELD.replace(
        "type: object", "$ref: 'http://169.254.169.254/latest/meta-data'", 1
    )
    assert (
        run_contract_analysis({"openapi.yaml": hostile}, {"openapi.yaml": SPEC_BASE}, _cfg()) == []
    )


@pytest.mark.skipif(shutil.which("buf") is None, reason="buf not installed")
def test_buf_really_flags_a_renumbered_field() -> None:
    found = run_contract_analysis(
        {"proto/user.proto": PROTO_RENUMBERED}, {"proto/user.proto": PROTO_BASE}, _cfg()
    )

    assert {(f.tool, f.path) for f in found} == {("buf", "proto/user.proto")}
    assert "email" in " ".join(f.message for f in found)
    assert all(f.severity is Severity.high for f in found)
    assert all(1 <= f.line <= len(PROTO_RENUMBERED.splitlines()) for f in found)


@pytest.mark.skipif(shutil.which("buf") is None, reason="buf not installed")
def test_buf_is_silent_on_a_new_field() -> None:
    assert (
        run_contract_analysis({"user.proto": PROTO_ADDED_FIELD}, {"user.proto": PROTO_BASE}, _cfg())
        == []
    )


@pytest.mark.skipif(shutil.which("buf") is None, reason="buf not installed")
def test_buf_degrades_to_nothing_on_an_unresolvable_import() -> None:
    """An import outside the changed files fails to compile: no hints, no crash."""
    head = PROTO_RENUMBERED.replace("package", 'import "acme/common.proto";\n\npackage')
    base = PROTO_BASE.replace("package", 'import "acme/common.proto";\n\npackage')
    assert run_contract_analysis({"user.proto": head}, {"user.proto": base}, _cfg()) == []


# ---------------------------------------------------------------------------
# Sandbox posture, with the subprocess faked
# ---------------------------------------------------------------------------

_OASDIFF_JSON = json.dumps(
    [
        {
            "id": "response-required-property-removed",
            "text": "removed the required property `email` from the response",
            "level": 3,
            "operation": "GET",
            "path": "/users/{id}",
            "baseSource": {"file": "base.yaml", "line": 28},
        }
    ]
)


def test_oasdiff_runs_pinned_offline_and_on_the_spec_pair_alone(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run = _FakeRun(_OASDIFF_JSON)
    _patch_tools(monkeypatch, run, {"oasdiff"})

    found = run_contract_analysis(
        {"api/openapi.yaml": SPEC_REMOVED_FIELD, "app.py": "x"},
        {"api/openapi.yaml": SPEC_BASE},
        _cfg(),
    )

    [call] = run.calls
    argv = [str(a) for a in call["argv"]]
    assert argv[1:4] == ["breaking", "base.yaml", "revision.yaml"]
    assert "--allow-external-refs=false" in argv
    assert "--config" in argv  # never a `.oasdiff.*` from the corpus
    assert not any(a.startswith(("--open", "--fetch")) for a in argv)
    # Fixed names, not the PR path: a `:` would read as a git ref.
    assert call["files"] == ["base.yaml", "revision.yaml"]
    env = call["env"]
    assert isinstance(env, dict) and "HTTPS_PROXY" not in env
    assert Path(env["HOME"]) != Path(str(call["cwd"]))
    assert [(f.path, f.rule, f.severity) for f in found] == [
        ("api/openapi.yaml", "response-required-property-removed", Severity.high)
    ]
    assert found[0].message.startswith("GET /users/{id}: ")


def test_oasdiff_prefers_the_revision_line_when_it_reports_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    item = json.loads(_OASDIFF_JSON)[0] | {"revisionSource": {"file": "revision.yaml", "line": 7}}
    _patch_tools(monkeypatch, _FakeRun(json.dumps([item])), {"oasdiff"})

    [found] = run_contract_analysis(
        {"openapi.yaml": SPEC_REMOVED_FIELD}, {"openapi.yaml": SPEC_BASE}, _cfg()
    )
    assert found.line == 7


_BUF_JSON = json.dumps(
    {
        "path": "proto/user.proto",
        "start_line": 5,
        "type": "FIELD_SAME_NUMBER",
        "message": 'Field "2" with name "email" on message "User" changed number.',
    }
)


def test_buf_runs_on_the_proto_files_alone_with_a_pinned_config(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run = _FakeRun(_BUF_JSON + "\n", returncode=100)
    _patch_tools(monkeypatch, run, {"buf"})

    found = run_contract_analysis(
        {
            "proto/user.proto": PROTO_RENUMBERED,
            "proto/new.proto": 'syntax = "proto3";\n',
            "buf.yaml": "version: v2\nbreaking:\n  use: []\n",
        },
        {"proto/user.proto": PROTO_BASE},
        _cfg(),
    )

    [call] = run.calls
    argv = [str(a) for a in call["argv"]]
    assert argv[1:3] == ["breaking", "."]
    assert "--against" in argv and "--config" in argv and "--against-config" in argv
    assert "--disable-symlinks" in argv
    # Every head proto (imports resolve), never the PR's own buf.yaml.
    assert call["files"] == ["proto", "proto/new.proto", "proto/user.proto"]
    assert call["against"] == ["user.proto"]
    assert [(f.tool, f.path, f.line, f.rule) for f in found] == [
        ("buf", "proto/user.proto", 5, "FIELD_SAME_NUMBER")
    ]


def test_a_buf_failure_is_no_hints_not_a_finding(monkeypatch: pytest.MonkeyPatch) -> None:
    """Exit 1 is a compile failure; its JSON lines are errors, not breaks."""
    _patch_tools(monkeypatch, _FakeRun(_BUF_JSON, returncode=1), {"buf"})
    assert (
        run_contract_analysis({"u.proto": PROTO_RENUMBERED}, {"u.proto": PROTO_BASE}, _cfg()) == []
    )


def test_a_proto_that_did_not_compile_is_no_hints(monkeypatch: pytest.MonkeyPatch) -> None:
    """buf reports an unresolved import as a COMPILE line with the breaking exit status."""
    compile_error = json.dumps(
        {
            "path": "u.proto",
            "start_line": 2,
            "type": "COMPILE",
            "message": "imported file does not exist",
        }
    )
    _patch_tools(monkeypatch, _FakeRun(_BUF_JSON + "\n" + compile_error, returncode=100), {"buf"})
    assert (
        run_contract_analysis({"u.proto": PROTO_RENUMBERED}, {"u.proto": PROTO_BASE}, _cfg()) == []
    )


def test_garbage_output_degrades_to_no_hints(monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_tools(monkeypatch, _FakeRun("not json"), {"oasdiff"})
    assert (
        run_contract_analysis(
            {"openapi.yaml": SPEC_REMOVED_FIELD}, {"openapi.yaml": SPEC_BASE}, _cfg()
        )
        == []
    )


def test_a_contract_with_no_base_runs_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    run = _FakeRun(_OASDIFF_JSON)
    _patch_tools(monkeypatch, run, {"oasdiff", "buf"})
    assert run_contract_analysis({"openapi.yaml": SPEC_REMOVED_FIELD}, {}, _cfg()) == []
    assert run.calls == []


def test_a_missing_tool_runs_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    run = _FakeRun(_OASDIFF_JSON)
    _patch_tools(monkeypatch, run, set())
    assert (
        run_contract_analysis(
            {"openapi.yaml": SPEC_REMOVED_FIELD}, {"openapi.yaml": SPEC_BASE}, _cfg()
        )
        == []
    )
    assert run.calls == []


@pytest.mark.parametrize(
    "cfg",
    [_cfg(enabled=False), _cfg(tools=[StaticAnalysisTool.ruff])],
    ids=["disabled", "not-selected"],
)
def test_off_or_unselected_runs_nothing(monkeypatch: pytest.MonkeyPatch, cfg: ReviewConfig) -> None:
    run = _FakeRun(_OASDIFF_JSON)
    _patch_tools(monkeypatch, run, {"oasdiff", "buf"})
    assert (
        run_contract_analysis(
            {"openapi.yaml": SPEC_REMOVED_FIELD}, {"openapi.yaml": SPEC_BASE}, cfg
        )
        == []
    )
    assert run.calls == []


def test_the_severity_floor_applies(monkeypatch: pytest.MonkeyPatch) -> None:
    item = json.loads(_OASDIFF_JSON)[0] | {"level": 2}
    _patch_tools(monkeypatch, _FakeRun(json.dumps([item])), {"oasdiff"})
    cfg = _cfg(tool_min_severity={_OAS: Severity.high})
    assert (
        run_contract_analysis(
            {"openapi.yaml": SPEC_REMOVED_FIELD}, {"openapi.yaml": SPEC_BASE}, cfg
        )
        == []
    )


def test_the_general_runner_leaves_contract_tools_to_this_module(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Contract tools need a base; the single-corpus runner must never start them."""
    from lgtmaybe.engine.static_analysis import run_static_analysis

    run = _FakeRun("[]")
    _patch_tools(monkeypatch, run, {"oasdiff", "buf"})
    assert run_static_analysis({"openapi.yaml": SPEC_REMOVED_FIELD}, _cfg()) == []
    assert run.calls == []


# ---------------------------------------------------------------------------
# Stage wiring: contract hints join the review's hints
# ---------------------------------------------------------------------------


def test_scan_files_hands_contract_hints_to_the_lenses(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[tuple[dict[str, str], dict[str, str]]] = []
    hint = ToolFinding("oasdiff", "openapi.yaml", 23, "r", "GET /x: removed", Severity.high)

    def fake(head: dict[str, str], base: dict[str, str], cfg: object) -> list[ToolFinding]:
        seen.append((dict(head), dict(base)))
        return [hint]

    monkeypatch.setattr(stages, "run_contract_analysis", fake)
    diff = _modified("openapi.yaml", SPEC_BASE, SPEC_REMOVED_FIELD)
    ctx = PRContext(
        diff=diff,
        changed_files=["openapi.yaml"],
        base_sha="b",
        head_sha="h",
        repo="o/r",
        pr_number=1,
        file_contents={"openapi.yaml": SPEC_REMOVED_FIELD},
    )
    cfg = _cfg()

    scan = stages.scan_files([("openapi.yaml", diff)], ctx, cfg)

    assert seen == [({"openapi.yaml": SPEC_REMOVED_FIELD}, {"openapi.yaml": SPEC_BASE})]
    assert scan.hints == [hint]
    assert scan.tool_findings == [hint]


def test_scan_files_skips_the_base_rebuild_when_no_contract_tool_is_selected(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden(*args: object) -> object:
        raise AssertionError("rebuilt a base nobody will read")

    monkeypatch.setattr(stages, "contract_bases", forbidden)
    ctx = PRContext(
        diff="",
        changed_files=["openapi.yaml"],
        base_sha="b",
        head_sha="h",
        repo="o/r",
        pr_number=1,
        file_contents={"openapi.yaml": SPEC_REMOVED_FIELD},
    )
    cfg = _cfg(tools=[StaticAnalysisTool.ruff])
    stages.scan_files([("openapi.yaml", "p")], ctx, cfg)


def test_contract_tools_default_to_hint_mode() -> None:
    from lgtmaybe.engine.static_analysis import mode_for

    cfg = _cfg()
    assert {mode_for(t, cfg).value for t in (_OAS, _BUF)} == {"hint"}


def test_contract_tools_are_in_the_default_tool_list() -> None:
    assert {_OAS, _BUF} <= set(StaticAnalysisConfig().tools)


def test_the_module_names_both_tools() -> None:
    assert contract_diff.CONTRACT_TOOLS == frozenset({_OAS, _BUF})


def test_the_api_design_lens_is_told_to_ground_on_contract_hints() -> None:
    """The lens that judges wire breaks reads the tools' verdict as proof, not prose."""
    import yaml

    from lgtmaybe.config.loader import _BUNDLED_LENSES_DIR

    lens = yaml.safe_load(
        (_BUNDLED_LENSES_DIR / "interface" / "api-design.yml").read_text(encoding="utf-8")
    )
    text = lens["instructions"]
    assert "oasdiff" in text and "buf" in text
    assert "hint" in text.lower()


def _counting_run(
    wait: Callable[[], object],
) -> tuple[Callable[..., SimpleNamespace], Callable[[], int]]:
    """A subprocess.run stand-in that records the most calls in flight at once."""
    active, peak = 0, 0
    lock = threading.Lock()

    def run(argv: list[str], **kwargs: object) -> SimpleNamespace:
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        wait()
        with lock:
            active -= 1
        tool = Path(str(argv[0])).name
        out = _OASDIFF_JSON if tool == "oasdiff" else _BUF_JSON
        return SimpleNamespace(stdout=out, stderr="", returncode=0 if tool == "oasdiff" else 100)

    return run, lambda: peak


def test_comparisons_run_concurrently_and_keep_a_stable_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Many changed specs must not stack one tool timeout after another.

    A barrier, not a sleep: no call returns until all four are in flight, so a
    serial runner times the barrier out rather than passing on a slow machine.
    """
    barrier = threading.Barrier(4, timeout=10)
    run, peak = _counting_run(barrier.wait)
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(subprocess, "run", run)
    specs = [f"svc{i}/openapi.yaml" for i in range(3)]
    head = {path: SPEC_REMOVED_FIELD for path in specs} | {"proto/user.proto": PROTO_RENUMBERED}
    base = {path: SPEC_BASE for path in specs} | {"proto/user.proto": PROTO_BASE}

    found = run_contract_analysis(head, base, _cfg())

    assert 1 < peak() <= contract_diff._MAX_WORKERS
    assert [f.path for f in found] == [*specs, "proto/user.proto"]


def test_concurrency_stays_under_the_worker_ceiling(monkeypatch: pytest.MonkeyPatch) -> None:
    """A PR changing many specs queues the rest rather than forking one per spec."""
    run, peak = _counting_run(lambda: time.sleep(0.01))
    monkeypatch.setattr(contract_diff, "_MAX_WORKERS", 2)
    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(subprocess, "run", run)
    specs = [f"svc{i}/openapi.yaml" for i in range(6)]

    found = run_contract_analysis(
        dict.fromkeys(specs, SPEC_REMOVED_FIELD), dict.fromkeys(specs, SPEC_BASE), _cfg()
    )

    assert peak() <= 2
    assert [f.path for f in found] == specs
