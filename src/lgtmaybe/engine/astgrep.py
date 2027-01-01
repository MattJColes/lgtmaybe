"""ast-grep symbol resolution for cross-file reflection deferrals.

When the reflection auditor (``engine/reflect.py``) would drop a finding ONLY
because it cannot see a SYMBOL the finding depends on — a function, class, type,
or const defined in a file the diff doesn't include — it defers by naming that
symbol. The existing fetcher (``engine/retrieve.py``) can only resolve a *path*;
a bare symbol name resolves to nothing. This module closes that gap: it
structurally locates the file(s) that DEFINE the symbol so the existing
read-only fetcher can pull the right file and the auditor can re-judge with the
real definition in front of it.

ast-grep only *parses* the corpus — it never executes it — so running it over the
local worktree (the CLI's own checkout) or a checkout of the trusted BASE branch
(the GitHub path) stays inside the fork-safety model: the corpus is never PR head
code, and parsing is not execution. Resolution is best-effort end to end: a
missing binary, an absent corpus root, a non-identifier symbol, an unsupported
language, or any ast-grep failure yields ``[]`` and the caller falls back to its
existing path-only behaviour.
"""

from __future__ import annotations

import functools
import json
import re
import shutil
import subprocess
import tempfile
from collections.abc import Callable, Iterator, Sequence
from pathlib import Path
from typing import Any, NamedTuple

from lgtmaybe.core.logging import get_logger

from .static_analysis import scrubbed_env

_log = get_logger(__name__)

# A symbol name -> candidate repo-relative file paths that define it.
SymbolResolver = Callable[[str], list[str]]
# Lazily yields the corpus root to search (the worktree, or a base checkout), or
# None when none is available. Called once; the result is cached by the resolver,
# so a costly provision (e.g. cloning the base branch) happens at most once per
# review and only when a symbol deferral actually occurs.
RootProvider = Callable[[], "Path | None"]
# Abstracts the ast-grep subprocess: (binary, rule_yaml, root) -> stdout. Injected
# so tests don't shell out. Returns "" on any failure.
AstGrepRunner = Callable[[str, str, Path], str]

# A structural scan of one repo is sub-second (validated at ~20ms over this repo);
# the timeout only caps a pathological run, never a normal one — so it is set well
# above what a large monorepo needs rather than near the measured cost.
_SCAN_TIMEOUT = 60
_MAX_CANDIDATES = 3

# How many names from a class header to look up: `ABC` or `Generic` may precede the base.
_MAX_BASES = 5
# Only resolve identifier-shaped names. This both filters out path-shaped `needs`
# (handled by the path fetcher) and keeps the symbol safe to drop into the rule's
# ``regex: ^<name>$`` — an identifier carries no regex or YAML metacharacters.
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class _LangSpec(NamedTuple):
    """One ast-grep language: the files it owns and its definition node kinds.

    ``block`` kinds OPEN a body worth padding a hunk back to (functions, methods,
    classes) — ``engine/boundaries.py`` scans those alone, since a
    ``variable_declarator`` boundary would be noise. Symbol resolution scans
    :attr:`kinds`, the block kinds plus the rest. One table, one blockness flag —
    so adding a language can no longer land in half of it.
    """

    exts: tuple[str, ...]
    block: tuple[str, ...]
    other: tuple[str, ...] = ()
    #: The node kinds a USE of a name parses to (a call, an attribute access),
    #: which the related-test reference search matches. Every language has a
    #: plain ``identifier``; the ones that parse ``obj.name`` to a distinct kind
    #: list it too.
    refs: tuple[str, ...] = ("identifier",)
    #: The node kinds that sit BEFORE a definition and belong to it (a Python
    #: or TypeScript decorator, a Rust attribute), so a symbol slice can carry
    #: them. Empty where they already sit inside the definition's own range
    #: (Java annotations) or the language has none.
    decorators: tuple[str, ...] = ()
    #: Comment kinds that may sit between a decorator and its definition.
    comments: tuple[str, ...] = ("comment",)
    #: The node kinds that hold a set's members (an enum body, a constant group,
    #: a literal mapping), for feature-completeness member detection. Empty where
    #: the language has no member rule.
    containers: tuple[str, ...] = ()
    #: The body of the ast-grep rule matching ONE member of a container, with
    #: its name captured as ``$NAME``. Each branch pins the member's direct
    #: parent, so a nested value is never mistaken for a member.
    members: str = ""
    #: Extra YAML alternatives for a NAMED definition whose name is not the
    #: ``name`` field (a Python module- or class-level constant lives on
    #: ``left``), with ``{match}`` standing for the name predicate. OR-ed with
    #: the ``name``-field kinds by the symbol-resolution rule only: the
    #: definition-name scan (outlines, related tests) deliberately ignores
    #: module-level constants.
    named_extra: str = ""

    @property
    def kinds(self) -> tuple[str, ...]:
        return self.block + self.other

    @property
    def functions(self) -> tuple[str, ...]:
        """The block kinds whose body is code to run, not members to list.

        A file outline cuts these bodies and keeps a container's (a class, an
        ``impl``, a module), whose own lines are the fields and signatures an
        outline exists to show.
        """
        return tuple(kind for kind in self.block if kind not in _CONTAINER_KINDS)


