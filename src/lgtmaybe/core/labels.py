"""The PR labels lgtmaybe owns, and the reconcile the forge adapters share.

Host-neutral on purpose: adapters keep their own HTTP calls and import only
the family test and the stale/missing diff, so every forge reconciles the
same way and a renamed family cannot break one adapter silently.
"""

from __future__ import annotations

from collections.abc import Iterable

from lgtmaybe.core.models import (
    EFFORT_PREFIX,
    RISK_PREFIX,
    SECURITY_LABEL,
    SPLITTING_LABEL,
)


def is_managed(label: str) -> bool:
    """Whether *label* belongs to one of lgtmaybe's own families."""
    return label.startswith((EFFORT_PREFIX, RISK_PREFIX)) or label in (
        SECURITY_LABEL,
        SPLITTING_LABEL,
    )


def reconcile_labels(current: Iterable[str], wanted: Iterable[str]) -> tuple[set[str], set[str]]:
    """``(managed labels to remove, wanted labels to add)``.

    Removal touches managed labels only: a label a human applied is never
    removed, whichever side it appears on.
    """
    current_names = set(current)
    managed = {name for name in current_names if is_managed(name)}
    return managed - set(wanted), set(wanted) - current_names
