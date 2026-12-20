"""Tests for retrieve.py — bounded read-only file fetching for deferred verdicts."""

from __future__ import annotations

from lgtmaybe.engine.compress import count_tokens
from lgtmaybe.engine.parse import coerce_needs, parse_needs
from lgtmaybe.engine.retrieve import (
    MAX_FETCH_FILES,
    MAX_HOPS,
    local_file_fetcher,
    resolve_needs,
)


def test_resolve_needs_fetches_and_redacts() -> None:
    fetched_paths: list[str] = []

    def fetch(path: str) -> str | None:
        fetched_paths.append(path)
        return "def helper():\n    return 1\n"

    out = resolve_needs(["other.py"], fetch, already=set(), budget_tokens=10_000, max_files=5)

    assert fetched_paths == ["other.py"]
    assert out == {"other.py": "def helper():\n    return 1\n"}


def test_resolve_needs_redacts_secret() -> None:
    secret = "AKIA" + "A" * 16

    def fetch(path: str) -> str | None:
        return f"key = '{secret}'\n"

    out = resolve_needs(["s.py"], fetch, already=set(), budget_tokens=10_000, max_files=5)

    assert secret not in out["s.py"]
    assert "[REDACTED]" in out["s.py"]


def test_resolve_needs_skips_already_seen() -> None:
    calls: list[str] = []

    def fetch(path: str) -> str | None:
        calls.append(path)
        return "x = 1\n"

    out = resolve_needs(
        ["a.py", "b.py"],
        fetch,
        already={"a.py"},
        budget_tokens=10_000,
        max_files=5,
    )

    assert calls == ["b.py"]  # a.py already grounded — never fetched
    assert set(out) == {"b.py"}


def test_resolve_needs_skips_none_and_empty() -> None:
    def fetch(path: str) -> str | None:
        if path == "missing.py":
            return None
        if path == "empty.py":
            return ""
        return "real = 1\n"

    out = resolve_needs(
        ["missing.py", "empty.py", "real.py"],
        fetch,
        already=set(),
        budget_tokens=10_000,
        max_files=5,
    )

    assert set(out) == {"real.py"}


def test_resolve_needs_honours_max_files_cap() -> None:
    def fetch(path: str) -> str | None:
        return "x = 1\n"

    out = resolve_needs(
        ["a.py", "b.py", "c.py"],
        fetch,
        already=set(),
        budget_tokens=10_000,
        max_files=2,
    )

    assert len(out) == 2


def test_resolve_needs_honours_token_budget() -> None:
    huge = "\n".join(f"line {i} of a big file" for i in range(50_000)) + "\n"

    def fetch(path: str) -> str | None:
        if path == "huge.py":
            return huge
        return "small = 1\n"

    # Budget too small for the huge file, but the small one fits.
    out = resolve_needs(
        ["huge.py", "small.py"],
        fetch,
        already=set(),
        budget_tokens=500,
        max_files=5,
    )

    assert "huge.py" not in out  # skipped — would blow the budget
    assert "small.py" in out
    assert count_tokens("".join(out.values())) <= 500


def test_resolve_needs_maps_symbol_to_defining_file() -> None:
    # The auditor named a SYMBOL, not a path. Without a resolver it dead-ends;
    # with one (ast-grep), the symbol is mapped to its file and that file fetched.
    def fetch(path: str) -> str | None:
        return "def already_applied(): ...\n" if path == "pkg/ledger.py" else None

    def resolve_symbol(symbol: str) -> list[str]:
        return ["pkg/ledger.py"] if symbol == "already_applied" else []

    out = resolve_needs(
        ["already_applied"],
        fetch,
        already=set(),
        budget_tokens=10_000,
        max_files=5,
        resolve_symbol=resolve_symbol,
    )

    assert set(out) == {"pkg/ledger.py"}


def test_resolve_needs_skips_symbol_when_no_resolver() -> None:
    # Back-compat: with no resolver a non-path symbol is simply skipped.
    def fetch(path: str) -> str | None:
        return None  # the bare symbol isn't a fetchable path

    out = resolve_needs(
        ["already_applied"],
        fetch,
        already=set(),
        budget_tokens=10_000,
        max_files=5,
    )

    assert out == {}


def test_resolve_needs_prefers_path_over_symbol_resolution() -> None:
    # A `need` that fetches as a real path is used directly — the resolver,
    # which would be wasted work, is never consulted for it.
    consulted: list[str] = []

    def fetch(path: str) -> str | None:
        return "x = 1\n"

    def resolve_symbol(symbol: str) -> list[str]:
        consulted.append(symbol)
        return []

    out = resolve_needs(
        ["models.py"],
        fetch,
        already=set(),
        budget_tokens=10_000,
        max_files=5,
        resolve_symbol=resolve_symbol,
    )

    assert set(out) == {"models.py"}
    assert consulted == []  # path fetched — never fell through to symbol resolution


