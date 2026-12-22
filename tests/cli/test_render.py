"""render_findings formats findings for the local CLI (human, json, agent),
and flatten_details unwraps the comment-shaped collapsible blocks for a terminal."""

from __future__ import annotations

import json

import pytest

from lgtmaybe.cli import render_findings
from lgtmaybe.cli.render import flatten_details
from lgtmaybe.core.findings import finding_fingerprint
from lgtmaybe.core.models import ReviewFinding, Severity

_FINDING = ReviewFinding(
    path="src/app.py",
    line=42,
    severity=Severity.high,
    title="possible NPE",
    body="`user` may be None here.",
    suggestion="if user is not None:",
)


def test_human_output_shows_location_severity_and_body() -> None:
    out = render_findings([_FINDING], "1 finding · llama3 · ~$0.00", fmt="human")

    assert "src/app.py:42" in out
    assert "[HIGH]" in out
    assert "possible NPE" in out
    assert "`user` may be None here." in out
    assert "if user is not None:" in out
    assert "1 finding · llama3 · ~$0.00" in out


def test_human_output_with_no_findings_is_just_the_summary() -> None:
    out = render_findings([], "👍 LGTM! · llama3 · ~$0.00", fmt="human")

    assert "👍 LGTM!" in out


def test_json_output_round_trips_to_findings() -> None:
    out = render_findings([_FINDING], "summary", fmt="json")

    parsed = json.loads(out)
    # The fingerprint is what `ignore_fingerprints` takes, so a user can
    # silence a false positive from the JSON alone.
    fingerprint = finding_fingerprint(_FINDING.path, _FINDING.title)
    assert parsed == [{**_FINDING.model_dump(mode="json"), "fingerprint": fingerprint}]


def test_agent_output_is_directive_and_carries_the_fix() -> None:
    out = render_findings([_FINDING], "1 finding · llama3", fmt="agent")

    assert "apply" in out.lower()  # tells the AI to act, not just observe
    assert "src/app.py:42" in out
    assert "possible NPE" in out
    assert "`user` may be None here." in out
    assert "if user is not None:" in out


def test_agent_output_with_no_findings_says_nothing_to_correct() -> None:
    out = render_findings([], "👍 LGTM! · llama3", fmt="agent")

    assert "nothing to correct" in out.lower()


_NO_SUGGESTION = ReviewFinding(
    path="src/db.py",
    line=7,
    severity=Severity.low,
    title="unused import",
    body="`os` is never used.",
    suggestion=None,
)


def test_human_output_omits_suggestion_line_when_absent() -> None:
    out = render_findings([_NO_SUGGESTION], "summary", fmt="human")

    assert "unused import" in out
    assert "suggestion:" not in out


def test_agent_output_omits_suggested_fix_when_absent() -> None:
    out = render_findings([_NO_SUGGESTION], "summary", fmt="agent")

    assert "unused import" in out
    assert "Suggested fix:" not in out


def test_agent_output_indents_each_line_of_a_multiline_suggestion() -> None:
    finding = ReviewFinding(
        path="src/app.py",
        line=1,
        severity=Severity.medium,
        title="use a guard",
        body="add an early return",
        suggestion="if not user:\n    return None",
    )
    out = render_findings([finding], "summary", fmt="agent")

    assert "        if not user:" in out
    assert "            return None" in out


def test_human_output_renders_every_finding_with_one_trailing_summary() -> None:
    out = render_findings([_FINDING, _NO_SUGGESTION], "2 findings · llama3", fmt="human")

    assert "possible NPE" in out
    assert "unused import" in out
    assert out.count("2 findings · llama3") == 1
    assert out.rstrip().endswith("2 findings · llama3")


def test_human_format_shows_confidence_when_scored() -> None:
    finding = ReviewFinding(
        path="a.py",
        line=3,
        severity=Severity.high,
        title="real bug",
        body="broken",
        confidence=8,
    )

    out = render_findings([finding], "1 finding", fmt="human")

    assert "(confidence 8/10)" in out


def test_human_format_omits_confidence_when_unscored() -> None:
    finding = ReviewFinding(
        path="a.py", line=3, severity=Severity.high, title="real bug", body="broken"
    )

    out = render_findings([finding], "1 finding", fmt="human")

    assert "confidence" not in out


