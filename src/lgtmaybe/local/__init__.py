"""Build a PRContext from the local git repo — the engine input for local mode.

This is the local counterpart to the GitHub REST gateway: instead of fetching a
PR's diff over the API, it shells out to ``git`` so a human can review their
current branch (or working tree) with no GitHub involvement at all.
"""

from __future__ import annotations

import os
import re
import subprocess
from collections.abc import Callable
from pathlib import Path, PurePosixPath

from lgtmaybe.core.diff import is_reviewable, is_scannable_manifest
from lgtmaybe.core.diffparse import split_by_file
from lgtmaybe.core.models import PRContext
from lgtmaybe.engine.worktree import worktree_file_fetcher

# `git diff` over a large working tree (or a repo whose objects are cold) can
# take a while; the timeout only caps a hung git, never a slow one.
_TIMEOUT = 120

# git's default `core.quotePath` renders a non-ASCII path as a C-quoted string:
# `café.py` comes back as `"caf\303\251.py"`, quotes and octal escapes included.
# That is not a path anything can open, its apparent extension is `py"`, and the
# patch header stops matching `b/<path>` — so an accented or CJK filename was
# silently dropped from the review. We already decode git's output as UTF-8, so
# turning the quoting off gives us the real bytes.
_QUOTE_PATH_OFF = ("-c", "core.quotePath=false")

# The patch parser reads plain `a/<path> b/<path>` headers. A user's
# `diff.noprefix` / `diff.mnemonicPrefix`, `color.diff=always` or `diff.external`
# reshapes that output, which used to leave `changed_files` empty and every
# finding unanchored — so every `git diff` we run pins the format explicitly.
# A `diff.<driver>.textconv` filter rewrites the hunk lines themselves.
_DIFF_FORMAT = (
    "--no-color",
    "--no-ext-diff",
    "--no-textconv",
    "--src-prefix=a/",
    "--dst-prefix=b/",
)

# Names `git cat-file --batch` would not read as one path in the commit. It takes one
# name per line, and Git 2.47 reads `<commit>:x-g1a2b3c4` as `git describe` output,
# which names any object in the repository by four or more digits of its hash.
_NOT_ONE_PATH = re.compile(r"[\n\r\0]|-g[0-9a-fA-F]{4,}(?:[\^~].*)?$")

# The longest path worth asking git for: Linux opens none longer.
_MAX_PATH = 4096


class LocalGitError(Exception):
    """A git command hung past ``_TIMEOUT`` seconds.

    Deliberately not a ValueError: this module's ``except ValueError``
    fallbacks (repo root, branch, default base) degrade on a git *failure*
    and must never swallow a hung git. The CLI layer converts it into a
    clean ClickException for the user.
    """


