"""Tests for ast-grep cross-file symbol resolution (engine/astgrep.py).

Most tests inject a fake runner so they never shell out; the final test exercises
the real ast-grep binary (a core dependency) against a temp tree so the rule
shapes and JSON parsing are verified end to end.
"""

from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path

import pytest

from lgtmaybe.engine.astgrep import (
    _LANGS,
    _parse_paths,
    block_kinds_for_path,
    build_symbol_resolver,
    rule_yaml,
)

_HAVE_BINARY = "ast-grep"  # any non-None string stands in for "binary present"

# The two pre-refactor tables, frozen verbatim (astgrep._LANG_KINDS and
# boundaries._LANG_DEFS). The shared table + shared builder must keep emitting the
# same rule for every language — same id, same language, same kind set.
_OLD_LANG_KINDS: dict[str, tuple[str, ...]] = {
    "python": ("function_definition", "class_definition"),
    "javascript": (
        "function_declaration",
        "class_declaration",
        "method_definition",
        "variable_declarator",
    ),
    "typescript": (
        "function_declaration",
        "class_declaration",
        "method_definition",
        "variable_declarator",
        "interface_declaration",
        "type_alias_declaration",
        "enum_declaration",
    ),
    "tsx": (
        "function_declaration",
        "class_declaration",
        "method_definition",
        "variable_declarator",
        "interface_declaration",
        "type_alias_declaration",
        "enum_declaration",
    ),
    "go": ("function_declaration", "method_declaration", "type_spec", "const_spec"),
    "java": (
        "method_declaration",
        "class_declaration",
        "interface_declaration",
        "enum_declaration",
        "record_declaration",
    ),
    "rust": (
        "function_item",
        "struct_item",
        "enum_item",
        "trait_item",
        "impl_item",
        "const_item",
        "static_item",
        "type_item",
        "mod_item",
        "macro_definition",
    ),
    "ruby": ("method", "singleton_method", "class", "module"),
}

_OLD_LANG_DEFS: dict[str, tuple[str, tuple[str, ...]]] = {
    ".py": ("python", ("function_definition", "class_definition")),
    ".js": ("javascript", ("function_declaration", "method_definition", "class_declaration")),
    ".jsx": ("javascript", ("function_declaration", "method_definition", "class_declaration")),
    ".ts": ("typescript", ("function_declaration", "method_definition", "class_declaration")),
    ".tsx": ("tsx", ("function_declaration", "method_definition", "class_declaration")),
    ".go": ("go", ("function_declaration", "method_declaration")),
    ".rs": ("rust", ("function_item", "impl_item", "trait_item")),
    ".java": ("java", ("method_declaration", "class_declaration")),
    ".rb": ("ruby", ("method", "singleton_method", "class", "module")),
}


def _old_kinds_flow(kinds: tuple[str, ...]) -> str:
    # The line that was character-for-character identical in both modules.
    return ", ".join(f"{{kind: {k}}}" for k in kinds)


def _old_symbol_rule(language: str, kinds: tuple[str, ...], symbol: str) -> str:
    return (
        "id: lgtmaybe-find-def\n"
        f"language: {language}\n"
        "rule:\n"
        "  all:\n"
        f"    - any: [{_old_kinds_flow(kinds)}]\n"
        f"    - has: {{field: name, regex: ^{symbol}$, stopBy: end}}\n"
    )


def _old_boundary_rule(language: str, kinds: tuple[str, ...]) -> str:
    return (
        f"id: lgtmaybe-boundaries\nlanguage: {language}\n"
        f"rule: {{any: [{_old_kinds_flow(kinds)}]}}\n"
    )


def _sorted_kinds(rule: str) -> str:
    """The rule with its ``any: [...]`` list sorted — that list is order-insensitive."""
    return re.sub(
        r"\[(\{kind: [^\]]+)\]",
        lambda m: "[" + ", ".join(sorted(m.group(1).split(", "))) + "]",
        rule,
    )


