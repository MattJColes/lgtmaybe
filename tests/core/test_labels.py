"""Tests for the shared label families and reconcile the forge adapters use."""

from __future__ import annotations

from lgtmaybe.core.labels import is_managed, reconcile_labels


def test_is_managed_covers_every_owned_family() -> None:
    assert is_managed("review-effort/3")
    assert is_managed("risk/high")
    assert is_managed("possible-security-issue")
    assert is_managed("consider-splitting")


def test_a_lookalike_name_is_not_managed() -> None:
    assert not is_managed("bug")
    assert not is_managed("review-effort")
    assert not is_managed("risk")


def test_reconcile_removes_stale_managed_and_adds_missing() -> None:
    stale, to_add = reconcile_labels(
        ["review-effort/2", "risk/high", "possible-security-issue", "bug"],
        ["review-effort/4", "possible-security-issue"],
    )
    assert stale == {"review-effort/2", "risk/high"}
    assert to_add == {"review-effort/4"}


def test_reconcile_never_removes_a_human_label() -> None:
    stale, to_add = reconcile_labels(["bug", "team:backend"], ["risk/low"])
    assert stale == set()
    assert to_add == {"risk/low"}
