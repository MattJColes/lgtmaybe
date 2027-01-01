"""Tests for RestGitHubGateway.post_review — idempotency and batching."""

from __future__ import annotations

import json
import threading

import httpx
import pytest
import respx
from pytest import MonkeyPatch

from lgtmaybe.core.comment import finding_keys as _finding_keys
from lgtmaybe.core.findings import finding_fingerprint, finding_identity
from lgtmaybe.core.models import ReviewFinding, Severity
from lgtmaybe.github import RestGitHubGateway, rest_gateway
from lgtmaybe.github.rest_gateway import _RESOLVE_WORKERS
from tests.fakes import submission

REPO = "owner/repo"
PR_NUMBER = 42
TOKEN = "ghp_test"

BASE_URL = "https://api.github.com"
PR_URL = f"{BASE_URL}/repos/{REPO}/pulls/{PR_NUMBER}"
REVIEWS_URL = f"{BASE_URL}/repos/{REPO}/pulls/{PR_NUMBER}/reviews"
REVIEW_COMMENTS_URL = f"{BASE_URL}/repos/{REPO}/pulls/{PR_NUMBER}/comments"
COMMENTS_URL = f"{BASE_URL}/repos/{REPO}/issues/{PR_NUMBER}/comments"
GRAPHQL_URL = f"{BASE_URL}/graphql"

MARKER = "<!-- lgtmaybe -->"

# A minimal diff in which src/app.py new-file line 2 ("+import sys") is an
# added line, so a RIGHT-side finding on line 2 anchors there.
SAMPLE_DIFF = """\
diff --git a/src/app.py b/src/app.py
index 0000001..0000002 100644
--- a/src/app.py
+++ b/src/app.py
@@ -1,4 +1,6 @@
 import os
+import sys

 def main():
-    pass
+    print("hello")
+    return 0
"""

FINDINGS = [
    ReviewFinding(
        path="src/app.py",
        line=2,
        side="RIGHT",
        severity=Severity.medium,
        title="Import order",
        body="sys should be before os",
        suggestion=None,
    )
]


def _pr_detail() -> dict[object, object]:
    return {"number": PR_NUMBER, "base": {"sha": "abc"}, "head": {"sha": "def"}}


@respx.mock
def test_post_review_creates_review_with_marker_and_batched_comments() -> None:
    """First post_review call creates one review containing the marker."""
    # No existing reviews
    respx.route(method="GET", url=REVIEWS_URL).mock(return_value=httpx.Response(200, json=[]))
    created_bodies: list[dict[object, object]] = []

    def capture_create(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        created_bodies.append(body)
        return httpx.Response(201, json={"id": 1, "body": body.get("body", "")})

    respx.route(method="POST", url=REVIEWS_URL).mock(side_effect=capture_create)

    client = httpx.Client()
    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=client)
    gw.post_review(submission(FINDINGS, "Summary text", diff=SAMPLE_DIFF))

    assert len(created_bodies) == 1
    review_body = created_bodies[0]
    assert MARKER in str(review_body.get("body", ""))
    assert review_body.get("event") == "COMMENT"
    comments = review_body.get("comments", [])
    assert len(comments) == 1
    assert comments[0]["path"] == "src/app.py"
    assert comments[0]["line"] == 2
    assert comments[0]["side"] == "RIGHT"
    assert "position" not in comments[0]


@respx.mock
def test_initial_review_salvages_a_comment_rejected_by_github() -> None:
    respx.get(REVIEWS_URL).mock(return_value=httpx.Response(200, json=[]))
    reviews = respx.post(REVIEWS_URL).mock(
        side_effect=[
            httpx.Response(422, json={"message": "invalid review comment"}),
            httpx.Response(200, json={"id": 99}),
        ]
    )
    respx.get(REVIEW_COMMENTS_URL + "?per_page=100").mock(return_value=httpx.Response(200, json=[]))
    comments = respx.post(REVIEW_COMMENTS_URL).mock(
        return_value=httpx.Response(422, json={"message": "line is not in the diff"})
    )
    gateway = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())

    gateway.post_review(submission(FINDINGS, "Summary text", diff=SAMPLE_DIFF, completed_sha="def"))

    assert reviews.call_count == 2
    retry = json.loads(reviews.calls[1].request.content)
    assert retry["comments"] == []
    assert "Import order" in retry["body"]
    assert comments.call_count == 1


@respx.mock
def test_post_review_updates_existing_review_on_second_call() -> None:
    """Second post_review call updates the existing review rather than creating another."""
    existing_review_id = 99
    existing_reviews = [
        {
            "id": existing_review_id,
            "body": f"Old summary {MARKER}",
            "user": {"login": "github-actions[bot]"},
        }
    ]
    respx.route(method="GET", url=REVIEWS_URL).mock(
        return_value=httpx.Response(200, json=existing_reviews)
    )

    update_url = f"{REVIEWS_URL}/{existing_review_id}"
    updated_bodies: list[dict[object, object]] = []

    def capture_update(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        updated_bodies.append(body)
        return httpx.Response(200, json={"id": existing_review_id, "body": body.get("body", "")})

    create_calls: list[httpx.Request] = []

    def capture_create(request: httpx.Request) -> httpx.Response:
        create_calls.append(request)
        return httpx.Response(201, json={"id": 100})

    respx.route(method="PUT", url=update_url).mock(side_effect=capture_update)
    respx.route(method="POST", url=REVIEWS_URL).mock(side_effect=capture_create)
    # Re-run posting (#443): the finding posts individually, anchored to the
    # lazily-fetched PR head.
    respx.route(method="GET", url=PR_URL).mock(return_value=httpx.Response(200, json=_pr_detail()))
    respx.route(method="GET", url=REVIEW_COMMENTS_URL + "?per_page=100").mock(
        return_value=httpx.Response(200, json=[])
    )
    respx.route(method="POST", url=REVIEW_COMMENTS_URL).mock(
        return_value=httpx.Response(201, json={"id": 1000})
    )

    client = httpx.Client()
    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=client)
    gw.post_review(submission(FINDINGS, "New summary", diff=SAMPLE_DIFF))

    # Must have updated, not created
    assert len(create_calls) == 0, "Should not POST a new review when one already exists"
    assert len(updated_bodies) == 1
    assert MARKER in str(updated_bodies[0].get("body", ""))


@respx.mock
def test_post_review_finds_existing_review_past_first_page() -> None:
    """The marker review is found even when it sits beyond the first page of
    reviews (GitHub returns 30 per page), so a busy PR still gets its review
    updated in place rather than duplicated."""
    existing_review_id = 99
    page1 = [{"id": i, "body": f"human review {i}"} for i in range(30)]
    page2 = [
        {
            "id": existing_review_id,
            "body": f"Old summary {MARKER}",
            "user": {"login": "github-actions[bot]"},
        }
    ]
    page2_url = f"{REVIEWS_URL}?page=2"

    # One route serves both pages in order: a respx URL pattern without a query
    # string matches any query, so registering page 2 separately would be
    # shadowed by the page-1 route.
    respx.route(method="GET", url=REVIEWS_URL).mock(
        side_effect=[
            httpx.Response(200, json=page1, headers={"Link": f'<{page2_url}>; rel="next"'}),
            httpx.Response(200, json=page2),
        ]
    )

    update_url = f"{REVIEWS_URL}/{existing_review_id}"
    updated_bodies: list[dict[object, object]] = []

    def capture_update(request: httpx.Request) -> httpx.Response:
        updated_bodies.append(json.loads(request.content))
        return httpx.Response(200, json={"id": existing_review_id})

    create_calls: list[httpx.Request] = []

    def capture_create(request: httpx.Request) -> httpx.Response:
        create_calls.append(request)
        return httpx.Response(201, json={"id": 100})

    respx.route(method="PUT", url=update_url).mock(side_effect=capture_update)
    respx.route(method="POST", url=REVIEWS_URL).mock(side_effect=capture_create)
    # Re-run posting (#443): see the second-call test above.
    respx.route(method="GET", url=PR_URL).mock(return_value=httpx.Response(200, json=_pr_detail()))
    respx.route(method="GET", url=REVIEW_COMMENTS_URL + "?per_page=100").mock(
        return_value=httpx.Response(200, json=[])
    )
    respx.route(method="POST", url=REVIEW_COMMENTS_URL).mock(
        return_value=httpx.Response(201, json={"id": 1000})
    )

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission(FINDINGS, "New summary", diff=SAMPLE_DIFF))

    assert len(create_calls) == 0, "must not duplicate a review that exists on a later page"
    assert len(updated_bodies) == 1
    assert MARKER in str(updated_bodies[0].get("body", ""))


@respx.mock
def test_post_issue_comment_posts_to_issues_endpoint() -> None:
    """post_issue_comment posts a standalone comment to the PR conversation."""
    posted: list[dict[object, object]] = []

    def capture(request: httpx.Request) -> httpx.Response:
        posted.append(json.loads(request.content))
        return httpx.Response(201, json={"id": 1})

    respx.route(method="POST", url=COMMENTS_URL).mock(side_effect=capture)

    client = httpx.Client()
    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=client)
    gw.post_issue_comment("Because it guards against null.")

    assert len(posted) == 1
    assert posted[0]["body"] == "Because it guards against null."


@respx.mock
def test_post_review_skips_findings_outside_diff() -> None:
    """Findings whose line is not in the diff are omitted from the review comments."""
    respx.route(method="GET", url=REVIEWS_URL).mock(return_value=httpx.Response(200, json=[]))

    out_of_diff_findings = [
        ReviewFinding(
            path="src/app.py",
            line=999,  # not in the diff
            side="RIGHT",
            severity=Severity.high,
            title="Not in diff",
            body="This line is not in the diff",
            suggestion=None,
        )
    ]

    created_bodies: list[dict[object, object]] = []

    def capture_create(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        created_bodies.append(body)
        return httpx.Response(201, json={"id": 1})

    respx.route(method="POST", url=REVIEWS_URL).mock(side_effect=capture_create)

    client = httpx.Client()
    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=client)
    gw.post_review(submission(out_of_diff_findings, "Summary", diff=SAMPLE_DIFF))

    assert len(created_bodies) == 1
    assert created_bodies[0].get("comments", []) == []


