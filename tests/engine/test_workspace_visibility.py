"""Readers of workspace files keep what git ignores out of the prompts.

Feature completeness walks the tree, related-test discovery reads the files a
search names, and the spec lens and directory rules read named files. In a
local review all of them see the developer's own checkout, ignored files
included.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from lgtmaybe.core.models import DirectoryRule, PRContext, ReviewConfig
from lgtmaybe.engine import LLMReviewEngine, feature_completeness, related_tests, worktree
from lgtmaybe.engine.directory import load_context_files
from lgtmaybe.engine.feature_completeness import Member, NewMember, find_sites
from lgtmaybe.engine.specs import SpecBundle, SpecSystem, load_spec_files
from tests.conftest import make_cfg
from tests.fakes import FakeProvider

SIBLINGS = ("openai", "bedrock", "vertex", "azure", "ollama")


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


def _write(root: Path, path: str, text: str) -> None:
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def _symlink(link: Path, target: str) -> None:
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        link.symlink_to(Path(target))  # Windows cannot follow a link stored with "/"
    except OSError:
        pytest.skip("symlinks unavailable on this platform")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-b", "main")
    _write(tmp_path, ".gitignore", "local_*\n.env\n")
    _write(tmp_path, ".env", "SESSION_SALT=dummy-not-a-real-value\n")
    return tmp_path


def test_sibling_sites_skip_ignored_files(repo: Path) -> None:
    text = "".join(f"{name} = 1\n" for name in SIBLINGS)
    _write(repo, "registry.py", text)
    _write(repo, "local_settings.py", text)
    member = NewMember(
        member=Member("zai", "zai"),
        path="providers.py",
        line=1,
        siblings=tuple(Member(n, n) for n in SIBLINGS),
    )

    sites = find_sites([member], repo, changed_files=("providers.py",))

    assert [site.path for site in sites] == ["registry.py"]


class _Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


def test_a_slow_git_listing_stays_inside_the_scan_budget(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _write(repo, "registry.py", "".join(f"{name} = 1\n" for name in SIBLINGS))
    member = NewMember(
        member=Member("zai", "zai"),
        path="providers.py",
        line=1,
        siblings=tuple(Member(n, n) for n in SIBLINGS),
    )
    clock = _Clock()
    timeouts: list[float] = []
    real_run = subprocess.run

    def slow_run(argv: list[str], *, timeout: float, **kwargs: Any) -> Any:
        """Git that needs four seconds per command."""
        timeouts.append(timeout)
        clock.now += min(4.0, timeout)
        if timeout < 4.0:
            raise subprocess.TimeoutExpired(argv, timeout)
        return real_run(argv, timeout=60, **kwargs)

    monkeypatch.setattr(worktree.subprocess, "run", slow_run)

    sites = find_sites([member], repo, changed_files=(), max_seconds=5.0, clock=clock)

    assert sites == []
    assert timeouts == [5.0, 1.0]
    assert clock.now == 5.0


def test_a_git_timeout_is_not_taken_for_a_folder_without_a_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``GIT_DIR`` can name a repository that leaves no ``.git`` in the tree."""
    _write(tmp_path, "notes.py", "x = 1\n")
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "elsewhere"))

    def hang(argv: list[str], *, timeout: float, **_kwargs: Any) -> Any:
        raise subprocess.TimeoutExpired(argv, timeout)

    monkeypatch.setattr(worktree.subprocess, "run", hang)
    target = tmp_path.resolve() / "notes.py"

    assert not worktree.readable_filter(tmp_path.resolve())(target)
    assert not worktree.readable_filter(tmp_path.resolve(), remaining=lambda: 0.0)(target)


