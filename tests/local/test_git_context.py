"""local_pr_context builds a PRContext from real git, no GitHub involved."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import NoReturn

import pytest

from lgtmaybe.local import (
    local_file_reader,
    local_head_file_reader,
    local_pr_context,
    local_repo_root,
)


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)
    return result.stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A git repo on `main` with one base commit, plus a `feature` branch."""
    _git(tmp_path, "init", "-b", "main")
    _git(tmp_path, "config", "user.email", "t@example.com")
    _git(tmp_path, "config", "user.name", "Test")
    # Never sign commits in a throwaway test repo — inheriting a global
    # commit.gpgsign would otherwise fail the fixture in environments that
    # force signing (e.g. a signing server that rejects scratch repos).
    _git(tmp_path, "config", "commit.gpgsign", "false")
    (tmp_path / "app.py").write_text("def f():\n    return 1\n")
    _git(tmp_path, "add", "app.py")
    _git(tmp_path, "commit", "-m", "base")
    _git(tmp_path, "checkout", "-b", "feature")
    return tmp_path


def test_branch_vs_base_captures_committed_change(repo: Path) -> None:
    (repo / "app.py").write_text("def f():\n    return 2\n")
    _git(repo, "commit", "-am", "change")

    ctx = local_pr_context(base="main", working=False, cwd=repo)

    assert "+    return 2" in ctx.diff
    assert ctx.changed_files == ["app.py"]
    assert ctx.head_sha and ctx.base_sha
    assert ctx.pr_number == 0


def test_working_captures_uncommitted_change(repo: Path) -> None:
    (repo / "app.py").write_text("def f():\n    return 99\n")  # not committed

    ctx = local_pr_context(working=True, cwd=repo)

    assert "+    return 99" in ctx.diff
    assert ctx.changed_files == ["app.py"]


def test_branch_vs_base_ignores_uncommitted_when_not_working(repo: Path) -> None:
    (repo / "app.py").write_text("def f():\n    return 99\n")  # working tree only

    ctx = local_pr_context(base="main", working=False, cwd=repo)

    assert ctx.diff == ""
    assert ctx.changed_files == []


# ---------------------------------------------------------------------------
# head text: the branch diff is base...HEAD, so the engine's text must be
# HEAD's blob, never the working tree's
# ---------------------------------------------------------------------------


def test_branch_mode_serves_head_text_not_the_working_tree(repo: Path) -> None:
    """A committed change plus an uncommitted insert above it: the diff is
    base...HEAD, so serving working-tree text shifted every line the context
    expansion pads findings with, garbling the code the model saw."""
    lines = [f"value_{i} = {i}\n" for i in range(1, 36)]
    (repo / "app.py").write_text("".join(lines), encoding="utf-8")
    _git(repo, "commit", "-am", "feat: thirty-five lines")
    lines[29] = "value_30 = 30  # changed\n"  # a committed change at line 30
    (repo / "app.py").write_text("".join(lines), encoding="utf-8")
    _git(repo, "commit", "-am", "feat: change line 30")
    head_text = "".join(lines)
    # An uncommitted insert of 5 lines at the top shifts the working tree.
    (repo / "app.py").write_text("# inserted\n" * 5 + head_text, encoding="utf-8")

    ctx = local_pr_context(base="main", working=False, cwd=repo)

    assert "+value_30 = 30  # changed" in ctx.diff
    assert ctx.file_contents["app.py"] == head_text


def test_branch_mode_notes_a_deleted_file(tmp_path: Path) -> None:
    """A file the branch deletes has no HEAD text to serve, never the stale
    working-tree copy."""
    _git(tmp_path, "init", "-b", "main")
    _git(tmp_path, "config", "user.email", "t@example.com")
    _git(tmp_path, "config", "user.name", "Test")
    _git(tmp_path, "config", "commit.gpgsign", "false")
    (tmp_path / "gone.py").write_text("x = 1\n", encoding="utf-8")
    _git(tmp_path, "add", "gone.py")
    _git(tmp_path, "commit", "-m", "base")  # gone.py exists at the base
    _git(tmp_path, "checkout", "-b", "feature")
    _git(tmp_path, "rm", "gone.py")
    _git(tmp_path, "commit", "-m", "feat: remove gone")
    (tmp_path / "gone.py").write_text("x = 1\n", encoding="utf-8")  # back, untracked

    ctx = local_pr_context(base="main", working=False, cwd=tmp_path)

    assert "gone.py" in ctx.changed_files
    assert "gone.py" not in ctx.file_contents


