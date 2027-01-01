"""Secret redaction: scrub obvious secrets from patches before they reach the provider.

This is a defence against leaking credentials to a third-party LLM provider
(OWASP A02 *Cryptographic Failures* / A07 *Identification and Authentication
Failures* — secrets exposure). It is best-effort pattern matching, not a
guarantee; it complements, never replaces, keeping real secrets out of git.
"""

from __future__ import annotations

import re
from functools import lru_cache

REDACTED_PLACEHOLDER = "[REDACTED]"

# Simple patterns — the whole match is replaced wholesale.
_SIMPLE_PATTERNS: list[re.Pattern[str]] = [
    # AWS access key IDs (AKIA... 20 chars)
    re.compile(r"AKIA[0-9A-Z]{16}"),
    # OpenAI keys: sk- followed by at least 20 word chars
    re.compile(r"sk-[A-Za-z0-9\-_]{20,}"),
    # GitHub tokens: ghp_, gho_, ghu_, ghs_, ghr_, ght_ followed by at least 20 word chars
    re.compile(r"gh[pousrt]_[A-Za-z0-9]{20,}"),
    # GitHub fine-grained PATs: github_pat_ followed by base62/underscore
    re.compile(r"github_pat_[A-Za-z0-9_]{22,}"),
    # Slack tokens: xoxb-/xoxp-/xoxa-/xoxr-/xoxs- bot/user/app tokens
    re.compile(r"xox[baprs]-[A-Za-z0-9\-]{10,}"),
    # Google API keys: AIza followed by 35 url-safe chars
    re.compile(r"AIza[0-9A-Za-z\-_]{35}"),
    # Stripe live/test secret keys
    re.compile(r"sk_(?:live|test)_[A-Za-z0-9]{16,}"),
    # JSON Web Encryption (compact): header.encrypted_key.iv.ciphertext.tag —
    # five base64url segments. The second segment is an encrypted key, NOT a
    # base64url JSON header, so the three-part JWT pattern below never matches a
    # JWE; without this it would egress whole. Listed first so the 5-segment form
    # is consumed before the 3-segment pattern can claim a prefix of it.
    re.compile(r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{8,}(?:\.[A-Za-z0-9_-]{8,}){4}"),
    # JSON Web Tokens: header.payload.signature, each base64url. The payload
    # carries claims/PII, so the whole token must go — not just up to a dot.
    re.compile(r"(?<![A-Za-z0-9_-])eyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"),
    # npm automation/auth tokens: npm_ followed by 36 base62 chars.
    re.compile(r"npm_[A-Za-z0-9]{36,}"),
    # PyPI API tokens: pypi- followed by a long base64 macaroon.
    re.compile(r"pypi-[A-Za-z0-9_-]{16,}"),
    # GitLab PATs: glpat- followed by base62/underscore (GitLab is a forge we read).
    re.compile(r"glpat-[A-Za-z0-9_\-]{20,}"),
]

# PEM private-key blocks (RSA/EC/OPENSSH/generic) — the one multi-line pattern,
# kept out of _SIMPLE_PATTERNS because its replacement must be line-count
# preserving: hunk expansion and diff hunk headers index into the redacted text
# by line number, so collapsing an N-line block into one placeholder desyncs
# (and can crash) everything downstream that counts lines.
#
# The body is matched line by line: each line is an optional diff marker and
# indent, then one unbroken base64 run or a `Proc-Type:`/`DEK-Info:` header with
# a value of the real shape. A character class over the whole body admitted
# letters and spaces, so fake markers could still hide ordinary code
# (`import os`) from the reviewer; taking any text after a header name did the
# same for a command on a `Proc-Type:` line; and an unbounded `.*?` rescanned to
# end of text from every unterminated header. Base64 only carries `=` at its end
# (padding) or its start (a split pad, an armour checksum), so `DEBUG=True` is
# not a key line. A bare word alone on a line still counts, because the last
# line of a real key can be that short. Lines may be split by line ends (a lone
# `\r` included), JSON/YAML-escaped `\n`, or (one-line keys in env files) a space between long
# base64 runs, or between the BEGIN marker and one: a space after a short word
# separates a command from its argument. Atomic groups keep every step linear on
# attacker input.
_PEM_KIND = r"(?:RSA |EC |OPENSSH |DSA |PGP |ENCRYPTED )?"
_PEM_SEP = (
    r"(?:(?>[ \t]*)(?:\r\n|\r(?!\n)|\n|(?:\\r)?\\n)"
    r"|(?:(?<=[A-Za-z0-9+/=]{16})|(?<=-----))(?>[ \t]+)(?=[A-Za-z0-9+/=]{16}))"
)
_PEM_INDENT = r"(?>[ \t]*)(?:[+-](?>[ \t]*))?"
_PEM_HEADER = (
    r"Proc-Type:[ \t]*[0-9],[ \t]*[A-Z-]+"
    # Ciphers without an IV carry the algorithm name alone.
    r"|DEK-Info:[ \t]*[A-Za-z0-9-]+(?:[ \t]*,[ \t]*[0-9A-Fa-f]+)?"
)
_PEM_BASE64 = r"(?>=?[A-Za-z0-9+/]*={0,2})"  # may be empty: blank lines are allowed
# Atomic: a `+` reads as a diff marker or as base64, and both end in the same place.
_PEM_LINE = rf"(?>{_PEM_INDENT}(?:{_PEM_HEADER}|{_PEM_BASE64}))"
# Armored PGP keys carry a `` BLOCK`` suffix on both markers.
_PEM_BLOCK = r"(?: BLOCK)?"
_PEM_PATTERN = re.compile(
    rf"-----BEGIN {_PEM_KIND}PRIVATE KEY{_PEM_BLOCK}-----"
    rf"(?:{_PEM_SEP}{_PEM_LINE})*?(?:{_PEM_SEP})?{_PEM_INDENT}"
    rf"-----END {_PEM_KIND}PRIVATE KEY{_PEM_BLOCK}-----"
)


def _replace_pem(m: re.Match[str]) -> str:
    """One placeholder per matched line, so the block's line count is preserved."""
    return "\n".join([REDACTED_PLACEHOLDER] * (m.group(0).count("\n") + 1))


def _replace_value(m: re.Match[str]) -> str:
    """Replace only the captured ``secret`` group, preserving the key name / scheme.

    A match without the group only moves the scan on, so its text is kept.
    """
    full = m.group(0)
    if m.group("secret") is None:
        return full
    start = m.start("secret") - m.start()
    end = m.end("secret") - m.start()
    return full[:start] + REDACTED_PLACEHOLDER + full[end:]


# Capturing-group patterns — only the named ``secret`` group is replaced, so the
# surrounding key name / scheme stays readable in the diff.
#
# Shared key tail: an optional closing quote and dict-subscript bracket, then
# whitespace and the `=`/`:` separator. `==` is accepted too, so a spaced
# comparison against a literal (`password == "hunter2"`) redacts exactly like
# an assignment instead of leaking past the first `=`.
#
# The value sits on the same line, indented on the next one, as in YAML, or
# opening with a quote on a later line, as JSON allows. Nothing else may start in the first
# column: in a diff that is the next line's marker or the next file's header, and
# replacing either hides code from the review. Nor does it follow a lone `\r`,
# which Python reads as a line end.
_VALUE_GAP = r"""[^\S\r\n]*(?:\r?\n(?:[ \t]+|(?:[^\S\r\n]*\r?\n)*[ \t]*(?=["'])))?"""
_KEY_TAIL = r"[\"']?\]?\s*(?:==|[:=])" + _VALUE_GAP

# An unquoted value is one run of characters up to `;`, a quote, whitespace or
# the end of the text.
_UNQUOTED_KEY = r"(?:password|passwd|pwd)"
_RUN_END = r"(?![^\s;\"'])"

_VALUE_PATTERNS: list[re.Pattern[str]] = [
    # Generic high-entropy assignments: api_key = "..." or token = "..." (value ≥ 16 chars).
    # Keys may be dict-subscripted, so an optional closing quote and bracket sit
    # between the key name and the `=`: headers["X-Api-Key"] = "...".
    re.compile(
        r"(?i)(?:api[_\-]?key|api[_\-]?secret|secret[_\-]?access[_\-]?key|"
        r"session[_\-]?token|access[_\-]?token|secret[_\-]?key|"
        r"client[_\-]?secret|private[_\-]?key|token|secret)"
        + _KEY_TAIL
        + r"[\"']?(?P<secret>[A-Za-z0-9\-_/+=]{16,})[\"']?"
    ),
    # Quoted password / passphrase literals: password = "hunter2" (value ≥ 4 chars).
    # Quotes required so we don't swallow prose like "password reset"; the key may
    # be quoted too (JSON), or dict-subscripted (headers["X-Password"]). The value
    # never crosses a line end: an unterminated quote must not swallow the following
    # diff lines up to the next quote. An escaped quote is part of the value, not
    # its end, or the tail would leak.
    re.compile(
        r"(?i)(?:password|passwd|passphrase|pwd)"
        + _KEY_TAIL
        + r"(?P<q>[\"'])(?P<secret>(?:[^\"'\r\n\\]|\\[^\r\n]){4,})(?P=q)"
    ),
    # Unquoted connection-string passwords: Server=db;Password=hunter2;User ID=sa
    # (ADO.NET / JDBC). The value is bare and ends at `;`, a quote, whitespace or
    # line end. Parens and brackets may appear inside the value, but it must not
    # END with one: calls (`password = get_password()`) and subscript copies
    # (`password = payload["password"]`) do, and are ordinary code, while a
    # literal like `Password=Tr0ub(4)dor;` still scrubs. Identifier copies
    # (`x.password = user.password;`, `password = hashed_password`) are also
    # ordinary code, so the guard below skips only reference-shaped values: the
    # whole value is identifier-like and `password`/`passwd`/`pwd` sits in it as
    # its own dot/underscore component. A literal that merely embeds the word
    # (`Password=hunter2password;`) has no such separator and still redacts.
    #
    # The second branch keeps the scan linear. A run that yields no value is
    # consumed whole, or every key inside it (`pwd=pwd=…)`) would read to its end
    # again. It stops short of a key that closes the run, because that key's value
    # comes after it (`pwd=user.password = hunter2`).
    re.compile(
        rf"(?i){_UNQUOTED_KEY}{_KEY_TAIL}"
        # The guard: an identifier-like run with the key name as a component.
        rf"(?!(?=[A-Za-z0-9_.]*+{_RUN_END})"
        rf"(?:[A-Za-z0-9_.]*[._])?{_UNQUOTED_KEY}(?![^._\s;\"']))"
        r"(?P<secret>[^\s;\"\']{3,}[^\s;\"\'()\[\]])(?=[;\"'\s]|$)"
        rf"|{_UNQUOTED_KEY}{_KEY_TAIL}"
        rf"[^\s;\"']*?(?=(?:{_UNQUOTED_KEY}\]?(?:==|[:=])?)?{_RUN_END})"
    ),
    # Authorization headers carrying a Bearer/Basic credential. Tolerates a quoted
    # key and a quoted value, e.g. JSON `"Authorization": "Bearer <token>"`, or a
    # dict subscript: headers["Authorization"] = "Bearer ...".
    re.compile(
        r"(?i)[\"']?authorization"
        + _KEY_TAIL
        + r"[\"']?(?:bearer|basic)(?=\s)"
        + _VALUE_GAP
        + r"(?P<secret>[A-Za-z0-9\-._~+/=]{16,})"
    ),
    # Credentials embedded in connection-string URLs: scheme://user:secret@host.
    # The scheme length is bounded (schemes are short) so the leading character
    # class can't rescan a long run at every start offset — an unbounded `*` here
    # is quadratic (ReDoS) on a long credential-free line, e.g. a base64 blob.
    re.compile(r"(?i)[a-z][a-z0-9+.\-]{0,31}://[^:/?#\s]+:(?P<secret>[^@/?#\s]{4,})@"),
    # Azure storage / Cosmos connection strings: ...;AccountKey=<base64>;...
    # Only the key value is scrubbed; AccountName/EndpointSuffix stay readable.
    re.compile(
        r"(?i)(?:Account|Shared(?:Access)?)Key\s*="
        + _VALUE_GAP
        + r"(?P<secret>[A-Za-z0-9/+]{32,}={0,2})"
    ),
]


@lru_cache(maxsize=128)
def redact(text: str) -> str:
    """Return *text* with known secret patterns replaced by REDACTED_PLACEHOLDER.

    Memoized: the same file head text is redacted at several pipeline stages
    (hunk expansion, reflection grounding, every deferral re-judge), and each
    pass runs the full pattern battery over the whole input. Bounded so the
    cache can't retain an unbounded number of large file texts.
    """
    text = _PEM_PATTERN.sub(_replace_pem, text)
    for pattern in _SIMPLE_PATTERNS:
        text = pattern.sub(REDACTED_PLACEHOLDER, text)
    for pattern in _VALUE_PATTERNS:
        text = pattern.sub(_replace_value, text)
    return text