def test_resolve_needs_symbol_resolution_respects_caps() -> None:
    def fetch(path: str) -> str | None:
        return None if path == "thing" else "x = 1\n"  # bare symbol isn't a path

    def resolve_symbol(symbol: str) -> list[str]:
        return ["a.py", "b.py", "c.py"]  # resolver offers three candidates

    out = resolve_needs(
        ["thing"],
        fetch,
        already=set(),
        budget_tokens=10_000,
        max_files=2,  # cap below the candidate count
        resolve_symbol=resolve_symbol,
    )

    assert len(out) == 2  # symbol-resolved files honour the same file cap


class TestParseNeeds:
    """A review lens defers by putting `needs` on the findings envelope. It shares
    the auditor's coercion (one lenient normaliser, two callers), so a sloppy
    value never raises — it just yields the paths worth fetching."""

    def test_parses_needs_from_a_findings_envelope(self) -> None:
        raw = '{"findings": [], "needs": ["pkg/ledger.py", "already_applied"]}'

        assert parse_needs(raw) == ["pkg/ledger.py", "already_applied"]

    def test_tolerates_a_bare_string(self) -> None:
        assert parse_needs('{"findings": [], "needs": "pkg/ledger.py"}') == ["pkg/ledger.py"]

    def test_absent_or_empty_needs_is_no_deferral(self) -> None:
        assert parse_needs('{"findings": []}') == []
        assert parse_needs('{"findings": [], "needs": []}') == []
        assert parse_needs("[]") == []
        assert parse_needs("not json at all") == []

    def test_survives_fences_and_prose(self) -> None:
        """Same lenient extraction the findings parser uses, so a gateway without
        JSON mode (fenced output, chatty prose) still defers correctly."""
        raw = 'Sure!\n```json\n{"findings": [], "needs": ["a.py"]}\n```\nHope that helps.'

        assert parse_needs(raw) == ["a.py"]

    def test_drops_blank_and_non_string_entries(self) -> None:
        raw = '{"findings": [], "needs": ["  a.py  ", "", 7, null]}'

        assert parse_needs(raw) == ["a.py"]

    def test_coercion_is_shared_with_the_reflection_auditor(self) -> None:
        assert coerce_needs(None) == []
        assert coerce_needs("x.py") == ["x.py"]
        assert coerce_needs(["  x.py  ", 3, ""]) == ["x.py"]
        assert coerce_needs({"x.py": 1}) == []


def test_module_bounds_are_small() -> None:
    assert MAX_HOPS == 2
    assert MAX_FETCH_FILES == 5


class TestConcurrentFetching:
    """The deferral fetch is on the critical path: reflection can't start until
    every lens returns, so its round-trips are pure serial tail. They're
    independent, so they overlap — but the budget/cap accounting stays strictly
    ordered, or the same needs list could resolve differently run to run.
    """

    @staticmethod
    def _ordering_fetcher(delay: float = 0.05):
        """Records start/end order; each fetch sleeps so serial runs interleave."""
        import threading

        lock = threading.Lock()
        events: list[str] = []

        def fetch(path: str) -> str | None:
            with lock:
                events.append(f"start-{path}")
            threading.Event().wait(delay)
            with lock:
                events.append(f"end-{path}")
            return f"# {path}\nx = 1\n"

        return fetch, events

    def test_independent_fetches_overlap(self) -> None:
        fetch, events = self._ordering_fetcher()
        resolve_needs(
            ["a.py", "b.py", "c.py"], fetch, already=set(), budget_tokens=10_000, max_files=5
        )
        # Serial would be start-a, end-a, start-b, ... — at least two starts must
        # land before the first end.
        first_end = next(i for i, e in enumerate(events) if e.startswith("end-"))
        assert len([e for e in events[:first_end] if e.startswith("start-")]) >= 2

    def test_budget_still_applied_in_needs_order(self) -> None:
        """Concurrency must not reorder budget accounting: the first-named file
        takes the budget, the second is skipped — the same either way."""
        big = "\n".join(f"line {i} of a reasonably large file" for i in range(400)) + "\n"

        def fetch(path: str) -> str | None:
            return big

        out = resolve_needs(
            ["first.py", "second.py"],
            fetch,
            already=set(),
            budget_tokens=count_tokens(big) + 10,
            max_files=5,
        )
        assert list(out) == ["first.py"]

    def test_cap_bounds_the_number_of_fetches(self) -> None:
        """Overlapping must not fetch every candidate when the cap is far lower —
        an unbounded prefetch would burn API calls on files it then discards."""
        calls: list[str] = []

        def fetch(path: str) -> str | None:
            calls.append(path)
            return "x = 1\n"

        out = resolve_needs(
            [f"f{i}.py" for i in range(40)],
            fetch,
            already=set(),
            budget_tokens=10_000,
            max_files=2,
        )
        assert len(out) == 2
        assert len(calls) <= 10, f"fetched {len(calls)} files for a cap of 2"


