"""The issues a pull request closes or is part of: found, fetched and carried.

They feed the default spec lens. The gateway reads issues from the pull request's own
repository only, and a lookup that fails never fails a review.
"""

from __future__ import annotations

import json

import httpx
import pytest
import respx

from lgtmaybe.core.forge import closing_numbers, part_of_numbers
from lgtmaybe.core.models import LinkedWorkItems, ReviewCategory, WorkItem
from lgtmaybe.engine import INCOMPLETE_MARKER, LLMReviewEngine
from lgtmaybe.gitea import GiteaGateway
from lgtmaybe.github import RestGitHubGateway
from lgtmaybe.gitlab import GitLabGateway
from lgtmaybe.review import fetch_context, run_review
from tests.conftest import make_cfg
from tests.fakes import FakeGitHub, FakeProvider

REPO = "owner/repo"
HOST = "git.example.com"
GH_API = f"https://api.github.com/repos/{REPO}"
GH_GRAPHQL = "https://api.github.com/graphql"
GL_API = "https://gitlab.example.com/api/v4/projects/group%2Fproject"
GL_MR = f"{GL_API}/merge_requests/7"
PROJECT_ID = 5
GT_API = f"https://gitea.example.com/api/v1/repos/{REPO}"


class TestPartOfNumbers:
    @pytest.mark.parametrize(
        ("description", "numbers"),
        [
            ("Part of #1", [1]),
            ("part of: #1", [1]),
            ("Partially fixes #1, towards #2.\nContributes to #3", [1, 2, 3]),
            ("counterpart of #1", []),
            ("Part of #1. Part of #1", [1]),
            ("Part of #4, part of #3, part of #2, part of #1", [4, 3, 2]),
            ("Part of https://git.example.com/owner/repo/issues/1", [1]),
            ("Part of https://Git.Example.com/owner/repo/-/issues/1", [1]),
            ("Part of https://git.example.com/owner/repo/-/work_items/1", [1]),
            ("Part of https://git.example.com/other/repo/issues/1", []),
            ("Part of https://git.example.com/x/owner/repo/issues/1", []),
            ("Part of https://github.com/owner/repo/issues/1", []),
            ("Part of https://git.example.com.evil.test/owner/repo/issues/1", []),
            ("Write `Part of #1` to link it. Part of #2", [2]),
            ("```\nPart of #1\n```\nPart of #2", [2]),
            ("```\r\nPart of #1\r\n```\r\nPart of #2", [2]),
            ("Part of `x`#1", []),
            ("Part of other/repo#1", []),
            ("Part of owner/repo#1", [1]),
            ("Part of\n#1", []),
            ("<!-- Part of #1 -->\nPart of #2", [2]),
            ("Part of #2\n<!-- Part of #1", [2]),
            ("Part of #" + "1" * 5000 + ". Part of #2", [2]),
            ("Fixes #1", []),
            ("", []),
        ],
    )
    def test_reads_only_explicit_own_repository_references(
        self, description: str, numbers: list[int]
    ) -> None:
        assert part_of_numbers(description, REPO, HOST) == numbers


class TestClosingNumbers:
    """Read as Gitea reads them: one keyword closes one issue."""

    @pytest.mark.parametrize(
        ("description", "numbers"),
        [
            ("Closes #1", [1]),
            ("fixes: #1", [1]),
            ("Resolved owner/repo#1", [1]),
            ("Closes https://git.example.com/owner/repo/issues/1", [1]),
            ("Closes https://github.com/owner/repo/issues/1", []),
            ("Closes other/repo#1", []),
            ("Closes #1, #2", [1]),
            ("Fixes #1. Closes #2.\nresolve #3, fix #4", [1, 2, 3]),
            ("prefixes #1", []),
            ("<!-- Closes #1 -->", []),
            ("Part of #1", []),
        ],
    )
    def test_reads_own_repository_closing_references(
        self, description: str, numbers: list[int]
    ) -> None:
        assert closing_numbers(description, REPO, HOST) == numbers


def _item(number: int) -> WorkItem:
    return WorkItem(number=number, title=f"Issue {number}", body=f"Body {number}")