def local_pr_context(
    *,
    base: str | None = None,
    working: bool = False,
    uncommitted: bool = False,
    cwd: Path | None = None,
) -> PRContext:
    """Return a PRContext for the local repo, compared against the remote primary branch.

    Branch and ``working`` mode resolve the same base — the remote's default
    branch (``origin/HEAD``, else the first of ``origin/main``/``origin/master``/
    ``main``/``master`` that exists), overridable with ``base``:

    - default: the branch's committed changes (``git diff <base>...HEAD``).
    - ``working``: the whole worktree — branch commits **plus** uncommitted
      edits — diffed against the merge-base with ``base``, so commits that only
      exist on the remote don't show up as reversed changes.
    - ``uncommitted``: the narrow view — only working-tree edits, vs HEAD
      (no base involved). Mutually exclusive with ``working``.

    Commit subjects between the base and HEAD are collected in branch and
    working mode (the stated intent for the intent lens); uncommitted edits are
    not described by any commit, so ``uncommitted`` mode collects none. Raises
    ValueError when git is missing, this is not a git repository, or ``base``
    names a ref git cannot resolve, and LocalGitError when a git command hangs.
    """
    if working and uncommitted:
        raise ValueError("--working and --uncommitted are mutually exclusive")

    cwd = _ensure_repo(cwd)
    # Everything downstream — the patch paths and the reader that
    # opens each changed file — speaks repo-relative paths, because that is what
    # `git diff` reports wherever it is invoked from. Anchor on the repo root so
    # a review run from a subdirectory sees the same worktree as one run from
    # the top, rather than half of it against the wrong base directory.
    head_sha = _git(cwd, "rev-parse", "HEAD").strip()

    if uncommitted:
        spec = "HEAD"
        base_sha = head_sha  # base and head are both HEAD — resolved once above
        commit_messages: list[str] = []
    else:
        _, commit = _resolve_base(cwd, base)
        base_sha = commit or head_sha
        commit_messages = _commit_subjects(cwd, base_sha)
        if working:
            base_sha = _git(cwd, "merge-base", base_sha, "HEAD").strip()
            spec = base_sha
        else:
            spec = f"{base_sha}...HEAD"

    diff = _git(cwd, "diff", *_DIFF_FORMAT, spec)
    changed_files = [path for path, _patch in split_by_file(diff, []) if path != "unknown"]

    # `git diff` only ever reports content git already tracks, so a file you
    # just created is invisible to it — and "review my working tree" almost
    # always means "review the file I just wrote". Branch mode reviews committed
    # history, where an untracked file genuinely has no place.
    if working or uncommitted:
        untracked = _untracked_files(cwd)
        if untracked:
            diff += _untracked_patches(cwd, untracked)
            changed_files += untracked

    # Head text for the changed files. Branch mode reviews base...HEAD, so its
    # text is HEAD's blob: reading the working tree instead would mix
    # uncommitted edits into the context expansion and every anchor, garbling
    # the code the model sees. --working/--uncommitted review the worktree, so
    # they keep the traversal-guarded working-tree reader reflection uses.
    read = local_file_reader(cwd) if working or uncommitted else local_head_file_reader(cwd)
    file_contents: dict[str, str] = {}
    scan_contents: dict[str, str] = {}
    for path in changed_files:
        if is_reviewable(path):
            text = read(path)
            if text is not None:
                file_contents[path] = text
        elif is_scannable_manifest(path):
            text = read(path)
            if text is not None:
                scan_contents[path] = text

    return PRContext(
        diff=diff,
        changed_files=changed_files,
        file_contents=file_contents,
        scan_contents=scan_contents,
        base_sha=base_sha,
        head_sha=head_sha,
        repo=_repo_name(cwd),
        pr_number=0,
        commit_messages=commit_messages,
        head_branch=_current_branch(cwd),
    )


def local_file_reader(cwd: Path | None = None) -> Callable[[str], str | None]:
    """A read-only working-tree file reader for the engine's reflection pass.

    Returns the current text of a repo-relative ``path`` (the user's own branch —
    safe to read directly, no untrusted PR content), or None when the file is
    missing or unreadable. Lets the local CLI resolve a deferred reflection verdict
    the same way the GitHub gateway does, and finally gives local reviews grounding
    content. Paths that escape the repo root are refused, and so are git metadata
    and files git ignores (see ``engine.worktree``): a model steered by the diff
    chooses some of these paths, and the branch under review can commit a symlink.

    ``cwd`` is the root to resolve against, used verbatim — the eval harness
    points it at a fixture corpus that is not a repo of its own. Omitting it
    means "this repo", which resolves the worktree's top level rather than the
    process's directory: the paths handed to the reader are repo-relative,
    because that is what git reports wherever it runs.
    """
    fetch = worktree_file_fetcher(Path(cwd) if cwd is not None else local_repo_root())

    def read(path: str) -> str | None:
        try:
            return fetch(path)
        except ValueError:
            return None  # an embedded null byte in a model-named path: unreadable

    return read


def local_head_file_reader(cwd: Path | None = None) -> Callable[[str], str | None]:
    """A HEAD-blob file reader: the text at HEAD, not the working tree's.

    Same interface as ``local_file_reader``, but the blob comes from
    ``git show HEAD:<path>``, so branch mode serves the exact text its
    ``base...HEAD`` diff describes. A path HEAD does not hold (a file the
    branch deletes, an untracked one) reads as None, like a missing file.
    Paths that escape the root are refused: git resolves ``HEAD:../x``
    against its own cwd, so without the guard a subdirectory cwd would let
    a climbing path reach a blob.
    """
    root = (Path(cwd) if cwd is not None else local_repo_root()).resolve()

    def read(path: str) -> str | None:
        try:
            target = (root / path).resolve()
            target.relative_to(root)  # refuse paths that climb out of the repo
            return _git(cwd, "show", f"HEAD:{path}")
        except (OSError, ValueError):
            return None

    return read


