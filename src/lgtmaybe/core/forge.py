"""Which code host a review targets, and how to authenticate to it.

lgtmaybe reviews merge requests on more than one forge. Almost nothing in the
codebase needs to know which one: the engine never sees a gateway at all, and
the diff, prompt, and finding types are host-neutral by construction. The
knowledge is concentrated here — parse a URL into a locator, name the token
variable — so a new forge is an adapter plus an entry in these tables, not a
change spread through the pipeline.

"Forge" rather than "provider" deliberately: ``Provider`` is already taken by
the LLM backend, which is a separate axis (any forge can be reviewed by any
model).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import StrEnum
from typing import Any
from urllib.parse import unquote, urlsplit

import httpx
from pydantic import ValidationError

from .comment import strip_code_and_comments
from .logging import get_logger
from .models import LinkedWorkItems, WorkItem

_log = get_logger(__name__)

# How many linked issues one review reads.
MAX_WORK_ITEMS = 3


class Forge(StrEnum):
    """A code host lgtmaybe can read a change from and post a review back to."""

    github = "github"
    gitlab = "gitlab"
    gitea = "gitea"
    azure_devops = "azure-devops"


@dataclass(frozen=True, slots=True)
class PRLocator:
    """Everything needed to address one change request, host included.

    ``repo`` is the forge's project path ("owner/repo", a nested
    "group/subgroup/project" on GitLab, or "organisation/project/repository" on
    Azure DevOps, decoded). ``host`` and ``scheme`` are kept because self-hosted
    GitLab and Gitea are the common case, so the API base cannot be a constant.
    """

    forge: Forge
    host: str
    repo: str
    number: int
    scheme: str = "https"


# One pattern per forge, discriminated by the segment before the number and
# matched against the URL *path* from its start — the host comes from the URL
# itself, so a path segment can never be mistaken for one. GitHub and Gitea
# differ only in singular/plural ("pull" vs "pulls"). GitLab's ``/-/``
# separator is what makes an arbitrarily nested group path unambiguous.
_URL_PATTERNS: tuple[tuple[Forge, re.Pattern[str]], ...] = (
    (Forge.gitlab, re.compile(r"/(?P<repo>.+?)/-/merge_requests/(?P<number>\d+)(?:/|$)")),
    (Forge.gitea, re.compile(r"/(?P<repo>[^/]+/[^/]+)/pulls/(?P<number>\d+)(?:/|$)")),
    (Forge.github, re.compile(r"/(?P<repo>[^/]+/[^/]+)/pull/(?P<number>\d+)(?:/|$)")),
)

# The GitHub gateway always calls api.github.com, so a GitHub-shaped URL on any
# other host would send GITHUB_TOKEN to github.com for a repo nobody named.
_GITHUB_HOSTS = frozenset({"github.com", "www.github.com"})

GHES_UNSUPPORTED = (
    "GitHub Enterprise Server is not supported; "
    "run lgtmaybe on GitHub.com, GitLab, Gitea or Forgejo, or Azure DevOps."
)

# Azure DevOps is told apart by its ``/_git/<repo>/pullrequest/<id>`` tail, and
# its organisation lives in the host (``<org>.visualstudio.com``) or the first
# path segment (``dev.azure.com/<org>``). The project segment is optional:
# Azure DevOps drops it from a URL when the repository shares the project's name.
_AZURE_DEVOPS_TAIL = re.compile(
    r"^/(?:(?P<project>[^/]+)/)?_git/(?P<name>[^/]+)/pullrequest/(?P<number>\d+)/?$",
    re.IGNORECASE,
)
_AZURE_DEVOPS_SERVER_TAIL = re.compile(r"/_git/[^/]+/pullrequest/\d+/?$", re.IGNORECASE)
_AZURE_DEVOPS_HOST = "dev.azure.com"
_LEGACY_AZURE_DEVOPS_SUFFIX = ".visualstudio.com"

# Every variable a forge's token may arrive in, most explicit first. Azure
# Pipelines hands a job its own short-lived token as SYSTEM_ACCESSTOKEN, so a
# pipeline needs no stored secret at all; a PAT still wins when one is set.
_TOKEN_ENV_VARS: dict[Forge, tuple[str, ...]] = {
    Forge.github: ("GITHUB_TOKEN",),
    Forge.gitlab: ("GITLAB_TOKEN",),
    Forge.gitea: ("GITEA_TOKEN",),
    Forge.azure_devops: ("AZURE_DEVOPS_TOKEN", "SYSTEM_ACCESSTOKEN"),
}


def _parse_azure_devops(host: str, path: str, scheme: str) -> PRLocator | None:
    """An Azure DevOps Services pull request, or None when the URL is not one.

    Each path segment is percent-decoded so a project named "My Project" reads
    as itself; a segment that decodes to contain ``/``, or to a dot segment, is
    refused, because it would make the organisation/project/repository split
    ambiguous or walk the API path.
    """
    lowered = host.lower()
    if lowered == _AZURE_DEVOPS_HOST:
        org, _, rest = path.lstrip("/").partition("/")
        if not org or org.lower() == "_git":
            return None
        tail = _AZURE_DEVOPS_TAIL.match(f"/{rest}")
    elif lowered.endswith(_LEGACY_AZURE_DEVOPS_SUFFIX):
        org = host[: -len(_LEGACY_AZURE_DEVOPS_SUFFIX)]
        tail = _AZURE_DEVOPS_TAIL.match(path)
    else:
        # The same tail on any other host is an on-premises Azure DevOps Server
        # collection: recognisable, so worth naming rather than "could not parse".
        if _AZURE_DEVOPS_SERVER_TAIL.search(path):
            raise ValueError(
                f"{host} looks like Azure DevOps Server (on-premises), which is not supported "
                "yet. lgtmaybe posts to Azure DevOps Services: "
                "https://dev.azure.com/org/project/_git/repo/pullrequest/42"
            )
        return None
    if tail is None or not org or "." in org:
        return None
    name = unquote(tail["name"])
    project = unquote(tail["project"]) if tail["project"] else name
    segments = (unquote(org), project, name)
    if any("/" in segment or segment in {"", ".", ".."} for segment in segments):
        return None
    return PRLocator(
        forge=Forge.azure_devops,
        host=host,
        repo="/".join(segments),
        number=int(tail["number"]),
        scheme=scheme,
    )


def parse_pr_url(pr_url: str) -> PRLocator:
    """Resolve a pull/merge request URL to the forge and project it names.

    Raises ValueError naming every supported shape when nothing matches — the
    user could be on any of four hosts, so a GitHub-only example would send
    most of them looking for a mistake they did not make.
    """
    parsed = urlsplit(pr_url if "://" in pr_url else f"https://{pr_url}")
    if parsed.scheme not in {"http", "https"}:
        raise ValueError(f"Unsupported pull/merge request URL scheme: {parsed.scheme!r}")
    azure = _parse_azure_devops(parsed.netloc, parsed.path, parsed.scheme)
    if azure is not None:
        return azure
    for forge, pattern in _URL_PATTERNS:
        match = pattern.match(parsed.path)
        if match is not None and parsed.netloc:
            if forge is Forge.github and parsed.netloc.lower() not in _GITHUB_HOSTS:
                raise ValueError(f"{GHES_UNSUPPORTED} ({pr_url!r} is not on github.com.)")
            return PRLocator(
                forge=forge,
                host=parsed.netloc,
                repo=match["repo"],
                number=int(match["number"]),
                scheme=parsed.scheme,
            )
    raise ValueError(
        f"Could not parse a pull/merge request URL from {pr_url!r}. Expected one of "
        "https://github.com/org/repo/pull/42, "
        "https://gitlab.com/org/repo/-/merge_requests/42, "
        "https://gitea.example.com/org/repo/pulls/42 (Gitea or Forgejo), or "
        "https://dev.azure.com/org/project/_git/repo/pullrequest/42"
    )


def token_env_var(forge: Forge) -> str:
    """The primary environment variable holding ``forge``'s API token."""
    return _TOKEN_ENV_VARS[forge][0]