# Block kinds that hold members rather than statements: never cut by a file
# outline (see ``_LangSpec.functions``).
_CONTAINER_KINDS = frozenset(
    {"class_definition", "class_declaration", "impl_item", "trait_item", "class", "module"}
)

# Feature-completeness member rules (see ``_LangSpec.members``), verified against
# ast-grep 0.51 with a test per language. A Python member is a class-level
# assignment (an ``Enum`` value, a constant, an annotated field) or a dict
# literal's string key; a TypeScript one an enum member or an object literal's
# key (JavaScript has no enums, so only the object branch).
_PY_MEMBERS = """\
any:
  - kind: assignment
    has: {field: left, kind: identifier, pattern: $NAME}
    inside: {kind: expression_statement, inside: {kind: block, inside: {kind: class_definition}}}
  - kind: pair
    has: {field: key, kind: string, pattern: $NAME}
    inside: {kind: dictionary}
"""
_OBJECT_KEY = """\
  - kind: pair
    has: {field: key, any: [{kind: property_identifier}, {kind: string}], pattern: $NAME}
    inside: {kind: object}
"""
_JS_MEMBERS = "any:\n" + _OBJECT_KEY
_TS_MEMBERS = (
    "any:\n"
    "  - {kind: property_identifier, pattern: $NAME, inside: {kind: enum_body}}\n"
    "  - kind: enum_assignment\n"
    "    has: {field: name, pattern: $NAME}\n"
    "    inside: {kind: enum_body}\n" + _OBJECT_KEY
)

# ast-grep language name -> its file extensions and the tree-sitter definition
# node kinds whose ``name`` field we match. Validated against ast-grep 0.44. C/C++
# are intentionally omitted: their function names nest inside declarators that
# ``has: {field: name}`` can't bind, and a broken matcher is worse than none.
# ``.jsx`` maps to ``javascript`` and ``.tsx`` to ``tsx`` by ast-grep's own
# extension table — we just supply the matching language name so its file
# selection lines up.
# A Python module-level or class-level constant (`MAX = 5`, `LIMIT: int = 3`);
# the name is the assignment's `left`, never a local inside a function.
_PY_CONST_ALT = """\
    - kind: assignment
      has: {field: left, kind: identifier, {match}}
      inside:
        kind: expression_statement
        inside:
          any:
            - {kind: module}
            - kind: block
              inside: {kind: class_definition}
"""

