"""Tests for redact.py — secret scrubbing before diffs leave for the provider."""

from __future__ import annotations

import pytest

from lgtmaybe.engine.redact import REDACTED_PLACEHOLDER, redact

_AWS_KEY = "AKIAIOSFODNN7EXAMPLE"
_OPENAI_KEY = "sk-proj-abcdefghijklmnopqrstuvwxyz1234567890ABCDEFGHIJKLMNOP"
_GITHUB_TOKEN = "ghp_abcdefghijklmnopqrstuvwxyz123456"
_API_KEY_ASSIGN = 'api_key = "supersecretvalue12345678901234567"'
_TOKEN_ASSIGN = 'token = "myverysecrettoken12345678901234567"'


def test_aws_key_redacted() -> None:
    diff = f"+AWS_ACCESS_KEY_ID={_AWS_KEY}\n"
    result = redact(diff)
    assert _AWS_KEY not in result
    assert REDACTED_PLACEHOLDER in result


def test_aws_secret_access_key_redacted() -> None:
    secret = "wJalrXUtnFEMI" + "/K7MDENG/bPxRfiCYEXAMPLEKEY"
    result = redact(f'+AWS_SECRET_ACCESS_KEY = "{secret}"\n')
    assert secret not in result
    assert "AWS_SECRET_ACCESS_KEY" in result


def test_aws_session_token_redacted() -> None:
    token = "AQoDYXdzEJr" + "//////////wEaEXAMPLETEMPORARYTOKEN"
    result = redact(f'+AWS_SESSION_TOKEN = "{token}"\n')
    assert token not in result
    assert "AWS_SESSION_TOKEN" in result


def test_openai_key_redacted() -> None:
    diff = f"+OPENAI_API_KEY={_OPENAI_KEY}\n"
    result = redact(diff)
    assert _OPENAI_KEY not in result
    assert REDACTED_PLACEHOLDER in result


def test_github_token_redacted() -> None:
    diff = f"+GH_TOKEN={_GITHUB_TOKEN}\n"
    result = redact(diff)
    assert _GITHUB_TOKEN not in result
    assert REDACTED_PLACEHOLDER in result


def test_generic_api_key_assignment_redacted() -> None:
    diff = f"+{_API_KEY_ASSIGN}\n"
    result = redact(diff)
    assert "supersecretvalue" not in result
    assert REDACTED_PLACEHOLDER in result


def test_non_secret_content_preserved() -> None:
    diff = "@@ -1,3 +1,4 @@\n context\n+added normal line\n"
    result = redact(diff)
    assert "added normal line" in result
    assert REDACTED_PLACEHOLDER not in result


def test_multiple_secrets_all_redacted() -> None:
    diff = f"+AWS_KEY={_AWS_KEY}\n+OPENAI={_OPENAI_KEY}\n"
    result = redact(diff)
    assert _AWS_KEY not in result
    assert _OPENAI_KEY not in result


def test_redact_returns_string() -> None:
    assert isinstance(redact("no secrets here"), str)


# ---------------------------------------------------------------------------
# Broader secret classes (OWASP A02/A07 — secrets must not egress to the LLM)
# ---------------------------------------------------------------------------
# These fixtures are assembled from fragments at runtime so the contiguous
# token literal never appears in source — that keeps push-protection / secret
# scanners from flagging obviously-fake test data, while redact() still sees the
# full string.

_GITHUB_FINE_GRAINED = "github_pat" + "_11ABCDEFG0abcdefghijkl_mnopqrstuvwxyz0123456789ABCDEFXY"
_SLACK_TOKEN = "xox" + "b-123456789012-1234567890123-AbCdEfGhIjKlMnOpQrStUvWx"
_GOOGLE_API_KEY = "AIza" + "SyA1234567890abcdefghijklmnopqrstuvw"
_STRIPE_KEY = "sk_" + "live_" + "abcdefghijklmnop1234567890"
_PRIVATE_KEY = (
    "-----BEGIN RSA PRIVATE KEY-----\n"
    "MIIEowIBAAKCAQEAtnotarealkeyjustfortestingpurposes1234567890\n"
    "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789\n"
    "-----END RSA PRIVATE KEY-----"
)