def token_env_vars(forge: Forge) -> tuple[str, ...]:
    """Every variable ``forge``'s token may arrive in, in the order they are tried."""
    return _TOKEN_ENV_VARS[forge]


def part_of_numbers(description: str, repo: str, host: str) -> list[int]:
    """The issues of *repo* a description says it partly delivers, first three, in order."""
    keywords = "part of|partially fixes|towards|contributes to"
    return _issue_numbers(keywords, description, repo, host)


def closing_numbers(description: str, repo: str, host: str) -> list[int]:
    """The issues of *repo* a description closes, first three, in order.

    For a host with no endpoint that lists them. These are Gitea's default
    keywords, and as there, one keyword closes one issue.
    """
    return _issue_numbers("close[sd]?|fix(?:e[sd])?|resolve[sd]?", description, repo, host)


def _issue_numbers(keywords: str, description: str, repo: str, host: str) -> list[int]:
    """The numbers of *repo*'s issues on *host* that directly follow one of *keywords*.

    References to other repositories are not read, nor is the same path on another
    host: a mirror numbers its issues on its own. Nothing ever fetches the URL itself.
    """
    path = re.escape(repo)
    pattern = re.compile(
        rf"\b(?:{keywords})\b:?[ \t]*"
        rf"(?:(?:{path})?#|https?://{re.escape(host)}/{path}/(?:-/)?(?:issues|work_items)/)"
        r"(\d{1,12})\b",
        re.IGNORECASE,
    )
    found = pattern.findall(strip_code_and_comments(description))
    return list(dict.fromkeys(int(number) for number in found))[:MAX_WORK_ITEMS]