_LANGS: dict[str, _LangSpec] = {
    "python": _LangSpec(
        (".py",),
        ("function_definition", "class_definition"),
        decorators=("decorator",),
        containers=("class_definition", "dictionary"),
        members=_PY_MEMBERS,
        named_extra=_PY_CONST_ALT,
    ),
    "javascript": _LangSpec(
        (".js", ".jsx", ".mjs", ".cjs"),
        ("function_declaration", "method_definition", "class_declaration"),
        ("variable_declarator",),
        ("identifier", "property_identifier"),
        ("decorator",),
        containers=("object",),
        members=_JS_MEMBERS,
    ),
    "typescript": _LangSpec(
        (".ts", ".mts", ".cts"),
        ("function_declaration", "method_definition", "class_declaration"),
        (
            "variable_declarator",
            "interface_declaration",
            "type_alias_declaration",
            "enum_declaration",
        ),
        ("identifier", "property_identifier"),
        ("decorator",),
        containers=("enum_body", "object"),
        members=_TS_MEMBERS,
    ),
    "tsx": _LangSpec(
        (".tsx",),
        ("function_declaration", "method_definition", "class_declaration"),
        (
            "variable_declarator",
            "interface_declaration",
            "type_alias_declaration",
            "enum_declaration",
        ),
        ("identifier", "property_identifier"),
        ("decorator",),
        containers=("enum_body", "object"),
        members=_TS_MEMBERS,
    ),
    "go": _LangSpec(
        (".go",),
        ("function_declaration", "method_declaration"),
        ("type_spec", "const_spec"),
        ("identifier", "field_identifier"),
        containers=("const_declaration",),
        members=(
            "kind: const_spec\n"
            "has: {field: name, pattern: $NAME}\n"
            "inside: {kind: const_declaration}\n"
        ),
    ),
    "java": _LangSpec(
        (".java",),
        ("method_declaration", "class_declaration"),
        ("interface_declaration", "enum_declaration", "record_declaration"),
        containers=("enum_body",),
        members=(
            "kind: enum_constant\nhas: {field: name, pattern: $NAME}\ninside: {kind: enum_body}\n"
        ),
    ),
    "rust": _LangSpec(
        (".rs",),
        ("function_item", "impl_item", "trait_item"),
        (
            "struct_item",
            "enum_item",
            "const_item",
            "static_item",
            "type_item",
            "mod_item",
            "macro_definition",
        ),
        ("identifier", "field_identifier"),
        ("attribute_item",),
        ("line_comment", "block_comment"),
        containers=("enum_variant_list",),
        members=(
            "kind: enum_variant\n"
            "has: {field: name, pattern: $NAME}\n"
            "inside: {kind: enum_variant_list}\n"
        ),
    ),
    "ruby": _LangSpec(
        (".rb",),
        ("method", "singleton_method", "class", "module"),
        containers=("hash",),
        members=(
            "kind: pair\n"
            "has:\n"
            "  field: key\n"
            "  any: [{kind: hash_key_symbol}, {kind: simple_symbol}, {kind: string}]\n"
            "  pattern: $NAME\n"
            "inside: {kind: hash}\n"
        ),
    ),
}

# Extension -> (language, block kinds), the lookup boundary detection needs.
_BY_EXT: dict[str, tuple[str, tuple[str, ...]]] = {
    ext: (language, spec.block) for language, spec in _LANGS.items() for ext in spec.exts
}


def block_kinds_for_path(path: str) -> tuple[str, tuple[str, ...]] | None:
    """``(ast-grep language, body-opening kinds)`` for *path*, or None if unsupported."""
    return _BY_EXT.get(Path(path).suffix.lower())


