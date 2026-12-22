"""The working-tree readers never hand a model what git keeps out of the repository.

Ignored files (a local ``.env``) and git's own metadata (a remote URL with
credentials in ``.git/config``) are never part of a diff. A reader that opens a
file by path must not add them back, whether the path is named directly or
reached through a symlink committed on the branch under review.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from lgtmaybe.local import local_file_reader, local_pr_context

SECRET = "SESSION_SALT=dummy-not-a-real-value\n"


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=repo, check=True, capture_output=True, text=True, encoding="utf-8"
    )
    return result.stdout.strip()


def _write(root: Path, path: str, text: str) -> None:
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def _symlink(link: Path, target: str, *, directory: bool = False) -> None:
    try:
        # Windows cannot follow a link stored with "/".
        link.symlink_to(Path(target), target_is_directory=directory)
    except OSError:
        pytest.skip("symlinks unavailable on this platform")


def _init(path: Path, *extra: str) -> None:
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init", "-b", "main", *extra)
    _git(path, "config", "user.email", "t@example.com")
    _git(path, "config", "user.name", "Test")
    _git(path, "config", "commit.gpgsign", "false")


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    _init(root)
    _write(root, ".gitignore", ".env\nprivate/\n*.local\n")
    _write(root, "app.py", "x = 1\n")
    _git(root, "add", ".gitignore", "app.py")
    _git(root, "commit", "-m", "base")
    _git(root, "remote", "add", "origin", "https://user:dummy-password@host.invalid/o/r.git")
    _write(root, ".env", SECRET)
    _write(root, "private/key.txt", SECRET)
    return root


@pytest.mark.parametrize(
    "path",
    [".env", "private/key.txt", "./.env", "private/../.env", ".git/config", ".git/HEAD"],
)
def test_an_ignored_file_or_git_metadata_reads_as_missing(repo: Path, path: str) -> None:
    assert local_file_reader(repo)(path) is None


def test_an_absolute_path_to_an_ignored_file_reads_as_missing(repo: Path) -> None:
    assert local_file_reader(repo)(str(repo / ".env")) is None


def test_tracked_and_new_unignored_files_are_still_read(repo: Path) -> None:
    _write(repo, "new.py", "y = 2\n")
    _write(repo, "sub dir/naïve #1 [x].py", "z = 3\n")

    read = local_file_reader(repo)

    assert read("app.py") == "x = 1\n"
    assert read("new.py") == "y = 2\n"
    assert read("sub dir/naïve #1 [x].py") == "z = 3\n"


def test_an_ignored_file_that_was_committed_anyway_is_read(repo: Path) -> None:
    _write(repo, "settings.local", "kept = True\n")
    _git(repo, "add", "--force", "settings.local")

    assert local_file_reader(repo)("settings.local") == "kept = True\n"


@pytest.mark.parametrize("target", [".env", "private/key.txt", ".git/config"])
def test_a_committed_symlink_does_not_lead_to_a_withheld_file(repo: Path, target: str) -> None:
    _symlink(repo / "notes.py", target)
    _git(repo, "add", "notes.py")

    assert local_file_reader(repo)("notes.py") is None


def test_a_symlinked_directory_does_not_lead_to_a_withheld_file(repo: Path) -> None:
    _symlink(repo / "docs", "private", directory=True)

    assert local_file_reader(repo)("docs/key.txt") is None


def test_a_symlink_to_a_tracked_file_is_still_read(repo: Path) -> None:
    _symlink(repo / "alias.py", "app.py")

    assert local_file_reader(repo)("alias.py") == "x = 1\n"


@pytest.mark.parametrize("mode", ["working", "uncommitted"])
def test_a_worktree_review_does_not_load_a_symlinks_ignored_target(repo: Path, mode: str) -> None:
    _symlink(repo / "notes.py", ".env")

    ctx = local_pr_context(cwd=repo, **{mode: True})

    assert "notes.py" in ctx.changed_files
    assert "notes.py" not in ctx.file_contents
    if os.name != "nt":  # git writes the link's target path, not the text behind it
        assert "dummy-not-a-real-value" not in ctx.diff


def test_a_linked_worktree_applies_the_same_rules(repo: Path, tmp_path: Path) -> None:
    """There ``.git`` is a file that points at the main repository."""
    linked = tmp_path / "linked"
    _git(repo, "worktree", "add", str(linked))
    _write(linked, ".env", SECRET)

    read = local_file_reader(linked)

    assert read(".git") is None
    assert read(".env") is None
    assert read("app.py") == "x = 1\n"


def test_a_separate_git_directory_inside_the_worktree_is_withheld(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    _init(root, "--separate-git-dir", str(root / "metadata"))
    _write(root, "app.py", "x = 1\n")

    read = local_file_reader(root)

    assert read("metadata/config") is None
    assert read("app.py") == "x = 1\n"


def test_a_tracked_file_in_a_submodule_is_still_read(repo: Path, tmp_path: Path) -> None:
    library = tmp_path / "library"
    _init(library)
    _write(library, ".gitignore", ".env\n")
    _write(library, "lib.py", "v = 1\n")
    _git(library, "add", ".gitignore", "lib.py")
    _git(library, "commit", "-m", "lib")
    _git(repo, "-c", "protocol.file.allow=always", "submodule", "add", str(library), "vendor")
    _write(repo, "vendor/.env", SECRET)

    read = local_file_reader(repo)

    assert read("vendor/lib.py") == "v = 1\n"
    assert read("vendor/.env") is None


def test_a_reader_rooted_below_the_top_level_honours_the_ignore_rules(repo: Path) -> None:
    _write(repo, "pkg/mod.py", "a = 1\n")
    _write(repo, "pkg/.env", SECRET)

    read = local_file_reader(repo / "pkg")

    assert read("mod.py") == "a = 1\n"
    assert read(".env") is None


def test_nothing_is_read_when_git_cannot_list_the_repository(repo: Path) -> None:
    """Without the listing there is no telling what is ignored."""
    (repo / ".git" / "index").write_bytes(b"not an index")

    read = local_file_reader(repo)

    assert read("app.py") is None
    assert read(".env") is None


def test_outside_a_repository_every_file_but_git_metadata_is_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))
    _write(tmp_path, "plain.txt", "plain\n")
    _write(tmp_path, "nested/.git/config", SECRET)

    read = local_file_reader(tmp_path)

    assert read("plain.txt") == "plain\n"
    assert read("nested/.git/config") is None


@pytest.mark.skipif(os.name != "nt", reason="Windows path separators and case")
def test_windows_separators_and_case_do_not_change_the_answer(repo: Path) -> None:
    _write(repo, "pkg/mod.py", "a = 1\n")

    read = local_file_reader(repo)

    assert read("PKG\\Mod.py") == "a = 1\n"
    assert read(".ENV") is None
    assert read(".GIT\\config") is None
