"""Release-please moves every pinned lgtmaybe major reference on a release.

The Action, the example workflows and the docs pin `MattJColes/lgtmaybe@vN`
and `ghcr.io/mattjcoles/lgtmaybe:vN`. A major release used to leave them on
the old major, failing `test_default_container_image_tracks_package_major` on
the Release PR until someone bumped them by hand. Each reference now carries
an `x-release-please-major` (or `-version`) annotation and its file is listed
in `extra-files`, so release-please rewrites them in the Release PR itself.

`_generic_update` ports release-please's generic updater
(`src/updaters/generic.ts`), so these tests check our files against the same
line rules release-please applies: an annotated line has its FIRST digit run
(`major`) or its first `X.Y.Z` (`version`) replaced, nothing else.
"""

from __future__ import annotations

import json
import re
import subprocess
import tomllib
from pathlib import Path

import pytest

_ROOT = Path(__file__).parent.parent
_CONFIG = _ROOT / "release-please-config.json"
_PYPROJECT = _ROOT / "pyproject.toml"

# A pinned reference: the Action ref or the container image, at a floating
# major (`@v4`, `:v4`) or an exact version (`@v4.0.0`, `:4.0.0`).
_REF = re.compile(r"mattjcoles/lgtmaybe[@:]v?\d+(?:\.\d+\.\d+)?", re.IGNORECASE)

# History and archived proposals describe past majors on purpose.
_EXEMPT = ("CHANGELOG.md", "openspec/changes/")

# Ported from release-please's generic updater.
_VERSION = re.compile(r"\d+\.\d+\.\d+(?:-[\w.]+)?(?:\+[-\w.]+)?")
_MAJOR = re.compile(r"\d+\b")
_INLINE = re.compile(r"x-release-please-(major|minor|patch|version-date|version|date)")
_BLOCK_START = re.compile(r"x-release-please-start-(major|minor|patch|version-date|version|date)")
_BLOCK_END = re.compile(r"x-release-please-end")


def _replace(line: str, scope: str, version: str) -> str:
    if scope == "major":
        return _MAJOR.sub(version.split(".", maxsplit=1)[0], line, count=1)
    if scope == "version":
        return _VERSION.sub(version, line, count=1)
    raise AssertionError(f"unsupported release-please scope {scope!r}: extend _replace")


def _generic_update(content: str, version: str) -> str:
    """What release-please's generic updater writes for `content` at `version`."""
    out: list[str] = []
    block: str | None = None
    for line in re.split(r"\r?\n", content):
        if inline := _INLINE.search(line):
            out.append(_replace(line, inline.group(1), version))
        elif block is not None:
            out.append(_replace(line, block, version))
            if _BLOCK_END.search(line):
                block = None
        else:
            if start := _BLOCK_START.search(line):
                block = start.group(1)
            out.append(line)
    return "\n".join(out)


def _package_version() -> str:
    version: str = tomllib.loads(_PYPROJECT.read_text(encoding="utf-8"))["project"]["version"]
    return version


def _extra_files() -> list[str]:
    config = json.loads(_CONFIG.read_text(encoding="utf-8"))
    entries = config["packages"]["."].get("extra-files", [])
    assert all(entry.get("type") == "generic" for entry in entries), (
        "pinned references are rewritten by the generic updater only"
    )
    return [entry["path"] for entry in entries]


def _files_with_refs() -> list[str]:
    tracked = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=_ROOT,
        capture_output=True,
        check=True,
        encoding="utf-8",
    ).stdout.split("\0")
    found = []
    for name in filter(None, tracked):
        if name.startswith(_EXEMPT) or name == "tests/test_release_major_refs.py":
            continue
        try:
            text = (_ROOT / name).read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError, IsADirectoryError):
            continue
        if _REF.search(text):
            found.append(name)
    return sorted(found)


def test_every_file_pinning_a_major_is_updated_by_release_please() -> None:
    assert _files_with_refs() == sorted(_extra_files())


@pytest.mark.parametrize("path", _extra_files())
def test_annotations_already_match_the_package_version(path: str) -> None:
    text = (_ROOT / path).read_text(encoding="utf-8")

    assert _generic_update(text, _package_version()) == text


@pytest.mark.parametrize("path", _extra_files())
def test_a_new_major_moves_every_reference_and_only_the_references(path: str) -> None:
    text = (_ROOT / path).read_text(encoding="utf-8")

    updated = _generic_update(text, "99.1.2")

    stale = [ref for ref in _REF.findall(updated) if not re.search(r"v?99(?:\.1\.2)?$", ref)]
    assert not stale, f"{path}: release-please would leave {stale} on the old version"
    for before, after in zip(text.splitlines(), updated.splitlines(), strict=True):
        if before != after:
            assert _REF.search(before), f"{path}: release-please would rewrite {before!r}"
            assert re.sub(r"\d+", "#", before) == re.sub(r"\d+", "#", after)