def work_item(number: object, title: object, body: object) -> WorkItem | None:
    """A host's issue as a ``WorkItem``, or None (logged) when a field is not what it should be.

    Hosts report an empty issue body as null.
    """
    try:
        return WorkItem.model_validate({"number": number, "title": title, "body": body or ""})
    except ValidationError:
        _log.info("linked issue dropped: missing or unexpected fields")
        return None


def github_style_work_item(issue: dict[str, Any]) -> WorkItem | None:
    """An issue as GitHub and Gitea report it, or None for one that is a pull request.

    Both number issues and pull requests together and serve either from the issues
    endpoint. GitHub leaves ``pull_request`` out of an issue; Gitea sends null.
    """
    if issue.get("pull_request") is not None:
        _log.info("linked issue #%s dropped: it is a pull request", issue.get("number"))
        return None
    return work_item(issue.get("number"), issue.get("title"), issue.get("body"))


def is_inaccessible(exc: Exception) -> bool:
    """Whether the host answered that the thing is not there or not ours to read.

    GitHub also answers 403 when it limits the rate, which says neither. Its
    secondary limit may name itself only in the message.
    """
    if not isinstance(exc, httpx.HTTPStatusError):
        return False
    status, headers = exc.response.status_code, exc.response.headers
    limited = (
        "Retry-After" in headers
        or headers.get("X-RateLimit-Remaining") == "0"
        or "rate limit" in exc.response.text.lower()
    )
    return status in (404, 410) or (status == 403 and not limited)


def linked_work_items(
    closing: Iterable[WorkItem | None],
    numbers: Iterable[int],
    read: Callable[[int], WorkItem | None],
) -> LinkedWorkItems:
    """The first three issues: the *closing* ones, then each of *numbers* via *read*.

    An issue that does not exist, or that the token may not see, is dropped. Any
    other failed read keeps the rest and marks the result incomplete.
    """
    items = {item.number: item for item in closing if item is not None}
    incomplete = False
    for number in dict.fromkeys(numbers):
        if len(items) >= MAX_WORK_ITEMS:
            break
        if number in items:
            continue
        try:
            item = read(number)
        except (httpx.HTTPError, ValueError) as exc:
            _log.warning("reading linked issue #%d failed: %s", number, exc)
            incomplete = incomplete or not is_inaccessible(exc)
            continue
        if item is not None:
            items[number] = item
    return LinkedWorkItems(items=tuple(items.values())[:MAX_WORK_ITEMS], incomplete=incomplete)