def outline_rule(path: str) -> str | None:
    """One multi-rule scan of *path*'s language for a definition outline, or None.

    Up to four rules in one ``ast-grep`` run, told apart by ``ruleId``:
    ``lgtmaybe-outline-blocks`` (every body-opening definition),
    ``lgtmaybe-outline-names`` (every definition symbol resolution matches,
    with its own name as ``$NAME``), ``lgtmaybe-outline-bodies`` (each
    function's ``body`` field as ``$BODY``, which a file outline cuts) and, where
    the language has them, ``lgtmaybe-outline-decorators``. One subprocess
    rather than four, since a slice or outline needs all of them. None for an
    unsupported extension.

    A decorator is matched only when the AST says which definition owns it: its
    run of following siblings, past further decorators and comments, must end
    at a definition, captured as ``$OWNER``. A decorator owned by something else
    (a TypeScript field's ``@Input()``) never matches, so it can never be
    attached to the definition that happens to start on the next line.
    """
    by_ext = _BY_EXT.get(Path(path).suffix.lower())
    if by_ext is None:
        return None
    language = by_ext[0]
    spec = _LANGS[language]
    blocks = ", ".join(f"{{kind: {k}}}" for k in spec.block)
    rules = [
        f"id: lgtmaybe-outline-blocks\nlanguage: {language}\nrule: {{any: [{blocks}]}}\n",
        definition_names_rule(language, spec.kinds).replace(
            "id: lgtmaybe-def-names", "id: lgtmaybe-outline-names", 1
        ),
    ]
    if spec.functions:
        functions = ", ".join(f"{{kind: {k}}}" for k in spec.functions)
        rules.append(
            f"id: lgtmaybe-outline-bodies\nlanguage: {language}\n"
            f"rule:\n  all: [{{any: [{functions}]}}, {{has: {{field: body, pattern: $BODY}}}}]\n"
        )
    if spec.decorators:
        decorators = ", ".join(f"{{kind: {k}}}" for k in spec.decorators)
        skip = ", ".join(f"{{kind: {k}}}" for k in (*spec.decorators, *spec.comments))
        kinds = ", ".join(f"{{kind: {k}}}" for k in spec.kinds)
        rules.append(
            f"id: lgtmaybe-outline-decorators\nlanguage: {language}\n"
            "rule:\n"
            f"  any: [{decorators}]\n"
            "  precedes:\n"
            f"    stopBy: {{not: {{any: [{skip}]}}}}\n"
            f"    all: [{{any: [{kinds}]}}, {{pattern: $OWNER}}]\n"
        )
    return "---\n".join(rules)


def is_identifier(name: str) -> bool:
    """Whether *name* is a bare identifier, safe inside a rule's ``^...$`` regex."""
    return bool(_IDENT.match(name))


def symbol_name(raw: str) -> str | None:
    """The definition name to search for, or None if *raw* isn't a bare symbol.

    Rejects path-shaped (`a/b.py`) and filename-shaped (`models.py`) inputs — those
    are the path fetcher's job — and accepts a dotted reference (`mod.func`,
    `self.method`) by taking its final segment, the name ast-grep can match.
    """
    s = raw.strip()
    if not s or "/" in s or "\\" in s or Path(s).suffix.lower() in _BY_EXT:
        return None
    name = s.rsplit(".", 1)[-1]
    return name if _IDENT.match(name) else None


def _class_name(raw: str) -> str | None:
    """The class in a ``Class.method`` reference, or None when *raw* names none.

    By the capitalised-name convention, so ``self.run`` and ``module.run`` have none.
    """
    owner = raw.strip().rpartition(".")[0].rpartition(".")[2]
    return owner if _IDENT.fullmatch(owner) and owner.lstrip("_")[:1].isupper() else None


def _base_names(root: Path, paths: Sequence[str], owner: str) -> list[str]:
    """The capitalised names in the headers of the *owner* classes in *paths*."""
    # A header ends at its brace or, in Python, at the colon after its bases.
    header = re.compile(rf"\bclass\s+{re.escape(owner)}\b(?!:)([^{{]*?)(?:\{{|\):)")
    names: list[str] = []
    for path in paths[:_MAX_CANDIDATES]:
        try:
            text = (root / path).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for match in header.finditer(text):
            names += re.findall(r"\b_*[A-Z]\w*", match[1])
    return [name for name in dict.fromkeys(names) if name != owner][:_MAX_BASES]


