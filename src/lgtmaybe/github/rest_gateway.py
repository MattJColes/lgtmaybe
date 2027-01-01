"""RestGitHubGateway: talks to the GitHub REST API.

Implements GitHubGateway with:
- get_pr_context(): fetches diff + paginated file list + base/head SHAs.
- post_review(): batches inline comments + summary; idempotent via a marker comment.

The httpx.Client is injected so tests can use respx without monkey-patching.
All network calls carry an explicit timeout.
"""

from __future__ import annotations

import re
import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.parse import quote, urljoin

import httpx
from tenacity import Retrying, retry_if_result, stop_after_attempt

from lgtmaybe.core.comment import (
    DESCRIBE_MARKER_FAMILY,
    DIAGRAM_MARKER_FAMILY,
    DIAGRAMMED_MARKER,
    REVIEWED_DIFF_MARKER,
    REVIEWED_MARKER,
    current_finding_keys,
    diagrammed_marker,
    finding_keys,
    last_match,
    marker,
    partition_findings,
    render_broad,
    render_demoted,
    render_inline_body,
    retire_stamped_ids,
    reviewed_diff_marker,
    reviewed_marker,
    split_stamped_ids,
    stamped_ids,
    strip_markers,
    unposted,
)
from lgtmaybe.core.diff import (
    CommentableLines,
    build_commentable_lines,
    is_deleted_patch,
    is_reviewable,
    is_scannable_manifest,
)
from lgtmaybe.core.diffparse import split_by_file
from lgtmaybe.core.forge import github_style_work_item, linked_work_items, part_of_numbers
from lgtmaybe.core.head_texts import fetch_head_texts, is_repository_path
from lgtmaybe.core.logging import get_logger
from lgtmaybe.core.models import (
    EFFORT_PREFIX,
    RISK_PREFIX,
    SECURITY_LABEL,
    SPLITTING_LABEL,
    ActiveFinding,
    LinkedWorkItems,
    PRContext,
    PRStack,
    ReviewFinding,
    ReviewSubmission,
    StackLayer,
)
from lgtmaybe.core.ports import DiffUnavailable
from lgtmaybe.core.stable_head import fetch_at_stable_head

from .checkout import clone_base_tree

_log = get_logger(__name__)

# GitHub's API is usually fast, but a cold runner behind a proxy — or a large
# PR's file listing — is not. The timeout exists to cap a hung socket, not to
# race a slow-but-healthy response into a failed review.
_TIMEOUT = httpx.Timeout(60.0)
_MARKER = marker("lgtmaybe", None)
_GRAPHQL_URL = "https://api.github.com/graphql"

# The superset of review-thread fields used across one run. Fetching them once
# is cheaper than paging the same connection separately for each consumer.
# ``viewerDidAuthor`` is how a thread is known to be ours: GitHub answers it for
# the token's own identity, where a login compare would have to reconcile REST's
# ``name[bot]`` with GraphQL's bare ``name`` for an App.
_THREAD_NODE_FIELDS = """
id isResolved isOutdated path
comments(first:1){ nodes{ body databaseId viewerDidAuthor
  reactions(content: THUMBS_DOWN, first: 50){ nodes{ user{ login } } }
} }
"""
_THREADS_QUERY = """
        query($owner:String!,$name:String!,$number:Int!,$cursor:String){
          repository(owner:$owner,name:$name){
            pullRequest(number:$number){
              reviewThreads(first:100, after:$cursor){
                pageInfo{ hasNextPage endCursor }
                nodes{ %s }
              }
            }
          }
        }
        """

# Ten leaves room to drop issues of other repositories and still keep three.
_CLOSING_ISSUES_QUERY = """
        query($owner:String!,$name:String!,$number:Int!){
          repository(owner:$owner,name:$name){
            pullRequest(number:$number){
              closingIssuesReferences(first:10){
                nodes{ number title body repository{ nameWithOwner } }
              }
            }
          }
        }
        """

# Stable name for the merge-gate Check Run (`fail_on`). Teams mark this exact
# name as a required status check in branch protection, so it must not change.
_CHECK_RUN_NAME = "lgtmaybe"

# Hidden marker stamped into the summary review body recording the head SHA
# this review covered, so the next run can review only the commits pushed
# since (commit-scoped incremental review). The capture group is the SHA.
# Defined in core.comment so every forge stamps the same wire format.
_REVIEWED_MARKER = REVIEWED_MARKER
_DIAGRAMMED_MARKER = DIAGRAMMED_MARKER
_REVIEWED_DIFF_MARKER = REVIEWED_DIFF_MARKER


# Concurrency for the per-file head-content fetch. The contents are independent
# GETs, so fetching them serially is pure round-trip latency on a many-file PR.
_CONTENT_FETCH_WORKERS = 8

# Concurrency for resolve-on-fix. Deliberately lower than the read pool above:
# these are writes (reply, resolve, marker rewrite) against one PR, and GitHub
# is stricter about concurrent mutations than concurrent reads.
_RESOLVE_WORKERS = 4


# How many other layers of a stack to name, each side of this PR. Each costs a
# lookup or two, and a model reading ten layer summaries is past the point where
# they help; a chain walk also stops here, so a cycle cannot run away.
_MAX_STACK_LAYERS = 8
# Layers fetched at once. Each layer is one or two independent GETs, so a deep
# stack must not pay them one after another on the context fetch.
_STACK_FETCH_WORKERS = 4


def _head_ref(meta: dict[str, Any]) -> str:
    """The PR's head branch name, or ``""`` when the payload doesn't carry one.

    Read by the spec lens to match a PR against the spec directory it is
    delivering. Defensive about shape because a fork PR whose head repository was
    deleted returns a partial ``head`` object.
    """
    ref = (meta.get("head") or {}).get("ref")
    return ref if isinstance(ref, str) else ""


def _first_comment(node: dict[str, Any]) -> dict[str, Any]:
    """A review thread's opening comment when WE wrote it, else ``{}``.

    Every thread consumer — resolve-on-fix, follow-up validation, the open-thread
    count, 👎 learning — reads our hidden ids off this comment. Anyone can type
    those ids (the identity is a prose-free hash), so a thread someone else
    opened is treated exactly like one with no comments: never ours.
    """
    comments = node.get("comments", {}).get("nodes", [])
    first = comments[0] if comments else {}
    return first if first.get("viewerDidAuthor") is True else {}


def _authored_by(item: dict[str, Any], login: str) -> bool:
    """Whether a REST review or comment payload was written by *login*."""
    user = item.get("user")
    return isinstance(user, dict) and user.get("login") == login


def _diff_refusal_reason(resp: httpx.Response) -> str:
    """GitHub's own words for refusing the diff, with the status for context."""
    try:
        message = resp.json().get("message")
    except (ValueError, AttributeError):
        message = None
    if not isinstance(message, str) or not message.strip():
        message = "GitHub would not serve the diff for this pull request."
    return f"{message.strip()} (HTTP 406 from {resp.request.url})"


def _rate_limited(resp: httpx.Response) -> bool:
    """Whether GitHub answered a request with a rate-limit signal."""
    if resp.status_code == 429:
        return True
    if resp.status_code != 403:
        return False
    return bool(resp.headers.get("retry-after")) or (
        resp.headers.get("x-ratelimit-remaining") == "0"
    )


def _retry_after(resp: httpx.Response) -> float:
    """Seconds GitHub asked us to wait, best-effort (0 when unstated/unparsable)."""
    try:
        return float(resp.headers.get("retry-after", "0"))
    except ValueError:
        return 0.0