@pytest.mark.parametrize("mode", ["working", "uncommitted"])
def test_dirty_modes_still_read_the_working_tree(repo: Path, mode: str) -> None:
    """--working and --uncommitted review the worktree, so their head text stays
    the working tree's; only branch mode switched to HEAD's blob."""
    (repo / "app.py").write_text("value_1 = 1\nvalue_2 = 2\n", encoding="utf-8")
    _git(repo, "commit", "-am", "feat: two lines")
    dirty = "# inserted\n" * 5 + "value_1 = 1\nvalue_2 = 2\n"
    (repo / "app.py").write_text(dirty, encoding="utf-8")

    ctx = local_pr_context(working=mode == "working", uncommitted=mode == "uncommitted", cwd=repo)

    assert ctx.file_contents["app.py"] == dirty


def test_head_file_reader_refuses_paths_that_escape_the_root(repo: Path) -> None:
    """The head reader promises the working-tree reader's interface, traversal
    guard included. Git resolves ``HEAD:../x`` against its cwd, so from a
    subdirectory it serves a blob for a climbing path; the reader must refuse
    the path itself, never hand it to git."""
    (repo / "pkg").mkdir()
    (repo.parent / "outside.py").write_text("secret = 1\n", encoding="utf-8")

    read = local_head_file_reader(repo / "pkg")

    assert read("../app.py") is None  # git would serve this one
    assert read("../outside.py") is None


def test_repo_name_from_remote(repo: Path) -> None:
    _git(repo, "remote", "add", "origin", "git@github.com:owner/myrepo.git")
    (repo / "app.py").write_text("def f():\n    return 2\n")
    _git(repo, "commit", "-am", "change")

    ctx = local_pr_context(base="main", working=False, cwd=repo)

    assert ctx.repo == "owner/myrepo"


def test_not_a_git_repo_raises(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="git"):
        local_pr_context(base="main", working=False, cwd=tmp_path)


