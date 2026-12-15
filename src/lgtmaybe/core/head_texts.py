"""Head-text fetching shared by the forge adapters.

A path can belong to both corpora the engine reads head text for: a reviewable
dependency manifest is part of the review corpus (`file_contents`) and of the
scanner corpus (`scan_contents`). The adapters used to fetch the two lists
separately, reading such a path twice. Fetching the union once and splitting
the result keeps one read per path; a failed read (`None`) is dropped from
both corpora rather than retried, because at a fixed head SHA a missing file
does not appear on a second read.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor


def fetch_head_texts(
    pool: ThreadPoolExecutor,
    fetch: Callable[[str], str | None],
    scannable: list[str],
    reviewable: list[str],
) -> tuple[dict[str, str], dict[str, str]]:
    """Head text for both corpora, one read per distinct path.

    `fetch` returns the path's head text, or `None` when it cannot be read
    (missing, binary, or oversize); empty text is a successful read and is
    kept. Returns `(scan_contents, file_contents)`, each holding only the
    paths that were read.
    """
    fetched = dict(
        pool.map(lambda path: (path, fetch(path)), dict.fromkeys([*scannable, *reviewable]))
    )
    scan_contents = {path: text for path in scannable if (text := fetched[path]) is not None}
    file_contents = {path: text for path in reviewable if (text := fetched[path]) is not None}
    return scan_contents, file_contents