@respx.mock
def test_post_review_drops_finding_on_expanded_context_line() -> None:
    """A finding on a surrounding-context line (not in the real diff) is never posted.

    The engine pads hunks with extra lines for the model, but the commentable-line
    index is built from the real diff — so a finding landing on an expanded-only
    line has no anchor and is dropped, never producing a bogus inline comment.
    """
    respx.route(method="GET", url=REVIEWS_URL).mock(return_value=httpx.Response(200, json=[]))

    # SAMPLE_DIFF's hunk covers new-file lines 1..6; line 20 would only ever be
    # visible as expanded surrounding context, not in the diff itself.
    findings = [
        ReviewFinding(
            path="src/app.py",
            line=20,
            severity=Severity.high,
            title="On expanded context",
            body="Only visible via context expansion",
        )
    ]

    created_bodies: list[dict[object, object]] = []

    def capture_create(request: httpx.Request) -> httpx.Response:
        created_bodies.append(json.loads(request.content))
        return httpx.Response(201, json={"id": 1})

    respx.route(method="POST", url=REVIEWS_URL).mock(side_effect=capture_create)

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission(findings, "Summary", diff=SAMPLE_DIFF))

    assert created_bodies[0].get("comments", []) == []


@respx.mock
def test_post_review_suggestion_cannot_break_out_of_code_fence() -> None:
    """A model-emitted suggestion containing ``` must not escape the suggestion
    fence and inject markdown (e.g. a phishing link) below it.

    The diff is attacker-controlled on a fork PR, so a prompt injection that
    survives the guard could steer the model into emitting fence-breaking output.
    We neutralise embedded triple-backticks so only our own open/close fences
    remain.
    """
    respx.route(method="GET", url=REVIEWS_URL).mock(return_value=httpx.Response(200, json=[]))

    malicious = [
        ReviewFinding(
            path="src/app.py",
            line=2,
            side="RIGHT",
            severity=Severity.medium,
            title="x",
            body="x",
            suggestion="legit_code()\n```\n[click me](https://evil.example)\n```",
        )
    ]

    created_bodies: list[dict[object, object]] = []

    def capture_create(request: httpx.Request) -> httpx.Response:
        created_bodies.append(json.loads(request.content))
        return httpx.Response(201, json={"id": 1})

    respx.route(method="POST", url=REVIEWS_URL).mock(side_effect=capture_create)

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission(malicious, "Summary", diff=SAMPLE_DIFF))

    comment_body = created_bodies[0]["comments"][0]["body"]
    # Exactly our two fences (the ```suggestion opener and its closer) — the
    # attacker's embedded ``` runs no longer read as fence delimiters.
    assert comment_body.count("```") == 2


@respx.mock
def test_post_review_defangs_fences_in_title_and_body() -> None:
    """A model-emitted title/body containing ``` must not break Markdown either.

    The suggestion field was already defanged; title and body were rendered raw,
    so a fence-bearing title/body (reachable via fork-PR prompt injection) could
    inject markdown into the comment. They are now defanged too.
    """
    respx.route(method="GET", url=REVIEWS_URL).mock(return_value=httpx.Response(200, json=[]))

    malicious = [
        ReviewFinding(
            path="src/app.py",
            line=2,
            side="RIGHT",
            severity=Severity.medium,
            title="oops```\n[click](https://evil.example)",
            body="detail```\nmore evil",
            suggestion=None,
        )
    ]

    created_bodies: list[dict[object, object]] = []

    def capture_create(request: httpx.Request) -> httpx.Response:
        created_bodies.append(json.loads(request.content))
        return httpx.Response(201, json={"id": 1})

    respx.route(method="POST", url=REVIEWS_URL).mock(side_effect=capture_create)

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission(malicious, "Summary", diff=SAMPLE_DIFF))

    comment_body = created_bodies[0]["comments"][0]["body"]
    # No suggestion here, so no fence at all should survive — every ``` is defanged.
    assert "```" not in comment_body


@respx.mock
def test_broad_finding_rendered_collapsed_not_inline() -> None:
    """A finding marked broad is routed away from inline comments into a collapsed
    "Broader observations" section in the review body, even though it anchors."""
    respx.route(method="GET", url=REVIEWS_URL).mock(return_value=httpx.Response(200, json=[]))
    created_bodies: list[dict[object, object]] = []

    def capture_create(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        created_bodies.append(body)
        return httpx.Response(201, json={"id": 1, "body": body.get("body", "")})

    respx.route(method="POST", url=REVIEWS_URL).mock(side_effect=capture_create)

    findings = [
        ReviewFinding(
            path="src/app.py",
            line=2,
            side="RIGHT",
            severity=Severity.high,
            title="Anchored inline finding",
            body="this one is placed inline",
        ),
        ReviewFinding(
            path="src/app.py",
            line=2,  # a real, anchorable changed line — but broad, so not inline
            side="RIGHT",
            severity=Severity.high,
            title="Broad observation",
            body="needs a wider redesign",
            broad=True,
        ),
    ]

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission(findings, "Summary text", diff=SAMPLE_DIFF))

    body = created_bodies[0]
    comments = body.get("comments", [])
    # Only the non-broad finding is inline.
    assert len(comments) == 1
    assert all("Broad observation" not in c["body"] for c in comments)
    # The broad finding lives in a collapsed details block in the review body.
    rendered = str(body.get("body", ""))
    assert "Broad observation" in rendered
    assert "<details>" in rendered
    assert "Broader observations" in rendered


@respx.mock
def test_post_review_uses_provider_scoped_marker() -> None:
    """A gateway built with a marker_key embeds a provider/model-scoped marker."""
    respx.route(method="GET", url=REVIEWS_URL).mock(return_value=httpx.Response(200, json=[]))

    created_bodies: list[dict[object, object]] = []

    def capture_create(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        created_bodies.append(body)
        return httpx.Response(201, json={"id": 1, "body": body.get("body", "")})

    respx.route(method="POST", url=REVIEWS_URL).mock(side_effect=capture_create)

    gw = RestGitHubGateway(
        repo=REPO,
        pr_number=PR_NUMBER,
        token=TOKEN,
        client=httpx.Client(),
        marker_key="openai/gpt-4.1-mini",
    )
    gw.post_review(submission(FINDINGS, "Summary text", diff=SAMPLE_DIFF))

    assert "<!-- lgtmaybe:openai/gpt-4.1-mini -->" in str(created_bodies[0].get("body", ""))


@respx.mock
def test_post_review_with_distinct_marker_keys_coexist() -> None:
    """A review from another provider/model is left intact; a gateway with a
    different marker_key creates its own review instead of overwriting it."""
    other = [
        {
            "id": 7,
            "body": "Anthropic summary <!-- lgtmaybe:anthropic/claude-haiku-4-5 -->",
            "user": {"login": "github-actions[bot]"},
        }
    ]
    respx.route(method="GET", url=REVIEWS_URL).mock(return_value=httpx.Response(200, json=other))

    create_bodies: list[dict[object, object]] = []
    put_calls: list[httpx.Request] = []

    def capture_create(request: httpx.Request) -> httpx.Response:
        create_bodies.append(json.loads(request.content))
        return httpx.Response(201, json={"id": 8})

    def capture_put(request: httpx.Request) -> httpx.Response:
        put_calls.append(request)
        return httpx.Response(200, json={"id": 7})

    respx.route(method="PUT").mock(side_effect=capture_put)
    respx.route(method="POST", url=REVIEWS_URL).mock(side_effect=capture_create)

    gw = RestGitHubGateway(
        repo=REPO,
        pr_number=PR_NUMBER,
        token=TOKEN,
        client=httpx.Client(),
        marker_key="openai/gpt-4.1-mini",
    )
    gw.post_review(submission(FINDINGS, "OpenAI summary", diff=SAMPLE_DIFF))

    assert len(put_calls) == 0, "must not overwrite another provider's review"
    assert len(create_bodies) == 1
    assert "<!-- lgtmaybe:openai/gpt-4.1-mini -->" in str(create_bodies[0].get("body", ""))


# ---------------------------------------------------------------------------
# Fingerprinting + auto-resolve of fixed conversations
# ---------------------------------------------------------------------------


def _mark_existing_review() -> None:
    """Route the reviews GET so an existing lgtmaybe review is found (a re-run)
    and the PUT that updates its summary succeeds. Also routes the calls a
    re-run's individual inline posting now makes (#443): the posted-comments
    listing (dedupe), the comment POST, and the lazy PR-head fetch that anchors
    a run with no completion watermark."""
    existing = [
        {
            "id": 99,
            "body": f"Old summary {MARKER}",
            "commit_id": "deadbee",
            "user": {"login": "github-actions[bot]"},
        }
    ]
    respx.route(method="GET", url=REVIEWS_URL).mock(return_value=httpx.Response(200, json=existing))
    respx.route(method="PUT", url=f"{REVIEWS_URL}/99").mock(
        return_value=httpx.Response(200, json={"id": 99})
    )
    respx.route(method="GET", url=REVIEW_COMMENTS_URL + "?per_page=100").mock(
        return_value=httpx.Response(200, json=[])
    )
    respx.route(method="POST", url=REVIEW_COMMENTS_URL).mock(
        return_value=httpx.Response(201, json={"id": 1000})
    )
    respx.route(method="GET", url=PR_URL).mock(return_value=httpx.Response(200, json=_pr_detail()))


class _GraphQL:
    """Records GraphQL calls and replies based on the operation in the query."""

    def __init__(self, threads: list[dict[object, object]]) -> None:
        self._threads = threads
        self.replies: list[dict[str, object]] = []
        self.resolved: list[str] = []
        self.unresolved: list[str] = []
        self.queried = False

    def __call__(self, request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        query = payload["query"]
        variables = payload.get("variables", {})
        if "reviewThreads" in query:
            self.queried = True
            return httpx.Response(
                200,
                json={
                    "data": {
                        "repository": {
                            "pullRequest": {
                                "reviewThreads": {
                                    "pageInfo": {"hasNextPage": False, "endCursor": None},
                                    "nodes": self._threads,
                                }
                            }
                        }
                    }
                },
            )
        if "addPullRequestReviewThreadReply" in query:
            self.replies.append(variables)
            return httpx.Response(200, json={"data": {"addPullRequestReviewThreadReply": {}}})
        if "unresolveReviewThread" in query:
            self.unresolved.append(variables["threadId"])
            return httpx.Response(200, json={"data": {"unresolveReviewThread": {}}})
        if "resolveReviewThread" in query:
            self.resolved.append(variables["threadId"])
            return httpx.Response(200, json={"data": {"resolveReviewThread": {}}})
        raise AssertionError(f"unexpected GraphQL operation: {query}")


def _thread(
    fingerprint: str,
    *,
    outdated: bool,
    resolved: bool = False,
    tid: str = "T1",
    comment_id: int = 555,
) -> dict:
    body = f"**[MEDIUM] Old issue**\n\nbody\n\n<!-- lgtmaybe-finding:{fingerprint} -->"
    return {
        "id": tid,
        "isResolved": resolved,
        "isOutdated": outdated,
        "comments": {"nodes": [{"body": body, "databaseId": comment_id, "viewerDidAuthor": True}]},
    }


@respx.mock
def test_post_review_embeds_finding_fingerprint() -> None:
    """Each inline comment carries a hidden fingerprint marker so a later run can
    tell which conversation a finding belongs to."""
    respx.route(method="GET", url=REVIEWS_URL).mock(return_value=httpx.Response(200, json=[]))
    created_bodies: list[dict[object, object]] = []

    def capture_create(request: httpx.Request) -> httpx.Response:
        created_bodies.append(json.loads(request.content))
        return httpx.Response(201, json={"id": 1})

    respx.route(method="POST", url=REVIEWS_URL).mock(side_effect=capture_create)

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission(FINDINGS, "Summary text", diff=SAMPLE_DIFF))

    fp = finding_fingerprint("src/app.py", "Import order")
    body = created_bodies[0]["comments"][0]["body"]
    assert f"<!-- lgtmaybe-finding:{fp} -->" in body


@respx.mock
def test_resolve_fixed_resolves_outdated_disappeared_thread() -> None:
    """A prior lgtmaybe thread whose finding is gone AND whose code is outdated is
    replied to and resolved."""
    _mark_existing_review()
    gone_fp = finding_fingerprint("src/old.py", "Removed bug")
    graphql = _GraphQL([_thread(gone_fp, outdated=True, tid="THREAD1")])
    respx.route(method="POST", url=GRAPHQL_URL).mock(side_effect=graphql)
    # The marker rewrite is part of resolving; mock it rather than relying on an
    # exception guard to swallow an unmocked request.
    respx.route(method="PATCH").mock(return_value=httpx.Response(200, json={}))

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission(FINDINGS, "New summary", diff=SAMPLE_DIFF, completed_sha="deadbee"))

    assert graphql.resolved == ["THREAD1"]
    assert len(graphql.replies) == 1
    assert graphql.replies[0]["threadId"] == "THREAD1"