def _find_binary() -> str | None:
    """Locate the ast-grep executable (shipped by the ``ast-grep-cli`` core dep)."""
    return shutil.which("ast-grep")


def rule_yaml(language: str, kinds: Sequence[str], symbol: str | None = None) -> str:
    """An inline ast-grep rule matching any of *kinds* in *language*.

    With *symbol*, the match is narrowed to a definition whose ``name`` field
    equals it (searched through nested declarators via ``stopBy: end``) — symbol
    resolution's rule. *symbol* is identifier-validated by the caller, so it is
    safe inside the ``^...$`` regex with no escaping. Without it, the bare
    ``any:`` rule boundary detection uses.
    """
    kinds_flow = ", ".join(f"{{kind: {k}}}" for k in kinds)
    if symbol is None:
        return f"id: lgtmaybe-boundaries\nlanguage: {language}\nrule: {{any: [{kinds_flow}]}}\n"
    spec = _LANGS.get(language)
    named = (
        "  any:\n"
        "    - all:\n"
        f"        - any: [{kinds_flow}]\n"
        f"        - has: {{field: name, regex: ^{symbol}$, stopBy: end}}\n"
        if spec is not None and spec.named_extra
        else "  all:\n"
        f"    - any: [{kinds_flow}]\n"
        f"    - has: {{field: name, regex: ^{symbol}$, stopBy: end}}\n"
    )
    extra = (
        spec.named_extra.replace("{match}", f"regex: ^{symbol}$")
        if spec is not None and spec.named_extra
        else ""
    )
    return f"id: lgtmaybe-find-def\nlanguage: {language}\nrule:\n{named}{extra}"


def definition_names_rule(language: str, kinds: Sequence[str]) -> str:
    """A rule matching any of *kinds* and capturing its own ``name`` as ``$NAME``.

    The direct ``name`` field only (no ``stopBy``), so a class captures its own
    name rather than a nested method's. The capture is the one ``pattern``: a
    bare metavariable, which is how ast-grep binds a node's text for the JSON.
    """
    kinds_flow = ", ".join(f"{{kind: {k}}}" for k in kinds)
    return (
        "id: lgtmaybe-def-names\n"
        f"language: {language}\n"
        "rule:\n"
        f"  any: [{kinds_flow}]\n"
        "  has: {field: name, pattern: $NAME}\n"
    )


def member_rule(path: str) -> str | None:
    """Two rules for *path*'s language: every set member, and every container.

    ``lgtmaybe-members`` matches one member with its name as ``$NAME``;
    ``lgtmaybe-containers`` matches each container kind, so a member is grouped
    with the innermost container whose range holds it. None for a language with
    no member rule (or an unsupported extension).
    """
    by_ext = _BY_EXT.get(Path(path).suffix.lower())
    if by_ext is None:
        return None
    language = by_ext[0]
    spec = _LANGS[language]
    if not spec.containers or not spec.members:
        return None
    boxes = ", ".join(f"{{kind: {k}}}" for k in spec.containers)
    body = "".join(f"  {line}\n" for line in spec.members.splitlines())
    return (
        f"id: lgtmaybe-members\nlanguage: {language}\nrule:\n{body}"
        "---\n"
        f"id: lgtmaybe-containers\nlanguage: {language}\nrule: {{any: [{boxes}]}}\n"
    )


def reference_rule(language: str, names: Sequence[str]) -> str:
    """A rule matching every use of any of *names* in *language*.

    One rule for every name, so a review pays one scan per language rather than
    one per symbol. The names are identifier-validated by the caller, so the
    alternation needs no escaping.
    """
    kinds_flow = ", ".join(f"{{kind: {k}}}" for k in _LANGS[language].refs)
    return (
        "id: lgtmaybe-find-refs\n"
        f"language: {language}\n"
        "rule:\n"
        f"  any: [{kinds_flow}]\n"
        f"  regex: ^({'|'.join(names)})$\n"
    )


