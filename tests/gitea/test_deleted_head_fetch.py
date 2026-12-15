"""Deleted files have no head blob but stay in the pull request diff.

Gitea and Forgejo mark them `"status": "deleted"` in the files list
(`services/convert.ToChangedFile`), not GitHub's `"removed"`.
"""

from __future__ import annotations

import httpx
import respx

from tests.gitea.test_gateway import API, PR_URL, _gateway, _stub_context_routes


@respx.mock
def test_deleted_files_do_not_trigger_head_reads() -> None:
    _stub_context_routes()
    respx.route(method="GET", url__startswith=f"{PR_URL}/files").mock(
        return_value=httpx.Response(
            200,
            json=[
                {"filename": "gone.py", "status": "deleted"},
                {"filename": "uv.lock", "status": "deleted"},
                {"filename": "app.py", "status": "changed"},
                {"filename": "new.py", "status": "renamed", "previous_filename": "old.py"},
                {"filename": "legacy.py"},
            ],
        )
    )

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
    # A file with no status keeps the previous behaviour and is still read.
    assert ctx.file_contents == {
        "app.py": "import os",
        "new.py": "import os",
        "legacy.py": "import os",
    }
    assert ctx.scan_contents == {}
    assert reads.call_count == 3