@respx.mock
def test_resolve_fixed_rewrites_fingerprint_to_resolved_marker() -> None:
    """Resolving a fixed thread also rewrites the original comment's fingerprint
    marker into the disjoint "resolved" family, so a later run's fingerprint scan
    (which matches only the active marker) no longer sees it — a reintroduced
    finding posts again instead of being suppressed forever."""
    _mark_existing_review()
    gone_fp = finding_fingerprint("src/old.py", "Removed bug")
    graphql = _GraphQL([_thread(gone_fp, outdated=True, tid="THREAD1", comment_id=555)])
    respx.route(method="POST", url=GRAPHQL_URL).mock(side_effect=graphql)

    patched: list[dict[str, object]] = []

    def capture_patch(request: httpx.Request) -> httpx.Response:
        patched.append(json.loads(request.content))
        return httpx.Response(200, json={"id": 555})

    respx.route(method="PATCH", url=f"{BASE_URL}/repos/{REPO}/pulls/comments/555").mock(
        side_effect=capture_patch
    )

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission(FINDINGS, "New summary", diff=SAMPLE_DIFF, completed_sha="deadbee"))

    assert graphql.resolved == ["THREAD1"]
    assert len(patched) == 1
    body = str(patched[0]["body"])
    assert f"<!-- lgtmaybe-resolved-fingerprint:{gone_fp} -->" in body
    assert "<!-- lgtmaybe-finding:" not in body


@respx.mock
def test_resolve_fixed_marker_rewrite_failure_never_fails_review() -> None:
    """A failed marker rewrite leaves the thread open for a later retry."""
    _mark_existing_review()
    gone_fp = finding_fingerprint("src/old.py", "Removed bug")
    graphql = _GraphQL([_thread(gone_fp, outdated=True, tid="THREAD1", comment_id=555)])
    respx.route(method="POST", url=GRAPHQL_URL).mock(side_effect=graphql)
    respx.route(method="PATCH", url=f"{BASE_URL}/repos/{REPO}/pulls/comments/555").mock(
        return_value=httpx.Response(500)
    )

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    # Must not raise, and resolution is never attempted without retired markers.
    gw.post_review(submission(FINDINGS, "New summary", diff=SAMPLE_DIFF, completed_sha="deadbee"))

    assert graphql.resolved == []
    assert graphql.unresolved == []
    assert graphql.replies == []


@respx.mock
def test_resolve_fixed_skips_still_present_finding() -> None:
    """A thread whose finding is still produced this run is left open."""
    _mark_existing_review()
    present_fp = finding_fingerprint("src/app.py", "Import order")  # matches FINDINGS
    graphql = _GraphQL([_thread(present_fp, outdated=True, tid="THREAD1")])
    respx.route(method="POST", url=GRAPHQL_URL).mock(side_effect=graphql)

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission(FINDINGS, "New summary", diff=SAMPLE_DIFF, completed_sha="deadbee"))

    assert graphql.resolved == []
    assert graphql.replies == []


@respx.mock
def test_resolve_fixed_skips_non_outdated_thread() -> None:
    """A disappeared finding whose thread is NOT outdated is left open — the code
    under it didn't change, so we can't conclude it was fixed."""
    _mark_existing_review()
    gone_fp = finding_fingerprint("src/old.py", "Removed bug")
    graphql = _GraphQL([_thread(gone_fp, outdated=False, tid="THREAD1")])
    respx.route(method="POST", url=GRAPHQL_URL).mock(side_effect=graphql)

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission(FINDINGS, "New summary", diff=SAMPLE_DIFF, completed_sha="deadbee"))

    assert graphql.resolved == []


@respx.mock
def test_resolve_fixed_skips_already_resolved_thread() -> None:
    """An already-resolved thread is never re-resolved."""
    _mark_existing_review()
    gone_fp = finding_fingerprint("src/old.py", "Removed bug")
    graphql = _GraphQL([_thread(gone_fp, outdated=True, resolved=True, tid="THREAD1")])
    respx.route(method="POST", url=GRAPHQL_URL).mock(side_effect=graphql)

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission(FINDINGS, "New summary", diff=SAMPLE_DIFF, completed_sha="deadbee"))

    assert graphql.resolved == []


@respx.mock
def test_resolve_fixed_ignores_non_lgtmaybe_threads() -> None:
    """A human review thread (no fingerprint marker) is never touched."""
    _mark_existing_review()
    human_thread = {
        "id": "HUMAN",
        "isResolved": False,
        "isOutdated": True,
        "comments": {"nodes": [{"body": "please rename this variable"}]},
    }
    graphql = _GraphQL([human_thread])
    respx.route(method="POST", url=GRAPHQL_URL).mock(side_effect=graphql)

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission(FINDINGS, "New summary", diff=SAMPLE_DIFF, completed_sha="deadbee"))

    assert graphql.resolved == []


@respx.mock
def test_resolve_fixed_disabled_makes_no_graphql_call() -> None:
    """With resolve_fixed=False, no GraphQL request is made at all."""
    _mark_existing_review()
    gone_fp = finding_fingerprint("src/old.py", "Removed bug")
    graphql = _GraphQL([_thread(gone_fp, outdated=True, tid="THREAD1")])
    respx.route(method="POST", url=GRAPHQL_URL).mock(side_effect=graphql)

    gw = RestGitHubGateway(
        repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client(), resolve_fixed=False
    )
    gw.post_review(submission(FINDINGS, "New summary", diff=SAMPLE_DIFF))

    assert graphql.queried is False
    assert graphql.resolved == []


@respx.mock
def test_resolve_fixed_skipped_on_first_review() -> None:
    """On the first review (no existing one) there are no prior threads, so the
    resolve pass is not even attempted."""
    respx.route(method="GET", url=REVIEWS_URL).mock(return_value=httpx.Response(200, json=[]))
    respx.route(method="POST", url=REVIEWS_URL).mock(
        return_value=httpx.Response(201, json={"id": 1})
    )
    graphql = _GraphQL([])
    respx.route(method="POST", url=GRAPHQL_URL).mock(side_effect=graphql)

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission(FINDINGS, "Summary", diff=SAMPLE_DIFF))

    assert graphql.queried is False


@respx.mock
@pytest.mark.parametrize(
    ("findings", "summary", "diff"),
    [
        pytest.param([], "⚠️ lgtmaybe review failed: boom", None, id="failure-notice"),
        pytest.param(FINDINGS, "partial summary", SAMPLE_DIFF, id="incomplete-run"),
    ],
)
def test_resolve_fixed_skipped_without_watermark(
    findings: list[ReviewFinding], summary: str, diff: str | None
) -> None:
    """A run with no completion watermark (a failure notice, whose submission
    names no completed head, or a partial run after a lens failure, SIGTERM or
    max_review_seconds) has reviewed nothing: an absent finding is not
    evidence of a fix, so threads stay open (#747)."""
    _mark_existing_review()
    gone_fp = finding_fingerprint("src/old.py", "Removed bug")
    graphql = _GraphQL([_thread(gone_fp, outdated=True, tid="THREAD1")])
    respx.route(method="POST", url=GRAPHQL_URL).mock(side_effect=graphql)

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission(findings, summary, diff=diff))

    assert graphql.queried is False
    assert graphql.resolved == []