def test_github_fine_grained_pat_redacted() -> None:
    result = redact(f"+TOKEN={_GITHUB_FINE_GRAINED}\n")
    assert _GITHUB_FINE_GRAINED not in result
    assert REDACTED_PLACEHOLDER in result


def test_slack_token_redacted() -> None:
    result = redact(f"+SLACK_BOT_TOKEN={_SLACK_TOKEN}\n")
    assert _SLACK_TOKEN not in result
    assert REDACTED_PLACEHOLDER in result


def test_google_api_key_redacted() -> None:
    result = redact(f"+GOOGLE_API_KEY={_GOOGLE_API_KEY}\n")
    assert _GOOGLE_API_KEY not in result
    assert REDACTED_PLACEHOLDER in result


def test_stripe_secret_key_redacted() -> None:
    result = redact(f"+STRIPE_KEY={_STRIPE_KEY}\n")
    assert _STRIPE_KEY not in result
    assert REDACTED_PLACEHOLDER in result


def test_pem_private_key_block_redacted() -> None:
    result = redact("+" + _PRIVATE_KEY + "\n")
    assert "MIIEowIBAAKCAQEA" not in result
    assert REDACTED_PLACEHOLDER in result


def test_pem_block_redaction_preserves_line_count() -> None:
    """A multi-line PEM block is replaced line-for-line, never collapsed: hunk
    expansion indexes into the redacted head text by line number, so a
    count-shrinking replacement would desync (and crash) it."""
    before = f"header line\n{_PRIVATE_KEY}\ntrailing line\n"

    after = redact(before)

    assert after.count("\n") == before.count("\n")
    assert "MIIEowIBAAKCAQEA" not in after
    # One placeholder per original PEM line (the fixture block spans 4 lines).
    assert after.count(REDACTED_PLACEHOLDER) == 4


def test_pem_block_in_diff_redaction_preserves_line_count() -> None:
    """A PEM block committed in a diff keeps one line per original `+` line, so
    the hunk header's line counts still describe the redacted hunk."""
    diff_block = "\n".join("+" + ln for ln in _PRIVATE_KEY.split("\n"))
    before = f"@@ -1,0 +1,4 @@\n{diff_block}\n"

    after = redact(before)

    assert after.count("\n") == before.count("\n")
    assert "MIIEowIBAAKCAQEA" not in after


def test_quoted_password_literal_redacted() -> None:
    result = redact('+    password = "hunter2pass"\n')
    assert "hunter2pass" not in result
    assert REDACTED_PLACEHOLDER in result
    # The key name survives so the reviewer still sees what was assigned.
    assert "password" in result


def test_password_value_overlapping_key_name_is_redacted() -> None:
    assert redact('password: "sword"') == 'password: "[REDACTED]"'


def test_password_prose_not_redacted() -> None:
    """Plain English mentioning a password must not trip the redactor."""
    result = redact("+# Send the user a password reset email when requested\n")
    assert REDACTED_PLACEHOLDER not in result
    assert "password reset" in result


def test_authorization_bearer_header_redacted() -> None:
    secret = "eyJ" + "hbGciOiJIUzI1Niexampletokenvalue0123456789"
    result = redact(f'+    "Authorization": "Bearer {secret}",\n')
    assert secret not in result
    assert REDACTED_PLACEHOLDER in result
    # Scheme word is preserved; only the credential is scrubbed.
    assert "Bearer" in result


def test_connection_string_password_redacted() -> None:
    result = redact("+DATABASE_URL=postgres://admin:s3cr3tDbPass@db.internal:5432/app\n")
    assert "s3cr3tDbPass" not in result
    assert REDACTED_PLACEHOLDER in result
    # Host stays visible — only the password segment is scrubbed.
    assert "db.internal" in result
    assert "admin" in result


def test_connection_password_matching_username_is_redacted() -> None:
    result = redact('url = "postgres://alice:alice@db.example.com/app"')

    assert result == 'url = "postgres://alice:[REDACTED]@db.example.com/app"'


def test_value_pattern_preserves_key_name() -> None:
    """Generic assignment redaction keeps the identifier, scrubs only the value."""
    result = redact('+api_key = "abcdefghijklmnop1234567890"\n')
    assert "api_key" in result
    assert "abcdefghijklmnop1234567890" not in result