def test_symbol_rule_yaml_unchanged_by_the_shared_table() -> None:
    # Byte-for-byte the pre-refactor rule for all eight languages, modulo the order
    # of the order-insensitive `any:` list.
    for language, old_kinds in _OLD_LANG_KINDS.items():
        assert sorted(_LANGS[language].kinds) == sorted(old_kinds)
        if _LANGS[language].named_extra:
            # Python ORs in module/class-level constants, whose name is on
            # `left`; pin the whole rule so a mis-indented alternative fails.
            assert rule_yaml(language, old_kinds, "foo") == (
                "id: lgtmaybe-find-def\n"
                "language: python\n"
                "rule:\n"
                "  any:\n"
                "    - all:\n"
                "        - any: [{kind: function_definition}, {kind: class_definition}]\n"
                "        - has: {field: name, regex: ^foo$, stopBy: end}\n"
                "    - kind: assignment\n"
                "      has: {field: left, kind: identifier, regex: ^foo$}\n"
                "      inside:\n"
                "        kind: expression_statement\n"
                "        inside:\n"
                "          any:\n"
                "            - {kind: module}\n"
                "            - kind: block\n"
                "              inside: {kind: class_definition}\n"
            )
            continue
        assert _sorted_kinds(rule_yaml(language, _LANGS[language].kinds, "foo")) == _sorted_kinds(
            _old_symbol_rule(language, old_kinds, "foo")
        )


def test_boundary_rule_yaml_unchanged_by_the_shared_table() -> None:
    for ext, (language, old_kinds) in _OLD_LANG_DEFS.items():
        lang_defs = block_kinds_for_path(f"src/sample{ext}")
        assert lang_defs is not None
        assert lang_defs[0] == language
        assert sorted(lang_defs[1]) == sorted(old_kinds)
        assert _sorted_kinds(rule_yaml(*lang_defs)) == _sorted_kinds(
            _old_boundary_rule(language, old_kinds)
        )


def test_unsupported_extension_has_no_block_kinds() -> None:
    assert block_kinds_for_path("notes.txt") is None


def test_build_returns_none_without_binary() -> None:
    # No ast-grep installed → no resolver, so the caller keeps today's behaviour.
    assert build_symbol_resolver(lambda: Path("/x"), find_binary=lambda: None) is None


def test_rule_yaml_names_language_kinds_and_anchored_symbol() -> None:
    yaml = rule_yaml("python", ("function_definition", "class_definition"), "foo")
    assert "language: python" in yaml
    assert "kind: function_definition" in yaml
    assert "kind: class_definition" in yaml
    # Anchored so `foo` doesn't match `foobar`; identifier guard keeps it regex-safe.
    assert "regex: ^foo$" in yaml


def test_resolver_skips_non_identifier_symbols(tmp_path: Path) -> None:
    calls: list[str] = []

    def runner(binary: str, rule: str, root: Path) -> str:
        calls.append(rule)
        return "[]"

    resolve = build_symbol_resolver(
        lambda: tmp_path, runner=runner, find_binary=lambda: _HAVE_BINARY
    )
    assert resolve is not None
    assert resolve("a/b.py") == []  # path-shaped — the path fetcher's job
    assert resolve("models.py") == []  # filename-shaped — not a `module.symbol`
    assert resolve("123") == []
    assert resolve("") == []
    assert resolve("has space") == []
    assert calls == []  # never shelled out for non-identifiers


def test_resolver_parses_and_dedupes_paths(tmp_path: Path) -> None:
    target = tmp_path / "ledger.py"
    target.write_text("def already_applied():\n    pass\n")
    payload = json.dumps([{"file": str(target)}, {"file": str(target)}])

    def runner(binary: str, rule: str, root: Path) -> str:
        return payload if "language: python\n" in rule else "[]"

    resolve = build_symbol_resolver(
        lambda: tmp_path, runner=runner, find_binary=lambda: _HAVE_BINARY
    )
    assert resolve is not None
    # Returned as a repo-relative path, de-duplicated across the match array.
    assert resolve("already_applied") == ["ledger.py"]


def test_parse_paths_emits_posix_separators(tmp_path: Path) -> None:
    output = json.dumps([{"file": str(tmp_path / "src" / "app.py")}])

    assert _parse_paths(output, tmp_path.resolve()) == ["src/app.py"]


