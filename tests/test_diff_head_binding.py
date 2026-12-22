"""The diff a forge adapter returns belongs to the head SHA it reports.

A push between requests can be undone before the final metadata read.
"""

from __future__ import annotations

import base64

import httpx
import pytest

from lgtmaybe.core.ports import ReviewGateway
from lgtmaybe.gitea import GiteaGateway
from lgtmaybe.github import RestGitHubGateway
from lgtmaybe.gitlab import GitLabGateway

FORGES = ["github", "gitlab", "gitea"]
FIRST = "a" * 40
PUSHED = "b" * 40
# The files each head changes: the push drops one, so a mix-up is visible.
FILES = {FIRST: ["bad.py", "ok.py"], PUSHED: ["ok.py"]}


def _diff(sha: str) -> str:
    return "".join(
        f"diff --git a/{path} b/{path}\n--- a/{path}\n+++ b/{path}\n@@ -0,0 +1 @@\n+{sha}\n"
        for path in FILES.get(sha, FILES[PUSHED])
    )


class _Forge:
    """One change on a fake forge, whose head can move between requests.

    ``pushes`` holds the heads that arrive, one straight after each metadata
    response, so the next request is served from the new head.
    """

    def __init__(self, pushes: list[str]) -> None:
        self.head = FIRST
        self.pushes = list(pushes)
        self.metadata_reads = 0
        self.diff_reads = 0

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        wants_diff = "diff" in request.headers.get("Accept", "")
        if "/compare/base..." in path and (
            wants_diff or request.url.params.get("output") == "diff"
        ):
            self.diff_reads += 1
            return httpx.Response(200, text=_diff(path.split("...")[-1]))
        if "/versions" in path:
            sha = self.snapshot
            version = {
                "id": 1,
                "base_commit_sha": "base",
                "head_commit_sha": sha,
                "start_commit_sha": "start",
            }
            if path.endswith("/versions"):
                return httpx.Response(200, json=[version])
            self.diff_reads += 1
            diffs = [
                {"old_path": name, "new_path": name, "diff": f"@@ -0,0 +1 @@\n+{sha}\n"}
                for name in FILES.get(sha, FILES[PUSHED])
            ]
            return httpx.Response(
                200,
                json={
                    **version,
                    "state": "collected",
                    "real_size": str(len(diffs)),
                    "diffs": diffs,
                },
            )
        if path.endswith((".diff", "/raw_diffs")) or (path.endswith("/pulls/7") and wants_diff):
            self.diff_reads += 1
            return httpx.Response(200, text=_diff(self.head))
        if path.endswith(("/pulls/7", "/merge_requests/7")):
            return self._metadata()
        if path.endswith(("/files", "/diffs")):
            names = FILES.get(self.head, FILES[PUSHED])
            return httpx.Response(200, json=[{"filename": n, "new_path": n} for n in names])
        if "/contents/" in path or "/repository/files/" in path:
            ref = request.url.params["ref"]
            if "github" in request.url.host:
                return httpx.Response(200, text=ref)
            encoded = base64.b64encode(ref.encode()).decode()
            return httpx.Response(200, json={"content": encoded, "encoding": "base64"})
        if path.endswith(("/commits", "/discussions")):
            return httpx.Response(200, json=[])
        return httpx.Response(404)

    def _metadata(self) -> httpx.Response:
        self.metadata_reads += 1
        self.snapshot = self.head
        response = httpx.Response(
            200,
            json={
                "changed_files": len(FILES.get(self.head, FILES[PUSHED])),
                "base": {"sha": "base", "ref": "main"},
                "head": {"sha": self.head, "ref": "feature"},
                "diff_refs": {"base_sha": "base", "head_sha": self.head, "start_sha": "start"},
            },
        )
        if self.pushes:
            self.head = self.pushes.pop(0)
        return response


def _gateway(name: str, forge: _Forge) -> ReviewGateway:
    client = httpx.Client(transport=httpx.MockTransport(forge))
    if name == "github":
        return RestGitHubGateway(repo="owner/repo", pr_number=7, token="dummy", client=client)
    cls = GitLabGateway if name == "gitlab" else GiteaGateway
    return cls(host="forge.example", repo="owner/repo", pr_number=7, token="dummy", client=client)


@pytest.mark.parametrize("name", FORGES)
def test_a_push_during_the_fetch_cannot_pair_the_old_sha_with_the_new_diff(name: str) -> None:
    forge = _Forge(pushes=[PUSHED])

    ctx = _gateway(name, forge).get_pr_context()

    assert ctx.head_sha == PUSHED
    assert ctx.diff == _diff(PUSHED)
    assert ctx.changed_files == FILES[PUSHED]
    assert ctx.file_contents == {"ok.py": PUSHED}


@pytest.mark.parametrize("name", FORGES)
def test_a_head_that_never_stops_moving_fails_loudly(name: str) -> None:
    forge = _Forge(pushes=[f"{n:040d}" for n in range(20)])

    with pytest.raises(RuntimeError, match="head kept moving"):
        _gateway(name, forge).get_pr_context()

    assert forge.diff_reads == 3


@pytest.mark.parametrize("name", FORGES)
def test_a_still_head_costs_one_extra_metadata_read(name: str) -> None:
    forge = _Forge(pushes=[])

    ctx = _gateway(name, forge).get_pr_context()

    assert ctx.head_sha == FIRST
    assert ctx.diff == _diff(FIRST)
    assert (forge.metadata_reads, forge.diff_reads) == (2, 1)


class _Restored(_Forge):
    """Both metadata reads see FIRST, but live listings serve PUSHED."""

    def _metadata(self) -> httpx.Response:
        self.head = FIRST
        self.pushes = [PUSHED]
        return super()._metadata()


def test_github_binds_the_listing_even_when_the_head_is_restored() -> None:
    ctx = _gateway("github", _Restored([])).get_pr_context()

    assert ctx.head_sha == FIRST
    assert ctx.diff == _diff(FIRST)
    assert ctx.changed_files == FILES[FIRST]
    assert ctx.file_contents == dict.fromkeys(FILES[FIRST], FIRST)


def test_github_retries_a_base_change_even_if_the_head_is_unchanged() -> None:
    class Retarget(_Forge):
        def __call__(self, request: httpx.Request) -> httpx.Response:
            if "/compare/other..." in request.url.path:
                return httpx.Response(200, text=_diff(FIRST).replace("+a", "+retarget"))
            return super().__call__(request)

        def _metadata(self) -> httpx.Response:
            data = super()._metadata().json()
            if self.metadata_reads > 1:
                data["base"]["sha"] = "other"
            return httpx.Response(200, json=data)

    ctx = _gateway("github", Retarget([])).get_pr_context()

    assert ctx.base_sha == "other"
    assert "+retarget" in ctx.diff


def test_github_rejects_a_partial_comparison() -> None:
    class Partial(_Forge):
        def __call__(self, request: httpx.Request) -> httpx.Response:
            if "/compare/" in request.url.path:
                return httpx.Response(200, text=_diff(PUSHED))
            return super().__call__(request)

    with pytest.raises(RuntimeError, match="incomplete"):
        _gateway("github", Partial([])).get_pr_context()
