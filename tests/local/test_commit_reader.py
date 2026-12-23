"""A branch review reads the code it asks for from the commit under review.

The diff and head text of a branch review come from HEAD. A file the auditor asks
for later must come from that same commit, not from uncommitted edits or from a
commit made while the model was answering.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

import lgtmaybe.cli as cli
from lgtmaybe.core.models import ProviderResult, ReflectionResult, ReviewFinding, Severity
from lgtmaybe.local import local_commit_file_reader
from tests.conftest import make_cfg
from tests.fakes import FakeProvider


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True, encoding="utf-8"
    )
    return result.stdout.strip()


def _write(root: Path, path: str, text: str) -> None:
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8", newline="\n")


def _symlink(link: Path, target: str) -> None:
    try:
        link.symlink_to(Path(target))
    except OSError:
        pytest.skip("symlinks unavailable on this platform")


def _init(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init", "-b", "main")
    _git(path, "config", "user.email", "t@example.com")
    _git(path, "config", "user.name", "Test")
    _git(path, "config", "commit.gpgsign", "false")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """`app.py` on main, and a feature branch that adds a caller of it."""
    root = tmp_path / "repo"
    _init(root)
    _write(root, ".gitignore", ".env\n")
    _write(root, "app.py", "def f():\n    return 1\n")
    _git(root, "add", ".")
    _git(root, "commit", "-m", "base")
    _git(root, "checkout", "-b", "feature")
    _write(root, "caller.py", "from app import f\n\nvalue = f() + 1\n")
    _git(root, "add", "caller.py")
    _git(root, "commit", "-m", "call f")
    return root


def _head(repo: Path) -> str:
    return _git(repo, "rev-parse", "HEAD")


class _AsksForApp(FakeProvider):
    """An auditor that asks for `app.py`, which is edited before the answer arrives."""

    def __init__(self, repo: Path, *, commit: bool) -> None:
        super().__init__(
            findings=[
                ReviewFinding(
                    path="caller.py",
                    line=3,
                    severity=Severity.high,
                    title="Wrong total",
                    body="f() already adds one.",
                    failure_scenario="Calling f() returns 2, so value is 3 instead of 2.",
                    anchor="value = f() + 1",
                )
            ]
        )
        self._repo = repo
        self._commit = commit
        self.audits: list[str] = []

    def complete(self, messages: Any, model: str, **opts: Any) -> ProviderResult:
        if opts.get("response_format") is not ReflectionResult:
            return super().complete(messages, model, **opts)
        self.audits.append("\n".join(str(m["content"]) for m in messages))
        verdict: dict[str, Any] = {"index": 0, "keep": True, "confidence": 9}
        if len(self.audits) == 1:
            _write(self._repo, "app.py", "def f():\n    return 42\n")
            if self._commit:
                _git(self._repo, "commit", "-am", "later edit")
            verdict = {"index": 0, "keep": False, "needs": ["app.py"]}
        text = json.dumps({"verdicts": [verdict]})
        return ProviderResult(text=text, input_tokens=1, output_tokens=1)


@pytest.mark.parametrize(
    ("mode", "commit", "shown", "hidden"),
    [
        ("branch", False, "return 1", "return 42"),
        ("branch", True, "return 1", "return 42"),
        ("working", False, "return 42", "return 1"),
    ],
)
def test_the_auditor_sees_the_reviewed_version_of_a_file_it_asks_for(
    repo: Path, monkeypatch: pytest.MonkeyPatch, mode: str, commit: bool, shown: str, hidden: str
) -> None:
    provider = _AsksForApp(repo, commit=commit)
    monkeypatch.setattr(cli, "build_provider", lambda *args, **kwargs: provider)
    monkeypatch.chdir(repo)

    findings, _summary = cli.run_local_review(
        make_cfg(categories=["correctness"], reflect=True),
        cli.RuntimeOptions(),
        base="main",
        working=mode == "working",
    )

    assert [f.title for f in findings] == ["Wrong total"]
    assert len(provider.audits) == 2
    assert f"{shown}\n" in provider.audits[1]
    assert f"{hidden}\n" not in provider.audits[1]


def test_reads_the_commit_whatever_the_worktree_holds(repo: Path) -> None:
    read = local_commit_file_reader(_head(repo), repo)
    _write(repo, "draft.py", "x = 1\n")
    _write(repo, ".env", "SALT=dummy-not-a-real-value\n")
    _git(repo, "rm", "app.py")

    assert read("app.py") == "def f():\n    return 1\n"
    assert read("./caller.py") == "from app import f\n\nvalue = f() + 1\n"
    for path in ("draft.py", ".env", "missing.py", ".git/HEAD", "."):
        assert read(path) is None


def test_refuses_a_path_that_leaves_the_commit(repo: Path) -> None:
    _write(repo.parent, "outside.py", "x = 1\n")
    read = local_commit_file_reader(_head(repo), repo)

    assert read("../outside.py") is None
    assert read(str(repo / "app.py")) is None
    # One path per request: a second line would name any object in the repository.
    assert read("missing.py\nHEAD:app.py") is None
    assert read("app.py\nHEAD:caller.py") is None
    assert read("app.py\0") is None


def test_a_path_is_never_taken_for_another_object(repo: Path) -> None:
    # Git can read a name ending in `-g<hex>` as `git describe` output, which names
    # any object: here a file that was added once, and never committed.
    _write(repo, "secret.txt", "SALT=dummy-not-a-real-value\n")
    blob = _git(repo, "hash-object", "-w", "secret.txt")
    read = local_commit_file_reader(_head(repo), repo)

    for path in (
        f"x-g{blob[:4]}",
        f"x-g{blob[:7]}",
        f"pkg/x-g{blob}",
        f"x-g{blob[:7]}^{{}}",
        f"x-g{blob[:7]}~0",
    ):
        assert read(path) is None

    _write(repo, "run-gc", "x = 1\n")  # too short to be a hash
    _git(repo, "add", "run-gc")
    _git(repo, "commit", "-m", "script")
    assert local_commit_file_reader(_head(repo), repo)("run-gc") == "x = 1\n"


def test_an_impossible_path_is_a_missing_file(repo: Path) -> None:
    read = local_commit_file_reader(_head(repo), repo)

    assert read("a" * 300 + "/x.py") is None
    assert read("a/" * 3000 + "x.py") is None


def test_follows_a_link_as_it_was_committed(repo: Path) -> None:
    _write(repo.parent, "outside.py", "x = 1\n")
    _symlink(repo / "alias.py", "app.py")
    _symlink(repo / "escape.py", "../outside.py")
    _git(repo, "add", "alias.py", "escape.py")
    _git(repo, "commit", "-m", "links")
    read = local_commit_file_reader(_head(repo), repo)
    (repo / "alias.py").unlink()
    _symlink(repo / "alias.py", "caller.py")

    assert read("alias.py") == "def f():\n    return 1\n"
    assert read("escape.py") is None


def _add_submodule(repo: Path, folder: str) -> None:
    library = repo.parent / "library"
    _init(library)
    _write(library, ".gitignore", ".env\n")
    _write(library, "pkg/lib.py", "v = 1\n")
    _write(library, "draft.py", "v = 3\n")
    _symlink(library / "climb.py", "../draft.py")
    _git(library, "add", ".")
    _git(library, "commit", "-m", "lib")
    _git(repo, "-c", "protocol.file.allow=always", "submodule", "add", str(library), folder)
    _git(repo, "commit", "-m", "add library")


@pytest.mark.parametrize("folder", ["vendor", "third/lib"])
def test_reads_a_submodule_at_the_commit_the_branch_records(repo: Path, folder: str) -> None:
    _add_submodule(repo, folder)
    read = local_commit_file_reader(_head(repo), repo)
    _write(repo, f"{folder}/.env", "SALT=dummy-not-a-real-value\n")
    _write(repo, f"{folder}/pkg/draft.py", "x = 1\n")
    _write(repo, f"{folder}/pkg/lib.py", "v = 2\n")
    assert read(f"{folder}/pkg/lib.py") == "v = 1\n"
    _git(
        repo / folder,
        "-c",
        "user.email=t@example.com",
        "-c",
        "user.name=Test",
        "-c",
        "commit.gpgsign=false",
        "commit",
        "-am",
        "later",
    )

    assert read(f"{folder}/pkg/lib.py") == "v = 1\n"
    for name in (".env", "pkg/draft.py", "pkg/missing.py", "pkg"):
        assert read(f"{folder}/{name}") is None


def test_a_submodule_opens_no_path_outside_it(repo: Path) -> None:
    _add_submodule(repo, "third/lib")
    _write(repo, "third/draft.py", "x = 1\n")
    _write(repo, "third/own/draft.py", "x = 1\n")
    read = local_commit_file_reader(_head(repo), repo)

    paths = ("third/own/draft.py", "third/lib/../draft.py", "third/lib/climb.py", "third/draft.py")
    for path in paths:
        assert read(path) is None


def test_a_submodule_that_is_not_checked_out_reads_as_missing(repo: Path) -> None:
    # In an empty folder git answers from the repository around it.
    _git(repo, "update-index", "--add", "--cacheinfo", f"160000,{_head(repo)},empty")
    _git(repo, "update-index", "--add", "--cacheinfo", f"160000,{_head(repo)},loop")
    _git(repo, "commit", "-m", "submodules")
    read = local_commit_file_reader(_head(repo), repo)
    (repo / "empty").mkdir()
    assert read("empty/app.py") is None

    _symlink(repo / "loop", "loop")
    assert read("loop/app.py") is None


def test_a_nested_repository_the_commit_does_not_record_is_not_a_submodule(repo: Path) -> None:
    _write(repo, "nested/kept.py", "y = 1\n")
    _git(repo, "add", "nested")
    _git(repo, "commit", "-m", "nested")
    _init(repo / "nested")
    _write(repo, "nested/draft.py", "x = 1\n")
    read = local_commit_file_reader(_head(repo), repo)

    assert read("nested/kept.py") == "y = 1\n"
    assert read("nested/draft.py") is None