def test_git_timeout_raises_local_git_error(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A hung git raises the module's own error naming the command; the CLI
    layer converts it into a clean ClickException (asserted at the cli seam)."""
    import lgtmaybe.local as local_mod
    from lgtmaybe.local import LocalGitError

    def hanging_run(*args: object, **kwargs: object) -> NoReturn:
        raise subprocess.TimeoutExpired(cmd=["git"], timeout=120)

    monkeypatch.setattr(local_mod.subprocess, "run", hanging_run)

    # Not a ValueError subclass: this module's `except ValueError` fallbacks
    # (repo root, branch, default base) must degrade on a git failure, never
    # swallow a hung git.
    assert not issubclass(LocalGitError, ValueError)

    with pytest.raises(LocalGitError, match=r"git log --format=%s timed out"):
        local_mod._git(repo, "log", "--format=%s")


def test_default_base_falls_back_to_head_with_no_main_master_or_remote(tmp_path: Path) -> None:
    """A repo with no remote and no main/master branch resolves the base to HEAD
    (an empty comparison) rather than raising — the last link in the fallback
    chain origin/HEAD → origin/main → origin/master → main → master → HEAD."""
    from lgtmaybe.local import default_base

    _git(tmp_path, "init", "-b", "trunk")
    _git(tmp_path, "config", "user.email", "t@example.com")
    _git(tmp_path, "config", "user.name", "Test")
    _git(tmp_path, "config", "commit.gpgsign", "false")
    (tmp_path / "app.py").write_text("x = 1\n")
    _git(tmp_path, "add", "app.py")
    _git(tmp_path, "commit", "-m", "base")

    assert default_base(tmp_path) == "HEAD"


def test_branch_mode_collects_commit_subjects(repo: Path) -> None:
    """Commit names are the CLI's stated intent — the local counterpart to a PR
    title — so the intent lens works without GitHub."""
    (repo / "app.py").write_text("def f():\n    return 2\n")
    _git(repo, "commit", "-am", "feat: return two")
    (repo / "app.py").write_text("def f():\n    return 3\n")
    _git(repo, "commit", "-am", "fix: actually return three")

    ctx = local_pr_context(base="main", working=False, cwd=repo)

    # Newest first, branch commits only — the base commit is not intent.
    assert ctx.commit_messages == ["fix: actually return three", "feat: return two"]
    assert ctx.title == ""  # no PR title locally


def test_working_mode_collects_commit_subjects(repo: Path) -> None:
    """Working mode compares the whole worktree to the base, so the branch's
    commit names are still the stated intent."""
    (repo / "app.py").write_text("def f():\n    return 2\n")
    _git(repo, "commit", "-am", "feat: return two")
    (repo / "app.py").write_text("def f():\n    return 99\n")  # uncommitted on top

    ctx = local_pr_context(working=True, cwd=repo)

    assert ctx.commit_messages == ["feat: return two"]


def test_working_mode_on_base_tip_has_no_commit_subjects(repo: Path) -> None:
    """No commits beyond the base → nothing states an intent; the lens is skipped."""
    (repo / "app.py").write_text("def f():\n    return 99\n")

    ctx = local_pr_context(working=True, cwd=repo)

    assert ctx.commit_messages == []


# ---------------------------------------------------------------------------
# Comparing to the remote primary branch
# ---------------------------------------------------------------------------


@pytest.fixture
def repo_with_remote(tmp_path: Path) -> Path:
    """A clone whose origin/main has advanced past the stale local main.

    origin/HEAD is deliberately unset (as after `git remote add` or cloning an
    empty repo) to exercise the fallback, and the local main is one commit
    behind origin/main — resolving the base to the LOCAL main would be wrong.
    """
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "--bare", str(origin))

    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "remote", "add", "origin", str(origin))
    (repo / "app.py").write_text("def f():\n    return 1\n")
    _git(repo, "add", "app.py")
    _git(repo, "commit", "-m", "base")
    _git(repo, "push", "-u", "origin", "main")
    # origin/main advances; local main resets back to the stale commit.
    (repo / "other.py").write_text("x = 1\n")
    _git(repo, "add", "other.py")
    _git(repo, "commit", "-m", "remote advance")
    _git(repo, "push", "origin", "main")
    _git(repo, "reset", "--hard", "HEAD~1")
    _git(repo, "checkout", "-b", "feature")
    return repo


def test_default_base_prefers_remote_main_over_stale_local_main(
    repo_with_remote: Path,
) -> None:
    """With origin/HEAD unset, the default base must still be the REMOTE primary
    branch — not a stale local main that happens to share its name."""
    repo = repo_with_remote
    (repo / "app.py").write_text("def f():\n    return 2\n")
    _git(repo, "commit", "-am", "feat: change")

    ctx = local_pr_context(working=False, cwd=repo)

    assert ctx.base_sha == _git(repo, "rev-parse", "origin/main")
    assert ctx.base_sha != _git(repo, "rev-parse", "main")
    assert "+    return 2" in ctx.diff


def test_working_mode_compares_worktree_to_remote_main(repo_with_remote: Path) -> None:
    """Working mode reviews the whole worktree against the remote primary branch:
    branch commits AND uncommitted edits, based at the merge-base so commits that
    only exist on origin/main don't show up as reversed changes."""
    repo = repo_with_remote
    (repo / "app.py").write_text("def f():\n    return 2\n")
    _git(repo, "commit", "-am", "feat: committed change")
    (repo / "app.py").write_text("def f():\n    return 2\nEXTRA = True\n")  # uncommitted

    ctx = local_pr_context(working=True, cwd=repo)

    assert "+    return 2" in ctx.diff  # the branch commit is included
    assert "+EXTRA = True" in ctx.diff  # so is the uncommitted edit
    # Based at merge-base(origin/main, HEAD): origin-only commits aren't reversed.
    assert ctx.base_sha == _git(repo, "merge-base", "origin/main", "HEAD")
    assert "other.py" not in ctx.changed_files
    assert ctx.commit_messages == ["feat: committed change"]


def test_working_mode_honours_base_override(repo: Path) -> None:
    """--base still wins in working mode."""
    (repo / "app.py").write_text("def f():\n    return 99\n")

    ctx = local_pr_context(base="main", working=True, cwd=repo)

    assert "+    return 99" in ctx.diff
    assert ctx.base_sha == _git(repo, "rev-parse", "main")


# ---------------------------------------------------------------------------
# --uncommitted: only the working-tree edits, vs HEAD
# ---------------------------------------------------------------------------


def test_uncommitted_reviews_only_uncommitted_changes(repo: Path) -> None:
    """--uncommitted is the narrow view: working-tree edits vs HEAD, with the
    branch's committed changes excluded."""
    (repo / "app.py").write_text("def f():\n    return 2\n")
    _git(repo, "commit", "-am", "feat: return two")
    (repo / "app.py").write_text("def f():\n    return 99\n")  # uncommitted on top

    ctx = local_pr_context(uncommitted=True, cwd=repo)

    assert "+    return 99" in ctx.diff
    assert "+    return 2" not in ctx.diff  # the committed change is excluded
    assert ctx.base_sha == _git(repo, "rev-parse", "HEAD")
    # Uncommitted edits aren't described by any commit message — no stated intent.
    assert ctx.commit_messages == []


def test_working_and_uncommitted_are_mutually_exclusive(repo: Path) -> None:
    with pytest.raises(ValueError, match="mutually exclusive"):
        local_pr_context(working=True, uncommitted=True, cwd=repo)


def test_uncommitted_resolves_head_with_a_single_rev_parse(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """In --uncommitted mode the base and head are both HEAD; resolving it should
    cost one `git rev-parse HEAD` subprocess, not two."""
    import lgtmaybe.local as local_mod

    real_git = local_mod._git
    head_calls = 0

    def counting_git(cwd: Path | None, *args: str) -> str:
        nonlocal head_calls
        if args == ("rev-parse", "HEAD"):
            head_calls += 1
        return real_git(cwd, *args)

    monkeypatch.setattr(local_mod, "_git", counting_git)

    (repo / "app.py").write_text("def f():\n    return 99\n")
    ctx = local_pr_context(uncommitted=True, cwd=repo)

    assert head_calls == 1
    assert ctx.base_sha == ctx.head_sha


def test_local_context_uses_one_diff_and_one_repo_lookup(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import lgtmaybe.local as local_mod

    real_git = local_mod._git
    calls: list[tuple[str, ...]] = []

    def counting_git(cwd: Path | None, *args: str) -> str:
        calls.append(args)
        return real_git(cwd, *args)

    monkeypatch.setattr(local_mod, "_git", counting_git)
    _git(repo, "remote", "add", "origin", "git@github.com:owner/repo.git")
    (repo / "app.py").write_text("def f():\n    return 2\n")
    _git(repo, "commit", "-am", "change")

    ctx = local_pr_context(base="main", working=False, cwd=repo)

    assert ctx.changed_files == ["app.py"]
    assert sum(call[0] == "diff" for call in calls) == 1
    assert calls.count(("rev-parse", "--show-toplevel")) == 1
    assert ("rev-parse", "--is-inside-work-tree") not in calls


# ---------------------------------------------------------------------------
# untracked files — a brand-new file is the most common thing to review locally
# ---------------------------------------------------------------------------


def test_working_includes_a_brand_new_untracked_file(repo: Path) -> None:
    """`git diff` never shows untracked files, so a file you just wrote was
    invisible to --working — the exact case local review exists for."""
    (repo / "brand_new.py").write_text("def g():\n    return 7\n")

    ctx = local_pr_context(working=True, cwd=repo)

    assert "brand_new.py" in ctx.changed_files
    assert "+    return 7" in ctx.diff
    assert "+++ b/brand_new.py" in ctx.diff
    assert ctx.file_contents.get("brand_new.py") == "def g():\n    return 7\n"


def test_uncommitted_includes_a_brand_new_untracked_file(repo: Path) -> None:
    (repo / "brand_new.py").write_text("def g():\n    return 7\n")

    ctx = local_pr_context(uncommitted=True, cwd=repo)

    assert ctx.changed_files == ["brand_new.py"]
    assert "+    return 7" in ctx.diff


def test_untracked_file_in_a_subdirectory_is_repo_relative(repo: Path) -> None:
    """The synthesised patch header must carry the repo-relative path, or every
    finding on it anchors to a path GitHub/the CLI can't resolve."""
    (repo / "pkg").mkdir()
    (repo / "pkg" / "mod.py").write_text("x = 1\n")

    ctx = local_pr_context(uncommitted=True, cwd=repo)

    assert ctx.changed_files == ["pkg/mod.py"]
    assert "+++ b/pkg/mod.py" in ctx.diff


def test_gitignored_file_is_not_reviewed(repo: Path) -> None:
    """Untracked is not the same as unwanted: honour .gitignore."""
    (repo / ".gitignore").write_text("secrets.env\n")
    (repo / "secrets.env").write_text("TOKEN=abc\n")

    ctx = local_pr_context(uncommitted=True, cwd=repo)

    assert "secrets.env" not in ctx.changed_files


def test_branch_mode_ignores_untracked_files(repo: Path) -> None:
    """Branch mode reviews committed history only — an untracked file is not
    part of it."""
    (repo / "brand_new.py").write_text("x = 1\n")

    ctx = local_pr_context(base="main", working=False, cwd=repo)

    assert "brand_new.py" not in ctx.changed_files


def test_untracked_and_tracked_edits_appear_together(repo: Path) -> None:
    (repo / "app.py").write_text("def f():\n    return 99\n")
    (repo / "brand_new.py").write_text("y = 2\n")

    ctx = local_pr_context(uncommitted=True, cwd=repo)

    assert set(ctx.changed_files) == {"app.py", "brand_new.py"}
    assert "+    return 99" in ctx.diff
    assert "+y = 2" in ctx.diff


# ---------------------------------------------------------------------------
# non-ASCII paths — git C-quotes them by default, which is not a real path
# ---------------------------------------------------------------------------


def test_non_ascii_path_is_not_c_quoted(repo: Path) -> None:
    """git's default `core.quotePath` renders `café.py` as `"caf\\303\\251.py"`
    — quotes, octal escapes and all. Left alone, that string is not a path any
    reader can open and not an extension `is_reviewable` recognises, so the file
    is silently dropped from the review."""
    (repo / "café.py").write_text("value = 1\n", encoding="utf-8")
    _git(repo, "add", "café.py")
    _git(repo, "commit", "-m", "feat: accented filename")

    ctx = local_pr_context(base="main", working=False, cwd=repo)

    assert ctx.changed_files == ["café.py"]
    assert "+++ b/café.py" in ctx.diff
    assert ctx.file_contents.get("café.py") == "value = 1\n"


def test_non_ascii_untracked_path_is_not_c_quoted(repo: Path) -> None:
    (repo / "naïve.py").write_text("value = 2\n", encoding="utf-8")

    ctx = local_pr_context(uncommitted=True, cwd=repo)

    assert ctx.changed_files == ["naïve.py"]
    assert "+++ b/naïve.py" in ctx.diff


def test_non_ascii_path_in_working_mode(repo: Path) -> None:
    (repo / "日本語.py").write_text("value = 3\n", encoding="utf-8")
    _git(repo, "add", "日本語.py")
    _git(repo, "commit", "-m", "feat: cjk filename")
    (repo / "日本語.py").write_text("value = 4\n", encoding="utf-8")

    ctx = local_pr_context(working=True, cwd=repo)

    assert ctx.changed_files == ["日本語.py"]
    assert "+value = 4" in ctx.diff


# ---------------------------------------------------------------------------
# running from a subdirectory — git reports repo-relative paths, so must we
# ---------------------------------------------------------------------------


def test_file_contents_populated_when_run_from_a_subdirectory(repo: Path) -> None:
    """`git diff` names paths from the repo root wherever it runs, so resolving
    them against the caller's cwd finds nothing: every file's head text came
    back empty, silently disabling grounding, static analysis, pragmas and
    context expansion for anyone not standing in the repo root."""
    (repo / "pkg").mkdir()
    (repo / "pkg" / "mod.py").write_text("def f():\n    return 1\n")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "feat: nested module")

    ctx = local_pr_context(base="main", working=False, cwd=repo / "pkg")

    assert ctx.changed_files == ["pkg/mod.py"]
    assert ctx.file_contents.get("pkg/mod.py") == "def f():\n    return 1\n"


def test_untracked_files_outside_the_cwd_are_still_found(repo: Path) -> None:
    """`git ls-files --others` lists only what is under the cwd, and names it
    relative to the cwd — both wrong for a review of the whole worktree."""
    (repo / "pkg").mkdir()
    (repo / "pkg" / "nested.py").write_text("x = 1\n")
    (repo / "top.py").write_text("y = 2\n")

    ctx = local_pr_context(uncommitted=True, cwd=repo / "pkg")

    assert set(ctx.changed_files) == {"pkg/nested.py", "top.py"}
    assert "+++ b/pkg/nested.py" in ctx.diff
    assert "+++ b/top.py" in ctx.diff


def test_default_file_reader_resolves_against_the_repo_root(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """With no explicit root the reader means "this repo", not "this directory"."""
    (repo / "pkg").mkdir()
    (repo / "pkg" / "mod.py").write_text("value = 1\n")
    monkeypatch.chdir(repo / "pkg")

    read = local_file_reader()

    assert read("pkg/mod.py") == "value = 1\n"
    assert read("../outside.py") is None


def test_default_repo_root_resolves_from_a_subdirectory(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (repo / "pkg").mkdir()
    monkeypatch.chdir(repo / "pkg")

    assert local_repo_root() == repo


def test_explicit_file_reader_root_is_used_verbatim(tmp_path: Path) -> None:
    """An explicit root is a root, not a hint — the eval harness points this at a
    fixture corpus that is not a git repo of its own."""
    corpus = tmp_path / "corpus"
    (corpus / "migrations").mkdir(parents=True)
    (corpus / "migrations" / "ledger.py").write_text("def pending():\n    return []\n")

    read = local_file_reader(corpus)

    assert read("migrations/ledger.py") == "def pending():\n    return []\n"


def test_repo_name_falls_back_to_the_directory_name_outside_a_repo(tmp_path: Path) -> None:
    """`_repo_name` reuses `local_repo_root`, whose fallback makes it answer for a
    directory git knows nothing about instead of raising."""
    from lgtmaybe.local import _repo_name

    assert _repo_name(tmp_path) == tmp_path.name


# ---------------------------------------------------------------------------
# The user's git config cannot reshape the diff we parse
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("diff.noprefix", "true"),
        ("diff.mnemonicPrefix", "true"),  # working mode renders `c/a.py w/a.py`
        ("color.diff", "always"),
        ("diff.external", "true"),  # an external diff tool replaces the patch
    ],
)
@pytest.mark.parametrize("mode", ["branch", "working", "uncommitted"])
def test_user_diff_config_does_not_change_the_patch_shape(
    repo: Path, monkeypatch: pytest.MonkeyPatch, key: str, value: str, mode: str
) -> None:
    """Every changed path parses out of the patch whatever the user's ~/.gitconfig says.

    The parser reads `a/<path> b/<path>` headers of plain text; a prefix, colour
    or external-diff setting used to leave ``changed_files`` empty, which left
    every finding unanchored.
    """
    if mode == "branch":
        (repo / "app.py").write_text("def f():\n    return 2\n")
        _git(repo, "commit", "-am", "change")
    else:
        (repo / "app.py").write_text("def f():\n    return 2\n")
    (repo / "new.py").write_text("x = 1\n")  # untracked: the --no-index path

    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", key)
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", value)

    ctx = local_pr_context(
        base="main" if mode == "branch" else None,
        working=mode == "working",
        uncommitted=mode == "uncommitted",
        cwd=repo,
    )

    expected = ["app.py"] if mode == "branch" else ["app.py", "new.py"]
    assert ctx.changed_files == expected
    assert "+    return 2" in ctx.diff
    assert "\x1b[" not in ctx.diff


@pytest.mark.parametrize("mode", ["branch", "working", "uncommitted"])
def test_a_textconv_filter_cannot_rewrite_the_patch_content(
    repo: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    """Porcelain `git diff` runs `diff.<driver>.textconv` by default, so a user's
    filter rewrote the hunk lines the review saw, untracked files included."""
    if mode == "branch":
        (repo / "app.py").write_text("def f():\n    return 2\n")
        _git(repo, "commit", "-am", "change")
    else:
        (repo / "app.py").write_text("def f():\n    return 2\n")
    (repo / "new.py").write_text("x = 1\n")
    # Untracked, so it never shows up as a changed file itself.
    (repo / ".git" / "info").mkdir(exist_ok=True)
    (repo / ".git" / "info" / "attributes").write_text("*.py diff=shout\n")

    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "diff.shout.textconv")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "tr a-z A-Z <")

    ctx = local_pr_context(
        base="main" if mode == "branch" else None,
        working=mode == "working",
        uncommitted=mode == "uncommitted",
        cwd=repo,
    )

    assert "+    return 2" in ctx.diff
    assert "RETURN" not in ctx.diff


@pytest.mark.parametrize("working", [False, True])
def test_unknown_base_names_the_ref_and_the_fix(repo: Path, working: bool) -> None:
    # Raw `git rev-parse` output advises `--`, which lgtmaybe cannot take.
    with pytest.raises(ValueError) as excinfo:
        local_pr_context(base="nope-branch", working=working, cwd=repo)

    message = str(excinfo.value)
    assert "base ref 'nope-branch' not found" in message
    assert "git fetch" in message
    assert "ambiguous argument" not in message


def test_annotated_base_tag_records_the_commit_id(repo: Path) -> None:
    _git(repo, "tag", "-a", "--no-sign", "release", "-m", "release")

    ctx = local_pr_context(base="release", cwd=repo)

    assert ctx.base_sha == _git(repo, "rev-parse", "HEAD")


@pytest.mark.parametrize("working", [False, True])
def test_base_ref_is_data_even_when_it_looks_like_a_git_option(repo: Path, working: bool) -> None:
    _git(repo, "update-ref", "refs/heads/-topic", "HEAD")
    (repo / "app.py").write_text("x = 2\n", encoding="utf-8")
    _git(repo, "commit", "-am", "change")

    ctx = local_pr_context(base="-topic", working=working, cwd=repo)

    assert ctx.changed_files == ["app.py"]
    assert ctx.commit_messages == ["change"]


def test_default_base_still_falls_back_to_head_before_first_commit(tmp_path: Path) -> None:
    from lgtmaybe.local import default_base

    _git(tmp_path, "init", "-b", "trunk")
    assert default_base(tmp_path) == "HEAD"


@pytest.mark.skipif(sys.platform == "win32", reason="Windows forbids this file name")
def test_a_name_git_still_quotes_arrives_as_the_real_path(repo: Path) -> None:
    """core.quotePath=false leaves a double quote quoted. The added line
    "++ b/uv.lock" is file content and must not become the path."""
    path = 'app".py'
    text = '"""\n++ b/uv.lock\n"""\nvalue = 1\n'
    (repo / path).write_text(text, encoding="utf-8")
    _git(repo, "add", path)
    _git(repo, "commit", "-m", "feat: add a quoted name")

    ctx = local_pr_context(base="main", working=False, cwd=repo)

    assert ctx.changed_files == [path]
    assert ctx.file_contents.get(path) == text