def test_symbol_candidates_are_also_bounded_by_the_cap() -> None:
    """The symbol branch must respect `max_files` too. `SymbolResolver` is an
    injected callable — ast-grep caps itself at 3 candidates, but that is the
    default's detail, not the contract — so prefetching every definition a
    resolver returns would burn fetches the cap can never accept."""
    calls: list[str] = []

    def fetch(path: str) -> str | None:
        calls.append(path)
        return "x = 1\n" if path.endswith(".py") else None

    def resolve_symbol(symbol: str) -> list[str]:
        return [f"def{i}.py" for i in range(30)]

    out = resolve_needs(
        ["a_symbol"],
        fetch,
        already=set(),
        budget_tokens=10_000,
        max_files=2,
        resolve_symbol=resolve_symbol,
    )

    assert len(out) == 2
    # 1 direct attempt on the symbol name + at most a cap-sized wave of candidates.
    assert len(calls) <= 5, f"fetched {len(calls)} candidates for a cap of 2"


def test_symbol_candidates_keep_trying_past_an_unfetchable_one() -> None:
    """Bounding the burst must not stop the search early: if the first candidate
    can't be fetched, later ones are still tried, as they were when each fetch
    blocked."""

    def fetch(path: str) -> str | None:
        return None if path in ("sym", "miss.py") else "x = 1\n"

    def resolve_symbol(symbol: str) -> list[str]:
        return ["miss.py", "real.py"]

    out = resolve_needs(
        ["sym"],
        fetch,
        already=set(),
        budget_tokens=10_000,
        max_files=1,
        resolve_symbol=resolve_symbol,
    )

    assert list(out) == ["real.py"]


class TestLocalFileFetcher:
    """The one containment-checked workspace reader both lenses read through."""

    def test_reads_a_file_under_the_root(self, tmp_path) -> None:
        (tmp_path / "ARCHITECTURE.md").write_text("the shape of it", encoding="utf-8")

        assert local_file_fetcher(tmp_path)("ARCHITECTURE.md") == "the shape of it"

    def test_a_path_escaping_the_root_reads_as_missing(self, tmp_path) -> None:
        """Config is trusted, so this is defence in depth — but a stray `../`
        must never reach outside the repository being reviewed."""
        outside = tmp_path.parent / "outside.md"
        outside.write_text("secret", encoding="utf-8")
        root = tmp_path / "repo"
        root.mkdir()

        assert local_file_fetcher(root)("../outside.md") is None

    def test_a_missing_file_reads_as_none_rather_than_raising(self, tmp_path) -> None:
        assert local_file_fetcher(tmp_path)("nope.md") is None

    def test_a_directory_reads_as_none_rather_than_raising(self, tmp_path) -> None:
        (tmp_path / "docs").mkdir()

        assert local_file_fetcher(tmp_path)("docs") is None

    def test_undecodable_bytes_are_replaced_rather_than_failing_the_review(self, tmp_path) -> None:
        (tmp_path / "weird.md").write_bytes(b"ok \xff\xfe end")

        text = local_file_fetcher(tmp_path)("weird.md")

        assert text is not None
        assert text.startswith("ok ")