def test_ignored_files_count_against_the_scan_budget(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    text = "".join(f"{name} = 1\n" for name in SIBLINGS)
    for i in range(10):
        _write(repo, f"local_{i}.py", text)
    _write(repo, "registry.py", text)
    member = NewMember(
        member=Member("zai", "zai"),
        path="providers.py",
        line=1,
        siblings=tuple(Member(n, n) for n in SIBLINGS),
    )
    clock = _Clock()
    checked: list[str] = []
    real_filter = worktree.readable_filter

    def slow_filter(root: Path, **kwargs: Any) -> Callable[[Path], bool]:
        readable = real_filter(root, **kwargs)

        def check(target: Path) -> bool:
            checked.append(target.name)
            clock.now += 2.0
            return readable(target)

        return check

    monkeypatch.setattr(feature_completeness, "readable_filter", slow_filter)

    sites = find_sites([member], repo, changed_files=(), max_seconds=5.0, clock=clock)

    assert sites == []
    assert len(checked) == 3


def test_the_related_tests_reader_withholds_ignored_files(repo: Path) -> None:
    _write(repo, "local_test_data.py", "SALT = 'dummy'\n")
    _write(repo, "tests/test_app.py", "def test_app(): ...\n")
    corpus = related_tests.build_reference_corpus(lambda: repo, find_binary=lambda: "ast-grep")
    assert corpus is not None

    assert corpus.read("local_test_data.py") is None
    assert corpus.read("tests/test_app.py") == "def test_app(): ...\n"


def test_a_spec_symlinked_to_an_ignored_file_is_not_loaded(repo: Path) -> None:
    _symlink(repo / "specs/thing/spec.md", "../../.env")
    _write(repo, "specs/thing/plan.md", "the plan\n")
    bundle = SpecBundle(
        system=SpecSystem.speckit,
        slug="thing",
        root="specs/thing",
        files=("specs/thing/spec.md", "specs/thing/plan.md"),
    )

    loaded = load_spec_files([bundle], root=repo, head_texts={}, budget_tokens=10_000)

    assert loaded == {"specs/thing/plan.md": "the plan\n"}


def test_a_context_file_symlinked_to_an_ignored_file_is_not_loaded(repo: Path) -> None:
    _symlink(repo / "CONVENTIONS.md", ".env")

    assert load_context_files(_rule("CONVENTIONS.md"), repo) == {}


@pytest.mark.parametrize("path", [".env", ".git/config"])
def test_a_rule_cannot_name_an_ignored_file_or_git_metadata(repo: Path, path: str) -> None:
    """In a local review the reviewed branch can write the rules."""
    assert load_context_files(_rule(path), repo) == {}


def test_a_rule_still_loads_a_file_git_does_not_ignore(repo: Path) -> None:
    _write(repo, "CONVENTIONS.md", "tabs, never spaces\n")

    assert load_context_files(_rule("CONVENTIONS.md"), repo) == {
        "CONVENTIONS.md": "tabs, never spaces\n"
    }


def test_an_ignored_spec_is_still_loaded(repo: Path) -> None:
    _write(repo, "specs/local_thing/spec.md", "the spec\n")
    bundle = SpecBundle(
        system=SpecSystem.speckit,
        slug="local_thing",
        root="specs/local_thing",
        files=("specs/local_thing/spec.md",),
    )

    loaded = load_spec_files([bundle], root=repo, head_texts={}, budget_tokens=10_000)

    assert loaded == {"specs/local_thing/spec.md": "the spec\n"}


def _rule(context_file: str) -> ReviewConfig:
    return ReviewConfig(
        provider="ollama",
        model="m",
        directory_rules=[DirectoryRule(paths=["**/*.py"], context_files=[context_file])],
    )


def _prompts(repo: Path, cfg: ReviewConfig, *, pr_number: int) -> str:
    provider = FakeProvider()
    ctx = PRContext(
        diff=(
            "diff --git a/app.py b/app.py\n--- a/app.py\n+++ b/app.py\n"
            "@@ -1 +1 @@\n-x = 1\n+x = 2\n"
        ),
        changed_files=["app.py"],
        base_sha="base",
        head_sha="head",
        repo="owner/repo",
        pr_number=pr_number,
    )
    LLMReviewEngine(provider, workspace_root=repo).review(ctx, cfg)
    return str([call["messages"] for call in provider.calls])


@pytest.mark.parametrize("pr_number", [0, 7])
def test_only_a_local_review_withholds_an_ignored_folder_named_in_spec_paths(
    repo: Path, pr_number: int
) -> None:
    _write(repo, "local_notes/task/plan.md", "the private plan\n")
    cfg = make_cfg(spec_paths=["local_notes/*"])

    assert ("the private plan" in _prompts(repo, cfg, pr_number=pr_number)) is (pr_number != 0)


def test_a_folder_named_in_spec_paths_is_read_when_git_does_not_ignore_it(repo: Path) -> None:
    _write(repo, "design/task/plan.md", "the shared plan\n")

    assert "the shared plan" in _prompts(repo, make_cfg(spec_paths=["design/*"]), pr_number=0)


def test_a_hosted_review_reads_its_trusted_files_when_git_refuses_the_checkout(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The Action's container runs as a user that does not own the workspace."""
    _write(repo, "CONVENTIONS.md", "tabs, never spaces\n")
    _write(repo, "docs/plan.md", "the linked plan\n")
    _symlink(repo / ".kiro/specs/thing/design.md", "../../../docs/plan.md")
    cfg = make_cfg(directory_rules=[DirectoryRule(context_files=["CONVENTIONS.md"])])
    monkeypatch.setenv("GIT_TEST_ASSUME_DIFFERENT_OWNER", "1")

    prompts = _prompts(repo, cfg, pr_number=7)

    assert "tabs, never spaces" in prompts
    assert "the linked plan" in prompts


def test_a_requested_path_differing_only_in_case_reaches_the_tracked_file(repo: Path) -> None:
    """macOS volumes fold case while os.path.normcase does not; the tracked
    file is still the one asked for."""
    probe = repo / "CaseProbe.tmp"
    probe.write_text("x", encoding="utf-8")
    case_insensitive = (repo / "caseprobe.tmp").exists()
    probe.unlink()
    if not case_insensitive:
        pytest.skip("case-sensitive filesystem")
    _write(repo, "docs/Guide.md", "content\n")

    visible = worktree.readable_filter(repo)

    assert (repo / "docs/guide.md").exists()
    assert visible((repo / "docs/guide.md").resolve())