def test_idempotent_on_already_redacted_text() -> None:
    once = redact(f"+SLACK={_SLACK_TOKEN}\n")
    twice = redact(once)
    assert once == twice


# ---------------------------------------------------------------------------
# Additional secret classes (JWTs, npm/PyPI tokens, Azure storage keys)
# ---------------------------------------------------------------------------
# Assembled from fragments so the contiguous literal never appears in source.

_JWT = (
    "eyJ" + "hbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9"
    ".eyJ" + "zdWIiOiIxMjM0NTY3ODkwIiwiZW1haWwiOiJhQGIuY29tIn0"
    ".dozjgNryP4J3jVmNHl0w5N" + "_XgL0n3I9PlFUP0K1Yc"
)
_NPM_TOKEN = "npm_" + "abcdefghijklmnopqrstuvwxyz0123456789AB"
_PYPI_TOKEN = "pypi-" + "AgEIcHlwaS5vcmcCJD%s" % ("abcd1234" * 6)
_AZURE_ACCOUNT_KEY = "ABCDdef123" * 6 + "ab=="


def test_jwt_redacted() -> None:
    """A full three-segment JWT (header.payload.signature) must be scrubbed whole."""
    result = redact(f"+const token = '{_JWT}';\n")
    assert _JWT not in result
    # The payload segment carries claims/PII — none of it may survive.
    assert "zdWIiOiIxMjM0" not in result
    assert REDACTED_PLACEHOLDER in result


_JWE = (
    "eyJ" + "hbGciOiJSU0EtT0FFUCIsImVuYyI6IkEyNTZHQ00ifQ"  # protected header (eyJ…)
    ".OKOawDo13gRp2ojaHV7LFpZcgV7T6DVZKTyKOMTYUmKoTCVJRgckCL9kiMT03JGe"  # encrypted key
    ".48V1_ALb6US04U3b"  # iv
    ".5eym8TW_c8SuK0ltJ3rpYIzOeDQz7TALvtu6UG9oMo4vpzs9tX_EFShS8iB7j6ji"  # ciphertext
    ".XFBoMYUZodetZdvTiFvSkQ"  # auth tag
)


def test_jwe_compact_token_redacted() -> None:
    """A five-segment compact JWE (common with cloud OIDC/Entra) must be scrubbed.

    The three-segment JWT pattern can't match a JWE — its second segment is an
    encrypted key, not a base64url JSON header (`eyJ…`) — so without a dedicated
    pattern the whole token would egress. Framed without an assignment keyword so
    the generic value pattern can't take credit by scrubbing only the first
    segment; the middle (ciphertext) segment must be gone for this to pass.
    """
    result = redact(f"+  cookie {_JWE}\n")
    assert _JWE not in result
    # A middle segment — not just the leading header — must be scrubbed.
    assert "5eym8TW_c8SuK0lt" not in result
    assert REDACTED_PLACEHOLDER in result


def test_jwt_still_redacted_alongside_jwe_pattern() -> None:
    """The new JWE pattern must not stop a plain three-segment JWT being scrubbed."""
    result = redact(f"+  cookie {_JWT}\n")
    assert _JWT not in result
    # The payload segment carries claims/PII — none of it may survive.
    assert "zdWIiOiIxMjM0" not in result
    assert REDACTED_PLACEHOLDER in result


def test_npm_token_redacted() -> None:
    result = redact(f"+//registry.npmjs.org/:_authToken={_NPM_TOKEN}\n")
    assert _NPM_TOKEN not in result
    assert REDACTED_PLACEHOLDER in result


def test_pypi_token_redacted() -> None:
    result = redact(f"+TWINE_PASSWORD={_PYPI_TOKEN}\n")
    assert _PYPI_TOKEN not in result
    assert REDACTED_PLACEHOLDER in result


def test_azure_storage_account_key_redacted() -> None:
    conn = (
        "DefaultEndpointsProtocol=https;AccountName=devstore;"
        f"AccountKey={_AZURE_ACCOUNT_KEY};EndpointSuffix=core.windows.net"
    )
    result = redact(f"+AZURE_STORAGE_CONNECTION_STRING={conn}\n")
    assert _AZURE_ACCOUNT_KEY not in result
    assert REDACTED_PLACEHOLDER in result
    # Non-secret structure stays readable for the reviewer.
    assert "AccountName=devstore" in result