class TestSymbolSlices:
    """A symbol need sends that symbol's definition, not its whole file.

    The path walk is unchanged (a path need is still the whole file); only the
    symbol branch slices. The slicer is injected, so most of these pin the
    accounting with a fake, and two run the real one end to end.
    """

    _SRC = (
        "import os\n"
        "\n"
        "LIMIT = 10\n"
        "\n"
        "\n"
        + "".join(
            f"def filler_{i}(x):\n    y = x * {i}\n    z = y + {i}\n    return z\n\n\n"
            for i in range(8)
        )
        + "def target(x):\n    return x + LIMIT\n\n\n"
        + "class Box:\n    capacity = 4\n\n"
        + "".join(f"    def m{i}(self):\n        return {i}\n\n" for i in range(6))
        + "    def size(self):\n        return self.capacity\n"
    )

    @staticmethod
    def _resolver(path: str = "pkg/mod.py"):  # type: ignore[no-untyped-def]
        return lambda symbol: [path]

    def _fetch(self, path: str) -> str | None:
        return self._SRC if path == "pkg/mod.py" else None

    def test_a_symbol_need_sends_its_definition_not_the_whole_file(self) -> None:
        out = resolve_needs(
            ["target"],
            self._fetch,
            already=set(),
            budget_tokens=10_000,
            max_files=5,
            resolve_symbol=self._resolver(),
        )

        text = out["pkg/mod.py"]
        assert "def target(x):" in text
        assert "import os" in text
        assert "LIMIT = 10" in text
        assert "def filler_0(x):" not in text
        assert count_tokens(text) < count_tokens(self._SRC)

    def test_a_path_need_still_sends_the_whole_file(self) -> None:
        def fetch(path: str) -> str | None:
            return self._SRC if path == "pkg/mod.py" else None

        out = resolve_needs(
            ["pkg/mod.py"],
            fetch,
            already=set(),
            budget_tokens=10_000,
            max_files=5,
            resolve_symbol=self._resolver(),
        )

        assert out == {"pkg/mod.py": self._SRC}

    def test_two_symbols_in_one_file_merge_into_one_entry(self) -> None:
        """Both definitions, one key (the real path), one file slot."""
        out = resolve_needs(
            ["target", "size"],
            self._fetch,
            already=set(),
            budget_tokens=10_000,
            max_files=1,
            resolve_symbol=self._resolver(),
        )

        assert list(out) == ["pkg/mod.py"]
        lines = out["pkg/mod.py"].splitlines()
        assert "def target(x):" in lines
        assert "    def size(self):" in lines
        assert "class Box:" in lines
        assert lines.count("import os") == 1

    def test_a_later_path_need_upgrades_a_slice_to_the_whole_file(self) -> None:
        out = resolve_needs(
            ["target", "pkg/mod.py"],
            self._fetch,
            already=set(),
            budget_tokens=10_000,
            max_files=5,
            resolve_symbol=self._resolver(),
        )

        assert out == {"pkg/mod.py": self._SRC}

    def test_the_slicer_only_ever_sees_redacted_text(self) -> None:
        """Redact the whole file, THEN slice: a span boundary must never be
        able to cut a secret into pieces the patterns no longer match."""
        secret = "AKIA" + "B" * 16
        seen: list[str] = []

        def slicer(text: str, path: str, names) -> str:  # type: ignore[no-untyped-def]
            seen.append(text)
            return text

        resolve_needs(
            ["target"],
            lambda path: f"KEY = '{secret}'\ndef target(): ...\n" if path == "a.py" else None,
            already=set(),
            budget_tokens=10_000,
            max_files=5,
            resolve_symbol=self._resolver("a.py"),
            slicer=slicer,
        )

        assert seen
        assert all(secret not in text for text in seen)

    def test_a_secret_straddling_a_span_boundary_is_still_redacted(self) -> None:
        """End to end with a scan whose span ends inside a PEM block: sliced
        raw, the half-block would no longer match the PEM pattern and leak."""
        import functools
        import json

        body = ["MIIEowIBAAKCAQEA" + "Q" * 48 for _ in range(6)]
        src_lines = [
            "import os",
            "",
            "def target():",
            '    key = """-----BEGIN RSA PRIVATE KEY-----',
            *body,
            '-----END RSA PRIVATE KEY-----"""',
            "    return key",
            "",
            *[f"filler_{i} = {i}" for i in range(80)],
        ]
        src = "\n".join(src_lines) + "\n"

        def match(rule: str, start: int, end: int, name: str | None = None) -> dict:  # type: ignore[type-arg]
            entry: dict = {  # type: ignore[type-arg]
                "ruleId": rule,
                "range": {"start": {"line": start}, "end": {"line": end}},
            }
            if name is not None:
                entry["metaVariables"] = {"single": {"NAME": {"text": name}}}
            return entry

        # 0-based: `def target` is line 2; the span ends after two body lines.
        scan = json.dumps(
            [
                match("lgtmaybe-outline-blocks", 2, 5),
                match("lgtmaybe-outline-names", 2, 5, "target"),
            ]
        )
        # Every filler line is module level, so make the module tail elided by
        # declaring it one big block the target is not inside.
        scan = json.dumps(
            [*json.loads(scan), match("lgtmaybe-outline-blocks", 13, len(src_lines) - 1)]
        )
        from lgtmaybe.engine.symbol_slice import symbol_context

        slicer = functools.partial(
            symbol_context, runner=lambda *_args: scan, find_binary=lambda: "ast-grep"
        )
        out = resolve_needs(
            ["target"],
            lambda path: src if path == "keys.py" else None,
            already=set(),
            budget_tokens=10_000,
            max_files=5,
            resolve_symbol=self._resolver("keys.py"),
            slicer=slicer,
        )

        text = out["keys.py"]
        assert "filler_70 = 70" not in text  # really a slice, not the whole file
        assert all(line not in text for line in body)
        assert "BEGIN RSA PRIVATE KEY" not in text

    def test_the_budget_is_charged_the_slice_not_the_file(self) -> None:
        """A file far over budget still fits as a slice, and what is left of
        the budget is what the slice did not use."""
        huge = "\n".join(f"line {i} of a big file" for i in range(5_000)) + "\n"

        def fetch(path: str) -> str | None:
            return {"big.py": huge, "small.py": "small = 1\n"}.get(path)

        out = resolve_needs(
            ["sym", "small.py"],
            fetch,
            already=set(),
            budget_tokens=200,
            max_files=5,
            resolve_symbol=lambda symbol: ["big.py"] if symbol == "sym" else [],
            slicer=lambda text, path, names: "def sym(): ...\n",
        )

        assert out == {"big.py": "def sym(): ...\n", "small.py": "small = 1\n"}

    def test_a_merge_that_would_blow_the_budget_keeps_the_first_slice(self) -> None:
        def slicer(text: str, path: str, names) -> str:  # type: ignore[no-untyped-def]
            return "x\n" if len(names) == 1 else "word " * 500

        out = resolve_needs(
            ["a", "b"],
            lambda path: "anything\n" if path == "f.py" else None,
            already=set(),
            budget_tokens=50,
            max_files=5,
            resolve_symbol=lambda symbol: ["f.py"],
            slicer=slicer,
        )

        assert out == {"f.py": "x\n"}

    def test_the_slicer_is_asked_for_every_symbol_in_the_file(self) -> None:
        calls: list[list[str]] = []

        def slicer(text: str, path: str, names) -> str:  # type: ignore[no-untyped-def]
            calls.append(list(names))
            return "+".join(names)

        out = resolve_needs(
            ["a", "b", "a"],
            lambda path: "anything\n" if path == "f.py" else None,
            already=set(),
            budget_tokens=10_000,
            max_files=5,
            resolve_symbol=lambda symbol: ["f.py"],
            slicer=slicer,
        )

        assert out == {"f.py": "a+b"}
        assert calls == [["a"], ["a", "b"]]  # a repeated symbol costs no rescan