def test_only_languages_present_in_the_tree_are_scanned(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text("x = 1\n")
    scanned: list[str] = []

    def runner(binary: str, rule: str, root: Path) -> str:
        scanned.append(rule.split("language: ", 1)[1].split("\n", 1)[0])
        return "[]"

    resolve = build_symbol_resolver(
        lambda: tmp_path, runner=runner, find_binary=lambda: _HAVE_BINARY
    )
    assert resolve is not None
    # Defined nowhere — the common case, since this runs only after the fetch failed.
    assert resolve("defined_nowhere") == []
    # One subprocess for the one language present, not one per supported language.
    assert scanned == ["python"]


def test_resolver_uses_last_dotted_segment(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text("x = 1\n")
    seen: list[str] = []

    def runner(binary: str, rule: str, root: Path) -> str:
        seen.append(rule)
        return "[]"

    resolve = build_symbol_resolver(
        lambda: tmp_path, runner=runner, find_binary=lambda: _HAVE_BINARY
    )
    assert resolve is not None
    resolve("ledger.already_applied")
    assert seen and all("regex: ^already_applied$" in rule for rule in seen)


def test_resolver_caps_candidates(tmp_path: Path) -> None:
    files = [tmp_path / f"f{i}.py" for i in range(5)]
    for f in files:
        f.write_text("x = 1\n")
    payload = json.dumps([{"file": str(f)} for f in files])

    resolve = build_symbol_resolver(
        lambda: tmp_path,
        runner=lambda *_: payload,
        find_binary=lambda: _HAVE_BINARY,
    )
    assert resolve is not None
    assert len(resolve("x")) == 3


def test_resolver_returns_empty_when_no_corpus_root() -> None:
    resolve = build_symbol_resolver(
        lambda: None, runner=lambda *_: "[]", find_binary=lambda: _HAVE_BINARY
    )
    assert resolve is not None
    assert resolve("anything") == []


def test_corpus_root_resolved_at_most_once(tmp_path: Path) -> None:
    calls = {"n": 0}

    def get_root() -> Path:
        calls["n"] += 1
        return tmp_path

    resolve = build_symbol_resolver(
        get_root, runner=lambda *_: "[]", find_binary=lambda: _HAVE_BINARY
    )
    assert resolve is not None
    resolve("a")
    resolve("b")
    assert calls["n"] == 1  # the (potentially expensive) provision is cached


def test_malformed_runner_output_is_tolerated(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text("x = 1\n")
    resolve = build_symbol_resolver(
        lambda: tmp_path, runner=lambda *_: "not json", find_binary=lambda: _HAVE_BINARY
    )
    assert resolve is not None
    assert resolve("foo") == []


def test_the_subprocess_does_not_inherit_the_parent_env(tmp_path: Path, monkeypatch) -> None:
    """The runner shells out over untrusted text (boundaries scans PR-head
    files), so it gets the same scrubbed environment as static analysis and the
    risk scan: no credentials to leak, and a HOME apart from the scan tree."""

    import lgtmaybe.engine.astgrep as astgrep_module

    monkeypatch.setenv("LGTMAYBE_TEST_SENTINEL", "a-secret")
    captured: dict[str, object] = {}

    class _Proc:
        stdout = "[]"

    def fake_run(argv, **kwargs):  # type: ignore[no-untyped-def]
        captured.update(kwargs)
        return _Proc()

    monkeypatch.setattr(astgrep_module.subprocess, "run", fake_run)

    assert astgrep_module._default_runner("ast-grep", "language: python\n", tmp_path) == "[]"

    env = captured["env"]
    assert isinstance(env, dict)
    assert "LGTMAYBE_TEST_SENTINEL" not in env
    assert env.get("PATH")  # the binary itself still resolves
    # Neither the user's home nor the scanned tree.
    assert env.get("HOME") not in (None, os.environ.get("HOME"), str(tmp_path))
    # The hard timeout is the sandbox's other half and stays as it was.
    assert captured["timeout"] == astgrep_module._SCAN_TIMEOUT


def test_the_subprocess_home_is_kept_apart_from_a_file_target(tmp_path: Path, monkeypatch) -> None:
    """A single-file target (boundaries scans PR-head files one at a time)
    does not share its directory with HOME."""
    import lgtmaybe.engine.astgrep as astgrep_module

    target = tmp_path / "app.py"
    target.write_text("x = 1\n", encoding="utf-8")
    captured: dict[str, object] = {}

    class _Proc:
        stdout = "[]"

    def fake_run(argv, **kwargs):  # type: ignore[no-untyped-def]
        captured.update(kwargs)
        return _Proc()

    monkeypatch.setattr(astgrep_module.subprocess, "run", fake_run)

    assert astgrep_module._default_runner("ast-grep", "language: python\n", target) == "[]"

    env = captured["env"]
    assert isinstance(env, dict)
    assert env.get("HOME") not in (None, str(target), str(tmp_path))


@pytest.mark.skipif(shutil.which("ast-grep") is None, reason="ast-grep binary not installed")
def test_real_ast_grep_finds_definitions_across_languages(tmp_path: Path) -> None:
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "ledger.py").write_text(
        "async def already_applied(run_id) -> bool:\n    return run_id in _seen\n"
    )
    (tmp_path / "app.ts").write_text(
        "export function markApplied(id: string): Promise<void> { return; }\n"
    )

    resolve = build_symbol_resolver(lambda: tmp_path)
    assert resolve is not None
    assert resolve("already_applied") == ["pkg/ledger.py"]
    assert resolve("markApplied") == ["app.ts"]
    assert resolve("does_not_exist_anywhere") == []


@pytest.mark.skipif(shutil.which("ast-grep") is None, reason="ast-grep binary not installed")
class TestClassQualifiedLookup:
    """`Class.method` when more files define `method` than the cap lets through."""

    @pytest.fixture
    def tree(self, tmp_path: Path) -> Path:
        # The wanted files sort last, so taking the first matches always misses them.
        files = {
            f"a{i}.py": f"class Other{i}:\n    def __init__(self): pass\n"
            "    def run(self): pass\n    def render(self): pass\n"
            for i in range(5)
        }
        files["z_model.py"] = (
            "class Model:\n    @traced\n    def __init__(self): self.size = 1\n"
            "    async def run(self): pass\n"
        )
        files["z_row.py"] = "@dataclass\nclass Row(Base):\n    size: int = 1\n"
        files |= {f"a{i}.ts": f"class Other{i} {{ render() {{}} run() {{}} }}\n" for i in range(5)}
        files["z_widget.ts"] = "export class Widget { render() { return 1; } }\n"
        for path, text in files.items():
            (tmp_path / path).write_text(text, encoding="utf-8")
        return tmp_path

    @pytest.mark.parametrize(
        ("symbol", "expected"),
        [
            ("Model.__init__", ["z_model.py"]),
            ("pkg.models.Model.run", ["z_model.py"]),
            ("Widget.render", ["z_widget.ts"]),
            # Row has no constructor of its own: its class shows the fields and base.
            ("Row.__init__", ["z_row.py", "a0.py", "a1.py"]),
        ],
    )
    def test_finds_the_named_class(self, tree: Path, symbol: str, expected: list[str]) -> None:
        resolve = build_symbol_resolver(lambda: tree)
        assert resolve is not None
        assert resolve(symbol) == expected

    @pytest.mark.parametrize("symbol", ["run", "self.run", "runner.run", "Missing.run"])
    def test_without_a_known_class_the_cap_still_applies(self, tree: Path, symbol: str) -> None:
        resolve = build_symbol_resolver(lambda: tree)
        assert resolve is not None
        assert resolve(symbol) == ["a0.py", "a1.py", "a2.py"]

    @pytest.mark.parametrize(
        ("name", "header", "base"),
        [
            (
                "row.py",
                "class Row(\n    Mixin,\n    models.Base,\n):  # stored\n    size = 1\n",
                "z/base.py",
            ),
            ("row.ts", "export class Row extends Base { size = 1; }\n", "z/base.ts"),
        ],
    )
    def test_an_inherited_method_brings_the_base_class(
        self, tree: Path, name: str, header: str, base: str
    ) -> None:
        body = {
            "z/base.py": "class Base:\n    def run(self): pass\n",
            "z/base.ts": "export class Base { run() {} }\n",
        }
        (tree / "z").mkdir()
        (tree / base).write_text(body[base], encoding="utf-8")
        (tree / name).write_text(header, encoding="utf-8")
        resolve = build_symbol_resolver(lambda: tree)
        assert resolve is not None
        assert resolve("Row.run")[-1] == base
        assert len(resolve("Row.run")) <= 3

    @pytest.mark.parametrize(
        ("header", "found"),
        [
            ("class Row(ABC, Generic[T], Base): pass\n", True),
            ("class Row(  # stored:\n    Base,\n):\n    pass\n", True),
            ("class Row: pass\nx = Base()\ny = {}\n", False),
            ("class Row(Mixin): pass\nx = Base()\ny = {}\n", False),
        ],
    )
    def test_a_base_is_read_from_the_class_header_only(
        self, tree: Path, header: str, found: bool
    ) -> None:
        # Three files declare Row: one slot stays free for the base.
        for name in ("row0.py", "row1.py", "row2.py"):
            (tree / name).write_text(header, encoding="utf-8")
        (tree / "z_base.py").write_text("class Base:\n    def run(self): pass\n", encoding="utf-8")
        resolve = build_symbol_resolver(lambda: tree)
        assert resolve is not None
        assert ("z_base.py" in resolve("Row.run")) is found

    @pytest.mark.parametrize(
        ("packages", "expected"),
        [
            ("z", ["z/types.go", "z/run.go", "a0/job.go"]),
            ("xyz", ["x/types.go", "y/types.go", "z/run.go"]),
        ],
    )
    def test_a_method_declared_beside_its_type_is_found(
        self, tmp_path: Path, packages: str, expected: list[str]
    ) -> None:
        # Go declares a method outside its type, often in another file of the package.
        for i in range(5):
            (tmp_path / f"a{i}").mkdir()
            (tmp_path / f"a{i}" / "job.go").write_text(
                f"package a{i}\nfunc (j *Job{i}) Run() {{}}\n", encoding="utf-8"
            )
        for package in packages:
            (tmp_path / package).mkdir()
            (tmp_path / package / "types.go").write_text(
                f"package {package}\ntype Server struct {{ size int }}\n", encoding="utf-8"
            )
        (tmp_path / "z" / "run.go").write_text(
            "package z\nfunc (s *Server) Run() {}\n", encoding="utf-8"
        )
        resolve = build_symbol_resolver(lambda: tmp_path)
        assert resolve is not None
        assert resolve("Server.Run") == expected


def test_a_class_is_searched_for_only_past_the_cap(tmp_path: Path) -> None:
    (tmp_path / "app.py").touch()
    rules: list[str] = []
    names = ["b", "a", "b"]

    def runner(binary: str, rule: str, root: Path) -> str:
        rules.append(rule)
        return json.dumps([{"file": str(root / f"{name}.py")} for name in names])

    resolve = build_symbol_resolver(
        lambda: tmp_path, runner=runner, find_binary=lambda: _HAVE_BINARY
    )
    assert resolve is not None
    assert resolve("Model.run") == ["a.py", "b.py"]
    assert len(rules) == 1


@pytest.mark.skipif(shutil.which("ast-grep") is None, reason="ast-grep binary not installed")
def test_real_ast_grep_resolves_a_python_module_constant(tmp_path: Path) -> None:
    (tmp_path / "settings.py").write_text(
        "MAX_ITEMS = 5\n\nclass Limits:\n    MIN_ITEMS = 1\n\n"
        "def local_use():\n    local_only = 2\n    return local_only\n",
        encoding="utf-8",
    )

    resolve = build_symbol_resolver(lambda: tmp_path)

    assert resolve is not None
    assert resolve("MAX_ITEMS") == ["settings.py"]
    assert resolve("MIN_ITEMS") == ["settings.py"]
    assert resolve("local_only") == []
