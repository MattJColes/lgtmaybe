"""Deleted files have no head blob but stay in the merge request diff."""

from __future__ import annotations

import httpx
import respx

from tests.gitlab.test_gateway import (
    API,
    _gateway,
    _stub_context_routes,
    _stub_post_routes,
    _stub_version,
)


@respx.mock
def test_deleted_files_do_not_trigger_head_reads() -> None:
    _stub_context_routes()
    _stub_post_routes()
    diff = (
        "diff --git a/gone.py b/gone.py\n"
        "deleted file mode 100644\n--- a/gone.py\n+++ /dev/null\n"
        "@@ -1 +0,0 @@\n-old()\n"
        "diff --git a/uv.lock b/uv.lock\n"
        "deleted file mode 100644\n--- a/uv.lock\n+++ /dev/null\n"
        "@@ -1 +0,0 @@\n-version = 1\n"
        "diff --git a/app.py b/app.py\n--- a/app.py\n+++ b/app.py\n"
        "@@ -1 +1 @@\n-old()\n+new()\n"
        "diff --git a/old.py b/new.py\n"
        "rename from old.py\nrename to new.py\n"
    )
    _stub_version(
        [
            {
                "old_path": "gone.py",
                "new_path": "gone.py",
                "deleted_file": True,
                "diff": "@@ -1 +0,0 @@\n-old()\n",
            },
            {
                "old_path": "uv.lock",
                "new_path": "uv.lock",
                "deleted_file": True,
                "diff": "@@ -1 +0,0 @@\n-version = 1\n",
            },
            {"old_path": "app.py", "new_path": "app.py", "diff": "@@ -1 +1 @@\n-old()\n+new()\n"},
            {"old_path": "old.py", "new_path": "new.py", "renamed_file": True, "diff": ""},
        ]
    )

    def read(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith(("/gone.py", "/uv.lock")):
            return httpx.Response(404)
        return httpx.Response(200, json={"content": "aW1wb3J0IG9z", "encoding": "base64"})

    reads = respx.route(method="GET", url__startswith=f"{API}/repository/files/").mock(
        side_effect=read
    )
    gateway = _gateway()
    gateway.set_scan_manifests(True)
    ctx = gateway.get_pr_context()

    assert ctx.diff == diff
    assert ctx.changed_files == ["gone.py", "uv.lock", "app.py", "new.py"]
    assert ctx.file_contents == {"app.py": "import os", "new.py": "import os"}
    assert ctx.scan_contents == {}
    assert reads.call_count == 2