def test_a_symbol_deferral_end_to_end_with_the_real_ast_grep(tmp_path) -> None:  # type: ignore[no-untyped-def]
    """The whole symbol path with nothing faked: the real ast-grep resolver
    finds the defining file in a corpus, the real workspace fetcher reads it,
    and the real slicer cuts it. The slice must carry what the definition
    needs and cost well under the whole-file fetch it replaces."""
    from lgtmaybe.engine.astgrep import build_symbol_resolver

    pkg = tmp_path / "billing"
    pkg.mkdir()
    helpers = "".join(
        f"\n\ndef helper_{i}(order):\n"
        f'    """Adjust the order by step {i}."""\n'
        f"    total = order.total * {i + 1}\n"
        f"    if total > LIMIT:\n"
        f"        total = LIMIT\n"
        f"    return round(total, 2)\n"
        for i in range(20)
    )
    source = (
        "from decimal import Decimal\n"
        "\n"
        "LIMIT = Decimal('1000')\n"
        "RATES = {'gold': Decimal('0.2'), 'silver': Decimal('0.1')}\n"
        + helpers
        + "\n\nclass Pricing:\n"
        "    tier = 'gold'\n"
        "\n"
        "    def apply_discount(self, amount):\n"
        "        return amount - amount * RATES[self.tier]\n"
    )
    (pkg / "pricing.py").write_text(source, encoding="utf-8")
    (pkg / "other.py").write_text("def unrelated():\n    return 1\n", encoding="utf-8")

    resolve = build_symbol_resolver(lambda: tmp_path)
    assert resolve is not None, "ast-grep is a core dependency"
    fetch = local_file_fetcher(tmp_path)

    out = resolve_needs(
        ["Pricing.apply_discount"],
        fetch,
        already=set(),
        budget_tokens=10_000,
        max_files=5,
        resolve_symbol=resolve,
    )

    assert list(out) == ["billing/pricing.py"]
    lines = out["billing/pricing.py"].splitlines()
    for kept in (
        "from decimal import Decimal",
        "LIMIT = Decimal('1000')",
        "RATES = {'gold': Decimal('0.2'), 'silver': Decimal('0.1')}",
        "class Pricing:",
        "    tier = 'gold'",
        "    def apply_discount(self, amount):",
        "        return amount - amount * RATES[self.tier]",
    ):
        assert kept in lines, kept
    assert "def helper_3(order):" not in lines
    sent, whole = count_tokens(out["billing/pricing.py"]), count_tokens(source)
    assert sent < whole * 0.4, (sent, whole)