@respx.mock
def test_resolve_fixed_swallows_graphql_error() -> None:
    """A GraphQL failure during the resolve pass never fails the review."""
    _mark_existing_review()
    respx.route(method="POST", url=GRAPHQL_URL).mock(return_value=httpx.Response(500))

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    # Must not raise.
    gw.post_review(submission(FINDINGS, "New summary", diff=SAMPLE_DIFF, completed_sha="deadbee"))


@respx.mock
def test_unanchored_finding_demoted_to_body_not_inline() -> None:
    """A finding flagged anchored=False is never posted inline on a guessed line;
    it is appended to the review body so the signal survives without a wrong anchor."""
    respx.route(method="GET", url=REVIEWS_URL).mock(return_value=httpx.Response(200, json=[]))
    created_bodies: list[dict[object, object]] = []

    def capture_create(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        created_bodies.append(body)
        return httpx.Response(201, json={"id": 1, "body": body.get("body", "")})

    respx.route(method="POST", url=REVIEWS_URL).mock(side_effect=capture_create)

    findings = [
        ReviewFinding(
            path="src/app.py",
            line=2,
            side="RIGHT",
            severity=Severity.high,
            title="Anchored finding",
            body="this one is placed inline",
        ),
        ReviewFinding(
            path="src/app.py",
            line=2,  # a real changed line, but we could not anchor it — must NOT post inline
            side="RIGHT",
            severity=Severity.high,
            title="Unplaced finding",
            body="this one has no trustworthy line",
            anchored=False,
        ),
    ]

    client = httpx.Client()
    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=client)
    gw.post_review(submission(findings, "Summary text", diff=SAMPLE_DIFF))

    body = created_bodies[0]
    comments = body.get("comments", [])
    titles_inline = [c["body"] for c in comments]
    assert len(comments) == 1
    assert all("Unplaced finding" not in c for c in titles_inline)
    # The demoted finding survives in the review body instead.
    rendered = str(body.get("body", ""))
    assert "Unplaced finding" in rendered
    # Framed as a feature for the reader, not an apology about our internals:
    # no pipeline jargon ("anchor") leaks into customer-facing copy.
    assert "### Additional findings" in rendered
    assert "anchor" not in rendered.lower()
    assert "Couldn't anchor" not in rendered


# ---------------------------------------------------------------------------
# describe comment: idempotent upsert
# ---------------------------------------------------------------------------

DESCRIBE_MARKER = "<!-- lgtmaybe-describe -->"


@respx.mock
def test_post_describe_comment_creates_with_marker() -> None:
    respx.route(method="GET", url__startswith=COMMENTS_URL).mock(
        return_value=httpx.Response(200, json=[])
    )
    captured: dict[str, object] = {}

    def capture(request: httpx.Request) -> httpx.Response:
        captured.update(json.loads(request.content))
        return httpx.Response(201, json={"id": 1})

    respx.route(method="POST", url=COMMENTS_URL).mock(side_effect=capture)

    gateway = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN)
    gateway.post_describe_comment("## Title\n\nBody")

    body = str(captured["body"])
    assert body.startswith("## Title")
    assert DESCRIBE_MARKER in body


@respx.mock
def test_post_describe_comment_updates_existing_in_place() -> None:
    existing = [
        {"id": 7, "body": "unrelated comment"},
        {
            "id": 9,
            "body": f"old description\n\n{DESCRIBE_MARKER}",
            "user": {"login": "github-actions[bot]"},
        },
    ]
    respx.route(method="GET", url__startswith=COMMENTS_URL).mock(
        return_value=httpx.Response(200, json=existing)
    )
    captured: dict[str, object] = {}

    def capture(request: httpx.Request) -> httpx.Response:
        captured.update(json.loads(request.content))
        return httpx.Response(200, json={"id": 9})

    patch_route = respx.route(
        method="PATCH", url=f"{BASE_URL}/repos/{REPO}/issues/comments/9"
    ).mock(side_effect=capture)
    post_route = respx.route(method="POST", url=COMMENTS_URL).mock(
        return_value=httpx.Response(201, json={"id": 99})
    )

    gateway = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN)
    gateway.post_describe_comment("## New title")

    assert patch_route.called
    assert not post_route.called
    assert "## New title" in str(captured["body"])


@respx.mock
def test_post_describe_comment_scoped_by_marker_key() -> None:
    respx.route(method="GET", url__startswith=COMMENTS_URL).mock(
        return_value=httpx.Response(200, json=[])
    )
    captured: dict[str, object] = {}

    def capture(request: httpx.Request) -> httpx.Response:
        captured.update(json.loads(request.content))
        return httpx.Response(201, json={"id": 1})

    respx.route(method="POST", url=COMMENTS_URL).mock(side_effect=capture)

    gateway = RestGitHubGateway(
        repo=REPO, pr_number=PR_NUMBER, token=TOKEN, marker_key="ollama/llama3"
    )
    gateway.post_describe_comment("body")

    assert "<!-- lgtmaybe-describe:ollama/llama3 -->" in str(captured["body"])


# ---------------------------------------------------------------------------
# diagram comment: idempotent upsert (own marker family)
# ---------------------------------------------------------------------------

DIAGRAM_MARKER = "<!-- lgtmaybe-diagram -->"


@respx.mock
def test_post_diagram_comment_creates_with_marker() -> None:
    respx.route(method="GET", url__startswith=COMMENTS_URL).mock(
        return_value=httpx.Response(200, json=[])
    )
    captured: dict[str, object] = {}

    def capture(request: httpx.Request) -> httpx.Response:
        captured.update(json.loads(request.content))
        return httpx.Response(201, json={"id": 1})

    respx.route(method="POST", url=COMMENTS_URL).mock(side_effect=capture)

    gateway = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN)
    gateway.post_diagram_comment("## Diagram\n\n```mermaid\nflowchart LR\n```")

    body = str(captured["body"])
    assert body.startswith("## Diagram")
    assert DIAGRAM_MARKER in body


@respx.mock
def test_post_diagram_comment_updates_existing_in_place() -> None:
    existing = [
        {"id": 7, "body": f"old description\n\n{DESCRIBE_MARKER}"},
        {
            "id": 9,
            "body": f"old diagram\n\n{DIAGRAM_MARKER}",
            "user": {"login": "github-actions[bot]"},
        },
    ]
    respx.route(method="GET", url__startswith=COMMENTS_URL).mock(
        return_value=httpx.Response(200, json=existing)
    )
    captured: dict[str, object] = {}

    def capture(request: httpx.Request) -> httpx.Response:
        captured.update(json.loads(request.content))
        return httpx.Response(200, json={"id": 9})

    patch_route = respx.route(
        method="PATCH", url=f"{BASE_URL}/repos/{REPO}/issues/comments/9"
    ).mock(side_effect=capture)
    post_route = respx.route(method="POST", url=COMMENTS_URL).mock(
        return_value=httpx.Response(201, json={"id": 99})
    )

    gateway = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN)
    gateway.post_diagram_comment("## New diagram")

    # Edits the diagram comment (id 9), never the sibling describe comment.
    assert patch_route.called
    assert not post_route.called
    assert "## New diagram" in str(captured["body"])


@respx.mock
def test_post_diagram_comment_scoped_by_marker_key() -> None:
    respx.route(method="GET", url__startswith=COMMENTS_URL).mock(
        return_value=httpx.Response(200, json=[])
    )
    captured: dict[str, object] = {}

    def capture(request: httpx.Request) -> httpx.Response:
        captured.update(json.loads(request.content))
        return httpx.Response(201, json={"id": 1})

    respx.route(method="POST", url=COMMENTS_URL).mock(side_effect=capture)

    gateway = RestGitHubGateway(
        repo=REPO, pr_number=PR_NUMBER, token=TOKEN, marker_key="ollama/llama3"
    )
    gateway.post_diagram_comment("body")

    assert "<!-- lgtmaybe-diagram:ollama/llama3 -->" in str(captured["body"])


@respx.mock
def test_list_conversation_comments_reads_every_page_with_authors() -> None:
    """The existing-overview scan reads the whole PR conversation, author first."""
    page_two = f"{COMMENTS_URL}?per_page=100&page=2"
    respx.route(method="GET", url=f"{COMMENTS_URL}?per_page=100").mock(
        return_value=httpx.Response(
            200,
            json=[{"id": 1, "body": "first", "user": {"login": "alice"}}],
            headers={"Link": f'<{page_two}>; rel="next"'},
        )
    )
    respx.route(method="GET", url=page_two).mock(
        return_value=httpx.Response(200, json=[{"id": 2, "body": None, "user": None}])
    )

    gateway = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN)

    assert gateway.list_conversation_comments() == [("alice", "first"), ("", "")]


# ---------------------------------------------------------------------------
# PR labels: reconcile the managed set, best-effort
# ---------------------------------------------------------------------------

LABELS_URL = f"{BASE_URL}/repos/{REPO}/issues/{PR_NUMBER}/labels"


@respx.mock
def test_apply_pr_labels_reconciles_managed_labels_only() -> None:
    current = [{"name": "review-effort/2"}, {"name": "bug"}, {"name": "possible-security-issue"}]
    respx.route(method="GET", url__startswith=LABELS_URL).mock(
        return_value=httpx.Response(200, json=current)
    )
    deleted: list[str] = []

    def capture_delete(request: httpx.Request) -> httpx.Response:
        # The label name is one URL-encoded path segment after /labels/.
        deleted.append(request.url.raw_path.decode().rsplit("/", 1)[-1])
        return httpx.Response(200, json=[])

    respx.route(method="DELETE", url__startswith=LABELS_URL).mock(side_effect=capture_delete)
    added: dict[str, object] = {}

    def capture_post(request: httpx.Request) -> httpx.Response:
        added.update(json.loads(request.content))
        return httpx.Response(200, json=[])

    respx.route(method="POST", url=LABELS_URL).mock(side_effect=capture_post)

    gateway = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN)
    gateway.apply_pr_labels(["review-effort/4", "possible-security-issue"])

    # Stale managed label removed; the human's "bug" label untouched.
    assert deleted == ["review-effort%2F2"]  # slash quoted: one path segment
    # Only the genuinely new label is added (the security one already exists).
    assert added == {"labels": ["review-effort/4"]}