def _github() -> RestGitHubGateway:
    return RestGitHubGateway(repo=REPO, pr_number=42, token="t", client=httpx.Client())


def _gh_node(number: int, repo: str = REPO) -> dict[str, object]:
    return {
        "number": number,
        "title": f"Issue {number}",
        "body": f"Body {number}",
        "repository": {"nameWithOwner": repo},
    }


def _gh_closing(*nodes: object) -> respx.Route:
    connection = {"closingIssuesReferences": {"nodes": list(nodes)}}
    data = {"repository": {"pullRequest": connection}}
    return respx.post(GH_GRAPHQL).mock(return_value=httpx.Response(200, json={"data": data}))


def _gh_issue(number: int, status: int = 200, **extra: object) -> respx.Route:
    issue = {"number": number, "title": f"Issue {number}", "body": f"Body {number}", **extra}
    return respx.get(f"{GH_API}/issues/{number}").mock(
        return_value=httpx.Response(status, json=issue)
    )


_RATE_LIMITED = [{"Retry-After": "60"}, {"X-RateLimit-Remaining": "0"}]


class TestGitHub:
    @respx.mock
    def test_reads_closing_issues_then_part_of_issues_once_each(self) -> None:
        closing = _gh_closing(_gh_node(1))
        _gh_issue(2)

        linked = _github().list_work_items("Closes #1. Part of #1. Part of #2.")

        assert linked == LinkedWorkItems(items=(_item(1), _item(2)))
        sent = json.loads(closing.calls.last.request.content)
        assert sent["variables"] == {"owner": "owner", "name": "repo", "number": 42}

    @respx.mock
    def test_keeps_the_first_three_and_requests_no_more(self) -> None:
        _gh_closing(*(_gh_node(n) for n in (4, 3, 2, 1)))
        extra = _gh_issue(9)

        linked = _github().list_work_items("Part of #9")

        assert [item.number for item in linked.items] == [4, 3, 2]
        assert not extra.called

    @respx.mock
    def test_an_issue_in_another_repository_or_unreadable_is_dropped(self) -> None:
        _gh_closing(_gh_node(1, "other/repo"), None, {"number": 3}, _gh_node(2, "Owner/Repo"))

        assert _github().list_work_items("") == LinkedWorkItems(items=(_item(2),))

    @respx.mock
    def test_an_empty_issue_body_is_kept_as_empty(self) -> None:
        _gh_closing()
        _gh_issue(1, body=None)

        linked = _github().list_work_items("Part of #1")

        assert linked.items == (WorkItem(number=1, title="Issue 1", body=""),)

    @respx.mock
    def test_a_number_that_is_a_pull_request_is_dropped(self) -> None:
        _gh_closing()
        _gh_issue(1, pull_request={"url": "x"})

        assert _github().list_work_items("Part of #1") == LinkedWorkItems()

    @respx.mock
    @pytest.mark.parametrize(
        ("status", "incomplete"),
        [(403, False), (404, False), (410, False), (500, True), (301, True)],
    )
    def test_a_failed_part_of_lookup_keeps_the_others(self, status: int, incomplete: bool) -> None:
        _gh_closing(_gh_node(1))
        _gh_issue(2, status)

        linked = _github().list_work_items("Part of #2")

        assert linked == LinkedWorkItems(items=(_item(1),), incomplete=incomplete)

    @respx.mock
    def test_a_rate_limit_named_only_in_the_message_is_not_a_skip(self) -> None:
        """GitHub's secondary limit may come without either header."""
        _gh_closing()
        message = {"message": "You have exceeded a secondary rate limit."}
        respx.get(f"{GH_API}/issues/2").mock(return_value=httpx.Response(403, json=message))

        assert _github().list_work_items("Part of #2") == LinkedWorkItems(incomplete=True)

    @respx.mock
    @pytest.mark.parametrize("headers", _RATE_LIMITED)
    def test_a_rate_limited_lookup_is_not_a_skip(self, headers: dict[str, str]) -> None:
        """GitHub refuses with 403 here too, but the token may read the issue."""
        _gh_closing()
        respx.get(f"{GH_API}/issues/2").mock(return_value=httpx.Response(403, headers=headers))

        assert _github().list_work_items("Part of #2") == LinkedWorkItems(incomplete=True)

    @respx.mock
    def test_a_link_to_another_host_is_not_read(self) -> None:
        """A mirror has the same path, and its numbers mean other issues."""
        _gh_closing()
        foreign, _ = _gh_issue(1), _gh_issue(2)

        linked = _github().list_work_items(
            "Part of https://gitlab.example.com/owner/repo/-/issues/1. "
            "Part of https://github.com/owner/repo/issues/2"
        )

        assert linked == LinkedWorkItems(items=(_item(2),))
        assert not foreign.called

    @respx.mock
    @pytest.mark.parametrize("kind", ["FORBIDDEN", "NOT_FOUND"])
    def test_closing_issues_the_token_may_not_read_are_skipped(self, kind: str) -> None:
        """GitHub answers with the readable nodes beside the error. A skip is not a failure."""
        connection = {"closingIssuesReferences": {"nodes": [None, _gh_node(2)]}}
        payload = {
            "data": {"repository": {"pullRequest": connection}},
            "errors": [{"type": kind, "message": "Resource not accessible by integration"}],
        }
        respx.post(GH_GRAPHQL).mock(return_value=httpx.Response(200, json=payload))

        assert _github().list_work_items("") == LinkedWorkItems(items=(_item(2),))

    @respx.mock
    @pytest.mark.parametrize("data", [None, {"repository": None}])
    def test_no_readable_closing_issue_still_reads_the_part_of_ones(self, data: object) -> None:
        payload = {"data": data, "errors": [{"type": "FORBIDDEN", "message": "no"}]}
        respx.post(GH_GRAPHQL).mock(return_value=httpx.Response(200, json=payload))
        _gh_issue(2)

        assert _github().list_work_items("Part of #2") == LinkedWorkItems(items=(_item(2),))

    @respx.mock
    def test_a_failed_closing_lookup_raises(self) -> None:
        respx.post(GH_GRAPHQL).mock(
            return_value=httpx.Response(200, json={"errors": [{"message": "no"}]})
        )
        with pytest.raises(RuntimeError):
            _github().list_work_items("Part of #1")