class TestPartialCoverageAcrossCalls:
    """``sliced`` carries "shown only as a slice" from one call to the next, so
    ``already`` blocks only what was shown whole."""

    @staticmethod
    def _slicer(text: str, path: str, names) -> str:  # type: ignore[no-untyped-def]
        return "slice:" + "+".join(names)

    def test_a_new_symbol_from_a_sliced_file_is_not_blocked(self) -> None:
        coverage = {"f.py": ["a"]}

        out = resolve_needs(
            ["b"],
            lambda path: "text\n" if path == "f.py" else None,
            already={"f.py"},
            budget_tokens=10_000,
            max_files=5,
            resolve_symbol=lambda symbol: ["f.py"],
            slicer=self._slicer,
            sliced=coverage,
        )

        assert out == {"f.py": "slice:a+b"}  # re-sliced for both, never just b
        assert coverage == {"f.py": ["a", "b"]}

    def test_a_symbol_the_slice_already_holds_fetches_nothing(self) -> None:
        calls: list[str] = []

        def fetch(path: str) -> str | None:
            calls.append(path)
            return "text\n" if path.endswith(".py") else None

        out = resolve_needs(
            ["a"],
            fetch,
            already={"f.py"},
            budget_tokens=10_000,
            max_files=5,
            resolve_symbol=lambda symbol: ["f.py"],
            slicer=self._slicer,
            sliced={"f.py": ["a"]},
        )

        assert out == {}
        assert "f.py" not in calls

    def test_a_path_need_upgrades_a_sliced_file_and_clears_its_coverage(self) -> None:
        coverage = {"f.py": ["a"]}

        out = resolve_needs(
            ["f.py"],
            lambda path: "whole text\n" if path == "f.py" else None,
            already={"f.py"},
            budget_tokens=10_000,
            max_files=5,
            slicer=self._slicer,
            sliced=coverage,
        )

        assert out == {"f.py": "whole text\n"}
        assert coverage == {}

    def test_a_file_shown_whole_stays_blocked(self) -> None:
        out = resolve_needs(
            ["b", "g.py"],
            lambda path: "text\n" if path.endswith(".py") else None,
            already={"g.py"},
            budget_tokens=10_000,
            max_files=5,
            resolve_symbol=lambda symbol: ["g.py"],
            slicer=self._slicer,
            sliced={},
        )

        assert out == {}


def test_at_the_cap_an_earlier_hops_slice_needs_a_slot_like_any_new_file() -> None:
    """A path sliced on an earlier hop is not in this call's output, so
    re-slicing it would add an entry. At the file cap there is no slot for it,
    whether the walk stops early or not: the cap bounds what one call sends.
    Its coverage is left as it was, so a later call can still re-slice it."""
    coverage = {"f.py": ["a"]}

    out = resolve_needs(
        ["other.py", "b"],
        lambda path: "text\n" if path.endswith(".py") else None,
        already={"f.py"},
        budget_tokens=10_000,
        max_files=1,
        resolve_symbol=lambda symbol: ["f.py"] if symbol == "b" else [],
        slicer=lambda text, path, names: "slice:" + "+".join(names),
        sliced=coverage,
    )

    assert out == {"other.py": "text\n"}
    assert coverage == {"f.py": ["a"]}


class TestPathSymbolNeeds:
    """``path::name`` asks for one definition in a named file: the drill-down
    an outline offers. It goes through the slicer, needs no symbol resolver,
    and is recorded in the coverage map like any other slice."""

    @staticmethod
    def _slicer(text: str, path: str, names) -> str:  # type: ignore[no-untyped-def]
        return "slice:" + "+".join(names)

    def test_a_path_symbol_need_slices_that_file_for_that_name(self) -> None:
        calls: list[str] = []

        def fetch(path: str) -> str | None:
            calls.append(path)
            return "text\n" if path == "pkg/f.py" else None

        coverage: dict[str, list[str]] = {}
        out = resolve_needs(
            ["pkg/f.py::Box.size"],
            fetch,
            already=set(),
            budget_tokens=10_000,
            max_files=5,
            slicer=self._slicer,
            sliced=coverage,
        )

        assert calls == ["pkg/f.py"]
        assert out == {"pkg/f.py": "slice:Box.size"}
        assert coverage == {"pkg/f.py": ["Box.size"]}

    def test_a_path_symbol_need_on_a_file_shown_whole_fetches_nothing(self) -> None:
        calls: list[str] = []

        def fetch(path: str) -> str | None:
            calls.append(path)
            return "text\n"

        out = resolve_needs(
            ["pkg/f.py::target"],
            fetch,
            already={"pkg/f.py"},
            budget_tokens=10_000,
            max_files=5,
            slicer=self._slicer,
        )

        assert out == {}
        assert calls == []

    def test_a_rust_path_is_not_mistaken_for_a_file(self) -> None:
        """``std::io::Read`` is a symbol path, not ``file::name``: it keeps
        going to the symbol resolver."""
        asked: list[str] = []

        def resolve(symbol: str) -> list[str]:
            asked.append(symbol)
            return []

        resolve_needs(
            ["std::io::Read"],
            lambda path: None,
            already=set(),
            budget_tokens=10_000,
            max_files=5,
            resolve_symbol=resolve,
        )

        assert asked == ["std::io::Read"]