def _present_languages(root: Path) -> tuple[str, ...]:
    """The languages actually present under *root*, by file extension.

    Scanning a pure-Python tree for a Ruby ``singleton_method`` is guaranteed-zero
    work; one filesystem walk (cached with the corpus root) replaces up to eight
    repo-wide ``ast-grep scan`` subprocesses per unresolved symbol.
    """
    try:
        exts = {path.suffix.lower() for path in root.rglob("*")}
    except OSError:  # unreadable corpus — best-effort, scan nothing
        return ()
    return tuple(name for name, spec in _LANGS.items() if not exts.isdisjoint(spec.exts))


def _default_runner(binary: str, rule_yaml: str, target: Path) -> str:
    """Run ``ast-grep scan`` with an inline rule, returning stdout (or "").

    Exit codes are ignored on purpose: a no-match scan exits 0 with ``[]`` and a
    rule with a kind invalid for the language exits non-zero — either way the JSON
    on stdout (or its absence) is what we parse, so a failure degrades to "no
    candidates" rather than raising.
    """
    try:
        # The scan runs over untrusted text (boundaries feeds it PR-head files),
        # so it gets static analysis' scrubbed env, with an empty HOME apart
        # from the scanned files.
        with tempfile.TemporaryDirectory(
            prefix="lgtmaybe-home-", ignore_cleanup_errors=True
        ) as home:
            proc = subprocess.run(
                [binary, "scan", "--inline-rules", rule_yaml, "--json=compact", str(target)],
                env=scrubbed_env(Path(home)),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=_SCAN_TIMEOUT,
                check=False,
            )
    except (OSError, subprocess.SubprocessError):
        return ""
    return proc.stdout or ""


def iter_matches(stdout: str) -> Iterator[dict[str, Any]]:
    """The dict entries of ast-grep's compact JSON match array.

    Tolerates empty or malformed output (yields nothing) — shared guard
    scaffolding for every ast-grep output parser.
    """
    try:
        data = json.loads(stdout or "[]")
    except json.JSONDecodeError:
        return
    if not isinstance(data, list):
        return
    for match in data:
        if isinstance(match, dict):
            yield match


def _parse_paths(stdout: str, root: Path) -> list[str]:
    """Repo-relative file paths from ast-grep's compact JSON match array.

    A path that doesn't sit under *root* (shouldn't happen — we scan *root*) is
    skipped rather than leaked as an absolute path.
    """
    out: list[str] = []
    for match in iter_matches(stdout):
        file = match.get("file")
        if not isinstance(file, str) or not file:
            continue
        try:
            rel = Path(file).resolve().relative_to(root)
        except ValueError:
            continue
        out.append(rel.as_posix())
    return out