def _gitlab() -> GitLabGateway:
    return GitLabGateway(
        host="gitlab.example.com",
        repo="group/project",
        pr_number=7,
        token="t",
        client=httpx.Client(),
    )


def _gl_raw(number: int, **extra: object) -> dict[str, object]:
    return {
        "iid": number,
        "title": f"Issue {number}",
        "description": f"Body {number}",
        "project_id": PROJECT_ID,
        "confidential": False,
        **extra,
    }


def _gl_project(**project: object) -> None:
    respx.get(GL_API).mock(return_value=httpx.Response(200, json={"id": PROJECT_ID, **project}))


def _gl_closing(*issues: object, access: str = "enabled") -> None:
    _gl_project(issues_access_level=access)
    respx.get(f"{GL_MR}/closes_issues").mock(return_value=httpx.Response(200, json=list(issues)))


def _gl_issue(number: int, status: int = 200, **extra: object) -> respx.Route:
    return respx.get(f"{GL_API}/issues/{number}").mock(
        return_value=httpx.Response(status, json=_gl_raw(number, **extra))
    )


class TestGitLab:
    @respx.mock
    def test_reads_closing_issues_then_part_of_issues_once_each(self) -> None:
        _gl_closing(_gl_raw(1))
        _gl_issue(2)

        linked = _gitlab().list_work_items("Closes #1. Part of #1. Part of #2.")

        assert linked == LinkedWorkItems(items=(_item(1), _item(2)))

    @respx.mock
    def test_keeps_the_first_three_and_requests_no_more(self) -> None:
        _gl_closing(*(_gl_raw(n) for n in (4, 3, 2, 1)))
        extra = _gl_issue(9)

        linked = _gitlab().list_work_items("Part of #9")

        assert [item.number for item in linked.items] == [4, 3, 2]
        assert not extra.called

    @respx.mock
    def test_only_public_issues_of_the_target_project_are_kept(self) -> None:
        """An issue GitLab does not say is public is dropped, which is not a failed read."""
        unknown = _gl_raw(3)
        del unknown["confidential"]
        _gl_closing(_gl_raw(1, project_id=6), _gl_raw(2, confidential=True), unknown, _gl_raw(4))
        _gl_issue(5, confidential=True)

        linked = _gitlab().list_work_items("Part of #5")

        assert linked == LinkedWorkItems(items=(_item(4),))

    @respx.mock
    def test_a_link_to_another_host_is_not_read(self) -> None:
        _gl_closing()
        foreign, _ = _gl_issue(1), _gl_issue(2)

        linked = _gitlab().list_work_items(
            "Part of https://github.com/group/project/issues/1. "
            "Part of https://gitlab.example.com/group/project/-/issues/2"
        )

        assert linked == LinkedWorkItems(items=(_item(2),))
        assert not foreign.called

    @respx.mock
    @pytest.mark.parametrize("access", ["private", "disabled"])
    def test_restricted_issues_give_no_items(self, access: str) -> None:
        _gl_closing(_gl_raw(1), access=access)

        assert _gitlab().list_work_items("Part of #2") == LinkedWorkItems()

    @respx.mock
    def test_an_unreported_access_level_gives_no_items_and_says_so(self) -> None:
        _gl_project()
        respx.get(f"{GL_MR}/closes_issues").mock(return_value=httpx.Response(200, json=[]))

        assert _gitlab().list_work_items("Part of #2") == LinkedWorkItems(incomplete=True)

    @respx.mock
    def test_nothing_linked_costs_one_request(self) -> None:
        """The lookup runs on every merge request, so an unlinked one stays cheap."""
        respx.get(f"{GL_MR}/closes_issues").mock(return_value=httpx.Response(200, json=[]))

        assert _gitlab().list_work_items("Tidy up.") == LinkedWorkItems()
        assert respx.calls.call_count == 1

    @respx.mock
    @pytest.mark.parametrize(("status", "incomplete"), [(404, False), (500, True)])
    def test_a_failed_part_of_lookup_keeps_the_others(self, status: int, incomplete: bool) -> None:
        _gl_closing(_gl_raw(1))
        _gl_issue(2, status)

        linked = _gitlab().list_work_items("Part of #2")

        assert linked == LinkedWorkItems(items=(_item(1),), incomplete=incomplete)

    @respx.mock
    @pytest.mark.parametrize("url", [GL_API, f"{GL_MR}/closes_issues"])
    def test_a_failed_main_lookup_raises(self, url: str) -> None:
        _gl_closing(_gl_raw(1))
        respx.get(url).mock(return_value=httpx.Response(500))

        with pytest.raises(httpx.HTTPStatusError):
            _gitlab().list_work_items("")


