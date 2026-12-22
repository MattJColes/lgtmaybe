"""Deleted files have no head blob but stay in the pull request diff."""

from __future__ import annotations

import httpx
import respx

from tests.gitea.test_gateway import API, COMPARE, DIFF, _gateway, _stub_context_routes


@respx.mock
def test_deleted_files_do_not_trigger_head_reads() -> None:
    _stub_context_routes()
    diff = (
        "diff --git a/gone.py b/gone.py\ndeleted file mode 100644\n"
        "diff --git a/uv.lock b/uv.lock\n--- a/uv.lock\n+++ /dev/null\n"
        + DIFF
        + "diff --git a/old.py b/new.py\nrename from old.py\nrename to new.py\n"
        + DIFF.replace("app.py", "legacy.py")
    )
    respx.get(COMPARE).mock(return_value=httpx.Response(200, text=diff))

    def read(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith(("/gone.py", "/uv.lock")):
            return httpx.Response(404)
        return httpx.Response(200, json={"content": "aW1wb3J0IG9z", "encoding": "base64"})

    reads = respx.route(method="GET", url__startswith=f"{API}/contents/").mock(side_effect=read)
    with httpx.Client() as client:
        gateway = _gateway(client)
        gateway.set_scan_manifests(True)
        ctx = gateway.get_pr_context()

    assert ctx.changed_files == ["gone.py", "uv.lock", "app.py", "new.py", "legacy.py"]
    assert ctx.file_contents == {
        "app.py": "import os",
        "new.py": "import os",
        "legacy.py": "import os",
    }
    assert ctx.scan_contents == {}
    assert reads.call_count == 3