def test_connection_string_pattern_is_not_quadratic() -> None:
    """A long credential-free line must not blow up the connection-string regex.

    The diff is attacker-controlled on a fork PR; with an unbounded scheme the
    pattern was O(n^2) (~18s for 100k chars), stalling every review. Bounding the
    scheme keeps it linear. A generous bound stays robust on a slow CI box.
    """
    import time

    pathological = "x://" + "a" * 200_000  # scheme-like prefix, no credentials
    start = time.perf_counter()
    redact(pathological)
    assert time.perf_counter() - start < 2.0


def test_web_token_patterns_are_not_quadratic() -> None:
    """Repeated token prefixes must not start a full backtracking scan at every offset."""
    import time

    pathological = "eyJ" * 20_000
    start = time.perf_counter()
    redact(pathological)
    assert time.perf_counter() - start < 2.0


@pytest.mark.parametrize(
    "pathological",
    [
        "pwd=" * 10_000 + ")",
        "password=" * 5_000 + "]",
        "pwd==" * 8_000 + ")",
        "pwd=" + "pwd." * 10_000 + "!",
    ],
    ids=["bracket-end", "long-key", "double-equals", "identifier-copy-guard"],
)
def test_unquoted_password_pattern_is_not_quadratic(pathological: str) -> None:
    """A long run of password keys that never yields a value must not be rescanned
    from every key in it (a fork PR controls the diff)."""
    import time

    start = time.perf_counter()
    redact(pathological)
    assert time.perf_counter() - start < 2.0


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("pwd=foo.password = hunter2x", "pwd=foo.password = [REDACTED]"),
        ("pwd=a(pwd] = hunter2x;", "pwd=a(pwd] = [REDACTED];"),
        ("pwd=a[password] : hunter2x", "pwd=a[password] : [REDACTED]"),
        ("pwd=user.password == hunter2x", "pwd=user.password == [REDACTED]"),
        ("pwd=x[pwd] ==abc", "pwd=x[pwd] =[REDACTED]"),
        ("password ==abc", "password =[REDACTED]"),
    ],
)
def test_password_after_a_skipped_value_is_redacted(text: str, expected: str) -> None:
    """A value that is ordinary code is passed over, but a password key at the end
    of it still has its own value to redact."""
    assert redact(text) == expected


def test_redact_memoizes_repeated_text() -> None:
    """The same file head text is redacted at several pipeline stages (hunk
    expansion, reflection grounding, every deferral hop) — repeats must hit a
    cache instead of re-running the whole pattern battery."""
    redact.cache_clear()
    text = 'api_key = "abcdefghijklmnop1234"\n' + ("plain line\n" * 50)
    first = redact(text)
    assert redact(text) == first
    info = redact.cache_info()
    assert info.hits >= 1
    assert info.misses == 1


def test_password_pattern_stops_at_line_end() -> None:
    """A quoted password value never spans lines: an unterminated quote on one
    `+` line must not swallow the following lines up to the next quote — that
    hid real code from the reviewer and shifted every later line number."""
    diff = '+echo "enter password: "\n+read -s P\n+curl x\n+echo "done"\n'

    after = redact(diff)

    assert after == diff
    assert after.count("\n") == diff.count("\n")


def test_quoted_key_names_are_redacted() -> None:
    """JSON / dict literals quote the key, so the `=`/`:` does not follow the
    key name directly — those values must still be scrubbed."""
    api = "0123456789abcdef" + "0123456789abcdef"
    secret = "abcdefghij" + "klmnopqrstuv"
    cases = [
        (f'{{"api_key": "{api}"}}', api),
        ('{"password": "hunter2hunter2"}', "hunter2hunter2"),
        (f"{{'secret_key': '{secret}'}}", secret),
    ]
    for text, value in cases:
        result = redact(text)
        assert value not in result, text
        assert REDACTED_PLACEHOLDER in result


def test_github_user_to_server_token_redacted() -> None:
    token = "ghu" + "_abcdefghijklmnopqrstuvwxyz123456"
    result = redact(f"+client = connect({token})\n")
    assert token not in result


