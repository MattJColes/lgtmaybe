"""Which working-tree files may be read into a prompt.

A checkout holds more than the repository does: files git ignores, such as a
local ``.env``, and git's own metadata, whose config can carry a remote URL
with credentials. A diff never includes either, so a reader that opens files by
path must not add them back.

The answer is judged on the resolved target, never the requested name: the
branch under review can commit a symlink that points at an ignored file.
"""

from __future__ import annotations

import functools
import os
import subprocess
from collections.abc import Callable
from pathlib import Path

from lgtmaybe.core.logging import get_logger

from .retrieve import FileFetcher, local_file_fetcher

_log = get_logger(__name__)

# Caps a hung git, not a slow one.
_GIT_TIMEOUT = 120


def worktree_file_fetcher(root: Path) -> FileFetcher:
    """A ``local_file_fetcher`` for paths a model, a diff, a search or a rule names.

    Reads only files git tracks (submodules included) or would add (untracked
    and not ignored), and nothing inside a git directory.
    """
    resolved_root = root.resolve()
    read = local_file_fetcher(resolved_root)
    visible = readable_filter(resolved_root)

    def fetch(path: str) -> str | None:
        target = _resolve(resolved_root, path)
        if target is None or not visible(target):
            return None
        return read(str(target))

    return fetch


def symlink_safe_file_fetcher(root: Path) -> FileFetcher:
    """A ``local_file_fetcher`` for spec files in one of the known spec layouts.

    Such a spec is read even when git ignores it, because a developer may keep
    specs out of the repository. A symlink is followed only to a file
    ``worktree_file_fetcher`` would read.
    """
    resolved_root = root.resolve()
    read = local_file_fetcher(resolved_root)
    visible = readable_filter(resolved_root)

    def fetch(path: str) -> str | None:
        target = _resolve(resolved_root, path)
        if target is None:
            return None
        named = Path(os.path.normpath(resolved_root / path))
        if target != named and not visible(target):
            return None
        return read(str(target))

    return fetch


def _resolve(root: Path, path: str) -> Path | None:
    """The file *path* really leads to, or None for a symlink loop or OS error."""
    try:
        return (root / path).resolve()
    except (OSError, RuntimeError):
        return None


def readable_filter(
    root: Path, *, remaining: Callable[[], float] | None = None
) -> Callable[[Path], bool]:
    """Whether the file at a resolved path under *root* may be read.

    Git is asked once, on first use, however many files are then checked.
    Outside a git repository there are no ignore rules, so everything under
    *root* but git metadata qualifies. Inside one that git cannot list, nothing
    does, because there is no telling what is ignored. *remaining* gives the
    seconds a caller on a time budget has left, which then caps each git command.
    """

    def git(*args: str) -> bytes | None:
        left = _GIT_TIMEOUT if remaining is None else min(_GIT_TIMEOUT, remaining())
        return _git(root, *args, timeout=left) if left > 0 else None

    @functools.cache
    def listing() -> tuple[frozenset[str] | None, list[Path]]:
        """The readable paths (None outside a repository) and git directories."""
        # GIT_DIR can name a repository that leaves no ``.git`` in the tree.
        if "GIT_DIR" not in os.environ and not any(
            (folder / ".git").exists() for folder in (root, *root.parents)
        ):
            return None, []
        tracked = git("ls-files", "-z", "--cached", "--recurse-submodules")
        untracked = git("ls-files", "-z", "--others", "--exclude-standard")
        git_dirs = git("rev-parse", "--git-dir", "--git-common-dir")
        if tracked is None or untracked is None or git_dirs is None:
            _log.warning("git could not list the repository; not reading its files")
            return frozenset(), []
        names = frozenset(
            os.path.normcase(os.fsdecode(name))
            for name in (tracked + untracked).split(b"\0")
            if name
        )
        # A git directory inside the worktree need not be called ``.git``
        # (``--separate-git-dir``), and git would list its files as untracked.
        # One that holds the worktree instead (a bare clone with worktrees
        # inside it) says nothing about the files here.
        inside = [(root / os.fsdecode(line)).resolve() for line in git_dirs.splitlines()]
        return names, [folder for folder in inside if folder != root and root in folder.parents]

    def visible(target: Path) -> bool:
        if not target.is_relative_to(root):
            return False
        relative = target.relative_to(root)
        if any(part.casefold() == ".git" for part in relative.parts):
            return False
        names, git_dirs = listing()
        if any(target.is_relative_to(folder) for folder in git_dirs):
            return False
        # normcase folds case and separators on Windows and is a no-op elsewhere.
        return names is None or os.path.normcase(relative.as_posix()) in names

    return visible


def _git(root: Path, *args: str, timeout: float) -> bytes | None:
    """A git command's raw output, or None when it cannot answer."""
    try:
        return subprocess.run(
            ["git", *args], cwd=root, check=True, capture_output=True, timeout=timeout
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