def build_symbol_resolver(
    get_root: RootProvider,
    *,
    runner: AstGrepRunner | None = None,
    find_binary: Callable[[], str | None] = _find_binary,
) -> SymbolResolver | None:
    """A resolver mapping a symbol name to the file(s) defining it — or None.

    Returns None when ast-grep isn't installed; the caller then leaves the
    reflection pass on its existing path-only fetch (no behaviour change).
    Otherwise returns a callable that, given a symbol the auditor deferred on,
    structurally searches the corpus (``get_root()``, resolved and cached on first
    use) for its definition and returns up to :data:`_MAX_CANDIDATES`
    repo-relative paths. Only the languages the corpus actually contains are
    scanned, so an unresolved symbol costs one subprocess per present language
    rather than one per supported language.

    Best-effort throughout: a non-identifier symbol, an absent corpus, an
    unsupported language, or any ast-grep failure yields [] so the deferral falls
    back to its existing behaviour instead of erroring.
    """
    binary = find_binary()
    if binary is None:
        _log.info("ast-grep not found — cross-file symbol resolution disabled")
        return None
    run = runner or _default_runner

    @functools.cache
    def _corpus() -> tuple[Path, tuple[str, ...]] | None:
        """The resolved corpus root and the languages present in it, or None."""
        root = get_root()
        if root is None:
            return None
        root = root.resolve()
        return root, _present_languages(root)

    def resolve(symbol: str) -> list[str]:
        name = symbol_name(symbol)
        if name is None:
            return []
        corpus = _corpus()
        if corpus is None:
            return []
        root, languages = corpus

        def defining(wanted: str, *, every: bool) -> list[str]:
            """The files defining *wanted*; unless *every*, only until the cap is met."""
            paths: list[str] = []
            for language in languages:
                rule = rule_yaml(language, _LANGS[language].kinds, wanted)
                # Sorted: a parallel scan reports its matches in a different order each run.
                paths += sorted(set(_parse_paths(run(binary, rule, root), root)))
                if not every and len(paths) >= _MAX_CANDIDATES:
                    break
            return list(dict.fromkeys(paths))

        owner = _class_name(symbol)
        found = defining(name, every=owner is not None)
        if owner and len(found) > _MAX_CANDIDATES:
            # A common method name: keep the files that also define its class. None do when
            # the method is inherited, so send the class and the base that defines it, or,
            # as in Go, when it is declared beside its type: then send the class and the
            # other matches, those in its own folder first.
            classes = defining(owner, every=True)
            known = [path for path in found if path in classes]
            if not known:
                bases = _base_names(root, classes, owner)
                parents = {path for base in bases for path in defining(base, every=True)}
                inherited = [path for path in found if path in parents]
                folders = {Path(path).parent for path in classes}
                nearest = sorted(found, key=lambda path: Path(path).parent not in folders)
                known = classes[: _MAX_CANDIDATES - 1] + (inherited or nearest)
            found = known
        found = found[:_MAX_CANDIDATES]
        if found:
            _log.info(
                "ast-grep resolved deferred symbol",
                extra={"symbol": name, "files": found},
            )
        return found

    return resolve


# (ast-grep language, symbol names) -> {name: sorted repo-relative paths using it}.
ReferenceSearch = Callable[[str, Sequence[str]], dict[str, list[str]]]


def build_reference_search(
    get_root: RootProvider,
    *,
    runner: AstGrepRunner | None = None,
    find_binary: Callable[[], str | None] = _find_binary,
) -> ReferenceSearch | None:
    """A search mapping symbol names to the files that USE them, or None.

    The mirror of :func:`build_symbol_resolver`: that one finds where a name is
    defined, this one where it is referenced (a call, an attribute access, an
    import). Related-test discovery narrows the answer to test files. Returns None
    when ast-grep isn't installed. Same corpus posture: ``get_root()`` is resolved
    once, on first use, and is the trusted base checkout or the local worktree,
    parsed and never executed.

    Best-effort throughout: an unknown language, a non-identifier name, an absent
    corpus or any ast-grep failure yields ``{}``.
    """
    binary = find_binary()
    if binary is None:
        _log.info("ast-grep not found — related-test discovery disabled")
        return None
    run = runner or _default_runner

    @functools.cache
    def _root() -> Path | None:
        root = get_root()
        return root.resolve() if root is not None else None

    def search(language: str, names: Sequence[str]) -> dict[str, list[str]]:
        wanted = [name for name in dict.fromkeys(names) if is_identifier(name)]
        if language not in _LANGS or not wanted:
            return {}
        root = _root()
        if root is None:
            return {}
        found: dict[str, set[str]] = {}
        for match in iter_matches(run(binary, reference_rule(language, wanted), root)):
            name, file = match.get("text"), match.get("file")
            if name not in wanted or not isinstance(file, str):
                continue
            try:
                rel = Path(file).resolve().relative_to(root).as_posix()
            except ValueError:
                continue
            found.setdefault(name, set()).add(rel)
        return {name: sorted(found[name]) for name in wanted if name in found}

    return search
