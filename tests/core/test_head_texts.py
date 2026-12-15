"""Head-text fetching shared by the forge adapters."""

from __future__ import annotations

import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

from lgtmaybe.core.head_texts import fetch_head_texts


def _fetch(
    texts: dict[str, str | None],
) -> tuple[Callable[[str], str | None], dict[str, int]]:
    calls: dict[str, int] = {}
    lock = threading.Lock()

    def fetch(path: str) -> str | None:
        with lock:
            calls[path] = calls.get(path, 0) + 1
        return texts[path]

    return fetch, calls


def test_shared_path_is_read_once_for_both_corpora() -> None:
    fetch, calls = _fetch({"package.json": "{}", "uv.lock": "", "app.py": "code"})
    with ThreadPoolExecutor(max_workers=2) as pool:
        scan_contents, file_contents = fetch_head_texts(
            pool, fetch, ["package.json", "uv.lock"], ["package.json", "app.py"]
        )

    assert calls == {"package.json": 1, "uv.lock": 1, "app.py": 1}
    assert scan_contents == {"package.json": "{}", "uv.lock": ""}
    assert file_contents == {"package.json": "{}", "app.py": "code"}


def test_failed_read_is_dropped_and_not_retried() -> None:
    fetch, calls = _fetch({"package.json": None, "app.py": "code"})
    with ThreadPoolExecutor(max_workers=2) as pool:
        scan_contents, file_contents = fetch_head_texts(
            pool, fetch, ["package.json"], ["package.json", "app.py"]
        )

    assert calls == {"package.json": 1, "app.py": 1}
    assert scan_contents == {}
    assert file_contents == {"app.py": "code"}


def test_no_paths_fetches_nothing() -> None:
    fetch, calls = _fetch({})
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert fetch_head_texts(pool, fetch, [], []) == ({}, {})

    assert calls == {}
