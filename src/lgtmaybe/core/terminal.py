"""Text made safe to print to a terminal.

Model replies are untrusted, and a JSON string can carry any character. A
terminal obeys control characters: they can move the cursor, erase earlier
lines or set the window title.
"""

from __future__ import annotations

import re

# C0, DEL and C1, keeping newline and tab.
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


def strip_control_characters(text: str) -> str:
    """*text* without control characters other than newline and tab.

    Apply it to untrusted text. Styling lgtmaybe adds itself is made of the same
    characters, so it goes on afterwards.
    """
    return _CONTROL_RE.sub("", text)