def _gitea() -> GiteaGateway:
    return GiteaGateway(
        host="gitea.example.com", repo=REPO, pr_number=42, token="t", client=httpx.Client()
    )


def _gt_issue(number: int, status: int = 200, **extra: object) -> respx.Route:
    issue = {
        "number": number,
        "title": f"Issue {number}",
        "body": f"Body {number}",
        "pull_request": None,
        **extra,
    }
    return respx.get(f"{GT_API}/issues/{number}").mock(
        return_value=httpx.Response(status, json=issue)
    )


class TestGitea:
    @respx.mock
    def test_reads_closing_issues_then_part_of_issues_once_each(self) -> None:
        for number in (1, 2):
            _gt_issue(number)

        linked = _gitea().list_work_items("Part of #2. Closes #1. Part of #1.")

        assert linked == LinkedWorkItems(items=(_item(1), _item(2)))
        assert respx.calls.call_count == 2

    @respx.mock
    def test_a_link_to_another_host_is_not_read(self) -> None:
        foreign, _ = _gt_issue(1), _gt_issue(2)

        linked = _gitea().list_work_items(
            "Closes https://github.com/owner/repo/issues/1. "
            "Part of https://github.com/owner/repo/issues/1. "
            "Closes https://gitea.example.com/owner/repo/issues/2"
        )

        assert linked == LinkedWorkItems(items=(_item(2),))
        assert not foreign.called

    @respx.mock
    def test_a_number_that_is_a_pull_request_is_dropped(self) -> None:
        _gt_issue(1, pull_request={"merged": False})

        assert _gitea().list_work_items("Closes #1") == LinkedWorkItems()

    @respx.mock
    @pytest.mark.parametrize(("status", "incomplete"), [(403, False), (404, False), (500, True)])
    def test_a_failed_lookup_keeps_the_others(self, status: int, incomplete: bool) -> None:
        _gt_issue(1, status)
        _gt_issue(2)

        linked = _gitea().list_work_items("Closes #1. Closes #2.")

        assert linked == LinkedWorkItems(items=(_item(2),), incomplete=incomplete)

    @respx.mock
    def test_nothing_linked_costs_no_request(self) -> None:
        assert _gitea().list_work_items("Tidy up.") == LinkedWorkItems()
        assert respx.calls.call_count == 0