class TestOutlines:
    """With an ``outliner`` (reflection's first fetch hop), a path need sends
    the file's outline, and the coverage map records that only an outline was
    shown, so a later ``path::name`` still slices it and a later bare path
    upgrades it to the whole file."""

    @staticmethod
    def _outliner(text: str, path: str, names) -> str:  # type: ignore[no-untyped-def]
        return "outline" + "".join(f"+{name}" for name in names)

    @staticmethod
    def _slicer(text: str, path: str, names) -> str:  # type: ignore[no-untyped-def]
        return "slice:" + "+".join(names)

    @staticmethod
    def _fetch(path: str) -> str | None:
        return "whole text\n" if path == "f.py" else None

    def test_a_path_need_sends_the_outline_and_records_it(self) -> None:
        from lgtmaybe.engine.retrieve import OUTLINED

        coverage: dict[str, list[str]] = {}
        out = resolve_needs(
            ["f.py"],
            self._fetch,
            already=set(),
            budget_tokens=10_000,
            max_files=5,
            outliner=self._outliner,
            sliced=coverage,
        )

        assert out == {"f.py": "outline"}
        assert coverage == {"f.py": [OUTLINED]}

    def test_an_outline_that_does_not_pay_is_the_whole_file(self) -> None:
        coverage: dict[str, list[str]] = {}
        out = resolve_needs(
            ["f.py"],
            self._fetch,
            already=set(),
            budget_tokens=10_000,
            max_files=5,
            outliner=lambda text, path, names: text,
            sliced=coverage,
        )

        assert out == {"f.py": "whole text\n"}
        assert coverage == {}  # shown whole: nothing partial to record

    def test_the_outliner_only_ever_sees_redacted_text(self) -> None:
        secret = "AKIA" + "A" * 16
        seen: list[str] = []

        def outliner(text: str, path: str, names) -> str:  # type: ignore[no-untyped-def]
            seen.append(text)
            return "outline"

        resolve_needs(
            ["f.py"],
            lambda path: f"key = '{secret}'\n",
            already=set(),
            budget_tokens=10_000,
            max_files=5,
            outliner=outliner,
        )

        assert seen and all(secret not in text for text in seen)

    def test_a_later_path_symbol_need_slices_an_outlined_file(self) -> None:
        """The next hop has no outliner (no round after it to drill down in),
        so the body comes through the symbol slicer."""
        from lgtmaybe.engine.retrieve import OUTLINED

        coverage = {"f.py": [OUTLINED]}
        out = resolve_needs(
            ["f.py::target"],
            self._fetch,
            already=set(),
            budget_tokens=10_000,
            max_files=5,
            slicer=self._slicer,
            sliced=coverage,
        )

        assert out == {"f.py": "slice:target"}
        assert coverage == {"f.py": [OUTLINED, "target"]}

    def test_a_later_path_need_upgrades_an_outline_to_the_whole_file(self) -> None:
        """Asking for a file already shown as an outline insists on all of it."""
        from lgtmaybe.engine.retrieve import OUTLINED

        for outliner in (self._outliner, None):
            coverage = {"f.py": [OUTLINED]}
            out = resolve_needs(
                ["f.py"],
                self._fetch,
                already=set(),
                budget_tokens=10_000,
                max_files=5,
                outliner=outliner,
                sliced=coverage,
            )

            assert out == {"f.py": "whole text\n"}
            assert coverage == {}

    def test_a_path_and_a_body_in_one_hop_give_one_outline_with_that_body(self) -> None:
        from lgtmaybe.engine.retrieve import OUTLINED

        for needs in (["f.py", "f.py::target"], ["f.py::target", "f.py"]):
            coverage: dict[str, list[str]] = {}
            out = resolve_needs(
                needs,
                self._fetch,
                already=set(),
                budget_tokens=10_000,
                max_files=5,
                outliner=self._outliner,
                slicer=self._slicer,
                sliced=coverage,
            )

            assert out == {"f.py": "outline+target"}, needs
            assert sorted(coverage["f.py"]) == sorted([OUTLINED, "target"])

    def test_a_repeated_path_need_in_one_hop_is_not_an_insistence(self) -> None:
        out = resolve_needs(
            ["f.py", "f.py"],
            self._fetch,
            already=set(),
            budget_tokens=10_000,
            max_files=5,
            outliner=self._outliner,
        )

        assert out == {"f.py": "outline"}

    def test_a_path_need_on_a_sliced_file_outlines_it_with_its_bodies(self) -> None:
        from lgtmaybe.engine.retrieve import OUTLINED

        coverage = {"f.py": ["a"]}
        out = resolve_needs(
            ["f.py"],
            self._fetch,
            already={"f.py"},
            budget_tokens=10_000,
            max_files=5,
            outliner=self._outliner,
            sliced=coverage,
        )

        assert out == {"f.py": "outline+a"}
        assert coverage == {"f.py": [OUTLINED, "a"]}