class RestGitHubGateway:
    """GitHub REST adapter.

    Args:
        repo:      Full repo name, e.g. "owner/repo".
        pr_number: Pull-request number.
        token:     GitHub personal access token or GITHUB_TOKEN.
        client:    Injected httpx.Client; a default is created if omitted.
    """

    def __init__(
        self,
        repo: str,
        pr_number: int,
        token: str,
        client: httpx.Client | None = None,
        marker_key: str | None = None,
        resolve_fixed: bool = True,
    ) -> None:
        self._repo = repo
        self._pr_number = pr_number
        self._token = token
        self._headers = {
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        # The JSON Accept header rides every REST call bar the raw-content and
        # ``.diff`` ones; the auth header stays out of the client's defaults so an
        # injected client (the tests') is never mutated.
        self._json_headers = {**self._headers, "Accept": "application/vnd.github+json"}
        self._api = f"https://api.github.com/repos/{repo}"
        self._pr_api = f"{self._api}/pulls/{pr_number}"
        self._issue_api = f"{self._api}/issues/{pr_number}"
        self._client = client if client is not None else httpx.Client(timeout=_TIMEOUT)
        # Three disjoint marker families: the review summary, the describe
        # comment, and the change diagram, so an update of one never clobbers
        # another. Each is scoped to the provider/model key when there is one.
        self._marker = marker("lgtmaybe", marker_key)
        self._describe_marker = marker(DESCRIBE_MARKER_FAMILY, marker_key)
        self._diagram_marker = marker(DIAGRAM_MARKER_FAMILY, marker_key)
        self._resolve_fixed = resolve_fixed
        # Per-run cache of "does this login have write+ access?" — feedback
        # learning only trusts a 👎 from someone who can push, and a PR's
        # downvoters repeat across threads.
        self._perm_cache: dict[str, bool] = {}
        # Cached PR head SHA for read-only on-demand file fetches (get_file_contents),
        # populated lazily and reused so a deferral recheck doesn't re-fetch metadata.
        self._head_sha: str | None = None
        # Memoized PR metadata resource: three callers each want one field out of
        # the same GET, and nothing mutates the PR within a run.
        self._meta: Any | None = None
        # Lazily-cloned base tree for ast-grep symbol resolution (cloned at most once,
        # and only if a symbol deferral actually needs it). _done guards the one-shot.
        self._base_root: Path | None = None
        self._base_root_done = False
        # Read cache of list_active_findings, for resolving the threads a
        # submission's validated allowlist names without re-walking them.
        self._active_findings: list[ActiveFinding] | None = None
        self._review_threads_cache: list[dict[str, Any]] | None = None
        # Whether to fetch dependency manifests for the vulnerability scanner
        # (set via set_scan_manifests). Off by default so the overwhelming
        # majority of runs — static analysis is opt-in — pay no extra API calls.
        self._scan_manifests = False
        # Watermark reads and pre-post lookup share one paginated scan. A
        # successful post invalidates it so later reads see the new native summary.
        # _done distinguishes a cached missing match from an unfetched list.
        self._existing_review_entry: tuple[int, str, str | None] | None = None
        self._existing_review_done = False
        self._posting_login: str | None = None

    def _post(self, url: str, **kwargs: Any) -> httpx.Response:
        """POST once more when GitHub explicitly tells us how long to wait."""

        def retry_after(response: httpx.Response) -> bool:
            return response.status_code in {403, 429} and "Retry-After" in response.headers

        def wait(retry_state: Any) -> float:
            response = retry_state.outcome.result()
            try:
                return max(0.0, float(response.headers["Retry-After"]))
            except (KeyError, ValueError):
                return 0.0

        def final_response(retry_state: Any) -> httpx.Response:
            response = retry_state.outcome.result()
            assert isinstance(response, httpx.Response)
            return response

        retrying = Retrying(
            stop=stop_after_attempt(2),
            retry=retry_if_result(retry_after),
            wait=wait,
            sleep=time.sleep,
            retry_error_callback=final_response,
        )
        return retrying(self._client.post, url, **kwargs)

    # ------------------------------------------------------------------
    # GitHubGateway implementation
    # ------------------------------------------------------------------

    def get_pr_context(self) -> PRContext:
        """Fetch PR metadata and the unified diff between the captured commits."""

        def read_meta() -> Any:
            # Bypasses `_pr_meta`'s cache, which would hide a push, and refreshes it.
            self._meta = self._get_json(self._pr_api)
            return self._meta

        def shas(meta: Any) -> tuple[str, str]:
            try:
                return meta["base"]["sha"], meta["head"]["sha"]
            except (KeyError, TypeError) as exc:
                raise RuntimeError(
                    f"PR metadata for {self._repo}#{self._pr_number} is missing the "
                    f"base/head SHA, an unexpected GitHub API response ({exc})."
                ) from exc

        def fetch_listing(meta: Any) -> str:
            base, head = shas(meta)
            return self._fetch_pr_diff(f"{self._api}/compare/{base}...{head}")

        meta, diff = fetch_at_stable_head(
            read_meta, shas, fetch_listing, change=f"{self._repo}#{self._pr_number}"
        )
        base_sha, head_sha = shas(meta)
        # The JSON compare listing stops at 300 files. Read paths and deletions
        # from the same raw comparison instead, checking against the PR total.
        patches = split_by_file(diff, None)
        if len(patches) != meta.get("changed_files"):
            raise RuntimeError("GitHub comparison is incomplete: changed file count mismatch")
        self._head_sha = head_sha
        changed_files = [path for path, _ in patches]
        present = [path for path, patch in patches if not is_deleted_patch(patch)]

        # Fetch head-revision text of reviewable files so the engine can pad hunks
        # with surrounding context. Read-only API fetch — never a checkout — and
        # the engine redacts it before it leaves the process. The fetches are
        # independent, so run them concurrently to cut round-trip latency.
        # The open-conversation count walks the reviewThreads connection, which is
        # a round trip (more on a PR with hundreds of threads) for what is only
        # disclosure metadata. It shares nothing with the content fetches, so it
        # rides the same pool rather than sitting in front of them: on the common
        # single-page PR the whole count hides inside the file-fetch latency.
        reviewable = [path for path in present if is_reviewable(path)]
        # Dependency manifests for the vulnerability scanner. Lockfiles are not
        # reviewable, so they are fetched separately and kept out of
        # `file_contents` — see PRContext.scan_contents. Only fetched when
        # something will actually read them.
        scannable = (
            [path for path in present if is_scannable_manifest(path)]
            if self._scan_manifests
            else []
        )
        # +1, not a shared slot: the count must be free, and taking a worker
        # from the pool would narrow content fetching to
        # _CONTENT_FETCH_WORKERS - 1 for as long as the count runs — turning an
        # overlap into a slowdown on exactly the wide PRs the pool sizing is for.
        with ThreadPoolExecutor(max_workers=_CONTENT_FETCH_WORKERS + 3) as pool:
            open_threads = pool.submit(self.count_open_finding_threads)
            # Like the count: metadata on its own slot, overlapping the fetches.
            stack = pool.submit(self._fetch_stack, meta)
            commits = pool.submit(self._fetch_commit_subjects)

            def fetch(path: str) -> str | None:
                return self._get_file_content(path, head_sha)

            # One read per path across both corpora, submitted after the
            # metadata futures above so the fetches stay one wave with them.
            scan_contents, file_contents = fetch_head_texts(pool, fetch, scannable, reviewable)
            open_finding_threads = open_threads.result()
            pr_stack = stack.result()
            commit_messages = commits.result()

        return PRContext(
            diff=diff,
            changed_files=changed_files,
            base_sha=base_sha,
            head_sha=head_sha,
            repo=self._repo,
            pr_number=self._pr_number,
            file_contents=file_contents,
            scan_contents=scan_contents,
            title=meta.get("title") or "",
            description=meta.get("body") or "",
            commit_messages=commit_messages,
            head_branch=_head_ref(meta),
            open_finding_threads=open_finding_threads,
            stack=pr_stack,
        )

    # ------------------------------------------------------------------
    # Stacked pull requests (adapter-only, read into PRContext.stack)
    # ------------------------------------------------------------------

    def _fetch_stack(self, meta: dict[str, Any]) -> PRStack | None:
        """Where this PR sits in a stack of pull requests, or None.

        GitHub's native stacks put a ``stack`` object on the PR; the stacks API
        then lists every layer bottom to top. Older tools (Graphite, ghstack,
        git-town) stack by basing each PR on the branch of the one below, so
        without the object the chain is walked by branch name. Best-effort
        context: any failure is logged and the review goes on without it.
        """
        try:
            native = meta.get("stack")
            if isinstance(native, dict):
                return self._native_stack(native)
            return self._chained_stack(meta)
        except (httpx.HTTPError, KeyError, TypeError, ValueError, IndexError) as exc:
            _log.warning("could not read the pull request's stack", extra={"error": str(exc)})
            return None

    def _native_stack(self, native: dict[str, Any]) -> PRStack | None:
        listing = self._get_json(f"{self._api}/stacks/{int(native['number'])}")
        numbers = [
            int(pr["number"])
            for pr in listing["pull_requests"]
            if pr.get("state", "open") == "open"
        ]
        if self._pr_number not in numbers:
            return None
        at = numbers.index(self._pr_number)
        below = numbers[:at][-_MAX_STACK_LAYERS:]
        above = numbers[at + 1 :][:_MAX_STACK_LAYERS]
        layers = self._stack_layers([(number, None) for number in below + above])
        # Position and size from the listing, not the payload: the block names the
        # listing's layers, and the payload can still count ones no longer open.
        return PRStack(
            position=at + 1,
            size=len(numbers),
            base_ref=str(native["base"]["ref"]),
            below=layers[: len(below)],
            above=layers[len(below) :],
        )

    def _chained_stack(self, meta: dict[str, Any]) -> PRStack | None:
        """The chain of open PRs this one is based on, and those based on it.

        Same-repository only: a fork's branch names say nothing about this
        repository's branches. A side ends naturally at the default branch or a
        step with no match (a branch no PR heads, a last layer). An ambiguous
        step, a branch already seen or the layer cap also end it, but leave the
        stack ``complete=False``: its position, size and base are then guesses,
        and the engine does not present them as facts.
        """
        head = meta.get("head") or {}
        if (head.get("repo") or {}).get("full_name") != self._repo:
            return None
        base = meta["base"]
        default = (base.get("repo") or {}).get("default_branch")
        ref, head_ref = str(base["ref"]), str(head["ref"])
        owner = quote(self._repo.split("/", 1)[0], safe="")
        seen = {head_ref}
        # (number, title) per layer while walking: each step depends on the one
        # before, but the layers' file lists do not, so they are fetched after.
        below: list[tuple[int, str | None]] = []
        complete = True
        while ref != default:
            if ref in seen or len(below) == _MAX_STACK_LAYERS:
                complete = False
                break
            parents = self._get_json(
                f"{self._api}/pulls?state=open&head={owner}:{quote(ref, safe='')}&per_page=2"
            )
            if len(parents) != 1:
                complete = complete and not parents
                break
            seen.add(ref)
            below.insert(0, (int(parents[0]["number"]), parents[0].get("title")))
            ref = str(parents[0]["base"]["ref"])
        above: list[tuple[int, str | None]] = []
        tip = head_ref
        while True:
            children = self._get_json(
                f"{self._api}/pulls?state=open&base={quote(tip, safe='')}&per_page=2"
            )
            if len(children) != 1:
                complete = complete and not children
                break
            child_head = children[0]["head"]
            tip = str(child_head["ref"])
            if (child_head.get("repo") or {}).get("full_name") != self._repo:
                break  # a fork's PR is not a layer: this side ends here
            if tip in seen or len(above) == _MAX_STACK_LAYERS:
                complete = False
                break
            seen.add(tip)
            above.append((int(children[0]["number"]), children[0].get("title")))
        if not below and not above:
            return None
        layers = self._stack_layers(below + above)
        return PRStack(
            position=len(below) + 1,
            size=len(below) + 1 + len(above),
            base_ref=ref,
            below=layers[: len(below)],
            above=layers[len(below) :],
            complete=complete,
        )

    def _stack_layers(self, layers: list[tuple[int, str | None]]) -> list[StackLayer]:
        """Fetch several layers at once, keeping their bottom-to-top order."""
        if not layers:
            return []
        with ThreadPoolExecutor(max_workers=min(len(layers), _STACK_FETCH_WORKERS)) as pool:
            return list(pool.map(lambda layer: self._stack_layer(*layer), layers))

    def _stack_layer(self, number: int, title: str | None = None) -> StackLayer:
        """Another layer's number, title and changed files (the first page)."""
        if title is None:
            title = str(self._get_json(f"{self._api}/pulls/{number}").get("title") or "")
        files = self._get_json(f"{self._api}/pulls/{number}/files?per_page=100")
        return StackLayer(
            number=number, title=title, files=[str(item["filename"]) for item in files]
        )

    def post_review(self, submission: ReviewSubmission) -> None:
        """Post (or update) a single review with batched inline comments.

        A completed review at a new commit gets a fresh native summary carrying
        its not-yet-posted inline comments in the same single POST; reruns at
        that commit update it in-place. Older summaries retain their history.

        ``submission.completed_sha`` drives the reviewed-SHA stamp, re-run
        inline-comment posting and resolve-on-fix. It is never inferred here: a
        failure notice posts through the same method with no completed head and
        must never record "reviewed up to head", or the next run would skip
        commits nobody reviewed.

        ``submission.diff`` is optional; when omitted the method fetches just
        the PR diff (one ``.diff``-Accept GET — never the full ``get_pr_context``
        fan-out) to build the commentable-line index. With no findings there is
        nothing to anchor, so even that fetch is skipped — a failure notice must
        not re-fetch anything (and must still post when a fetch is exactly what
        failed).
        """
        findings, summary, diff = submission.findings, submission.summary, submission.diff
        reviewed_sha = submission.completed_sha
        if diff is None and findings:
            diff = self._fetch_pr_diff(self._pr_api)

        commentable: CommentableLines = build_commentable_lines(diff or "")
        inline, demoted, broad = self._partition_findings(findings, commentable)
        comments = [comment for comment, _finding in inline]

        existing = self._find_existing_review_entry()

        def build_body(demoted_findings: list[ReviewFinding]) -> str:
            # A watermark is only ever the one appended below, so any in the
            # content is stripped rather than left for a reader to take as ours.
            # Only that family: the summary carries the engine's own lenses and
            # risk markers, and finding prose is already stripped of every one.
            content = strip_markers(
                strip_markers(
                    f"{summary}{render_demoted(demoted_findings)}{render_broad(broad)}",
                    _REVIEWED_MARKER,
                ),
                _REVIEWED_DIFF_MARKER,
            )
            body = f"{content}\n\n{self._marker}"
            # The update edits the existing review in place, so an unmarked post
            # (an incomplete run) keeps the head the last completed run recorded
            # instead of erasing it: those commits were reviewed, and nothing
            # since was. Same carry-forward as GitLab and Gitea.
            watermark = reviewed_sha
            fingerprint = submission.diff_fingerprint
            if watermark is None and existing is not None:
                watermark = last_match(_REVIEWED_MARKER, existing[1])
                fingerprint = last_match(_REVIEWED_DIFF_MARKER, existing[1]) if watermark else None
            if watermark:
                body += f"\n{reviewed_marker(watermark)}"
                if fingerprint:
                    body += f"\n{reviewed_diff_marker(fingerprint)}"
            return body

        body = build_body(demoted)

        reviews_url = f"{self._pr_api}/reviews"

        new_commit = (
            existing is not None and reviewed_sha is not None and existing[2] != reviewed_sha
        )
        if existing is not None and not new_commit:
            # Update the existing review body (inline comments cannot be changed
            # through this endpoint, but the summary is updated).
            update_url = f"{reviews_url}/{existing[0]}"
            resp = self._client.put(
                update_url,
                headers=self._json_headers,
                json={"body": body},
                timeout=_TIMEOUT,
            )
            resp.raise_for_status()
            # The review-update endpoint can't add inline comments, so post the
            # NEW findings (fingerprints not already on the PR) as individual
            # review comments — otherwise a re-run's fresh findings would only
            # ever appear in the summary body, silently losing their line.
            # Anchored to the completion watermark when there is one, else the
            # PR's current head: an incomplete run stamps no watermark, but the
            # findings its successful calls produced are real and still belong
            # inline — anchoring them to nothing silently dropped them (#443).
            rejected = self._post_new_inline_comments(inline, reviewed_sha or self._anchor_sha())
            if rejected:
                resp = self._client.put(
                    update_url,
                    headers=self._json_headers,
                    json={"body": build_body([*demoted, *rejected])},
                    timeout=_TIMEOUT,
                )
                resp.raise_for_status()
        else:
            # A first post, or a completed review at a new commit: a fresh native
            # review, which (unlike the update endpoint) carries inline comments —
            # so a re-run's new findings ride this ONE post rather than one
            # content-creating call (and notification) each, which GitHub's
            # secondary rate limit cuts off part-way on a PR with many findings.
            # A re-run first drops what we already posted, one-for-one. Comments
            # and completion land atomically: a failed post publishes neither.
            if new_commit and inline:
                comments = [c for c, _f in unposted(inline, self._existing_finding_keys())]
            payload: dict[str, Any] = {
                "body": body,
                "event": "COMMENT",
                "comments": comments,
            }
            if reviewed_sha is not None:
                payload["commit_id"] = reviewed_sha
            resp = self._post(
                reviews_url,
                headers=self._json_headers,
                json=payload,
                timeout=_TIMEOUT,
            )
            if resp.status_code == 422 and comments:
                # One bad position refuses the whole review; the per-comment path
                # isolates it (and dedupes again, one-for-one, from scratch).
                rejected = self._post_new_inline_comments(
                    inline, reviewed_sha or self._anchor_sha()
                )
                payload["body"] = build_body([*demoted, *rejected])
                payload["comments"] = []
                resp = self._post(
                    reviews_url,
                    headers=self._json_headers,
                    json=payload,
                    timeout=_TIMEOUT,
                )
            resp.raise_for_status()
        # A re-run: any of our prior conversations whose finding is now gone
        # (and whose code changed) is fixed — collapse it. Best-effort, so a
        # GraphQL hiccup never fails an otherwise-successful review.
        if existing is not None and self._resolve_fixed:
            self._resolve_fixed_threads(submission)
        self._existing_review_entry = None
        self._existing_review_done = False

    def get_file_contents(self, path: str) -> str | None:
        """Return the head-revision text of *path*, or None if it can't be fetched.

        Read-only adapter method (beyond the frozen GitHubGateway port) used by the
        engine's reflection pass to resolve a deferred verdict: when the auditor
        needs to SEE a file it didn't get in the diff, this fetches that file's TEXT
        at the PR head via the same contents API ``get_pr_context`` uses — never a
        checkout, never executing PR code (fork-safe). The head SHA is fetched once
        and cached so repeated lookups in one review don't re-hit the PR metadata.
        """
        if self._head_sha is None:
            try:
                self._head_sha = self._pr_meta()["head"]["sha"]
            except httpx.HTTPError:
                return None
        return self._get_file_content(path, self._head_sha)

    def base_checkout_root(self) -> Path | None:
        """Lazily clone the PR's BASE tree (once) for ast-grep symbol resolution.

        On the GitHub path there is no working tree to search, so this shallow-clones
        the **base** branch — the trusted target repo, never the PR head/fork — into a
        throwaway temp dir. ast-grep only *parses* it (parsing is not executing), so it
        stays within the fork-safety model. Cloned at most once per gateway and only
        when a symbol deferral asks for a corpus; returns None if the base ref can't be
        resolved or the clone fails, in which case symbol resolution simply finds
        nothing. Suitable as the ``get_root`` callback of ``build_symbol_resolver``.
        """
        if not self._base_root_done:
            self._base_root_done = True
            ref = self._get_base_ref()
            self._base_root = clone_base_tree(self._repo, ref, self._token) if ref else None
        return self._base_root

    def _pr_meta(self) -> Any:
        """The PR metadata resource, shared rather than fetched per caller.

        The base/head SHAs, the base ref, and the title/body all live in this one
        GET, so the callers share it rather than each paying their own round
        trip. Only `get_pr_context` reads it afresh, to catch a push that lands
        while it fetches the diff. A failure is not cached: it raises
        (and the callers that must degrade to None still catch it), so a later
        caller retries rather than inheriting a transient error.
        """
        if self._meta is None:
            self._meta = self._get_json(self._pr_api)
        return self._meta

    def _get_base_ref(self) -> str | None:
        """The PR's base branch name (e.g. ``main``), or None if it can't be fetched."""
        try:
            ref = self._pr_meta()["base"]["ref"]
        except (httpx.HTTPError, KeyError, TypeError):
            return None
        return ref if isinstance(ref, str) and ref else None

    def post_issue_comment(self, body: str) -> None:
        """Post a standalone comment to the PR conversation (in-thread reply).

        Used by slash commands (/ask, /describe). Beyond the frozen GitHubGateway
        port, which only models reviews.
        """
        url = f"{self._issue_api}/comments"
        resp = self._post(
            url,
            headers=self._json_headers,
            json={"body": body},
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()

    def post_describe_comment(self, body: str) -> None:
        """Post or update the structured PR-description comment, idempotently.

        Finds our previous description by its hidden marker and edits it in
        place, so a re-run (or auto-describe after new pushes) never stacks
        duplicate description comments. Adapter-only, beyond the frozen port.
        """
        self._upsert_marked_comment(body, self._describe_marker)

    def post_diagram_comment(self, body: str, *, completed_sha: str | None = None) -> None:
        """Post or update the change-diagram comment, idempotently.

        Its marker family is disjoint from the describe and review markers, so
        the three comments never clobber each other. Adapter-only, beyond the
        frozen port.
        """
        body = strip_markers(body, _DIAGRAMMED_MARKER).rstrip()
        if completed_sha is not None:
            body = f"{body}\n\n{diagrammed_marker(completed_sha)}"
        self._upsert_marked_comment(body, self._diagram_marker, preserve=_DIAGRAMMED_MARKER)

    def list_conversation_comments(self) -> list[tuple[str, str]]:
        """Every PR conversation comment as ``(author, body)``, oldest first."""
        return [
            (
                (comment.get("user") or {}).get("login") or "",
                comment.get("body") or "",
            )
            for resp in self._paginate(f"{self._issue_api}/comments?per_page=100")
            for comment in resp.json()
        ]

    def _upsert_marked_comment(
        self, body: str, marker: str, *, preserve: re.Pattern[str] | None = None
    ) -> None:
        """Post *body* as an issue comment stamped with *marker*, or edit the
        existing comment carrying that marker in place.

        Only a comment the posting actor wrote is edited: anyone can paste our
        marker, and editing theirs would 403 (failing the run) or write into
        their comment. An unknown actor edits nothing — a new comment is the
        safe failure."""
        stamped = f"{body}\n\n{marker}"
        url = f"{self._issue_api}/comments"
        login = self._login_or_none()
        for resp in self._paginate(f"{url}?per_page=100"):
            for comment in resp.json():
                ours = login is not None and _authored_by(comment, login)
                if ours and marker in (comment.get("body") or ""):
                    if preserve is not None and preserve.search(stamped) is None:
                        # The last stamp: ours is always appended after the body.
                        previous = list(preserve.finditer(comment.get("body") or ""))
                        if previous:
                            stamped += f"\n{previous[-1].group(0)}"
                    patched = self._client.patch(
                        f"{self._api}/issues/comments/{comment['id']}",
                        headers=self._json_headers,
                        json={"body": stamped},
                        timeout=_TIMEOUT,
                    )
                    patched.raise_for_status()
                    return
        created = self._post(
            url,
            headers=self._json_headers,
            json={"body": stamped},
            timeout=_TIMEOUT,
        )
        created.raise_for_status()

    def apply_pr_labels(self, labels: list[str]) -> None:
        """Reconcile our managed PR labels to exactly *labels*. Best-effort.

        Only labels this tool owns (the ``review-effort/`` and ``risk/``
        families, ``possible-security-issue``, ``consider-splitting``) are ever
        removed —
        anything a human applied is untouched. Any API failure is logged and
        swallowed: a labelling hiccup must never fail an otherwise-successful
        review. Adapter-only, beyond the frozen port.
        """
        try:
            base = self._issue_api
            current: set[str] = {
                item["name"]
                for resp in self._paginate(f"{base}/labels?per_page=100")
                for item in resp.json()
            }
            managed = {
                name
                for name in current
                if name.startswith((EFFORT_PREFIX, RISK_PREFIX))
                or name in (SECURITY_LABEL, SPLITTING_LABEL)
            }
            for stale in sorted(managed - set(labels)):
                # The label name is a single path segment — quote it fully, or
                # the slash in "review-effort/2" would read as a path separator.
                resp = self._client.delete(
                    f"{base}/labels/{quote(stale, safe='')}",
                    headers=self._json_headers,
                    timeout=_TIMEOUT,
                )
                resp.raise_for_status()
            to_add = sorted(set(labels) - current)
            if to_add:
                resp = self._post(
                    f"{base}/labels",
                    headers=self._json_headers,
                    json={"labels": to_add},
                    timeout=_TIMEOUT,
                )
                resp.raise_for_status()
        except Exception as exc:  # noqa: BLE001 — labels are auxiliary, never fatal
            _log.warning("applying PR labels failed: %s", exc)

    def create_check_run(self, head_sha: str, conclusion: str, title: str, summary: str) -> None:
        """Create a completed Check Run on *head_sha* — the merge-gate (`fail_on`).

        POSTs a `completed` check run whose *conclusion* (`failure`/`success`)
        a team can require in branch protection, so a blocking finding stops the
        merge. Enforcement rides the Check Run, never PR approval state (lgtmaybe
        never sets approval state). Adapter-only, beyond the frozen port.
        """
        url = f"{self._api}/check-runs"
        resp = self._post(
            url,
            headers=self._json_headers,
            json={
                "name": _CHECK_RUN_NAME,
                "head_sha": head_sha,
                "status": "completed",
                "conclusion": conclusion,
                "output": {"title": title, "summary": summary},
            },
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()

    # ------------------------------------------------------------------
    # Incremental review (adapter-only methods, beyond the frozen port)
    # ------------------------------------------------------------------

    def last_reviewed_sha(self) -> str | None:
        """The head SHA covered by our previous review, or None.

        Read the hidden ``core.comment.REVIEWED_MARKER`` watermark that
        ``post_review`` stamps into the summary — the LAST one, since the stamp
        is appended after the model prose. No prior marker or an HTTP
        lookup failure returns None, so the caller runs a full review. Invalid
        authenticated-actor metadata raises instead of authorizing reuse.
        """
        try:
            entry = self._find_existing_review_entry()
        except httpx.HTTPError:
            return None
        if entry is None:
            return None
        _review_id, body, _commit_id = entry
        return last_match(_REVIEWED_MARKER, body)

    def last_reviewed_diff(self) -> str | None:
        """The PR diff fingerprint stamped beside the watermark, or None.

        Read from the same summary as ``last_reviewed_sha`` and only when that
        summary carries a watermark, so it always describes that head. None on a
        missing marker or an HTTP failure, and the caller then reviews.
        """
        try:
            entry = self._find_existing_review_entry()
        except httpx.HTTPError:
            return None
        if entry is None:
            return None
        _review_id, body, _commit_id = entry
        if last_match(_REVIEWED_MARKER, body) is None:
            return None
        return last_match(_REVIEWED_DIFF_MARKER, body)

    def last_completed_sha(self, *, diagram_required: bool) -> str | None:
        """Return the latest head whose required review outputs were posted.

        A diagram marker is written only after its review post succeeds, so it
        is the durable completion record when diagrams are required. It may be
        older than the summary's reviewed marker after an interrupted newer
        attempt; returning it preserves the last genuinely completed head.
        """
        if not diagram_required:
            return self.last_reviewed_sha()
        try:
            if self._find_existing_review_entry() is None:
                return None
            url = f"{self._issue_api}/comments?per_page=100"
            for resp in self._paginate(url):
                for comment in resp.json():
                    body = comment.get("body") or ""
                    if self._diagram_marker not in body or not _authored_by(
                        comment, self._viewer_login()
                    ):
                        continue
                    return last_match(_DIAGRAMMED_MARKER, body)
        except httpx.HTTPError:
            return None
        return None

    def compare_diff(self, base_sha: str, head_sha: str) -> str | None:
        """Unified diff of the commits between *base_sha* and *head_sha*, or None.

        Uses the compare API (read-only — never a checkout). Returns the diff
        only when head is strictly **ahead** of the last-reviewed SHA through
        linear commits (a normal push). A merge, force-push/rebase
        (``diverged``/``behind``), an ``identical`` compare, and any API failure
        (e.g. a GC'd SHA 404ing after a force-push) all return None — the caller
        falls back to a full review rather than trusting a meaningless increment.
        """
        url = f"{self._api}/compare/{base_sha}...{head_sha}"
        try:
            comparison = self._get_json(url)
            status = comparison.get("status")
            if status != "ahead":
                _log.info(
                    "incremental compare not usable — falling back to full review",
                    extra={"status": status},
                )
                return None
            commits = comparison.get("commits") or []
            if comparison.get("total_commits") != len(commits):
                _log.info(
                    "incremental compare commit list is incomplete — falling back to full review"
                )
                return None
            if any(len(commit.get("parents") or []) > 1 for commit in commits):
                _log.info("incremental compare contains a merge — falling back to full review")
                return None
            resp = self._client.get(
                url,
                headers={**self._headers, "Accept": "application/vnd.github.v3.diff"},
                timeout=_TIMEOUT,
            )
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            _log.info("incremental compare failed — falling back to full review: %s", exc)
            return None
        return resp.text

    def set_scan_manifests(self, enabled: bool) -> None:
        """Fetch changed dependency manifests for scanning on the next context read.

        Off by default: `get_pr_context` takes no config, and fetching lockfiles
        for every review would cost API calls nothing would read. The CLI turns
        it on when static analysis is enabled.
        """
        self._scan_manifests = enabled

    def list_active_findings(self) -> list[ActiveFinding]:
        """Read our unresolved finding roots for explicit follow-up validation."""
        active: list[ActiveFinding] = []
        for node in self._walk_review_threads():
            if node.get("isResolved"):
                continue
            first = _first_comment(node)
            body = first.get("body", "") or ""
            fingerprint, identity = stamped_ids(body)
            if fingerprint is None and identity is None:
                continue
            active.append(
                ActiveFinding(
                    thread_id=node["id"],
                    comment_id=first.get("databaseId"),
                    path=node.get("path") or "",
                    body=body,
                    fingerprint=fingerprint,
                    identity=identity,
                    outdated=bool(node.get("isOutdated")),
                )
            )
        self._active_findings = active
        return active

    def _anchor_sha(self) -> str | None:
        """The PR's current head SHA, for anchoring re-run inline comments.

        The fallback when the completion watermark is absent — i.e. an
        incomplete run, whose submission names no completed head and so
        correctly suppresses the
        watermark stamp but must not also suppress the findings the run did
        compute. The head cached by ``get_pr_context``, with the same lazy
        metadata fetch ``get_file_contents`` uses when no context was fetched;
        None when even that fails, in which case the caller demotes rather than
        drops.
        """
        if self._head_sha is None:
            try:
                self._head_sha = self._pr_meta()["head"]["sha"]
            except (httpx.HTTPError, KeyError, TypeError):
                return None
        return self._head_sha

    def _post_new_inline_comments(
        self,
        inline: list[tuple[dict[str, Any], ReviewFinding]],
        head_sha: str | None,
    ) -> list[ReviewFinding]:
        """Post the inline comments whose finding isn't already on the PR.

        The review-update endpoint only replaces the body, so on a re-run new
        findings are posted as individual review comments (anchored to
        *head_sha*). Each comment body already carries its hidden ids
        (fingerprint + identity), and a candidate is matched to an already-posted
        comment when they share **either** — which is what makes dedupe survive
        the model rephrasing the finding, since that changes the fingerprint but
        not the identity.

        Matching is **one-for-one**: each existing comment can absorb at most one
        candidate, and only unmatched candidates post. Set membership alone would
        be wrong, because an identity is not unique within a file — two findings
        from the same lens on two *identical* source lines (``return None``
        twice) share one identity. Counting occurrences keeps both behaviours:
        a re-run of the same N findings posts nothing, while an N+1th occurrence
        the last run missed is still a new finding and still posts.

        A comment GitHub rejects with 422 is returned to the caller for demotion
        into the review body; later comments still post. Other errors remain
        fatal. Without a head SHA there is nothing to anchor to, so unmatched
        candidates are demoted into the review body the same way — never
        dropped silently.
        """
        if not inline:
            return []
        url = f"{self._pr_api}/comments"
        rejected: list[ReviewFinding] = []
        for comment, finding in unposted(inline, self._existing_finding_keys()):
            if head_sha is None:
                _log.warning(
                    "no head SHA to anchor a new inline comment at %s:%s:%s — "
                    "demoting to review body",
                    finding.path,
                    finding.line,
                    finding.side,
                )
                rejected.append(finding)
                continue
            resp = self._post(
                url,
                headers=self._json_headers,
                json={**comment, "commit_id": head_sha},
                timeout=_TIMEOUT,
            )
            if resp.status_code == 422:
                try:
                    error = resp.json()
                except ValueError:
                    error = {}
                message = error.get("message") if isinstance(error, dict) else None
                raw_errors = error.get("errors") if isinstance(error, dict) else None
                errors = (
                    [
                        {key: item[key] for key in ("resource", "field", "code") if key in item}
                        for item in raw_errors
                        if isinstance(item, dict)
                    ]
                    if isinstance(raw_errors, list)
                    else None
                )
                _log.warning(
                    "GitHub rejected inline comment at %s:%s:%s with 422: "
                    "message=%r errors=%r; demoting to review body",
                    finding.path,
                    finding.line,
                    finding.side,
                    message,
                    errors,
                )
                rejected.append(finding)
                continue
            resp.raise_for_status()
        return rejected

    def _existing_finding_keys(self) -> list[set[str]]:
        """Hidden ids of the lgtmaybe findings already posted inline on the PR.

        One entry **per posted comment** (its fingerprint and identity together),
        not one pooled set, so the caller can match candidates to occurrences
        one-for-one — an identity repeats when a file has two identical flagged
        lines. Only the active marker families are collected, so a thread
        collapsed by resolve-on-fix (its markers rewritten into the resolved
        families) stops suppressing — a finding that comes back posts again.

        Only comments the posting actor wrote count: the identity id is a
        prose-free hash a PR author can compute and paste ahead of the line it
        names. An unknown actor counts nothing — a duplicate, never a hidden
        finding.
        """
        login = self._login_or_none()
        if login is None:
            return []
        url = f"{self._pr_api}/comments?per_page=100"
        posted: list[set[str]] = []
        for resp in self._paginate(url):
            for item in resp.json():
                keys = finding_keys(item.get("body", "") or "")
                if keys and _authored_by(item, login):
                    posted.append(keys)
        return posted

    # ------------------------------------------------------------------
    # Resolve-on-fix thread replies (adapter-only, beyond the frozen port)
    # ------------------------------------------------------------------

    def reply_in_thread(self, thread_id: str, body: str) -> None:
        """Post *body* as a reply on review thread *thread_id* (a GraphQL node id).

        Resolve-on-fix uses ``addPullRequestReviewThreadReply`` to explain why a
        verified outdated finding is being closed. Adapter-only, beyond the
        frozen port.
        """
        mutation = """
        mutation($threadId:ID!,$body:String!){
          addPullRequestReviewThreadReply(
            input:{pullRequestReviewThreadId:$threadId, body:$body}
          ){ comment{ id } }
        }
        """
        self._graphql(mutation, {"threadId": thread_id, "body": body})

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _walk_review_threads(self) -> Iterator[dict[str, Any]]:
        """Yield every review thread on the PR, following GraphQL pagination.

        The first walk fetches the union of every caller's fields
        (``_THREAD_NODE_FIELDS``) and later walks reuse the cache.
        """
        if self._review_threads_cache is not None:
            yield from self._review_threads_cache
            return

        owner, _, name = self._repo.partition("/")
        cursor: str | None = None
        threads: list[dict[str, Any]] = []
        while True:
            data = self._graphql(
                _THREADS_QUERY % _THREAD_NODE_FIELDS,
                {"owner": owner, "name": name, "number": self._pr_number, "cursor": cursor},
            )
            conn = data["repository"]["pullRequest"]["reviewThreads"]
            threads.extend(conn["nodes"])
            page = conn.get("pageInfo", {})
            if not page.get("hasNextPage"):
                break
            cursor = page.get("endCursor")
        self._review_threads_cache = threads
        yield from threads

    def _get_json(self, url: str) -> Any:
        resp = self._client.get(
            url,
            headers=self._json_headers,
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        return resp.json()

    def list_work_items(self, description: str) -> LinkedWorkItems:
        """The issues this PR closes, then those its *description* says it is part of.

        Own repository only: the token may read issues elsewhere that this PR's
        readers cannot. Issues the token may not read are skipped. Raises when the
        lookup of the closing issues fails for any other reason.
        """
        owner, name = self._repo.split("/", 1)
        data: Any = self._graphql(
            _CLOSING_ISSUES_QUERY,
            {"owner": owner, "name": name, "number": self._pr_number},
            tolerated=("FORBIDDEN", "NOT_FOUND"),
        )
        # A refused part of the query comes back as null, at whichever level.
        for key in ("repository", "pullRequest", "closingIssuesReferences"):
            data = (data or {}).get(key)
        closing = [
            github_style_work_item(node)
            for node in (data or {}).get("nodes") or []
            if node
            and (node.get("repository") or {}).get("nameWithOwner", "").lower()
            == self._repo.lower()
        ]
        return linked_work_items(
            closing,
            part_of_numbers(description, self._repo, "github.com"),
            lambda number: github_style_work_item(self._get_json(f"{self._api}/issues/{number}")),
        )

    def _fetch_pr_diff(self, url: str) -> str:
        """The PR's unified diff — a single GET with the ``.diff`` Accept header.

        Raises :class:`DiffUnavailable` on GitHub's 406: the PR is over the 300
        files / 20,000 lines the diff media type will render, and the body
        names which (``"Sorry, the diff exceeded the maximum number of files
        (300)."``). The message rides the exception so the notice can quote
        the host rather than guess.
        """
        resp = self._client.get(
            url,
            headers={**self._headers, "Accept": "application/vnd.github.v3.diff"},
            timeout=_TIMEOUT,
        )
        if resp.status_code == 406:
            raise DiffUnavailable(_diff_refusal_reason(resp))
        resp.raise_for_status()
        return resp.text

    def _get_file_content(self, path: str, ref: str) -> str | None:
        """Return the raw text of *path* at *ref*, or None if it can't be fetched.

        Deleted/renamed-away files (404) and transient fetch errors degrade to
        None so the engine simply reviews the bare diff for that file. A
        rate-limited read (429, or 403 with the rate-limit headers) is retried
        once honouring Retry-After; an auth failure (401/403) is raised rather
        than silently reported as a missing file.
        """
        path = path.removeprefix("./")
        if not is_repository_path(path):
            return None
        # quote() the path, keeping `/` as a real separator: `#` in a filename
        # would otherwise open a client-side URL fragment, truncating the request
        # path and swallowing the `?ref=` query — a request that 404s and reads
        # exactly like a deleted file.
        url = f"{self._api}/contents/{quote(path)}?ref={ref}"
        for attempt in range(2):
            try:
                resp = self._client.get(
                    url,
                    headers={**self._headers, "Accept": "application/vnd.github.v3.raw"},
                    timeout=_TIMEOUT,
                )
            except httpx.HTTPError:
                return None
            if resp.status_code == 404:
                return None
            if _rate_limited(resp) and attempt == 0:
                # One bounded retry: a file read is best-effort context, so a
                # long Retry-After blocks a fan-out worker for no guarantee.
                time.sleep(min(_retry_after(resp), 5))
                continue
            if resp.status_code == 401 or (resp.status_code == 403 and not _rate_limited(resp)):
                resp.raise_for_status()
            if resp.is_error:
                _log.warning(
                    "reading %s at %s failed (%s); reviewing the diff without it",
                    path,
                    ref,
                    resp.status_code,
                )
                return None
            return resp.text
        return None

    def _fetch_commit_subjects(self) -> list[str]:
        """First line of each commit message on the PR (the commit "name").

        Stated-intent context for the engine's intent lens. Auxiliary, so it
        degrades like file contents: any fetch error returns [] (the intent lens
        still has the PR title/description) rather than failing the review.
        """
        url = f"{self._pr_api}/commits?per_page=100"
        subjects: list[str] = []
        try:
            for resp in self._paginate(url):
                for item in resp.json():
                    message: str = (item.get("commit") or {}).get("message") or ""
                    first_line = message.splitlines()[0].strip() if message else ""
                    if first_line:
                        subjects.append(first_line)
        except httpx.HTTPError:
            return []
        return subjects

    def _paginate(self, url: str) -> Iterator[httpx.Response]:
        next_url: str | None = url
        while next_url is not None:
            resp = self._client.get(
                next_url,
                headers=self._json_headers,
                timeout=_TIMEOUT,
            )
            resp.raise_for_status()
            yield resp
            # httpx parses the Link header but does not resolve it; RFC 8288
            # allows a relative target, which the client cannot fetch as-is.
            raw_next = resp.links.get("next", {}).get("url")
            next_url = urljoin(str(resp.url), raw_next) if raw_next else None

    def _find_existing_review_entry(self) -> tuple[int, str, str | None] | None:
        """Return ``(id, body, commit_id)`` of the latest matching review, or None.

        Follows every Link rel=next page. Watermark reads and pre-post lookup
        share the cached scan; a successful post invalidates it so later reads
        can find the newly created native summary.
        """
        if self._existing_review_done:
            return self._existing_review_entry
        login = self._viewer_login()
        for resp in self._paginate(f"{self._pr_api}/reviews?per_page=100"):
            for review in resp.json():
                if not _authored_by(review, login):
                    continue
                body: str = review.get("body", "") or ""
                if self._marker in body and (
                    self._existing_review_entry is None
                    or review["id"] > self._existing_review_entry[0]
                ):
                    review_id: int = review["id"]
                    commit_id = review.get("commit_id")
                    self._existing_review_entry = (
                        review_id,
                        body,
                        commit_id if isinstance(commit_id, str) else None,
                    )
        self._existing_review_done = True
        return self._existing_review_entry

    def _viewer_login(self) -> str:
        """The authenticated posting actor's REST login, resolved once per run.

        Raises when GitHub will not say: a caller that would otherwise *reuse*
        something on the strength of authorship must not guess.
        """
        if self._posting_login is None:
            data = self._graphql("query { viewer { login } }", {})
            viewer = data.get("viewer") if isinstance(data, dict) else None
            login = viewer.get("login") if isinstance(viewer, dict) else None
            if not isinstance(login, str) or not login.strip():
                raise RuntimeError("GitHub did not identify the authenticated posting actor")
            self._posting_login = login
        return self._posting_login

    def _login_or_none(self) -> str | None:
        """``_viewer_login``, failing closed to None: nothing then counts as ours."""
        try:
            return self._viewer_login()
        except Exception as exc:  # noqa: BLE001 — fail closed (see callers)
            _log.warning("could not identify the posting actor: %s", exc)
            return None

    # ------------------------------------------------------------------
    # Auto-resolve fixed conversations (GraphQL — the REST review API can't
    # resolve a review thread).
    # ------------------------------------------------------------------

    def _resolve_fixed_threads(self, submission: ReviewSubmission) -> None:
        """Resolve our prior conversations whose finding is gone and code changed.

        A thread is "fixed" when neither of its hidden ids (fingerprint or
        identity) is produced by this run AND GitHub marks it outdated (the lines
        it anchored to changed). Matching on either id matters as much here as it
        does for dedupe: keyed on the prose-derived fingerprint alone, a reworded
        finding reads as gone, so the thread would be resolved and its markers
        retired — and the "same" finding would post fresh on the next run.
        Each fixed thread gets a short reply for the audit trail, then collapses,
        and its opening comment's fingerprint marker is rewritten into the
        "resolved" family so a reintroduced finding is not suppressed forever.

        Entirely best-effort: any failure is logged and swallowed so an
        auto-resolve hiccup can never fail an otherwise-successful review.
        Best-effort **per thread** — the threads are independent, so one that
        fails is logged and the rest still resolve rather than being abandoned
        wherever the loop happened to stop.
        """
        # No completion watermark, no resolving: an incomplete run (or a failure
        # notice) is missing findings its failed calls never produced, and those
        # absences are not evidence of fixes (#747). Azure DevOps gates alike.
        if submission.completed_sha is None:
            return
        try:
            current = current_finding_keys(submission.findings)
            fixed = self._fixed_threads(
                current, submission.validated_fixed_threads, submission.incremental_scope
            )
        except Exception as exc:  # noqa: BLE001 — best-effort; never fail the review
            _log.warning("auto-resolve of fixed conversations failed: %s", exc)
            return
        if not fixed:
            return

        # A refusal is a property of the identity, not of the thread: it will
        # recur on every remaining thread and every future run until the setup
        # changes. The first one trips this and the rest are skipped, so a
        # misconfigured identity costs at most one WAVE of forbidden calls
        # (_RESOLVE_WORKERS) and exactly one warning, instead of one of each per
        # thread. Not exactly one call: workers already in flight when the flag
        # is set have passed the check. Bounding it to the pool width is the
        # point — serialising a probe first would slow the healthy path to save
        # three futile calls on the broken one.
        refused = threading.Event()

        def resolve_one(thread: tuple[str, int | None, str]) -> None:
            """Retire one finding marker, resolve its thread, then reply.

            Three steps with three different consequences, so they are sequenced
            so the unsafe failure state — a resolved thread with active markers —
            is impossible:

            1. **Rewrite the marker** — correctness-critical. If this fails the
               thread stays open and retryable.
            2. **Resolve** — if this fails, restore the active body. A failed
               restore may cause a duplicate later, but can never suppress a
               reintroduced finding.
            3. **Reply** — cosmetic audit trail. Last, because a failure here
               must not affect either durable state transition.
            """
            if refused.is_set():
                return
            thread_id, comment_id, first_body = thread
            try:
                self._mark_comment_resolved(comment_id, first_body)
            except Exception as exc:  # noqa: BLE001 — one thread never blocks the rest
                _log.warning("resolved-marker rewrite on %s failed: %s", thread_id, exc)
                return
            try:
                self._resolve_thread(thread_id)
            except Exception as exc:  # noqa: BLE001 — one thread never blocks the rest
                try:
                    self._restore_comment_active(comment_id, first_body)
                except Exception as restore_exc:  # noqa: BLE001 — safe duplicate failure mode
                    _log.warning(
                        "restoring active markers on thread %s failed: %s",
                        thread_id,
                        restore_exc,
                    )
                if "FORBIDDEN" in str(exc) or "not accessible by integration" in str(exc):
                    if not refused.is_set():
                        refused.set()
                        _log.warning(
                            "auto-resolve is not permitted for this identity — threads stay "
                            "open. Grant the token/App pull-request write access (the public "
                            "lgtmaybe App cannot resolve threads), or set resolve_fixed: false "
                            "to stop attempting it. (%s)",
                            exc,
                        )
                else:
                    _log.warning("auto-resolve of thread %s failed: %s", thread_id, exc)
                return
            try:
                self.reply_in_thread(thread_id, "✅ Looks resolved.")
            except Exception as exc:  # noqa: BLE001 — nothing depends on the reply
                _log.warning("resolved-thread reply on %s failed: %s", thread_id, exc)

        # Each thread costs a reply + a resolve + a marker rewrite; a PR with
        # several fixed findings paid all of it serially. They touch different
        # threads, so they overlap on the shared (thread-safe) httpx client.
        with ThreadPoolExecutor(max_workers=min(_RESOLVE_WORKERS, len(fixed))) as pool:
            list(pool.map(resolve_one, fixed))

    def count_open_finding_threads(self) -> int:
        """How many of OUR finding conversations are still unresolved on this PR.

        The business a run's own finding count cannot see. An incremental run
        reviews only the newest commits, so an earlier finding on an untouched
        file never reappears — its absence is not evidence it was fixed. The
        engine uses this to keep "👍 LGTM!" off a PR that still has open
        conversations (see `PRContext.open_finding_threads`).

        Counts only threads whose opening comment carries our ACTIVE finding
        marker: resolve-on-fix rewrites that marker into the "resolved" family,
        so a thread we already closed is excluded by construction, as is any
        thread we did not open. Best-effort and read-only — any failure returns
        0 rather than blocking a review over a disclosure nicety. Adapter-only,
        beyond the frozen port.
        """
        open_threads = 0
        try:
            for node in self._walk_review_threads():
                if node.get("isResolved"):
                    continue
                if finding_keys(_first_comment(node).get("body", "") or ""):
                    open_threads += 1
        except Exception as exc:  # noqa: BLE001 — disclosure is never worth a failed review
            _log.warning("counting open finding conversations failed: %s", exc)
            return 0
        return open_threads

    def _fixed_threads(
        self,
        current: set[str],
        validated: frozenset[str] | None,
        scope: frozenset[str] | None,
    ) -> list[tuple[str, int | None, str]]:
        """Our unresolved, outdated conversations whose finding is gone.

        ``validated`` is the submission's allowlist (None: no validation ran,
        so the implicit gone-and-outdated rule applies); ``scope`` the files an
        incremental run re-reviewed (None: no limit). An incremental run
        validated its own increment only: a thread on any other file has no
        fresh evidence behind it (#753).

        Each entry is ``(thread_id, opening comment's REST id or None, opening
        comment's body)`` — the comment id/body feed the resolved-marker rewrite.
        """
        if validated is not None and self._active_findings is not None:
            return [
                (finding.thread_id, finding.comment_id, finding.body)
                for finding in self._active_findings
                if finding.thread_id in validated and (scope is None or finding.path in scope)
            ]

        fixed: list[tuple[str, int | None, str]] = []
        for node in self._walk_review_threads():
            if node.get("isResolved"):
                continue
            if scope is not None and node.get("path") not in scope:
                continue
            if validated is not None:
                if node.get("id") not in validated:
                    continue
            elif not node.get("isOutdated"):
                continue
            first = _first_comment(node)
            first_body = first.get("body", "")
            keys = finding_keys(first_body)
            if not keys:
                continue  # not one of ours
            if validated is None and keys & current:
                continue  # still flagged this run (however worded) — leave it open
            fixed.append((node["id"], first.get("databaseId"), first_body))
        return fixed

    def _resolve_thread(self, thread_id: str) -> None:
        """Mark a review thread resolved. Raises if the identity may not.

        The gate for the whole resolve-on-fix step (see `resolve_one`): nothing
        else may happen until this succeeds. Replying first meant a resolve the
        app isn't permitted to make (GitHub answers FORBIDDEN, and GraphQL errors
        arrive as HTTP 200) left "✅ Looks resolved." on a thread that stayed
        open — which then re-qualified as fixed on every later run and collected
        another reply each time.
        """
        resolve = """
        mutation($threadId:ID!){
          resolveReviewThread(input:{threadId:$threadId}){ thread{ id isResolved } }
        }
        """
        self._graphql(resolve, {"threadId": thread_id})

    def _mark_comment_resolved(self, comment_id: int | None, body: str) -> None:
        """Rewrite a resolved comment's fingerprint marker into the "resolved" family.

        ``_existing_finding_keys`` matches only the active marker families, so
        without this rewrite a finding fixed once would be skipped forever if it
        reappeared. **Both** families are retired together — leaving the identity
        marker active would keep suppressing the finding after its fingerprint
        was retired. A failure raises so the caller can reopen the thread and
        preserve retryable state.
        """
        if comment_id is None:
            raise RuntimeError("the resolved finding has no comment id to rewrite")
        # Only the stamped id block is retired. The suggestion above it is code,
        # posted verbatim, and may quote an id of ours; rewriting it would change
        # what a reader applies with one click, and buys nothing, since ids
        # anywhere but the trailing block are never read.
        prose, ids = split_stamped_ids(body)
        if not ids:
            # Nothing to retire: a PATCH would put the body back unchanged and
            # leave the finding suppressed, so fail and let the caller reopen.
            raise RuntimeError("the resolved comment carries no trailing id block to rewrite")
        rewritten = prose + retire_stamped_ids(ids)
        self._update_review_comment(comment_id, rewritten)

    def _restore_comment_active(self, comment_id: int | None, body: str) -> None:
        """Restore the original active marker body after resolution fails."""
        if comment_id is None:
            return
        self._update_review_comment(comment_id, body)

    def _update_review_comment(self, comment_id: int, body: str) -> None:
        """Replace one review comment body, raising on any GitHub failure."""
        url = f"{self._api}/pulls/comments/{comment_id}"
        resp = self._client.patch(
            url,
            headers=self._json_headers,
            json={"body": body},
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()

    # ------------------------------------------------------------------
    # Feedback learning (adapter-only, beyond the frozen port): read the 👎
    # reactions on our finding comments so a later run can suppress them.
    # ------------------------------------------------------------------

    def list_downvoted_fingerprints(self) -> set[str]:
        """Fingerprints of our findings an authorised reviewer reacted 👎 to.

        A 👎 from a user with write access on one of our inline finding comments
        is a signal to stop surfacing that finding — the next run suppresses it.
        Reads, per review thread, the first comment's body and the *users* who
        left a ``THUMBS_DOWN`` reaction: a thread whose opening comment carries
        one of our hidden finding markers AND was downvoted by at least one
        write-access user contributes its fingerprint. On a public repo anyone
        can react, so an unprivileged 👎 is ignored (see ``has_repo_write``).

        The 👎 reaction is the ONLY learning signal — a resolved thread already
        means "fixed" (handled by resolve-on-fix), never a suppress. Reads only
        reactions and our own markers; PR content is never executed. High and
        critical security findings are never suppressed this way (enforced at
        suppression time), so a downvote can't hide a serious vulnerability.
        """
        downvoted: set[str] = set()
        for node in self._walk_review_threads():
            first = _first_comment(node)
            fingerprint, _identity = stamped_ids(first.get("body", "") or "")
            if fingerprint is None:
                continue  # not one of ours (or a thread with no comments)
            reactors = (first.get("reactions") or {}).get("nodes") or []
            logins: set[str] = set()
            for reaction in reactors:
                user = reaction.get("user") or {}
                login = user.get("login")
                if login:
                    logins.add(login)
            # Only an authorised (write+) reviewer's 👎 counts — on a public
            # repo anyone can react, and an unprivileged reaction must never
            # suppress a finding.
            if any(self.has_repo_write(login) for login in logins):
                downvoted.add(fingerprint)
        return downvoted

    def has_repo_write(self, login: str) -> bool:
        """Whether *login* has write (or higher) access to the repo.

        Feedback learning only trusts a 👎 from someone who can push, and a slash
        command only runs for one (``cli.execute_comment``). Fails closed — any
        lookup error (including a 404 for a non-collaborator) means "not
        authorised", so an unverifiable user never suppresses a finding or runs
        a command.
        Cached per run since a PR's downvoters repeat across threads.
        """
        cached = self._perm_cache.get(login)
        if cached is not None:
            return cached
        allowed = False
        try:
            resp = self._client.get(
                f"{self._api}/collaborators/{login}/permission",
                headers=self._json_headers,
                timeout=_TIMEOUT,
            )
            resp.raise_for_status()
            # The legacy `permission` field collapses maintain→write, triage→read.
            allowed = resp.json().get("permission") in {"admin", "write"}
        except (httpx.HTTPError, ValueError, AttributeError) as exc:
            _log.warning("permission check for %s failed: %s", login, exc)
        self._perm_cache[login] = allowed
        return allowed

    def _graphql(
        self, query: str, variables: dict[str, Any], *, tolerated: tuple[str, ...] = ()
    ) -> Any:
        """Run one GraphQL operation and return its ``data``, raising on errors.

        Errors whose ``type`` is in *tolerated* are logged instead: GitHub sends the
        rest of the answer beside them, or null.
        """
        resp = self._post(
            _GRAPHQL_URL,
            headers=self._json_headers,
            json={"query": query, "variables": variables},
            timeout=_TIMEOUT,
        )
        resp.raise_for_status()
        payload = resp.json()
        errors = payload.get("errors") or []
        if any(error.get("type") not in tolerated for error in errors):
            raise RuntimeError(f"GraphQL error: {errors}")
        if errors:
            _log.info("GraphQL answered in part: %s", errors)
        return payload["data"]

    @staticmethod
    def _partition_findings(
        findings: list[ReviewFinding],
        commentable: CommentableLines,
    ) -> tuple[
        list[tuple[dict[str, Any], ReviewFinding]],
        list[ReviewFinding],
        list[ReviewFinding],
    ]:
        """Split findings into inline comments, body-demoted, and broad findings.

        The placement rule is shared (``core.comment.partition_findings``); only
        the payload here is GitHub's: inline comments anchor by ``line`` +
        ``side`` (GitHub's recommended params), not the deprecated ``position``
        count, and the body renders the same way for every host.
        """

        def place(f: ReviewFinding) -> dict[str, Any]:
            return {
                "path": f.path,
                "line": f.line,
                "side": f.side,
                "body": render_inline_body(f),
            }

        return partition_findings(findings, commentable, place)
