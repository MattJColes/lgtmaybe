"""A manifest's head text is shared by the scanner and review."""

from __future__ import annotations

import httpx
import respx

from tests.gitea.test_gateway import API, COMPARE, DIFF, _gateway, _stub_context_routes


@respx.mock
def test_manifest_is_read_once() -> None:
    _stub_context_routes()
    diff = DIFF.replace("app.py", "package.json") + DIFF.replace("app.py", "uv.lock")
    respx.get(COMPARE).mock(return_value=httpx.Response(200, text=diff))
    reads = respx.route(method="GET", url__startswith=f"{API}/contents/").mock(
        return_value=httpx.Response(200, json={"content": "e30=", "encoding": "base64"})
    )
    with httpx.Client() as client:
        gateway = _gateway(client)
        gateway.set_scan_manifests(True)
        ctx = gateway.get_pr_context()

    assert ctx.file_contents == {"package.json": "{}"}
    assert ctx.scan_contents == {"package.json": "{}", "uv.lock": "{}"}
    assert reads.call_count == 2