def test_quoted_password_key_prose_not_redacted() -> None:
    """Allowing a quote after the key name must not start matching prose."""
    text = '+msg = "Click password reset to continue"\n+label = "password"\n'
    assert redact(text) == text


def test_encrypted_pem_keys_redacted() -> None:
    """Encrypted RSA (Proc-Type/DEK-Info headers), PKCS#8 encrypted, EC and
    OPENSSH blocks are all scrubbed, line count preserved."""
    body = "MIIEowIBAAKCAQEAtnotarealkey" + "justfortestingpurposes1234567890"
    blocks = [
        "-----BEGIN RSA PRIVATE KEY-----\n"
        "Proc-Type: 4,ENCRYPTED\n"
        "DEK-Info: AES-128-CBC,0123456789ABCDEF0123456789ABCDEF\n"
        "\n"
        f"{body}\n"
        "-----END RSA PRIVATE KEY-----",
        f"-----BEGIN ENCRYPTED PRIVATE KEY-----\n{body}\n-----END ENCRYPTED PRIVATE KEY-----",
        f"-----BEGIN EC PRIVATE KEY-----\n{body}\n-----END EC PRIVATE KEY-----",
        f"-----BEGIN OPENSSH PRIVATE KEY-----\n{body}\n-----END OPENSSH PRIVATE KEY-----",
    ]
    for block in blocks:
        diff = "\n".join("+" + ln for ln in block.split("\n")) + "\n"
        after = redact(diff)
        assert body not in after, block
        assert after.count("\n") == diff.count("\n")


def test_pem_markers_around_code_do_not_hide_it() -> None:
    """Fake BEGIN/END markers around ordinary code must not redact the code:
    a PEM body is only base64 + header characters."""
    diff = (
        "+# -----BEGIN PRIVATE KEY-----\n"
        "+os.system(request.args['cmd'])\n"
        "+# -----END PRIVATE KEY-----\n"
    )
    assert "os.system(request.args['cmd'])" in redact(diff)


@pytest.mark.parametrize(
    "code",
    ["import os", "x = y", "eval base64 decode this"],
)
def test_pem_markers_around_plain_words_do_not_hide_them(code: str) -> None:
    """Code made only of letters, spaces and `=` fits a PEM body's character set,
    so a fake block must be judged line by line: a key line is one unbroken
    base64 run, never words separated by spaces."""
    diff = f"+-----BEGIN PRIVATE KEY-----\n+{code}\n+-----END PRIVATE KEY-----\n"
    assert code in redact(diff)


@pytest.mark.parametrize(
    "code",
    [
        "Proc-Type: || echo hidden",
        "DEK-Info: || echo hidden",
        "Proc-Type: 4,ENCRYPTED; echo hidden",
        "DEK-Info: AES-128-CBC,0123456789ABCDEF || echo hidden",
        "DEK-Info: || echo hidden # -----END PRIVATE KEY-----",
        "DEBUG=True",
        "PATH=/tmp/payload",
        "sh payloadpayloadpayload",
        "rm /var/lib/postgresql/data",
        "Proc-Type: 4,X /tmp/abcdefghijklmnop",
    ],
)
def test_pem_markers_around_headers_and_assignments_do_not_hide_them(code: str) -> None:
    """A PEM header name is not enough to make a line key material: its value must
    look like the real one. A base64 line only ever carries `=` at its ends, so an
    assignment is not key material either."""
    diff = f"+# -----BEGIN PRIVATE KEY-----\n+{code}\n+-----END PRIVATE KEY-----\n"
    assert code in redact(diff)