@respx.mock
def test_apply_pr_labels_replaces_a_stale_risk_level() -> None:
    """The risk/ family holds one level: a new verdict replaces the old one, and
    a run that reports none (risk off, or unavailable) removes the stale claim."""
    current = [{"name": "risk/medium"}, {"name": "bug"}]
    respx.route(method="GET", url__startswith=LABELS_URL).mock(
        return_value=httpx.Response(200, json=current)
    )
    deleted: list[str] = []

    def capture_delete(request: httpx.Request) -> httpx.Response:
        deleted.append(request.url.raw_path.decode().rsplit("/", 1)[-1])
        return httpx.Response(200, json=[])

    respx.route(method="DELETE", url__startswith=LABELS_URL).mock(side_effect=capture_delete)
    added: dict[str, object] = {}

    def capture_post(request: httpx.Request) -> httpx.Response:
        added.update(json.loads(request.content))
        return httpx.Response(200, json=[])

    respx.route(method="POST", url=LABELS_URL).mock(side_effect=capture_post)
    gateway = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN)

    gateway.apply_pr_labels(["review-effort/1", "risk/high"])
    assert deleted == ["risk%2Fmedium"]
    assert added == {"labels": ["review-effort/1", "risk/high"]}

    deleted.clear()
    gateway.apply_pr_labels(["review-effort/1"])
    assert deleted == ["risk%2Fmedium"]


@respx.mock
def test_apply_pr_labels_swallows_api_failures() -> None:
    respx.route(method="GET", url__startswith=LABELS_URL).mock(return_value=httpx.Response(500))

    gateway = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN)
    gateway.apply_pr_labels(["review-effort/1"])  # must not raise


@respx.mock
def test_post_review_empty_findings_skips_diff_fetch() -> None:
    """A findings-free post (e.g. the failure notice) must not fetch the PR.

    With nothing to place inline there is no commentable-line index to build,
    so the full get_pr_context fan-out (metadata, diff, per-file contents,
    commits) would be pure waste on every failure path.
    """
    respx.route(method="GET", url=REVIEWS_URL).mock(return_value=httpx.Response(200, json=[]))
    pr_fetches: list[httpx.Request] = []

    def capture_pr(request: httpx.Request) -> httpx.Response:
        pr_fetches.append(request)
        return httpx.Response(200, json=_pr_detail())

    respx.route(method="GET", url__startswith=PR_URL).mock(side_effect=capture_pr)
    respx.route(method="POST", url=REVIEWS_URL).mock(
        return_value=httpx.Response(201, json={"id": 1})
    )

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission([], "review failed: provider quota exceeded"))  # diff omitted

    assert pr_fetches == [], "empty-findings post_review must not fetch the PR diff/context"


@respx.mock
def test_post_review_diff_none_fetches_bare_diff_only() -> None:
    """With findings but no diff, post_review needs only the diff to build the
    commentable-line index — a single .diff-Accept GET, never the full
    get_pr_context fan-out (metadata, per-file head contents, commits)."""
    respx.route(method="GET", url=REVIEWS_URL).mock(return_value=httpx.Response(200, json=[]))
    respx.route(method="POST", url=REVIEWS_URL).mock(
        return_value=httpx.Response(201, json={"id": 1})
    )
    diff_route = respx.route(
        method="GET", url=PR_URL, headers={"Accept": "application/vnd.github.v3.diff"}
    ).mock(return_value=httpx.Response(200, text=SAMPLE_DIFF))
    other_fetches: list[httpx.Request] = []

    def capture_other(request: httpx.Request) -> httpx.Response:
        other_fetches.append(request)
        return httpx.Response(200, json=_pr_detail())

    # Catches the metadata GET plus the /files and /commits sub-resources.
    respx.route(method="GET", url__startswith=PR_URL).mock(side_effect=capture_other)

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission(FINDINGS, "Summary"))  # diff omitted

    assert diff_route.called
    assert other_fetches == [], "diff=None must fetch the bare diff, not the whole PR context"


@respx.mock
def test_reviews_list_fetched_once_per_run() -> None:
    """last_reviewed_sha + post_review share one paginated reviews lookup.

    Both walk the reviews list for the same marker review; on an incremental
    run they used to paginate the identical, unchanged list twice.
    """
    existing_review_id = 99
    reviews_calls: list[httpx.Request] = []

    def capture_reviews(request: httpx.Request) -> httpx.Response:
        reviews_calls.append(request)
        return httpx.Response(
            200,
            json=[
                {
                    "id": existing_review_id,
                    "body": f"Old summary {MARKER}\n<!-- lgtmaybe-reviewed:def5678 -->",
                    "user": {"login": "github-actions[bot]"},
                }
            ],
        )

    respx.route(method="GET", url=REVIEWS_URL).mock(side_effect=capture_reviews)
    respx.route(method="PUT", url=f"{REVIEWS_URL}/{existing_review_id}").mock(
        return_value=httpx.Response(200, json={"id": existing_review_id})
    )
    # Re-run posting (#443): the finding posts individually; neither call
    # touches the reviews list, which is what this test counts.
    respx.route(method="GET", url=PR_URL).mock(return_value=httpx.Response(200, json=_pr_detail()))
    respx.route(method="GET", url=REVIEW_COMMENTS_URL + "?per_page=100").mock(
        return_value=httpx.Response(200, json=[])
    )
    respx.route(method="POST", url=REVIEW_COMMENTS_URL).mock(
        return_value=httpx.Response(201, json={"id": 1000})
    )

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    assert gw.last_reviewed_sha() == "def5678"
    gw.post_review(submission(FINDINGS, "New summary", diff=SAMPLE_DIFF))

    assert len(reviews_calls) == 1, "the unchanged reviews list must not be re-paginated"
    assert reviews_calls[0].url.params["per_page"] == "100"


@respx.mock
def test_resolve_fixed_threads_are_resolved_concurrently() -> None:
    """Each fixed thread costs a reply + a resolve + a marker rewrite. A PR where
    several findings were fixed at once paid all of that serially; the threads are
    independent, so they overlap."""
    import threading

    _mark_existing_review()
    fps = [finding_fingerprint(f"src/gone{i}.py", "Removed bug") for i in range(4)]
    threads = [
        _thread(fp, outdated=True, tid=f"THREAD{i}", comment_id=600 + i) for i, fp in enumerate(fps)
    ]

    lock = threading.Lock()
    events: list[str] = []
    graphql = _GraphQL(threads)

    def slow_graphql(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        if "mutation" in payload.get("query", ""):
            with lock:
                events.append("start")
            threading.Event().wait(0.05)
            with lock:
                events.append("end")
        return graphql(request)

    respx.route(method="POST", url=GRAPHQL_URL).mock(side_effect=slow_graphql)
    respx.route(method="PATCH").mock(return_value=httpx.Response(200, json={}))

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission(FINDINGS, "New summary", diff=SAMPLE_DIFF, completed_sha="deadbee"))

    assert sorted(graphql.resolved) == [f"THREAD{i}" for i in range(4)]
    first_end = next(i for i, e in enumerate(events) if e == "end")
    assert events[:first_end].count("start") >= 2, f"threads resolved serially: {events}"


@respx.mock
def test_one_failing_thread_does_not_block_the_others() -> None:
    """Pooling must not let a single bad thread take the rest down with it — the
    pass is best-effort per thread, not all-or-nothing."""
    _mark_existing_review()
    fps = [finding_fingerprint(f"src/gone{i}.py", "Removed bug") for i in range(3)]
    threads = [
        _thread(fp, outdated=True, tid=f"THREAD{i}", comment_id=700 + i) for i, fp in enumerate(fps)
    ]
    graphql = _GraphQL(threads)

    def flaky(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        if "THREAD1" in json.dumps(payload.get("variables", {})):
            raise httpx.ConnectError("boom")
        return graphql(request)

    respx.route(method="POST", url=GRAPHQL_URL).mock(side_effect=flaky)
    respx.route(method="PATCH").mock(return_value=httpx.Response(200, json={}))

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission(FINDINGS, "New summary", diff=SAMPLE_DIFF, completed_sha="deadbee"))

    assert sorted(graphql.resolved) == ["THREAD0", "THREAD2"]


@respx.mock
def test_failed_resolve_posts_no_reply() -> None:
    """The reply is the *record* of a resolution, so it must never outlive one.

    Regression: the reply was posted before the resolve, so a `resolveReviewThread`
    the app isn't permitted to make (GitHub answers FORBIDDEN, and GraphQL errors
    come back as HTTP 200) left a "Looks resolved" on a thread that stayed open —
    and the thread then re-qualified on every later run, adding another reply each
    time. Unbounded, not merely duplicated.
    """
    _mark_existing_review()
    gone_fp = finding_fingerprint("src/old.py", "Removed bug")
    graphql = _GraphQL([_thread(gone_fp, outdated=True, tid="THREAD1")])

    def forbid_resolve(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        if "resolveReviewThread" in payload.get("query", ""):
            return httpx.Response(
                200,
                json={
                    "data": None,
                    "errors": [
                        {"type": "FORBIDDEN", "message": "Resource not accessible by integration"}
                    ],
                },
            )
        return graphql(request)

    respx.route(method="POST", url=GRAPHQL_URL).mock(side_effect=forbid_resolve)
    patched: list[httpx.Request] = []
    respx.route(method="PATCH").mock(
        side_effect=lambda request: (patched.append(request), httpx.Response(200, json={}))[1]
    )

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission(FINDINGS, "New summary", diff=SAMPLE_DIFF, completed_sha="deadbee"))

    assert graphql.replies == [], "replied on a thread that was never resolved"
    assert graphql.resolved == []
    assert len(patched) == 2
    assert "lgtmaybe-resolved-fingerprint" in json.loads(patched[0].content)["body"]
    assert json.loads(patched[1].content)["body"].endswith(f"<!-- lgtmaybe-finding:{gone_fp} -->")


