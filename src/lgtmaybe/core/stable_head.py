"""Fetch a listing for a particular revision and retry if the change moved.

The listing must use the supplied metadata to select immutable inputs. Matching
metadata reads alone cannot detect a push undone between the two reads.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

from lgtmaybe.core.logging import get_logger

_log = get_logger(__name__)

_ATTEMPTS = 3

Meta = TypeVar("Meta")
Revision = TypeVar("Revision")
Listing = TypeVar("Listing")


def fetch_at_stable_head(
    read_meta: Callable[[], Meta],
    head_of: Callable[[Meta], Revision],
    fetch: Callable[[Meta], Listing],
    *,
    change: str,
) -> tuple[Meta, Listing]:
    """Run `fetch` between two metadata reads that name the same revision.

    `read_meta` must ask the forge every time: a cached answer would always
    match. A head that moved is fetched again, up to a small bound, and then
    raises rather than returning a diff that may belong to another commit.
    Returns the metadata read before the successful fetch, and what it fetched.
    """
    meta = read_meta()
    head = head_of(meta)
    for _ in range(_ATTEMPTS):
        listing = fetch(meta)
        latest = read_meta()
        latest_head = head_of(latest)
        if latest_head == head:
            return meta, listing
        _log.warning("head moved while the diff was being fetched", extra={"change": change})
        meta, head = latest, latest_head
    raise RuntimeError(
        f"The head kept moving while the diff of {change} was being fetched "
        f"({_ATTEMPTS} attempts). Run the review again once pushes have stopped."
    )