@pytest.mark.parametrize(
    "headers",
    [
        ["Proc-Type: 4,ENCRYPTED", "DEK-Info: AES-256-CBC,0123456789ABCDEF0123456789ABCDEF", ""],
        ["Proc-Type: 4,ENCRYPTED", "DEK-Info: DES-EDE3-CBC,0123456789abcdef", ""],
        ["Proc-Type:4,ENCRYPTED  ", "DEK-Info:\tDES-CBC , 0123456789ABCDEF", ""],
        ["Proc-Type: 4, MIC-CLEAR", "DEK-Info: DES-ECB", ""],
    ],
    ids=["aes", "triple-des", "loose-spacing", "no-iv"],
)
@pytest.mark.parametrize(
    ("separator", "prefix"),
    [("\n", ""), ("\n", "+"), ("\n", "    -"), ("\r\n", "+"), ("\\n", ""), ("\\r\\n", "")],
    ids=["lf", "added", "indented-removed", "crlf", "json-escaped", "json-escaped-crlf"],
)
def test_pem_key_with_real_headers_redacted(
    headers: list[str], separator: str, prefix: str
) -> None:
    """Encrypted keys keep their header lines, a padded short last line, and the
    checksum line some armour adds: the whole block is still one key."""
    body = [_B64, _B64[:20], "Zm8=", "=Xy9/"]
    lines = ["-----BEGIN RSA PRIVATE KEY-----", *headers, *body, "-----END RSA PRIVATE KEY-----"]

    after = redact(separator.join(prefix + line for line in lines))

    assert "PRIVATE KEY" not in after
    assert "DEK-Info" not in after
    assert not [line for line in body if line in after]


_B64 = "MIIEowIBAAKCAQEAu1SU1LfVLPHCozMxH2Mo4lgOEePzNm0tRgeLezV6ffAt0gun"


@pytest.mark.parametrize(
    "separator",
    ["\\n", "\\r\\n", " "],
    ids=["json-escaped", "json-escaped-crlf", "one-line"],
)
def test_pem_key_with_escaped_or_spaced_lines_redacted(separator: str) -> None:
    """A key pasted into JSON/YAML carries literal `\\n`, and an env file often
    holds it on one line split by spaces — both are still the whole key."""
    lines = [
        "-----BEGIN RSA PRIVATE KEY-----",
        _B64,
        _B64[:20] + "==",
        "-----END RSA PRIVATE KEY-----",
    ]
    text = '{"key": "' + separator.join(lines) + '"}'

    after = redact(text)

    assert _B64[:16] not in after
    assert after.startswith('{"key": "')


def test_escaped_quote_inside_password_is_redacted_whole() -> None:
    """An escaped quote is part of the value, not its end — the tail is secret too."""
    after = redact('password = "abc\\"def12345"')
    assert "def12345" not in after


def test_pem_pattern_is_not_quadratic() -> None:
    """Many BEGIN headers with no END must not rescan to end of text from each
    one (a fork PR controls the diff). A generous bound stays robust on CI."""
    import time

    pathological = "-----BEGIN PRIVATE KEY-----\n" * 20_000
    start = time.perf_counter()
    redact(pathological)
    assert time.perf_counter() - start < 2.0


# ---------------------------------------------------------------------------
# Assignment-key shapes the generic patterns missed (issue #756)
# ---------------------------------------------------------------------------
# Assembled from fragments so the contiguous literal never appears in source.

_CLIENT_SECRET = "c" + "lientsecretvalue1234567890abcd"
_JSON_SECRET = "s3cr3t" + "-value-0123456789abcdef"
_GITLAB_PAT = "glpat" + "-AbCdEfGhIjKlMnOpQrSt"
_HEADER_KEY = "api-key-value" + "-0123456789abcdef"
_RAW_PRIVATE_KEY = "MIIEvQIBADANBgkqhkiG9w0B" + "AQEFAAOCAQ8AMIIBCgKCAQEA7xPqZmLtK4uX3nDcRfHg"


def test_client_secret_assignment_redacted() -> None:
    result = redact(f'+client_secret = "{_CLIENT_SECRET}"\n')
    assert _CLIENT_SECRET not in result
    assert REDACTED_PLACEHOLDER in result
    assert "client_secret" in result


def test_json_secret_key_redacted() -> None:
    result = redact(f'{{"secret": "{_JSON_SECRET}"}}')
    assert _JSON_SECRET not in result
    assert REDACTED_PLACEHOLDER in result


def test_secret_compound_identifiers_not_redacted() -> None:
    """The bare `secret` key must not fire on plural or compound identifiers;
    only the tail guard (`=`, `:` right after the key) separates them."""
    text = (
        '+secrets = {"db_host": "db.internal.example.com"}\n'
        '+secret_name = "db-credentials"\n'
        "+client_secret_hash = challenge_digest\n"
    )
    assert redact(text) == text


def test_secret_word_in_prose_not_redacted() -> None:
    text = "+# The secret sauce is ordering imports before use\n"
    assert redact(text) == text


