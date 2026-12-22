"""Packaging guard: the keyless-cloud providers must ship their auth deps.

litellm normalises every provider to one ``completion()`` call, but it does
*not* pull the cloud SDKs needed to sign/authenticate the keyless paths — those
live behind litellm's own ``proxy``/``google`` extras. So each keyless-cloud
provider needs an extra here, and the Action image must bundle all of them, or
a review silently dies at call time with ``ModuleNotFoundError`` (e.g. "Missing
boto3 to call bedrock"). This test pins both halves so that regression can't
recur.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

from lgtmaybe.core.diff import is_scannable_manifest

_REPO_ROOT = Path(__file__).parent.parent
_PYPROJECT = _REPO_ROOT / "pyproject.toml"
_DOCKERFILE = _REPO_ROOT / "Dockerfile"
_PYINSTALLER_SPEC = _REPO_ROOT / "packaging" / "pyinstaller" / "lgtmaybe.spec"

# provider extra -> the import-name of the package its keyless path needs.
_CLOUD_EXTRAS = {
    "azure": "azure-identity",
    "bedrock": "boto3",
    "vertex": "google-auth",
}


def _optional_dependencies() -> dict[str, list[str]]:
    data = tomllib.loads(_PYPROJECT.read_text(encoding="utf-8"))
    return data["project"]["optional-dependencies"]


def test_each_keyless_cloud_provider_has_an_extra() -> None:
    extras = _optional_dependencies()
    for extra, package in _CLOUD_EXTRAS.items():
        assert extra in extras, f"missing optional-dependency extra '{extra}'"
        names = [req.split(">")[0].split("=")[0].split("[")[0].strip() for req in extras[extra]]
        assert package in names, (
            f"extra '{extra}' must pull '{package}' so the keyless path can authenticate; "
            f"got {names}"
        )


def test_dockerfile_bundles_every_cloud_extra() -> None:
    dockerfile = _DOCKERFILE.read_text(encoding="utf-8")
    for extra in _CLOUD_EXTRAS:
        assert f"--extra {extra}" in dockerfile, (
            f"Dockerfile must `uv sync ... --extra {extra}` so the image can run "
            f"keyless {extra} reviews"
        )


def test_pyinstaller_spec_collects_data_trees() -> None:
    spec = _PYINSTALLER_SPEC.read_text(encoding="utf-8")

    assert 'collect_data_files("lgtmaybe")' in spec
    assert 'collect_data_files("litellm")' in spec
    assert '"tiktoken_ext"' in spec
    assert '"tiktoken_ext.openai_public"' in spec


def test_dockerfile_bakes_the_tiktoken_vocab_for_air_gapped_runs() -> None:
    # compress.count_tokens loads cl100k_base, which tiktoken downloads from
    # openaipublic.blob.core.windows.net on first use unless it is cached.
    # Warmed at build time into a dir the runtime ENV also points at, the image
    # never needs that egress (#871).
    # The warm goes through compress's own loader, so the encoding name has
    # one source of truth and a tokenizer change cannot leave the image stale.
    lines = [line.strip() for line in _DOCKERFILE.read_text(encoding="utf-8").splitlines()]
    cache_env_line = "ENV TIKTOKEN_CACHE_DIR=/usr/share/tiktoken_cache"
    venv_path_line = 'ENV PATH="/app/.venv/bin:$PATH"'
    warm_line = (
        'RUN python -c "from lgtmaybe.engine.compress import load_tiktoken_counter; '
        'load_tiktoken_counter()"'
    )
    for expected in (cache_env_line, venv_path_line, warm_line):
        assert expected in lines, f"Dockerfile is missing: {expected}"
    cache_env, venv_path, warm = (
        lines.index(line) for line in (cache_env_line, venv_path_line, warm_line)
    )
    assert warm > cache_env, "set the cache dir before warming, or the vocab lands in /tmp"
    assert warm > venv_path, "warm with the venv's python, the one that has tiktoken"


# Every ecosystem osv-scanner can name for a file in the scan-only channel, except
# Packagist, whose current database makes osv-scanner 2.0.2 panic.
_OSV_ECOSYSTEMS = (
    "PyPI",
    "npm",
    "Go",
    "crates.io",
    "RubyGems",
    "Maven",
    "NuGet",
    "Pub",
    "Hex",
)


def _osv_seed_script() -> str:
    """The Dockerfile step that downloads the OSV database, as the shell sees it."""
    dockerfile = _DOCKERFILE.read_text(encoding="utf-8")
    after = dockerfile.split("ENV OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY=/opt/osv-db\n", 1)[1]
    step: list[str] = []
    for line in after.splitlines():
        step.append(line.removesuffix("\\"))
        if not line.endswith("\\"):
            break
    return "".join(step).removeprefix("RUN ")


def _run_osv_seed(
    tmp_path: Path, *, exit_status: int, ecosystems: tuple[str, ...]
) -> subprocess.CompletedProcess[str]:
    """Run the seed step with a stand-in osv-scanner that "downloads" *ecosystems*."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    stub = bin_dir / "osv-scanner"
    stub.write_text(
        "#!/bin/sh\n"
        'ls > "$SEEN"; cat ./* >> "$SEEN"\n'
        "for eco in $STUB_ECOSYSTEMS; do\n"
        '  mkdir -p "$OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY/osv-scanner/$eco"\n'
        '  echo zip > "$OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY/osv-scanner/$eco/all.zip"\n'
        "done\n"
        'exit "$STUB_EXIT"\n',
        encoding="utf-8",
    )
    stub.chmod(0o755)
    database = tmp_path / "osv-db"
    script = _osv_seed_script()
    script = script.replace("/opt/osv-db", str(database))
    script = script.replace("/tmp/osv-seed", str(tmp_path / "seed"))
    return subprocess.run(
        ["sh", "-c", script],
        cwd=tmp_path,
        env={
            "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
            "OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY": str(database),
            "SEEN": str(tmp_path / "seen"),
            "STUB_EXIT": str(exit_status),
            "STUB_ECOSYSTEMS": " ".join(ecosystems),
        },
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )


needs_sh = pytest.mark.skipif(
    sys.platform == "win32" or shutil.which("sh") is None, reason="needs a POSIX shell"
)


@needs_sh
@pytest.mark.parametrize("exit_status", [0, 1])
def test_dockerfile_osv_seed_names_a_package_in_every_ecosystem(
    tmp_path: Path, exit_status: int
) -> None:
    # osv-scanner downloads only the databases of the packages it is given.
    result = _run_osv_seed(tmp_path, exit_status=exit_status, ecosystems=_OSV_ECOSYSTEMS)

    assert result.returncode == 0, result.stderr
    seen = (tmp_path / "seen").read_text(encoding="utf-8")
    packages = {
        "requirements.txt": "jinja2==",
        "package-lock.json": "node_modules/lodash",
        "go.mod": "golang.org/x/text",
        "Cargo.lock": 'name = "time"',
        "Gemfile.lock": "rack (",
        "gradle.lockfile": "log4j-core:",
        "packages.lock.json": "Newtonsoft.Json",
        "pubspec.lock": "name: http",
        "mix.lock": ":hex, :plug",
    }
    for manifest, package in packages.items():
        assert is_scannable_manifest(manifest)
        assert manifest in seen.splitlines()
        assert package in seen


@needs_sh
@pytest.mark.parametrize("exit_status", [127, 128])
def test_dockerfile_osv_seed_fails_the_build_when_the_scan_fails(
    tmp_path: Path, exit_status: int
) -> None:
    result = _run_osv_seed(tmp_path, exit_status=exit_status, ecosystems=_OSV_ECOSYSTEMS)

    assert result.returncode != 0


@needs_sh
@pytest.mark.parametrize("missing", _OSV_ECOSYSTEMS)
def test_dockerfile_osv_seed_fails_the_build_without_every_database(
    tmp_path: Path, missing: str
) -> None:
    present = tuple(eco for eco in _OSV_ECOSYSTEMS if eco != missing)

    result = _run_osv_seed(tmp_path, exit_status=0, ecosystems=present)

    assert result.returncode != 0
    assert missing in result.stderr