def local_commit_file_reader(commit: str, cwd: Path | None = None) -> Callable[[str], str | None]:
    """A reader for the files a branch review asks for, as they are at *commit*.

    The diff and head text of a branch review are committed code, so an
    uncommitted edit, or a commit made while the model is answering, must not
    be shown beside them. Only the commit is read: an ignored file, an untracked
    file or git metadata is never in it, and a committed symlink is followed
    only to another path in it.

    Git keeps a submodule's files in a repository of their own. They are read
    there, at the commit that *commit* records for the submodule.
    """
    root = (Path(cwd) if cwd is not None else local_repo_root()).resolve()

    def read(path: str) -> str | None:
        name = Path(path).as_posix()
        if len(name) > _MAX_PATH or _NOT_ONE_PATH.search(name):
            return None
        folders = [parent.as_posix() for parent in PurePosixPath(name).parents][:-1]
        try:
            blob = _git(
                root,
                "cat-file",
                "--batch=%(objecttype)",
                "--follow-symlinks",
                stdin=f"{commit}:{name}\n",
            )
            if blob.startswith("blob\n"):
                return blob.removeprefix("blob\n").removesuffix("\n")
            if not folders:
                return None
            entries = _git(
                root, "--literal-pathspecs", "ls-tree", "--full-tree", "-z", commit, "--", *folders
            )
        except (OSError, ValueError, LocalGitError):
            return None
        for entry in entries.split("\0"):
            details, _, folder = entry.partition("\t")
            # Listing a folder also lists its neighbours, so match the path too.
            if not details.startswith("160000 ") or folder not in folders:
                continue
            submodule = root / folder
            if not os.path.exists(submodule / ".git"):
                return None  # not checked out: git would answer from the repository around it
            return local_commit_file_reader(details.split()[2], submodule)(name[len(folder) + 1 :])
        return None

    return read


def local_repo_root(cwd: Path | None = None) -> Path:
    """The worktree's top level, or *cwd* itself when git can't say.

    Falling back rather than raising keeps a non-repo caller (the file reader's
    default) behaving exactly as it did before, instead of turning a "no such
    file" into a crash.
    """
    try:
        return Path(_git(cwd, "rev-parse", "--show-toplevel").strip())
    except ValueError:
        return Path(cwd) if cwd is not None else Path.cwd()


def _untracked_files(cwd: Path | None) -> list[str]:
    """Repo-relative paths of untracked files worth reviewing, .gitignore honoured.

    ``--exclude-standard`` applies the same ignore rules git itself uses, so a
    build directory or a local ``.env`` never shows up. The reviewability filter
    is applied here rather than downstream so a repo full of un-ignored
    junk (images, archives) costs no ``git diff`` subprocesses at all.
    """
    listing = _git(cwd, "ls-files", "--others", "--exclude-standard", "-z")
    return [
        path
        for path in listing.split("\0")
        if path and (is_reviewable(path) or is_scannable_manifest(path))
    ]


def _untracked_patches(cwd: Path | None, paths: list[str]) -> str:
    """New-file patches for untracked *paths*, in the shape `git diff` would emit.

    ``git diff --no-index`` renders each file as the add-everything patch git
    would have produced had it been staged, without touching the user's index.
    It exits 1 when the two inputs differ — the normal case here — so the exit
    code is read as "there is a diff", not as failure. A file that vanishes
    between the listing and the diff is skipped rather than failing the review.
    """
    patches: list[str] = []
    for path in paths:
        try:
            result = subprocess.run(
                [
                    "git",
                    *_QUOTE_PATH_OFF,
                    "diff",
                    *_DIFF_FORMAT,
                    "--no-index",
                    "--",
                    "/dev/null",
                    path,
                ],
                cwd=cwd,
                capture_output=True,
                timeout=_TIMEOUT,
            )
        except (FileNotFoundError, subprocess.SubprocessError):
            continue
        # 0 = identical (an empty file), 1 = differs. Anything else is a real
        # git failure on this one path; skip it rather than lose the review.
        if result.returncode in (0, 1) and result.stdout:
            patches.append(_decode(result.stdout))
    return "".join(patches)