def test_connection_string_unquoted_password_redacted() -> None:
    """ADO.NET / JDBC style: `Password=hunter2;` with no quotes around the
    value, inside the quoted connection-string literal."""
    conn = "Server=db.internal,1433;Password=" + "Hunter" + "2Hunter2;User ID=sa;"
    result = redact(f'+cs = "{conn}"\n')
    assert "Hunter" + "2Hunter2" not in result
    assert REDACTED_PLACEHOLDER in result
    # The connection-string structure stays readable for the reviewer.
    assert "Server=db.internal,1433" in result
    assert "User ID=sa" in result


def test_unquoted_password_without_semicolon_redacted() -> None:
    result = redact("+smtp_password=hunter2pass99\n")
    assert "hunter2pass99" not in result
    assert REDACTED_PLACEHOLDER in result


def test_attribute_password_copy_not_redacted() -> None:
    """`x.password = user.password` is ordinary code, not a credential literal:
    a value that itself names a password marks an identifier copy."""
    text = "+account.password = user.password;\n"
    assert redact(text) == text


def test_password_named_identifier_copy_not_redacted() -> None:
    """The digit guard is gone, so what keeps `password = hashed_password`
    reviewable is the value naming a password — pin that guard."""
    text = "+password = hashed_password\n+self.pwd = other.pwd;\n"
    assert redact(text) == text


def test_unquoted_password_without_digit_redacted() -> None:
    """A digit-less credential literal must still be scrubbed: requiring a
    digit let `Password=hunter-two;` egress to the provider."""
    conn = "Server=db.internal,1433;Password=" + "hunter" + "-two;User ID=sa;"
    result = redact(f'+cs = "{conn}"\n')
    assert "hunter" + "-two" not in result
    assert REDACTED_PLACEHOLDER in result
    assert "Server=db.internal,1433" in result


def test_bare_unquoted_password_without_digit_redacted() -> None:
    result = redact("+smtp_password=huntertwopass\n")
    assert "huntertwopass" not in result
    assert REDACTED_PLACEHOLDER in result


def test_password_function_call_not_redacted() -> None:
    text = "+password = get_password()\n"
    assert redact(text) == text


def test_html_password_input_not_redacted() -> None:
    text = '+<input type="password" name="password">\n'
    assert redact(text) == text


def test_password_literal_embedding_the_word_redacted() -> None:
    """The identifier-copy guard must spare only reference-shaped values.

    `hunter2password` embeds the word with no dot or underscore separator, so
    it cannot be a variable reference and must not ride the guard out."""
    conn = "Server=db,1433;Password=" + "hunter" + "2password;User ID=sa;"
    result = redact(f'+cs = "{conn}"\n')
    assert "hunter" + "2password" not in result
    assert REDACTED_PLACEHOLDER in result
    assert "User ID=sa" in result


def test_spaced_password_comparison_quoted_redacted() -> None:
    """`password == "literal"` is a secret comparison; it must redact like `=`."""
    result = redact('+if password == "hunter2pass":\n')
    assert "hunter2pass" not in result
    assert REDACTED_PLACEHOLDER in result


def test_spaced_password_comparison_unquoted_redacted() -> None:
    text = "+assert password == hunter2pass123\n"
    result = redact(text)
    assert "hunter2pass123" not in result
    assert REDACTED_PLACEHOLDER in result


def test_unquoted_password_with_parens_redacted() -> None:
    """A credential literal may contain parens; only a value ending in one
    (a call or subscript) stays reviewable."""
    conn = "Server=db,1433;Password=" + "Tr0ub" + "(4)dor;User ID=sa;"
    result = redact(f'+cs = "{conn}"\n')
    assert "Tr0ub" + "(4)dor" not in result
    assert REDACTED_PLACEHOLDER in result
    assert "User ID=sa" in result


def test_password_subscript_copy_not_redacted() -> None:
    """`payload["password"]` is a lookup, not a literal; the value ends in `]`,
    which is the subscript shape the trailing-character rule excludes."""
    text = '+password = payload["password"]\n'
    assert redact(text) == text


def test_gitlab_pat_redacted() -> None:
    """GitLab is a supported forge, so its bare PAT prefix must be scrubbed."""
    result = redact(f'+gl = "{_GITLAB_PAT}"\n')
    assert _GITLAB_PAT not in result
    assert REDACTED_PLACEHOLDER in result


