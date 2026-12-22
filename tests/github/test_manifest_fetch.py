"""A manifest's head text is shared by the scanner and review."""

from __future__ import annotations

import httpx
import respx

from lgtmaybe.github import RestGitHubGateway
from tests.github.test_rest_gateway import (
    BASE_URL,
    COMMITS_URL,
    PR_NUMBER,
    REPO,
    TOKEN,
    _comparison,
)


@respx.mock
def test_manifest_is_read_once() -> None:
    _comparison("diff --git a/package.json b/package.json\ndiff --git a/uv.lock b/uv.lock\n", 2)
    respx.get(COMMITS_URL).respond(json=[])
    reads = respx.route(method="GET", url__startswith=f"{BASE_URL}/repos/{REPO}/contents/").mock(
        return_value=httpx.Response(200, text="{}")
    )
    with httpx.Client() as client:
        gateway = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=client)
        gateway.set_scan_manifests(True)
        ctx = gateway.get_pr_context()

    assert ctx.file_contents == {"package.json": "{}"}
    assert ctx.scan_contents == {"package.json": "{}", "uv.lock": "{}"}
    assert reads.call_count == 2
