"""Release-workflow and docs contracts for the Homebrew tap.

The tap slug comes from the tap repo's name: `MattJColes/homebrew-tap` resolves to
the tap `MattJColes/tap`, so the fully-qualified formula is
`MattJColes/tap/lgtmaybe`. These tests pin that name in the publish workflow and
the install docs, because a mismatch between the two only shows up at release time.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

from tests.conftest import read_workflow

_ROOT = Path(__file__).parent.parent

TAP_REPO = "MattJColes/homebrew-tap"
TAP = "MattJColes/tap"
FORMULA = f"{TAP}/lgtmaybe"


def test_homebrew_workflow_targets_the_tap_repo() -> None:
    text, workflow = read_workflow("homebrew.yml")
    steps = {step["name"]: step for step in workflow["jobs"]["push"]["steps"]}
    checkout = steps["Checkout the tap"]

    assert checkout["with"]["repository"] == TAP_REPO
    assert checkout["with"]["token"] == "${{ secrets.HOMEBREW_TAP_TOKEN }}"
    # A tap rename changes only the slug — the formula file keeps its name.
    assert "tap/Formula/lgtmaybe.rb" in text
    assert "homebrew-lgtmaybe" not in text


def test_homebrew_tap_checkout_names_its_branch() -> None:
    """Without a ref, checkout asks the REST API for the default branch.

    That call spends the HOMEBREW_TAP_TOKEN owner's hourly quota, and a release
    failed when the quota ran out. Naming the branch makes the checkout a plain
    git fetch.
    """
    _text, workflow = read_workflow("homebrew.yml")
    steps = {step["name"]: step for step in workflow["jobs"]["formula"]["steps"]}

    assert steps["Checkout the tap"]["with"]["ref"] == "main"


def test_homebrew_smoke_test_installs_the_generated_formula() -> None:
    _text, workflow = read_workflow("homebrew.yml")
    steps = {step["name"]: step for step in workflow["jobs"]["formula"]["steps"]}
    run = steps["Smoke-test that the formula installs and runs"]["run"]

    # The local tap directory name and the install spec must agree: Homebrew derives
    # `local/tap` from a `Library/Taps/local/homebrew-tap` directory.
    assert "Library/Taps/local/homebrew-tap" in run
    assert 'brew install --formula "local/tap/lgtmaybe"' in run


def test_homebrew_smoke_test_trusts_the_tap_like_a_user_does() -> None:
    """The gate must satisfy the tap-trust requirement, not switch it off.

    Homebrew requires third-party taps to be trusted (`HOMEBREW_REQUIRE_TAP_TRUST`
    defaults on), and our install docs tell users to run `brew trust`. Disabling the
    check with `HOMEBREW_NO_REQUIRE_TAP_TRUST` would leave the documented step as the
    one thing the gate cannot fail on — and that escape hatch is slated for removal
    upstream, so the gate would break with it.
    """
    text, workflow = read_workflow("homebrew.yml")
    step = next(
        s
        for s in workflow["jobs"]["formula"]["steps"]
        if s["name"] == "Smoke-test that the formula installs and runs"
    )
    run = step["run"]

    assert "brew trust local/tap" in run
    # Trusting and then disabling the requirement would prove nothing. Checked as a
    # real assignment, not a substring — the step's comment names the variable to
    # explain why it is not used.
    assert "HOMEBREW_NO_REQUIRE_TAP_TRUST:" not in text
    assert not any(
        "HOMEBREW_NO_REQUIRE_TAP_TRUST" in (s.get("env") or {})
        for s in workflow["jobs"]["formula"]["steps"]
    )
    assert "HOMEBREW_NO_REQUIRE_TAP_TRUST" not in (workflow["jobs"]["formula"].get("env") or {})
    # Trust has to be established before the install that needs it.
    assert run.index("brew trust local/tap") < run.index("brew install --formula")


def test_homebrew_docs_use_the_renamed_tap() -> None:
    readme = (_ROOT / "README.md").read_text(encoding="utf-8")
    guide = (_ROOT / "docs" / "how-to" / "install-the-cli.md").read_text(encoding="utf-8")
    tutorial = (_ROOT / "docs" / "tutorial" / "getting-started.md").read_text(encoding="utf-8")

    for text in (readme, guide, tutorial):
        assert f"brew tap {TAP}" in text
        assert f"brew trust {TAP}" in text
        assert "MattJColes/lgtmaybe/lgtmaybe" not in text

    assert f"brew install {FORMULA}" in guide
    assert f"https://github.com/{TAP_REPO}" in guide
    # Anyone already on the old tap needs the one-time switch.
    assert "brew untap MattJColes/lgtmaybe" in guide


def test_releasing_guide_names_the_tap_repo_to_create() -> None:
    guide = (_ROOT / "docs" / "how-to" / "releasing.md").read_text(encoding="utf-8")

    assert TAP_REPO in guide
    assert "HOMEBREW_TAP_TOKEN" in guide
    assert f"brew install {FORMULA}" in guide
    # The guide may name the old slug to explain why the repo isn't called that,
    # but it must never point at it.
    assert "MattJColes/homebrew-lgtmaybe" not in guide


_WHEEL_URL = "https://files.pythonhosted.org/packages/aa/lgtmaybe-9.9.9-py3-none-any.whl"
_SDIST_URL = "https://files.pythonhosted.org/packages/bb/lgtmaybe-9.9.9.tar.gz"


def _generate_formula(tmp_path: Path, *responses: list[dict]) -> tuple[str, list[str]]:
    """Run the generator against canned PyPI replies; return the formula and URLs asked.

    Each poll gets the next reply's file list. The last one repeats.
    """
    stubs = tmp_path / "bin"
    stubs.mkdir()
    for number, files in enumerate(responses, start=1):
        (tmp_path / f"reply-{number}.json").write_text(
            json.dumps({"urls": files}), encoding="utf-8"
        )
    log = tmp_path / "curl.log"
    curl = stubs / "curl"
    curl.write_text(
        "#!/usr/bin/env bash\n"
        f'echo "${{@: -1}}" >> "{log}"\n'
        f'n=$(wc -l < "{log}"); n=$((n))\n'
        f"[ $n -gt {len(responses)} ] && n={len(responses)}\n"
        f'cat "{tmp_path}/reply-$n.json"\n',
        encoding="utf-8",
    )
    sleep = stubs / "sleep"
    sleep.write_text("#!/usr/bin/env bash\n", encoding="utf-8")
    for stub in (curl, sleep):
        stub.chmod(0o755)
    out = tmp_path / "lgtmaybe.rb"

    subprocess.run(
        ["bash", str(_ROOT / "scripts" / "update-homebrew-formula.sh"), "9.9.9", str(out)],
        env={**os.environ, "PATH": f"{stubs}{os.pathsep}{os.environ['PATH']}"},
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return out.read_text(encoding="utf-8"), log.read_text(encoding="utf-8").splitlines()


_needs_bash = pytest.mark.skipif(
    sys.platform == "win32" or shutil.which("bash") is None, reason="runs the bash generator"
)
_WHEEL = {"packagetype": "bdist_wheel", "url": _WHEEL_URL, "digests": {"sha256": "a" * 64}}
_SDIST = {"packagetype": "sdist", "url": _SDIST_URL, "digests": {"sha256": "b" * 64}}


@_needs_bash
def test_formula_installs_the_release_by_wheel_url_not_index_lookup(tmp_path: Path) -> None:
    """A fresh release must install before pip's view of the index catches up.

    PyPI's CDN caches the simple index apart per Accept and Accept-Encoding, and
    per edge, so no poll can prove what pip will read. 2.15.1, 4.8.1, 4.9.0,
    4.13.1 and 4.13.2 all failed on `lgtmaybe==<version>` that way. An exact,
    checksummed wheel URL never consults the index for lgtmaybe itself.
    """
    formula, asked = _generate_formula(tmp_path, [_WHEEL, _SDIST])

    assert f'"lgtmaybe[mcp] @ {_WHEEL_URL}#sha256={"a" * 64}"' in formula
    assert "lgtmaybe[mcp]==" not in formula
    # Homebrew's own checksummed source stays the sdist.
    assert f'url "{_SDIST_URL}"\n  sha256 "{"b" * 64}"' in formula
    assert not any("/simple/" in url for url in asked)


@_needs_bash
def test_formula_generator_waits_until_both_files_are_uploaded(tmp_path: Path) -> None:
    """The wheel is uploaded before the sdist, so a reply can hold only one."""
    formula, asked = _generate_formula(tmp_path, [_WHEEL], [_WHEEL, _SDIST])

    assert len(asked) == 2
    assert _WHEEL_URL in formula
    assert _SDIST_URL in formula


def test_homebrew_installs_mcp_and_checks_the_server_handshake() -> None:
    script = (_ROOT / "scripts" / "update-homebrew-formula.sh").read_text(encoding="utf-8")
    assert '"lgtmaybe[mcp] @ ${WHEEL_URL}#sha256=${WHEEL_SHA}"' in script
    _, workflow = read_workflow("homebrew.yml")
    steps = {step["name"]: step for step in workflow["jobs"]["formula"]["steps"]}
    run = steps["Smoke-test that the formula installs and runs"]["run"]
    assert "brew --prefix local/tap/lgtmaybe" in run
    assert "await session.list_tools()" in run
    assert '"review_changes", "review_instructions"' in run


def _homebrew_jobs() -> dict:
    return read_workflow("homebrew.yml")[1]["jobs"]


def _installs(job: dict) -> bool:
    """Whether the job runs a package installer, and so third-party code."""
    return any(
        command in step.get("run", "")
        for step in job["steps"]
        for command in ("brew install", "pip install")
    )


def test_homebrew_install_job_never_sees_the_tap_token() -> None:
    """The smoke test installs dependencies resolved at run time.

    Any of them can run code in that job, so it must hold no secret and leave no
    git credential on disk.
    """
    _, workflow = read_workflow("homebrew.yml")
    # Workflow-level `env` reaches every job.
    assert "secrets" not in yaml.safe_dump(workflow.get("env", {}))
    installing = [job for job in workflow["jobs"].values() if _installs(job)]

    assert installing
    for job in installing:
        assert "secrets" not in yaml.safe_dump(job)
        checkouts = [s for s in job["steps"] if s.get("uses", "").startswith("actions/checkout@")]
        assert checkouts
        for checkout in checkouts:
            assert checkout["with"]["persist-credentials"] is False


def test_homebrew_token_job_installs_nothing_and_regenerates_the_formula() -> None:
    """The bytes published are written where no dependency has ever run."""
    jobs = _homebrew_jobs()
    holders = [name for name, job in jobs.items() if "secrets" in yaml.safe_dump(job)]
    assert holders == ["push"]
    push = jobs["push"]

    assert not _installs(push)
    # The gate: nothing is pushed unless the install job succeeded, which a
    # job-level `always()` or similar would defeat.
    assert "formula" in push["needs"]
    assert "if" not in push
    # Nothing crosses over from the install job: no artifact and no output.
    text = yaml.safe_dump(push)
    assert "needs.formula" not in text
    assert "download-artifact" not in text
    runs = "\n".join(step.get("run", "") for step in push["steps"])
    assert "scripts/update-homebrew-formula.sh" in runs
    assert "git push" in runs
    # Values reach the shell through `env`, never spliced into the script.
    assert "${{" not in runs
    # Every job reads the tap by branch name, without a REST call to find it.
    tap_checkouts = [
        s for job in jobs.values() for s in job["steps"] if s.get("name") == "Checkout the tap"
    ]
    assert len(tap_checkouts) == 3
    assert all(s["with"]["ref"] == "main" for s in tap_checkouts)


def _scratch_git_env() -> dict[str, str]:
    """An environment in which git sees only the repository it is run in.

    A git hook exports `GIT_DIR`, which would point these commands, and their
    push, at the developer's own repository. Their global config may also sign
    commits.
    """
    inherited = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return {**inherited, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
        cwd=cwd,
        env=_scratch_git_env(),
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    ).stdout.strip()


@pytest.mark.skipif(
    sys.platform == "win32" or shutil.which("bash") is None,
    reason="runs the step's bash against a local git remote",
)
@pytest.mark.parametrize("tap_moved", [False, True])
def test_homebrew_push_refuses_to_overwrite_a_tap_that_moved(
    tmp_path: Path, tap_moved: bool
) -> None:
    """The install job takes minutes, and another run may publish meanwhile.

    The push job checks the tap out afresh, so git alone would accept an older
    version on top of a newer one.
    """
    remote = tmp_path / "remote.git"
    tap = tmp_path / "tap"
    _git(tmp_path, "init", "--bare", "--initial-branch=main", str(remote))
    _git(tmp_path, "clone", str(remote), str(tap))
    formula = tap / "Formula" / "lgtmaybe.rb"
    formula.parent.mkdir()
    formula.write_text("version 1\n", encoding="utf-8")
    _git(tap, "add", ".")
    _git(tap, "commit", "-m", "one")
    _git(tap, "push", "origin", "HEAD:main")
    tested_against = _git(tap, "rev-parse", "HEAD")
    if tap_moved:
        formula.write_text("version 3\n", encoding="utf-8")
        _git(tap, "commit", "-am", "three")
        _git(tap, "push", "origin", "HEAD:main")
    formula.write_text("version 2\n", encoding="utf-8")
    step = next(s for s in _homebrew_jobs()["push"]["steps"] if s.get("name") == "Commit and push")

    result = subprocess.run(
        ["bash", "-e", "-c", step["run"]],
        cwd=tap,
        env={**_scratch_git_env(), "VERSION": "2", "TAP_SHA": tested_against},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )

    published = _git(remote, "show", "main:Formula/lgtmaybe.rb")
    if tap_moved:
        assert result.returncode != 0
        assert published == "version 3"
    else:
        assert result.returncode == 0, result.stderr
        assert published == "version 2"