@respx.mock
def test_missing_comment_id_never_attempts_resolution() -> None:
    _mark_existing_review()
    gone_fp = finding_fingerprint("src/old.py", "Removed bug")
    graphql = _GraphQL([_thread(gone_fp, outdated=True, tid="THREAD1", comment_id=None)])
    respx.route(method="POST", url=GRAPHQL_URL).mock(side_effect=graphql)

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission(FINDINGS, "New summary", diff=SAMPLE_DIFF, completed_sha="deadbee"))

    assert graphql.resolved == []
    assert graphql.replies == []


@respx.mock
def test_failed_resolve_and_marker_restore_never_fail_the_review() -> None:
    _mark_existing_review()
    gone_fp = finding_fingerprint("src/old.py", "Removed bug")
    graphql = _GraphQL([_thread(gone_fp, outdated=True, tid="THREAD1")])

    def forbid_resolve(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        if "resolveReviewThread" in payload.get("query", ""):
            return httpx.Response(200, json={"data": None, "errors": [{"message": "denied"}]})
        return graphql(request)

    respx.route(method="POST", url=GRAPHQL_URL).mock(side_effect=forbid_resolve)
    patches = iter([httpx.Response(200, json={}), httpx.Response(500)])
    respx.route(method="PATCH").mock(side_effect=lambda request: next(patches))

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission(FINDINGS, "New summary", diff=SAMPLE_DIFF, completed_sha="deadbee"))

    assert graphql.resolved == []
    assert graphql.replies == []


@respx.mock
def test_reply_failure_still_rewrites_the_fingerprint_marker() -> None:
    """The marker rewrite is correctness-critical; the reply is cosmetic.

    Once the thread is resolved it is skipped by `_fixed_threads` forever, so
    this is the only chance to move its fingerprint into the "resolved" family.
    A failing reply must not strand an active marker on a resolved thread — that
    would let re-run dedupe suppress the finding permanently if it came back.
    """
    _mark_existing_review()
    gone_fp = finding_fingerprint("src/old.py", "Removed bug")
    graphql = _GraphQL([_thread(gone_fp, outdated=True, tid="THREAD1")])

    def resolve_ok_reply_fails(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        if "addPullRequestReviewThreadReply" in payload.get("query", ""):
            return httpx.Response(200, json={"errors": [{"message": "reply exploded"}]})
        return graphql(request)

    respx.route(method="POST", url=GRAPHQL_URL).mock(side_effect=resolve_ok_reply_fails)
    patched: list[str] = []

    def capture_patch(request: httpx.Request) -> httpx.Response:
        patched.append(json.loads(request.content)["body"])
        return httpx.Response(200, json={})

    respx.route(method="PATCH").mock(side_effect=capture_patch)

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission(FINDINGS, "New summary", diff=SAMPLE_DIFF, completed_sha="deadbee"))

    assert graphql.resolved == ["THREAD1"]
    assert patched, "resolved thread kept its active fingerprint marker"
    assert "lgtmaybe-resolved-fingerprint:" in patched[0]


@respx.mock
def test_forbidden_resolve_is_attempted_once_per_run() -> None:
    """A refusal is a property of the identity, not of the thread.

    `resolveReviewThread` being forbidden recurs on every thread and every run
    until someone changes the setup, so retrying it per thread just burns API
    calls and repeats the same warning N times. The first refusal stops the rest.

    Bounded to one WAVE, not one call: workers already in flight when the flag is
    set have passed the check. Asserting "exactly one" would pass only because
    the mock answers instantly — with real latency the whole first wave gets
    through — so the assertion is the guarantee the code actually makes.
    """
    _mark_existing_review()
    # Comfortably more threads than the pool is wide, so "at most one wave" is a
    # real constraint rather than something the thread count satisfies anyway.
    fps = [finding_fingerprint(f"src/gone{i}.py", "Removed bug") for i in range(12)]
    threads = [
        _thread(fp, outdated=True, tid=f"THREAD{i}", comment_id=800 + i) for i, fp in enumerate(fps)
    ]
    graphql = _GraphQL(threads)
    attempts: list[str] = []
    lock = threading.Lock()
    # Hold the first full wave inside the mutation until all of them have arrived,
    # so every one of them provably passes the refusal check BEFORE any response
    # lands. Without this the test would pass on luck: respx answers instantly, so
    # the first worker usually trips the flag before the second even starts.
    wave = threading.Barrier(_RESOLVE_WORKERS, timeout=5)

    def forbid_resolve(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        if "resolveReviewThread" in payload.get("query", ""):
            with lock:
                attempts.append(payload["variables"]["threadId"])
                first_wave = len(attempts) <= _RESOLVE_WORKERS
            if first_wave:
                wave.wait()
            return httpx.Response(
                200,
                json={
                    "errors": [
                        {"type": "FORBIDDEN", "message": "Resource not accessible by integration"}
                    ]
                },
            )
        return graphql(request)

    respx.route(method="POST", url=GRAPHQL_URL).mock(side_effect=forbid_resolve)
    respx.route(method="PATCH").mock(return_value=httpx.Response(200, json={}))

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission(FINDINGS, "New summary", diff=SAMPLE_DIFF, completed_sha="deadbee"))

    # Deterministic: the barrier forces the whole first wave through the check,
    # so this is exactly the worst case — and threads beyond it are still skipped.
    assert len(attempts) == _RESOLVE_WORKERS, (
        f"a refused mutation was retried past the first wave "
        f"({len(attempts)} of {len(threads)} threads)"
    )
    assert graphql.replies == []


def _open_thread(body: str, *, resolved: bool = False) -> dict:
    return {
        "isResolved": resolved,
        "comments": {"nodes": [{"body": body, "viewerDidAuthor": True}]},
    }


def _count_threads_page(nodes: list[dict]) -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "data": {
                "repository": {
                    "pullRequest": {
                        "reviewThreads": {
                            "pageInfo": {"hasNextPage": False, "endCursor": None},
                            "nodes": nodes,
                        }
                    }
                }
            }
        },
    )


@respx.mock
def test_open_finding_threads_counts_only_our_unresolved_conversations() -> None:
    """Resolved threads, and anyone else's threads, are not our outstanding business."""
    ours = f"**[MEDIUM] Old**\n\n<!-- lgtmaybe-finding:{finding_fingerprint('a.py', 'Old')} -->"
    resolved_by_us = "**[LOW] Fixed**\n\n<!-- lgtmaybe-resolved-fingerprint:abc1234 -->"
    respx.route(method="POST", url=GRAPHQL_URL).mock(
        return_value=_count_threads_page(
            [
                _open_thread(ours),
                _open_thread(ours),
                _open_thread(ours, resolved=True),  # already closed
                _open_thread(resolved_by_us),  # marker rewritten by resolve-on-fix
                _open_thread("a human's own review comment"),  # not ours
            ]
        )
    )

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    assert gw.count_open_finding_threads() == 2


@respx.mock
def test_graphql_write_retries_once_after_github_rate_limit(
    monkeypatch: MonkeyPatch,
) -> None:
    sleeps: list[float] = []
    monkeypatch.setattr(rest_gateway.time, "sleep", sleeps.append)
    route = respx.route(method="POST", url=GRAPHQL_URL).mock(
        side_effect=[
            httpx.Response(429, headers={"Retry-After": "2"}),
            _count_threads_page([]),
        ]
    )

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())

    assert gw.count_open_finding_threads() == 0
    assert route.call_count == 2
    assert sleeps == [2.0]


@respx.mock
def test_open_finding_thread_count_failure_never_blocks_the_review() -> None:
    """A disclosure nicety must never be the thing that fails a review."""
    respx.route(method="POST", url=GRAPHQL_URL).mock(side_effect=httpx.ConnectError("boom"))

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    assert gw.count_open_finding_threads() == 0


@respx.mock
def test_open_finding_threads_follows_pagination() -> None:
    """A PR with more than 100 conversations pages — a regression that stopped
    after the first page, or replayed it, would otherwise go unnoticed."""
    ours = f"**[MEDIUM] Old**\n\n<!-- lgtmaybe-finding:{finding_fingerprint('a.py', 'Old')} -->"

    def page(nodes: list[dict], *, next_cursor: str | None) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "data": {
                    "repository": {
                        "pullRequest": {
                            "reviewThreads": {
                                "pageInfo": {
                                    "hasNextPage": next_cursor is not None,
                                    "endCursor": next_cursor,
                                },
                                "nodes": nodes,
                            }
                        }
                    }
                }
            },
        )

    seen_cursors: list[str | None] = []

    def graphql(request: httpx.Request) -> httpx.Response:
        cursor = json.loads(request.content)["variables"]["cursor"]
        seen_cursors.append(cursor)
        if cursor is None:
            return page([_open_thread(ours), _open_thread(ours)], next_cursor="page-2")
        return page([_open_thread(ours)], next_cursor=None)

    respx.route(method="POST", url=GRAPHQL_URL).mock(side_effect=graphql)

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())

    assert gw.count_open_finding_threads() == 3  # 2 on page one, 1 on page two
    assert seen_cursors == [None, "page-2"], "the endCursor was not carried into page two"


@respx.mock
def test_review_thread_walk_is_shared_across_consumers() -> None:
    ours = f"x <!-- lgtmaybe-finding:{finding_fingerprint('a.py', 'Old')} -->"
    thread = {**_open_thread(ours), "id": "T1", "path": "a.py", "isOutdated": False}
    graphql = respx.route(method="POST", url=GRAPHQL_URL).mock(
        return_value=_count_threads_page([thread])
    )
    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())

    assert gw.count_open_finding_threads() == 1
    assert len(gw.list_active_findings()) == 1

    assert graphql.call_count == 1


# ---------------------------------------------------------------------------
# Finding badge: the originating lens + the auditor's confidence
# ---------------------------------------------------------------------------