class TestOversizeViews:
    """``oversize`` (mid-review retrieval): what a file too big for the budget
    can still send. A file that fits is sent whole exactly as before."""

    def test_a_file_that_fits_is_sent_whole_and_the_views_are_never_built(self) -> None:
        def views(text: str, path: str) -> list[str]:
            raise AssertionError("never asked for a file that fits")

        out = resolve_needs(
            ["f.py"],
            lambda path: "whole text\n",
            already=set(),
            budget_tokens=10_000,
            max_files=5,
            oversize=views,
        )

        assert out == {"f.py": "whole text\n"}

    def test_an_oversized_file_sends_the_first_view_that_fits(self) -> None:
        big = "word " * 400
        rich = "rich " * 150
        bare = "bare " * 20

        out = resolve_needs(
            ["f.py"],
            lambda path: big,
            already=set(),
            budget_tokens=100,
            max_files=5,
            oversize=lambda text, path: [rich, bare],
        )

        assert out == {"f.py": bare}

    def test_nothing_fits_sends_nothing(self) -> None:
        out = resolve_needs(
            ["f.py"],
            lambda path: "word " * 400,
            already=set(),
            budget_tokens=100,
            max_files=5,
            oversize=lambda text, path: ["rich " * 150],
        )

        assert out == {}


def test_an_outline_from_an_earlier_hop_is_drilled_into_with_a_slice() -> None:
    """An outline shown on an earlier hop, then ``path::name``: the slicer
    answers, even when this hop has an outliner (a deferral chain with more
    hops than today's two). Only an outline asked for in this same call keeps
    the named body inside a fresh outline."""
    from lgtmaybe.engine.retrieve import OUTLINED

    coverage = {"f.py": [OUTLINED]}
    out = resolve_needs(
        ["f.py::target"],
        lambda path: "whole text\n" if path == "f.py" else None,
        already=set(),
        budget_tokens=10_000,
        max_files=5,
        outliner=lambda text, path, names: "outline+" + "+".join(names),
        slicer=lambda text, path, names: "slice:" + "+".join(names),
        sliced=coverage,
    )

    assert out == {"f.py": "slice:target"}
    assert coverage == {"f.py": [OUTLINED, "target"]}


def test_only_a_file_shaped_left_side_makes_a_drill_down() -> None:
    from lgtmaybe.engine.retrieve import split_symbol_need

    for symbol in ("std::io::Read", "Foo::bar", "crate::db::query", "Foo.Bar::baz"):
        assert split_symbol_need(symbol) is None, symbol
    assert split_symbol_need("pkg/f.py::Box.size") == ("pkg/f.py", "Box.size")
    assert split_symbol_need("f.py::target") == ("f.py", "target")
    assert split_symbol_need("src/lib.rs::query") == ("src/lib.rs", "query")
    assert split_symbol_need("f.py::") is None
    assert split_symbol_need("f.py::not a name") is None


def test_two_bodies_from_an_earlier_hops_outline_are_one_slice() -> None:
    from lgtmaybe.engine.retrieve import OUTLINED

    out = resolve_needs(
        ["f.py::a", "f.py::b"],
        lambda path: "whole text\n" if path == "f.py" else None,
        already=set(),
        budget_tokens=10_000,
        max_files=5,
        outliner=lambda text, path, names: "outline+" + "+".join(names),
        slicer=lambda text, path, names: "slice:" + "+".join(names),
        sliced={"f.py": [OUTLINED]},
    )

    assert out == {"f.py": "slice:a+b"}


def test_nested_method_need_fetches_only_the_real_path() -> None:
    calls: list[str] = []
    source = "class Ledger:\n    class Entry:\n        def post(self):\n            return 42\n"
    source += "".join(f"\ndef unrelated_{i}():\n    return {i}\n" for i in range(80))

    def fetch(path: str) -> str | None:
        calls.append(path)
        return source if path == "pkg/payments.py" else None

    # Only the real slice fits. Fetching the entire file cannot mask a bad symbol.
    result = resolve_needs(
        ["pkg/payments.py::Ledger::Entry::post", "pkg/payments.py::Ledger.Entry::post"],
        fetch,
        already=set(),
        budget_tokens=100,
        max_files=1,
    )
    assert calls == ["pkg/payments.py"]
    assert "return 42" in result["pkg/payments.py"]
    assert "unrelated_" not in result["pkg/payments.py"]
