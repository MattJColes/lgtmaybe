"""The weak-test pattern ids, one list for lgtmaybe and feature-complete.

feature-complete's test audit enumerates the same ids in its reply schema
(`test-audit-reply.schema.json`), so a rename here is a rename there. The
prompt prose lives in `prompt._WEAK_TESTS` and `prompt._INTENT_SECTION`;
`tests/engine/test_prompt.py` holds every id to the surface that owns it.
"""

from __future__ import annotations

# Patterns in a test the diff adds. The tests lens and the fast preset's
# artefacts group judge them from the added test alone.
ADDED_TEST_PATTERNS: tuple[str, ...] = (
    "assertion_free",
    "mocks_unit",
    "flaky",
    "happy_path_only",
    "smoke_only",
    "bypass",
    "snapshot_only",
)

# Patterns in a test that already exists and that the diff changes or removes.
# The removed lines show what the test checked before.
CHANGED_TEST_PATTERNS: tuple[str, ...] = (
    "weakened_assertion",
    "skipped",
    "expectation_rewritten",
    "deleted_test",
)

# Only the stated intent can tell a rewritten expectation from a deliberate
# behaviour change, and intent rides the intent call alone. So the intent
# rubric owns this one, and with no stated intent nothing raises it.
INTENT_OWNED: frozenset[str] = frozenset({"expectation_rewritten"})