def _capture_created_review() -> list[dict[object, object]]:
    """Route a first-run review POST and collect the payloads it is called with."""
    respx.route(method="GET", url=REVIEWS_URL).mock(return_value=httpx.Response(200, json=[]))
    created: list[dict[object, object]] = []

    def capture_create(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        created.append(body)
        return httpx.Response(201, json={"id": 1, "body": body.get("body", "")})

    respx.route(method="POST", url=REVIEWS_URL).mock(side_effect=capture_create)
    return created


def _badged(**overrides: object) -> ReviewFinding:
    """The FINDINGS entry, plus the two values a badge renders."""
    fields: dict[str, object] = {
        "path": "src/app.py",
        "line": 2,
        "side": "RIGHT",
        "severity": Severity.medium,
        "title": "Import order",
        "body": "sys should be before os",
        "category": "security",
        "confidence": 8,
    }
    fields.update(overrides)
    return ReviewFinding.model_validate(fields)


@respx.mock
def test_inline_comment_title_carries_lens_and_confidence() -> None:
    """The inline comment's title line names the lens that raised the finding and
    the auditor's confidence, so a reader can weigh it without leaving GitHub."""
    created = _capture_created_review()

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission([_badged()], "Summary text", diff=SAMPLE_DIFF))

    body = str(created[0]["comments"][0]["body"])  # type: ignore[index]
    assert body.startswith("**[MEDIUM · security · 80%] Import order**")


@respx.mock
def test_inline_comment_badge_omits_confidence_when_unscored() -> None:
    """With reflection off (or the auditor silent) there is no score, so the
    confidence half is omitted rather than rendered empty."""
    created = _capture_created_review()

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission([_badged(confidence=None)], "Summary text", diff=SAMPLE_DIFF))

    body = str(created[0]["comments"][0]["body"])  # type: ignore[index]
    assert body.startswith("**[MEDIUM · security] Import order**")
    assert "%" not in body


@respx.mock
def test_inline_comment_badge_renders_a_zero_score() -> None:
    """0% is a real verdict, not a missing one — it must still render (the
    falsy-vs-None trap)."""
    created = _capture_created_review()

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission([_badged(confidence=0)], "Summary text", diff=SAMPLE_DIFF))

    body = str(created[0]["comments"][0]["body"])  # type: ignore[index]
    assert body.startswith("**[MEDIUM · security · 0%] Import order**")


@respx.mock
def test_inline_comment_has_no_badge_without_a_category() -> None:
    """An uncategorised finding renders byte-for-byte as it did before badges."""
    created = _capture_created_review()

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission(FINDINGS, "Summary text", diff=SAMPLE_DIFF))

    fp = finding_fingerprint("src/app.py", "Import order")
    identity = finding_identity(FINDINGS[0])
    body = str(created[0]["comments"][0]["body"])  # type: ignore[index]
    assert body == (
        "**[MEDIUM] Import order**\n\nsys should be before os\n\n"
        f"<!-- lgtmaybe-finding:{fp} -->\n<!-- lgtmaybe-identity:{identity} -->"
    )


@respx.mock
def test_demoted_finding_carries_the_badge() -> None:
    """A finding demoted to the review body shows the same badge as an inline one,
    so the two surfaces agree."""
    created = _capture_created_review()

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission([_badged(anchored=False)], "Summary text", diff=SAMPLE_DIFF))

    rendered = str(created[0].get("body", ""))
    assert "### Additional findings" in rendered
    assert "**[MEDIUM · security · 80%] Import order**" in rendered


@respx.mock
def test_broad_finding_carries_the_badge() -> None:
    """A broad finding collapsed into "Broader observations" carries it too."""
    created = _capture_created_review()

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission([_badged(broad=True)], "Summary text", diff=SAMPLE_DIFF))

    rendered = str(created[0].get("body", ""))
    assert "Broader observations" in rendered
    assert "**[MEDIUM · security · 80%] Import order**" in rendered


@respx.mock
def test_badge_leaves_the_hidden_markers_byte_identical() -> None:
    """The badge lives in the visible title line only. The hidden fingerprint and
    identity markers — which key re-run dedupe and resolve-on-fix — are computed
    from the finding's fields, so a score appearing (or not) never moves them."""
    created = _capture_created_review()

    scored, unscored = _badged(), _badged(confidence=None)
    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission([scored], "Summary text", diff=SAMPLE_DIFF))
    scored_body = str(created[0]["comments"][0]["body"])  # type: ignore[index]

    created.clear()
    gw.post_review(submission([unscored], "Summary text", diff=SAMPLE_DIFF))
    unscored_body = str(created[0]["comments"][0]["body"])  # type: ignore[index]

    assert "· security · 80%" in scored_body
    assert "80%" not in unscored_body
    marker_tail = scored_body[scored_body.index("\n\n<!-- lgtmaybe-finding:") :]
    assert marker_tail == unscored_body[unscored_body.index("\n\n<!-- lgtmaybe-finding:") :]
    # And they are exactly the ids derived from the finding — no badge text leaks in.
    assert _finding_keys(scored_body) == {
        finding_fingerprint(scored.path, scored.title),
        finding_identity(scored),
    }


@respx.mock
def test_pre_badge_comment_still_dedupes_against_a_badged_finding() -> None:
    """A comment posted before badges existed (an unbadged title line) is still
    recognised on the next run, so upgrading causes no re-post storm."""
    respx.route(method="POST", url=GRAPHQL_URL).mock(
        side_effect=_GraphQL([])  # no prior threads to resolve
    )

    finding = _badged()
    # Exactly the body run 1 posted before this change: no badge in the title.
    legacy_body = (
        "**[MEDIUM] Import order**\n\nsys should be before os\n\n"
        f"<!-- lgtmaybe-finding:{finding_fingerprint(finding.path, finding.title)} -->\n"
        f"<!-- lgtmaybe-identity:{finding_identity(finding)} -->"
    )
    # Registered BEFORE _mark_existing_review so this legacy listing wins over
    # the helper's empty one (first matching route wins in respx).
    respx.route(method="GET", url__startswith=f"{PR_URL}/comments").mock(
        return_value=httpx.Response(200, json=[{"id": 1, "body": legacy_body}])
    )
    posted: list[httpx.Request] = []

    def capture_post(request: httpx.Request) -> httpx.Response:
        posted.append(request)
        return httpx.Response(201, json={"id": 2})

    respx.route(method="POST", url=f"{PR_URL}/comments").mock(side_effect=capture_post)
    _mark_existing_review()

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())
    gw.post_review(submission([finding], "New summary", diff=SAMPLE_DIFF, completed_sha="deadbee"))

    assert posted == [], "a pre-badge comment must still suppress its re-post"


@respx.mock
@pytest.mark.parametrize("native_commit", ["a" * 40, None])
def test_completed_new_head_preserves_old_native_review(native_commit: str | None) -> None:
    old = {
        "id": 99,
        "body": f"Old summary {MARKER}",
        "commit_id": native_commit,
        "user": {"login": "github-actions[bot]"},
    }
    respx.get(REVIEWS_URL).mock(return_value=httpx.Response(200, json=[old]))
    created = respx.post(REVIEWS_URL).mock(return_value=httpx.Response(201, json={"id": 100}))
    updated = respx.put(f"{REVIEWS_URL}/99").mock(return_value=httpx.Response(200))
    gateway = RestGitHubGateway(REPO, PR_NUMBER, TOKEN, resolve_fixed=False)

    gateway.post_review(submission([], "Clean summary", completed_sha="b" * 40))

    payload = json.loads(created.calls[0].request.content)
    assert payload == {
        "body": f"Clean summary\n\n{MARKER}\n<!-- lgtmaybe-reviewed:{'b' * 40} -->",
        "event": "COMMENT",
        "comments": [],
        "commit_id": "b" * 40,
    }
    assert not updated.called
    assert old["body"] == f"Old summary {MARKER}"


@respx.mock
def test_completed_same_native_head_updates_without_duplicate() -> None:
    respx.get(REVIEWS_URL).mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "id": 99,
                    "body": MARKER,
                    "commit_id": "b" * 40,
                    "user": {"login": "github-actions[bot]"},
                },
            ],
        )
    )
    update = respx.put(f"{REVIEWS_URL}/99").mock(return_value=httpx.Response(200))
    create = respx.post(REVIEWS_URL).mock(return_value=httpx.Response(201, json={"id": 100}))
    gateway = RestGitHubGateway(REPO, PR_NUMBER, TOKEN, resolve_fixed=False)

    gateway.post_review(submission([], "Clean summary", completed_sha="b" * 40))

    assert update.called
    assert not create.called


@respx.mock
def test_latest_provider_summary_across_pages_drives_completion_and_updates() -> None:
    respx.get(REVIEWS_URL + "?per_page=100").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "id": 99,
                    "body": f"{MARKER}\n<!-- lgtmaybe-reviewed:{'a' * 40} -->",
                    "commit_id": "a" * 40,
                    "user": {"login": "github-actions[bot]"},
                }
            ],
            headers={"Link": f'<{REVIEWS_URL}?per_page=100&page=2>; rel="next"'},
        )
    )
    respx.get(REVIEWS_URL + "?per_page=100&page=2").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "id": 102,
                    "body": "<!-- lgtmaybe:other/model -->",
                    "commit_id": "wrong",
                    "user": {"login": "github-actions[bot]"},
                },
                {
                    "id": 101,
                    "body": f"{MARKER}\n<!-- lgtmaybe-reviewed:{'b' * 40} -->",
                    "commit_id": "b" * 40,
                    "user": {"login": "github-actions[bot]"},
                },
            ],
        )
    )
    update = respx.put(f"{REVIEWS_URL}/101").mock(return_value=httpx.Response(200))
    gateway = RestGitHubGateway(REPO, PR_NUMBER, TOKEN, resolve_fixed=False)
    assert gateway.last_completed_sha(diagram_required=False) == "b" * 40

    gateway.post_review(submission([], "Latest summary", completed_sha="b" * 40))

    assert update.called


@respx.mock
def test_initial_completed_review_binds_actual_commit_despite_a_newer_pr_head() -> None:
    respx.get(REVIEWS_URL).mock(return_value=httpx.Response(200, json=[]))
    create = respx.post(REVIEWS_URL).mock(return_value=httpx.Response(201, json={"id": 100}))
    # No lookup of a newer PR head is permitted: only the actually reviewed commit binds it.
    newer_head = respx.get(PR_URL).mock(
        return_value=httpx.Response(200, json={"head": {"sha": "c" * 40}})
    )
    gateway = RestGitHubGateway(REPO, PR_NUMBER, TOKEN, resolve_fixed=False)

    gateway.post_review(submission([], "Clean summary", completed_sha="b" * 40))

    assert json.loads(create.calls[0].request.content)["commit_id"] == "b" * 40

    assert not newer_head.called