def test_hidden_markers_are_stripped_from_the_terminal_summary() -> None:
    """The summary is written for a GitHub comment; a terminal must not see its
    hidden markers — but the visible incompleteness notice must survive."""
    summary = (
        "⚠️ 1 of 4 review calls failed (TimeoutError); results may be "
        "incomplete.\n<!-- lgtmaybe-incomplete -->\n\n0 findings · model llama3"
    )

    human = render_findings([_FINDING], summary, fmt="human")
    assert "results may be incomplete" in human
    assert "<!--" not in human

    # The agent format shows the summary only when there is nothing to correct —
    # which is exactly when an incomplete run must not read as "all clear".
    agent = render_findings([], summary, fmt="agent")
    assert "results may be incomplete" in agent
    assert "<!--" not in agent


def test_details_blocks_flatten_into_labelled_sections() -> None:
    """The diagram comment tucks each text rendering in a <details> block GitHub
    can collapse. A terminal shows the raw tags instead, so the label becomes a
    heading and the tags go."""
    body = (
        "## Retry flow\n\n### Sequence\n\n```mermaid\nsequenceDiagram\n```\n\n"
        "<details><summary>Text version</summary>\n\n"
        "```\n1. [A] -> [B]: calls\n```\n\n"
        "</details>\n\nA note."
    )

    out = flatten_details(body)

    assert "<details>" not in out
    assert "</summary>" not in out
    assert "Text version:" in out
    assert "1. [A] -> [B]: calls" in out
    # The Mermaid source survives — it is what you paste into a GitHub comment.
    assert "```mermaid" in out
    assert "A note." in out


def test_two_details_blocks_both_flatten() -> None:
    """Structure and sequence each carry one, so a diagram body has two."""
    body = (
        "<details><summary>Text version</summary>\n\n```\nfirst\n```\n\n</details>\n\n"
        "<details><summary>Text version</summary>\n\n```\nsecond\n```\n\n</details>"
    )

    out = flatten_details(body)

    assert out.count("Text version:") == 2
    assert "details" not in out
    assert "first" in out
    assert "second" in out


def test_a_body_without_details_is_returned_unchanged() -> None:
    body = '## Title\n\n```mermaid\nflowchart LR\n    n0["A"]\n```\n\nNotes.'

    assert flatten_details(body) == body


# Window title (OSC ... BEL), cursor up and erase below (CSI), a carriage return
# that overwrites the line, C1 CSI and DEL: all obeyed by some terminal.
_HOSTILE = "\x1b]0;title\x07\x1b[99A\r\x1b[J\x9b2J\x7f\x00\x08\x0b\x0c"


def _control_characters(text: str) -> set[str]:
    return {c for c in text if (ord(c) < 32 or 127 <= ord(c) <= 159) and c not in "\n\t"}


@pytest.mark.parametrize("fmt", ["human", "agent"])
def test_text_output_carries_no_control_characters(fmt: str) -> None:
    hostile = ReviewFinding(
        path=f"src/a{_HOSTILE}.py",
        line=1,
        severity=Severity.low,
        title=f"ti{_HOSTILE}tle",
        body=f"first\r\n\tindented {_HOSTILE}body",
        suggestion=f"x = {_HOSTILE}1",
    )

    out = render_findings([hostile], f"1 finding · mo{_HOSTILE}del", fmt=fmt)

    assert _control_characters(out) == set()
    assert "first\n\tindented " in out
    assert "title" in out and "body" in out


def test_agent_output_without_findings_carries_no_control_characters() -> None:
    out = render_findings([], f"LGTM {_HOSTILE}", fmt="agent")

    assert _control_characters(out) == set()


@pytest.mark.parametrize("fmt", ["json", "sarif"])
def test_machine_formats_keep_the_text_as_escapes(fmt: str) -> None:
    """These escape control characters already, so no data is removed."""
    finding = _FINDING.model_copy(update={"body": "a\x1bb"})

    out = render_findings([finding], "summary", fmt=fmt)

    assert "a\\u001bb" in out
