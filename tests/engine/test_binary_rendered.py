"""A reviewable file the diff shows only as binary is named, never silently passed.

git renders a file as binary on its content (one NUL byte is enough) or on a
``.gitattributes`` entry, so a source file can arrive with a patch that holds
none of its code.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from lgtmaybe.core.models import PRContext
from lgtmaybe.engine import LLMReviewEngine
from lgtmaybe.engine.engine import INCOMPLETE_MARKER
from lgtmaybe.local import local_pr_context
from tests.conftest import make_cfg
from tests.fakes import FakeProvider

NOTICE = "shown only as binary"


def _binary(path: str, *, old: str | None = None, new: str | None = None) -> str:
    return (
        f"diff --git a/{path} b/{path}\nindex 111..222 100644\n"
        f"Binary files {old or f'a/{path}'} and {new or f'b/{path}'} differ\n"
    )


_TEXT = "diff --git a/ok.py b/ok.py\n--- a/ok.py\n+++ b/ok.py\n@@ -1 +1,2 @@\n import os\n+x = 1\n"


def _summary(diff: str, changed: list[str], **cfg: object) -> str:
    ctx = PRContext(
        diff=diff,
        changed_files=changed,
        base_sha="base",
        head_sha="head",
        repo="owner/repo",
        pr_number=1,
    )
    _findings, summary = LLMReviewEngine(FakeProvider(findings=[])).review(ctx, make_cfg(**cfg))
    return summary


def _notice(summary: str) -> str:
    return next((line for line in summary.splitlines() if NOTICE in line), "")


def test_a_source_file_shown_only_as_binary_is_named() -> None:
    summary = _summary(_binary("src/app.js") + _TEXT, ["src/app.js", "ok.py"])

    notice = _notice(summary)
    assert "`src/app.js`" in notice
    assert "Not reviewed: 1 file " in notice
    assert "ok.py" not in notice
    # Disclosure only: the run is complete, so the head is still recorded.
    assert INCOMPLETE_MARKER not in summary


@pytest.mark.parametrize(
    "patch",
    [
        pytest.param(_binary("run.sh", old="/dev/null"), id="added"),
        pytest.param(_binary("run.sh", new="/dev/null"), id="deleted"),
        pytest.param(
            "diff --git a/run.sh b/run.sh\nindex 111..222 100644\n"
            "GIT binary patch\nliteral 3\nKcmZ?w\n\n",
            id="binary-patch",
        ),
    ],
)
def test_every_binary_rendering_is_named_even_when_nothing_else_changed(patch: str) -> None:
    assert "`run.sh`" in _notice(_summary(patch, ["run.sh"]))


@pytest.mark.parametrize(
    "path", ["logo.png", "release.zip", "fonts/a.otf", "docs/spec.docx", "clip.webm", "A.AVIF"]
)
def test_a_binary_asset_adds_no_notice(path: str) -> None:
    assert NOTICE not in _summary(_binary(path) + _TEXT, [path, "ok.py"])


def test_a_path_the_user_excluded_adds_no_notice() -> None:
    summary = _summary(
        _binary("gen/app.js") + _TEXT, ["gen/app.js", "ok.py"], exclude_paths=["gen/**"]
    )

    assert NOTICE not in summary


def test_source_that_only_mentions_the_marker_adds_no_notice() -> None:
    patch = _TEXT + "+Binary files a/x and b/x differ\n+GIT binary patch\n"

    assert NOTICE not in _summary(patch, ["ok.py"])


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


def test_one_nul_byte_in_a_real_git_diff_is_named(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-b", "main")
    _git(tmp_path, "config", "user.email", "t@example.com")
    _git(tmp_path, "config", "user.name", "Test")
    _git(tmp_path, "config", "commit.gpgsign", "false")
    (tmp_path / "app.js").write_bytes(b"run();\n")
    _git(tmp_path, "add", "app.js")
    _git(tmp_path, "commit", "-m", "base")
    (tmp_path / "app.js").write_bytes(b"run();\nplanted(); // \x00\n")

    ctx = local_pr_context(working=True, base="main", cwd=tmp_path)
    assert "planted" not in ctx.diff
    _findings, summary = LLMReviewEngine(FakeProvider(findings=[])).review(ctx, make_cfg())

    assert "`app.js`" in _notice(summary)