def test_glpat_with_short_suffix_not_redacted() -> None:
    text = '+tag = "glpat-mini"\n'
    assert redact(text) == text


def test_glpat_suffix_length_boundary() -> None:
    """Pin the 20-character floor from both sides: 19 is prose, 20 is a PAT."""
    short = '+t = "glpat-' + "A" * 19 + '"\n'
    assert redact(short) == short
    result = redact('+t = "glpat-' + "A" * 20 + '"\n')
    assert "glpat-" + "A" * 20 not in result
    assert REDACTED_PLACEHOLDER in result


def test_bracketed_api_key_header_redacted() -> None:
    """Dict access quotes the key then closes the bracket (`key"] =`), which
    the single optional quote after the key name could not span."""
    result = redact(f'+headers["X-Api-Key"] = "{_HEADER_KEY}"\n')
    assert _HEADER_KEY not in result
    assert REDACTED_PLACEHOLDER in result
    assert "X-Api-Key" in result


def test_bracketed_password_key_redacted() -> None:
    result = redact('+headers["X-Password"] = "hunter2pass"\n')
    assert "hunter2pass" not in result
    assert "X-Password" in result


def test_bracketed_authorization_header_redacted() -> None:
    secret = "eyJ" + "hbGciOiJIUzI1Niexampletokenvalue0123456789"
    result = redact(f'+headers["Authorization"] = "Bearer {secret}"\n')
    assert secret not in result
    assert "Bearer" in result


def test_bracketed_token_key_with_compound_name_not_redacted() -> None:
    """Bracket support must not loosen the tail: `token_issuer` is not `token`."""
    text = '+config["token_issuer"] = "auth.example.com"\n'
    assert redact(text) == text


def test_private_key_base64_assignment_redacted() -> None:
    """Raw (non-PEM) base64 keys ride env assignments; the PEM block pattern
    cannot see them."""
    result = redact(f'+private_key = "{_RAW_PRIVATE_KEY}"\n')
    assert _RAW_PRIVATE_KEY not in result
    assert REDACTED_PLACEHOLDER in result
    assert "private_key" in result


def test_private_key_env_reference_not_redacted() -> None:
    text = '+private_key = os.environ["PRIVATE_KEY"]\n'
    assert redact(text) == text


def test_generic_pattern_unquoted_bare_word_values() -> None:
    """Pin the generic pattern's unquoted behaviour: the closing quote is
    optional, so a bare 16-plus-char identifier after a secret-ish key is
    redacted even though it is ordinary code, while a short value stays
    (the length floor is the only guard without quotes)."""
    assert redact("+secret = DATABASE_URL_DEFAULT\n") == "+secret = [REDACTED]\n"
    assert redact("+token = session_cache_key_v2\n") == "+token = [REDACTED]\n"
    assert redact("+client_secret = hunter2\n") == "+client_secret = hunter2\n"


def test_redaction_keeps_relative_import_evidence() -> None:
    statement = "const { total } = require('./cart.cjs');"
    text = redact(f"+{statement} // {_AWS_KEY}")
    assert statement in text
    assert _AWS_KEY not in text


@pytest.mark.parametrize("line_end", ["\n", "\r"])
def test_unterminated_key_with_added_lines_is_not_exponential(line_end: str) -> None:
    """A `+` can be a diff marker or a base64 character. Trying both on every line
    of a block with no END doubles the time per line."""
    import time

    pathological = "-----BEGIN RSA PRIVATE KEY-----" + f"{line_end}+A" * 22 + f"{line_end}!"
    start = time.perf_counter()
    assert redact(pathological) == pathological
    assert time.perf_counter() - start < 2.0


def test_armored_pgp_private_key_block_is_redacted() -> None:
    """PGP armour spells the marker ``PGP PRIVATE KEY BLOCK``."""
    body = "lQOYBG" + "A" * 40
    key = f"-----BEGIN PGP PRIVATE KEY BLOCK-----\n\n{body}\n-----END PGP PRIVATE KEY BLOCK-----"
    after = redact(key)
    assert body not in after
    assert "BEGIN PGP PRIVATE KEY" not in after