def _decode(output: bytes) -> str:
    """Git output as text, with only real line ends normalised.

    ``text=True`` would also turn a lone carriage return into a newline. Content
    could then put ``diff --git`` at the start of a line and pass for a header.
    """
    return output.decode("utf-8", errors="replace").replace("\r\n", "\n")


def _git(cwd: Path | None, *args: str, stdin: str | None = None) -> str:
    """Run a git command and return stdout.

    Raises ValueError when git fails (not installed, non-zero exit) and
    LocalGitError when it hangs past ``_TIMEOUT`` seconds.
    """
    try:
        result = subprocess.run(
            ["git", *_QUOTE_PATH_OFF, *args],
            cwd=cwd,
            check=True,
            capture_output=True,
            input=None if stdin is None else stdin.encode(),
            timeout=_TIMEOUT,
        )
    except FileNotFoundError as exc:
        raise ValueError("git is not installed or not on PATH") from exc
    except subprocess.CalledProcessError as exc:
        raise ValueError(f"git {' '.join(args)} failed: {_decode(exc.stderr).strip()}") from exc
    except subprocess.TimeoutExpired as exc:
        raise LocalGitError(f"git {' '.join(args)} timed out after {_TIMEOUT}s") from exc
    return _decode(result.stdout)


def _ensure_repo(cwd: Path | None) -> Path:
    """Return the worktree root, or raise a clear ValueError outside one."""
    try:
        return Path(_git(cwd, "rev-parse", "--show-toplevel").strip())
    except ValueError as exc:
        raise ValueError("not a git repository (run lgtmaybe from inside one)") from exc


def _current_branch(cwd: Path | None) -> str:
    """The checked-out branch name, or "" on a detached HEAD or any git failure.

    Feeds the spec lens's branch signal: spec-driven workflows name the branch
    after the spec directory, so locally this is often the only thing tying a
    review to the spec it delivers.
    """
    try:
        branch = _git(cwd, "rev-parse", "--abbrev-ref", "HEAD").strip()
    except ValueError:
        return ""
    return "" if branch == "HEAD" else branch


def _commit_subjects(cwd: Path | None, base_ref: str) -> list[str]:
    """Subject lines of the branch's commits (newest first), excluding *base_ref*."""
    log = _git(cwd, "log", "--format=%s", f"{base_ref}..HEAD")
    return [line for line in log.splitlines() if line.strip()]


def default_base(cwd: Path | None) -> str:
    """The remote primary branch, falling back through local names.

    ``origin/HEAD`` is only set by a normal clone of a non-empty repo; after
    ``git remote add`` (or cloning an empty repo) it is missing, and a bare
    ``main`` fallback would silently compare against a possibly stale LOCAL
    main. So prefer the remote-tracking refs before any local branch, and end
    at HEAD (an empty comparison) rather than failing.
    """
    ref, _ = _resolve_base(cwd, None)
    if ref == "origin/HEAD":
        return _git(cwd, "rev-parse", "--abbrev-ref", ref).strip()
    return ref


def _resolve_base(cwd: Path | None, base: str | None) -> tuple[str, str | None]:
    """Resolve the base once. A missing default uses the caller's existing HEAD commit."""
    refs = (base,) if base else ("origin/HEAD", "origin/main", "origin/master", "main", "master")
    for ref in refs:
        try:
            sha = _git(
                cwd, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{ref}^{{commit}}"
            )
        except ValueError:
            continue
        return ref, sha.strip()
    if not base:
        return "HEAD", None
    raise ValueError(
        f"base ref {base!r} not found; check the name, or run `git fetch` "
        "and name the remote branch (e.g. --base origin/main)"
    )


def _repo_name(cwd: Path | None) -> str:
    """'owner/repo' from the origin remote, else the work-tree directory name."""
    try:
        url = _git(cwd, "remote", "get-url", "origin").strip()
    except ValueError:
        url = ""
    if url:
        parts = re.split(r"[:/]", url.removesuffix(".git"))
        return "/".join(parts[-2:])
    return local_repo_root(cwd).name