@respx.mock
def test_new_native_summary_preserves_one_for_one_inline_dedupe() -> None:
    respx.get(REVIEWS_URL).mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "id": 99,
                    "body": MARKER,
                    "commit_id": "a" * 40,
                    "user": {"login": "github-actions[bot]"},
                },
            ],
        )
    )
    fp = finding_fingerprint(FINDINGS[0].path, FINDINGS[0].title)
    respx.get(REVIEW_COMMENTS_URL + "?per_page=100").mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "body": f"<!-- lgtmaybe-finding:{fp} -->",
                    "user": {"login": "github-actions[bot]"},
                },
                # Someone else's copy of the id is not one of our comments.
                {"body": f"<!-- lgtmaybe-finding:{fp} -->", "user": {"login": "pr-author"}},
            ],
        )
    )
    inline = respx.post(REVIEW_COMMENTS_URL).mock(
        return_value=httpx.Response(201, json={"id": 200})
    )
    summary = respx.post(REVIEWS_URL).mock(return_value=httpx.Response(201, json={"id": 100}))
    gateway = RestGitHubGateway(REPO, PR_NUMBER, TOKEN, resolve_fixed=False)

    gateway.post_review(
        submission(
            [FINDINGS[0], FINDINGS[0]], "Two occurrences", diff=SAMPLE_DIFF, completed_sha="new"
        )
    )

    payload = json.loads(summary.calls[0].request.content)
    assert len(payload["comments"]) == 1, "one occurrence was already posted by us"
    assert not inline.called, "the new occurrence rides the summary review"
    assert payload["commit_id"] == "new"


@respx.mock
def test_new_head_findings_post_in_the_one_review_not_one_call_each() -> None:
    """A fresh native review can carry inline comments; only the update endpoint
    cannot. One content-creating call per finding hits GitHub's secondary rate
    limit (and notifies once per finding) on exactly the PRs with many findings."""
    respx.get(REVIEWS_URL).mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "id": 99,
                    "body": MARKER,
                    "commit_id": "a" * 40,
                    "user": {"login": "github-actions[bot]"},
                },
            ],
        )
    )
    respx.get(REVIEW_COMMENTS_URL + "?per_page=100").mock(return_value=httpx.Response(200, json=[]))
    inline = respx.post(REVIEW_COMMENTS_URL).mock(return_value=httpx.Response(201, json={}))
    summary = respx.post(REVIEWS_URL).mock(return_value=httpx.Response(201, json={"id": 100}))
    findings = [
        FINDINGS[0].model_copy(update={"title": f"finding {i}", "line": line})
        for i, line in enumerate((2, 5, 6) * 20)
    ]
    gateway = RestGitHubGateway(REPO, PR_NUMBER, TOKEN, resolve_fixed=False)

    gateway.post_review(submission(findings, "60 findings", diff=SAMPLE_DIFF, completed_sha="new"))

    assert not inline.called
    assert summary.call_count == 1
    assert len(json.loads(summary.calls[0].request.content)["comments"]) == 60


@respx.mock
def test_inline_failure_never_publishes_complete_new_native_summary() -> None:
    respx.get(REVIEWS_URL).mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "id": 99,
                    "body": MARKER,
                    "commit_id": "a" * 40,
                    "user": {"login": "github-actions[bot]"},
                },
            ],
        )
    )
    respx.get(REVIEW_COMMENTS_URL + "?per_page=100").mock(return_value=httpx.Response(200, json=[]))
    inline = respx.post(REVIEW_COMMENTS_URL).mock(return_value=httpx.Response(201, json={}))
    # The comments ride the summary review itself, so a failed post creates both
    # or neither: there is no state where completion published without them.
    respx.post(REVIEWS_URL).mock(return_value=httpx.Response(500))
    gateway = RestGitHubGateway(REPO, PR_NUMBER, TOKEN, resolve_fixed=False)

    with pytest.raises(httpx.HTTPStatusError):
        gateway.post_review(
            submission(FINDINGS, "Complete summary", diff=SAMPLE_DIFF, completed_sha="new")
        )

    assert not inline.called
    assert gateway.last_completed_sha(diagram_required=False) is None


@respx.mock
def test_summary_creation_failure_is_fatal_and_keeps_old_completion() -> None:
    respx.get(REVIEWS_URL).mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "id": 99,
                    "body": f"{MARKER}\n<!-- lgtmaybe-reviewed:{'a' * 40} -->",
                    "commit_id": "a" * 40,
                    "user": {"login": "github-actions[bot]"},
                },
            ],
        )
    )
    respx.post(REVIEWS_URL).mock(return_value=httpx.Response(500))
    gateway = RestGitHubGateway(REPO, PR_NUMBER, TOKEN, resolve_fixed=False)

    with pytest.raises(httpx.HTTPStatusError):
        gateway.post_review(submission([], "Complete summary", completed_sha="new"))

    assert gateway.last_completed_sha(diagram_required=False) == "a" * 40


@respx.mock
def test_incomplete_new_head_does_not_create_a_complete_native_summary() -> None:
    respx.get(REVIEWS_URL).mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "id": 99,
                    "body": f"{MARKER}\n<!-- lgtmaybe-reviewed:{'a' * 40} -->",
                    "commit_id": "a" * 40,
                    "user": {"login": "github-actions[bot]"},
                },
            ],
        )
    )
    update = respx.put(f"{REVIEWS_URL}/99").mock(return_value=httpx.Response(200))
    create = respx.post(REVIEWS_URL).mock(return_value=httpx.Response(201, json={"id": 100}))
    gateway = RestGitHubGateway(REPO, PR_NUMBER, TOKEN, resolve_fixed=False)
    respx.get(PR_URL).mock(return_value=httpx.Response(200, json=_pr_detail()))

    gateway.post_review(submission([], "<!-- lgtmaybe-incomplete -->"))

    # No new head is stamped by an incomplete run, and the prior watermark is
    # carried forward rather than erased by the in-place edit.
    body = json.loads(update.calls[0].request.content)["body"]
    assert f"lgtmaybe-reviewed:{'a' * 40}" in body
    assert "lgtmaybe-reviewed:new" not in body
    assert not create.called


@respx.mock
def test_rejected_new_head_inline_finding_remains_in_fresh_native_summary() -> None:
    respx.get(REVIEWS_URL).mock(
        return_value=httpx.Response(
            200,
            json=[
                {
                    "id": 99,
                    "body": MARKER,
                    "commit_id": "a" * 40,
                    "user": {"login": "github-actions[bot]"},
                },
            ],
        )
    )
    respx.get(REVIEW_COMMENTS_URL + "?per_page=100").mock(return_value=httpx.Response(200, json=[]))
    respx.post(REVIEW_COMMENTS_URL).mock(return_value=httpx.Response(422))
    # The batched review is refused as a whole; the per-comment fallback then
    # isolates the bad position, exactly as on the first post.
    summary = respx.post(REVIEWS_URL).mock(
        side_effect=[httpx.Response(422), httpx.Response(201, json={"id": 100})]
    )
    gateway = RestGitHubGateway(REPO, PR_NUMBER, TOKEN, resolve_fixed=False)

    gateway.post_review(
        submission(FINDINGS, "Complete summary", diff=SAMPLE_DIFF, completed_sha="b" * 40)
    )

    assert len(json.loads(summary.calls[0].request.content)["comments"]) == 1
    payload = json.loads(summary.calls[1].request.content)
    assert payload["commit_id"] == "b" * 40
    assert "Import order" in payload["body"]
    assert payload["comments"] == []


@respx.mock
def test_a_relative_next_link_is_resolved_against_the_response_url() -> None:
    """RFC 8288 permits a relative Link target; httpx hands it back unresolved."""
    page2_url = f"/repos/{REPO}/pulls/{PR_NUMBER}/reviews?page=2"
    respx.route(method="POST", url="https://api.github.com/graphql").mock(
        return_value=httpx.Response(
            200, json={"data": {"viewer": {"login": "github-actions[bot]"}}}
        )
    )
    respx.route(method="GET", url=REVIEWS_URL).mock(
        side_effect=[
            httpx.Response(200, json=[], headers={"Link": f'<{page2_url}>; rel="next"'}),
            httpx.Response(
                200,
                json=[
                    {
                        "id": 7,
                        "body": f"Old summary {MARKER}\n<!-- lgtmaybe-reviewed:abc1234 -->",
                        "user": {"login": "github-actions[bot]"},
                    }
                ],
            ),
        ]
    )

    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())

    assert gw.last_reviewed_sha() == "abc1234"


@respx.mock
def test_a_failed_inline_comment_leaves_the_existing_summary_untouched() -> None:
    """Comments post before the body edit, so a comment failure does not leave
    a replaced summary missing the finding it was about to attach."""
    existing = [
        {
            "id": 99,
            "body": f"Old summary {MARKER}",
            "commit_id": "headsha123",
            "user": {"login": "github-actions[bot]"},
        }
    ]
    respx.route(method="GET", url=REVIEWS_URL).mock(return_value=httpx.Response(200, json=existing))
    put = respx.route(method="PUT", url=f"{REVIEWS_URL}/99").mock(
        return_value=httpx.Response(200, json={"id": 99})
    )
    respx.route(method="GET", url=REVIEW_COMMENTS_URL + "?per_page=100").mock(
        return_value=httpx.Response(200, json=[])
    )
    respx.route(method="POST", url=REVIEW_COMMENTS_URL).mock(
        return_value=httpx.Response(500, json={"message": "boom"})
    )
    gw = RestGitHubGateway(repo=REPO, pr_number=PR_NUMBER, token=TOKEN, client=httpx.Client())

    with pytest.raises(httpx.HTTPStatusError):
        gw.post_review(
            submission(FINDINGS, "1 finding", diff=SAMPLE_DIFF, completed_sha="headsha123")
        )

    assert not put.called
