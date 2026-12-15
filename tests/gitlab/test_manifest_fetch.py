"""A manifest's head text is shared by the scanner and review."""

from __future__ import annotations

import httpx
import pytest
import respx

from tests.gitlab.test_gateway import API, MR_URL, _gateway, _stub_context_routes, _stub_post_routes


@pytest.mark.parametrize("enabled", [False, True])
@respx.mock
def test_manifest_is_read_once(enabled: bool) -> None:
    _stub_context_routes()
    _stub_post_routes()
    respx.route(method="GET", url__startswith=f"{MR_URL}/diffs").mock(
        return_value=httpx.Response(
            200, json=[{"new_path": "package.json"}, {"new_path": "uv.lock"}]
        )
    )
    reads = respx.route(method="GET", url__startswith=f"{API}/repository/files/").mock(
        return_value=httpx.Response(200, json={"content": "e30=", "encoding": "base64"})
    )
    gateway = _gateway()
    gateway.set_scan_manifests(enabled)
    ctx = gateway.get_pr_context()

    assert ctx.file_contents == {"package.json": "{}"}
    assert ctx.scan_contents == ({"package.json": "{}", "uv.lock": "{}"} if enabled else {})
    assert reads.call_count == (2 if enabled else 1)


@respx.mock
def test_empty_text_is_kept_as_a_successful_read() -> None:
    """Empty text is a successful read, not a missing file: an empty
    `uv.lock` stays in the scanner corpus."""
    _stub_context_routes()
    _stub_post_routes()
    respx.route(method="GET", url__startswith=f"{MR_URL}/diffs").mock(
        return_value=httpx.Response(
            200, json=[{"new_path": "package.json"}, {"new_path": "uv.lock"}]
        )
    )

    def read(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/uv.lock"):
            return httpx.Response(200, json={"content": "", "encoding": "base64"})
        return httpx.Response(200, json={"content": "e30=", "encoding": "base64"})

    reads = respx.route(method="GET", url__startswith=f"{API}/repository/files/").mock(
        side_effect=read
    )
    gateway = _gateway()
    gateway.set_scan_manifests(True)
    ctx = gateway.get_pr_context()

    assert ctx.file_contents == {"package.json": "{}"}
    assert ctx.scan_contents == {"package.json": "{}", "uv.lock": ""}
    assert reads.call_count == 2