def _refused(status: int, headers: dict[str, str] | None = None) -> httpx.HTTPStatusError:
    request = httpx.Request("GET", GL_API)
    response = httpx.Response(status, request=request, headers=headers)
    return httpx.HTTPStatusError("refused", request=request, response=response)


class _LinkedGateway(FakeGitHub):
    """A gateway that serves linked work items, or fails to."""

    def __init__(self, linked: LinkedWorkItems | Exception) -> None:
        super().__init__()
        self._ctx = self._ctx.model_copy(update={"description": "Closes #1"})
        self._linked = linked
        self.descriptions: list[str] = []

    def list_work_items(self, description: str) -> LinkedWorkItems:
        self.descriptions.append(description)
        if isinstance(self._linked, Exception):
            raise self._linked
        return self._linked


class TestFetchContext:
    def test_the_items_ride_the_context_by_default(self) -> None:
        linked = LinkedWorkItems(items=(_item(1),))
        gateway = _LinkedGateway(linked)

        assert fetch_context(gateway, make_cfg()).work_items == linked
        assert gateway.descriptions == ["Closes #1"]

    @pytest.mark.parametrize(
        "overrides", [{"spec_review": False}, {"categories": [ReviewCategory.security]}]
    )
    def test_nothing_is_requested_when_nothing_would_read_it(
        self, overrides: dict[str, object]
    ) -> None:
        gateway = _LinkedGateway(LinkedWorkItems(items=(_item(1),)))

        assert fetch_context(gateway, make_cfg(**overrides)).work_items is None
        assert gateway.descriptions == []

    def test_a_gateway_without_the_capability_is_left_alone(self) -> None:
        assert fetch_context(FakeGitHub(), make_cfg()).work_items is None

    @pytest.mark.parametrize(("status", "incomplete"), [(403, False), (404, False), (502, True)])
    def test_a_refused_lookup_is_a_skip_and_a_broken_one_is_not(
        self, status: int, incomplete: bool
    ) -> None:
        """A token without issue access would otherwise add a line to every review."""
        ctx = fetch_context(_LinkedGateway(_refused(status)), make_cfg())

        assert ctx.work_items == LinkedWorkItems(incomplete=incomplete)

    @pytest.mark.parametrize("headers", _RATE_LIMITED)
    def test_a_rate_limited_lookup_is_not_a_skip(self, headers: dict[str, str]) -> None:
        ctx = fetch_context(_LinkedGateway(_refused(403, headers)), make_cfg())

        assert ctx.work_items == LinkedWorkItems(incomplete=True)

    def test_a_failed_lookup_is_named_and_the_review_still_completes(self) -> None:
        gateway = _LinkedGateway(RuntimeError("GraphQL error"))
        engine = LLMReviewEngine(FakeProvider(findings=[]))

        _, summary = run_review(github=gateway, engine=engine, cfg=make_cfg(), dry_run=False)

        assert "Some linked issues could not be read" in summary
        assert INCOMPLETE_MARKER not in summary
        assert gateway.submissions[0].completed_sha == "headsha"

    def test_a_complete_lookup_adds_no_line(self) -> None:
        gateway = _LinkedGateway(LinkedWorkItems())
        engine = LLMReviewEngine(FakeProvider(findings=[]))

        _, summary = run_review(github=gateway, engine=engine, cfg=make_cfg(), dry_run=True)

        assert "linked issues" not in summary
