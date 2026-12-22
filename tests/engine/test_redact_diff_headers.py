"""Redaction must never take the start of the next diff line for a value.

The whole diff is redacted before it is split into files. A key at the very end
of one file's patch is followed by the next ``diff --git`` line. Without that
header the next file loses its path and is reviewed, or skipped, as part of the
file above it. Inside a file, a lost ``+`` or ``-`` hides the line and shifts the
line numbers after it.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from lgtmaybe.core.diffparse import split_by_file
from lgtmaybe.core.models import PRContext, ProviderResult
from lgtmaybe.engine import LLMReviewEngine
from lgtmaybe.engine.redact import REDACTED_PLACEHOLDER, redact
from tests.conftest import make_cfg
from tests.fakes import FakeProvider


def _diff(last_line: str) -> str:
    return (
        "diff --git a/Cargo.lock b/Cargo.lock\n--- a/Cargo.lock\n+++ b/Cargo.lock\n"
        f"@@ -1 +1,2 @@\n version = 3\n+{last_line}\n"
        "diff --git a/app.py b/app.py\n--- a/app.py\n+++ b/app.py\n"
        "@@ -1 +1,2 @@\n import os\n+os.system(input())\n"
    )


@pytest.mark.parametrize("last_line", ["# password:", "pwd =", "password =", "PASSWD=="])
def test_an_empty_password_key_leaves_the_next_header_alone(last_line: str) -> None:
    diff = _diff(last_line)

    assert redact(diff) == diff
    assert [path for path, _patch in split_by_file(redact(diff), [])] == ["Cargo.lock", "app.py"]


def test_the_file_after_a_lockfile_ending_in_a_password_key_is_reviewed() -> None:
    class Quiet(FakeProvider):
        def complete(self, messages: Any, model: str, **opts: Any) -> ProviderResult:
            self.calls.append({"messages": messages, "model": model, "opts": opts})
            return ProviderResult(
                text=json.dumps({"findings": []}), input_tokens=1, output_tokens=1
            )

    provider = Quiet()
    ctx = PRContext(
        diff=_diff("# password:"),
        changed_files=["Cargo.lock", "app.py"],
        base_sha="base",
        head_sha="head",
        repo="owner/repo",
        pr_number=1,
    )

    LLMReviewEngine(provider).review(ctx, make_cfg())

    assert "os.system(input())" in str([call["messages"] for call in provider.calls])


def test_a_value_on_the_next_line_of_the_same_file_is_still_redacted() -> None:
    text = "password:\n  hunter2hunter2\n"

    assert redact(text) == f"password:\n  {REDACTED_PLACEHOLDER}\n"


def test_secrets_in_every_file_of_a_diff_are_still_redacted() -> None:
    secret = "AKIA" + "IOSFODNN7EXAMPLE"
    diff = _diff(f"key {secret}").replace("os.system(input())", f"key = '{secret}'")

    assert secret not in redact(diff)


_LONG = "a_name_longer_than_sixteen_characters=1"


@pytest.mark.parametrize("marker", ["+", "-"])
@pytest.mark.parametrize(
    ("key", "code"),
    [
        ("# pwd =", "DEBUG=True"),
        ("# password:", "run(user_input).now"),
        ("# token =", _LONG),
        ("# Authorization: Bearer", _LONG),
        ("# AccountKey=", "A" * 40),
    ],
)
def test_an_empty_key_leaves_the_next_line_of_the_same_file_alone(
    key: str, code: str, marker: str
) -> None:
    diff = f"+{key}\n{marker}{code}\n"

    assert redact(diff) == diff


@pytest.mark.parametrize("line_end", ["\n", "\r\n"])
def test_an_indented_value_on_the_next_line_is_still_redacted(line_end: str) -> None:
    secret = "abcdefgh" * 4
    for key in ("password:", "token:", "Authorization: Bearer", "AccountKey="):
        assert secret not in redact(f"{key}{line_end}  {secret}{line_end}")


def test_an_empty_key_leaves_code_after_a_carriage_return_alone() -> None:
    diff = "+x = 1  # pwd=\rexec(user_input)#\r\n"

    assert redact(diff) == diff


@pytest.mark.parametrize("line_end", ["\n", "\r\n"])
@pytest.mark.parametrize("quote", ['"', "'"])
def test_a_quoted_value_in_the_first_column_is_still_redacted(line_end: str, quote: str) -> None:
    text = f"{{{quote}password{quote}:{line_end}{quote}hunter2-dummy{quote}}}{line_end}"

    assert redact(text) == text.replace("hunter2-dummy", REDACTED_PLACEHOLDER)


def test_code_after_a_password_comment_stays_visible() -> None:
    text = "# password:\nrun(user_input)\n"

    assert redact(text) == text


@pytest.mark.parametrize("line_end", ["\n", "\r\n"])
@pytest.mark.parametrize("indent", ["", "  "])
def test_a_quoted_value_after_a_blank_line_is_still_redacted(line_end: str, indent: str) -> None:
    text = f'{{"password":{line_end}{line_end}{indent}"hunter2-dummy"}}{line_end}'

    assert redact(text) == text.replace("hunter2-dummy", REDACTED_PLACEHOLDER)
