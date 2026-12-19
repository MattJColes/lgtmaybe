"""Exercise the local review pipeline with only git and the provider replaced."""

import json
from pathlib import Path

import pytest
from click.testing import CliRunner

import lgtmaybe.cli as cli
from lgtmaybe.core.models import PRContext, ProviderResult, ReflectionResult
from tests.fakes import FakeProvider


def test_trace_follows_same_line_candidates_through_broad_filter(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    verdict = ProviderResult(
        input_tokens=1,
        output_tokens=2,
        text='{"verdicts":[{"index":0,"keep":true,"broad":true,"confidence":8}]}',
    )
    provider = FakeProvider(results_by_schema={ReflectionResult: verdict})
    ctx = PRContext(
        diff="diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -0,0 +1 @@\n+x = 1\n",
        changed_files=["a.py"],
        base_sha="a",
        head_sha="b",
        repo="local/local",
        pr_number=0,
    )
    monkeypatch.setattr(cli, "local_pr_context", lambda **kw: ctx)
    monkeypatch.setattr(cli, "build_provider", lambda *a, **kw: provider)
    monkeypatch.chdir(tmp_path)
    target = tmp_path / "review.jsonl"
    result = CliRunner().invoke(
        cli.main,
        [
            "review",
            "--provider",
            "ollama",
            "--model",
            "test",
            "--json",
            "--audit-jsonl",
            str(target),
        ],
    )
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == []
    rows = [json.loads(line) for line in target.read_text(encoding="utf-8").splitlines()]
    candidates = [r for r in rows if r["event"] == "candidate"]
    assert len({r["id"] for r in candidates}) == len(candidates) == 5
    assert candidates[0]["finding"]["title"] == "canned finding"
    votes = [r for r in rows if r["event"] == "verdict"]
    assert len(votes) == 1 and votes[0]["confidence"] == 8 and votes[0]["broad"]
    stages = {r["stage"]: r["ids"] for r in rows if r["event"] == "stage"}
    assert stages["dedupe"] == [votes[0]["id"]]
    assert stages["broad"] == []
    assert rows[-1]["event"] == "run_finished" and rows[-1]["status"] == "completed"


def test_trace_protects_existing_evidence(tmp_path: Path) -> None:
    target = tmp_path / "history.jsonl"
    target.write_text("original", encoding="utf-8")
    result = CliRunner().invoke(
        cli.main,
        ["review", "--provider", "ollama", "--model", "test", "--audit-jsonl", str(target)],
    )
    assert result.exit_code != 0
    assert target.read_text(encoding="utf-8") == "original"


def test_trace_cannot_be_overwritten_by_profile(tmp_path: Path) -> None:
    path = str(tmp_path / "shared.json")
    result = CliRunner().invoke(
        cli.main,
        [
            "review",
            "--provider",
            "ollama",
            "--model",
            "test",
            "--profile-json",
            path,
            "--audit-jsonl",
            path,
        ],
    )
    assert "different files" in result.output
    assert not Path(path).exists()
