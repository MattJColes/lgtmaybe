"""Frozen data contracts.

These pydantic models are the wire format between every track. They are frozen
in the foundation step: change them only by consensus, never to suit one track.
`extra="forbid"` makes typos and drift fail loudly instead of silently.
"""

from __future__ import annotations

from collections.abc import Mapping
from contextlib import suppress
from enum import StrEnum
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, field_validator, model_validator
from pydantic.fields import FieldInfo

# Side of the diff a comment attaches to, matching the GitHub review API.
Side = Literal["LEFT", "RIGHT"]

# The PR-label families lgtmaybe owns (F4). Shared vocabulary between the engine
# (which computes the labels), `core.labels` (which decides which are managed)
# and the forge adapters (which reconcile them, removing stale labels with
# these shapes) — one definition so a renamed family can't silently break the
# reconcile.
EFFORT_PREFIX = "review-effort/"
SECURITY_LABEL = "possible-security-issue"
SPLITTING_LABEL = "consider-splitting"
RISK_PREFIX = "risk/"


class Severity(StrEnum):
    """Finding severity, ordered low → high for `min_severity` filtering."""

    info = "info"
    low = "low"
    medium = "medium"
    high = "high"
    critical = "critical"

    @property
    def rank(self) -> int:
        # Enum iteration order IS declaration order, so the members above are the
        # single source of the ordering — no second list to keep in step.
        return list(Severity).index(self)

    # All four order comparisons rank by severity. Defined explicitly (not via
    # functools.total_ordering, which skips operators str already defines) so
    # none can fall back to str's alphabetical order, where "critical" < "high".
    def __lt__(self, other: object) -> bool:
        if isinstance(other, Severity):
            return self.rank < other.rank
        return NotImplemented

    def __le__(self, other: object) -> bool:
        if isinstance(other, Severity):
            return self.rank <= other.rank
        return NotImplemented

    def __gt__(self, other: object) -> bool:
        if isinstance(other, Severity):
            return self.rank > other.rank
        return NotImplemented

    def __ge__(self, other: object) -> bool:
        if isinstance(other, Severity):
            return self.rank >= other.rank
        return NotImplemented


class ReviewCategory(StrEnum):
    """A single review lens. The engine asks for each one in its own LLM call.

    ``intent`` checks the diff against the PR's stated intent (title, description,
    commit messages); it only runs when the context carries some stated intent.
    ``ponytail`` is the "lazy senior dev" lens — the best code is the code you
    never wrote — flagging code that needn't exist at all (YAGNI, reach for the
    standard library, do it in fewer lines).
    ``architecture`` flags design decisions the diff introduces that are
    expensive to reverse, and only those the diff can prove: a dependency
    pointing outward across a boundary the repository already has, code
    reaching across such a boundary, or an implementation breaking a shown
    base contract. Each is tied to a one-sentence change scenario.
    ``spec`` checks the diff against a specification the repository commits
    (OpenSpec, GitHub Spec Kit, Kiro); like ``intent`` it only runs when there is
    something to check against — here, a detected spec that matches the PR.
    ``feature-completeness`` finds the side changes a feature needs but the PR
    never made: an unchanged file that lists a set's members one by one but not
    the member the PR adds. It only runs when discovery finds such a file.
    """

    security = "security"
    correctness = "correctness"
    deprecation = "deprecation"
    tests = "tests"
    documentation = "documentation"
    performance = "performance"
    complexity = "complexity"
    intent = "intent"
    ponytail = "ponytail"
    architecture = "architecture"
    spec = "spec"
    feature_completeness = "feature-completeness"


class ReviewPreset(StrEnum):
    """How many model calls a review spends: the everyday path or the deep audit.

    ``fast`` (the default) covers all ten everyday categories in FIVE calls,
    one per concern: security, correctness (with stated intent folded in), code
    health, artefacts (tests + documentation), and architecture. The same five
    run on every provider — worker count changes the schedule, not the call
    count. A matched spec adds a call, and so does feature completeness when
    discovery finds a sibling site.
    ``full`` runs each category as its own call for release
    branches and deep audits. An explicit ``categories`` list always wins over
    the preset.
    """

    fast = "fast"
    full = "full"


class Provider(StrEnum):
    """The backend selected by the `--provider` flag."""

    openai = "openai"
    openrouter = "openrouter"
    anthropic = "anthropic"
    bedrock = "bedrock"
    vertex = "vertex"
    azure = "azure"
    ollama = "ollama"
    # Any server speaking the OpenAI /v1 wire format, reached via --api-base:
    # DeepSeek's API, llama.cpp, LM Studio, vLLM, and other proxies. Key optional.
    openai_compatible = "openai-compatible"
    # GLM / Zhipu AI via litellm's native zai/ route; API-key auth (ZAI_API_KEY),
    # optional --api-base override for the China / coding-plan endpoints.
    zai = "zai"
    # A ChatGPT Plus/Pro subscription via litellm's chatgpt/ route (the Codex
    # backend). No key: `lgtmaybe login chatgpt` stores an OAuth token locally.
    chatgpt = "chatgpt"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class StaticAnalysisTool(StrEnum):
    """A deterministic linter/SAST tool whose findings feed the review.

    The value is the binary name looked up on PATH, so it may differ from the
    member name where the binary is hyphenated.
    """

    ruff = "ruff"
    bandit = "bandit"
    semgrep = "semgrep"
    mypy = "mypy"
    gitleaks = "gitleaks"
    zizmor = "zizmor"
    # Member name differs from the binary: enum members cannot be hyphenated,
    # and `_run_tool` looks up `tool.value` on PATH.
    ast_grep = "ast-grep"
    osv_scanner = "osv-scanner"
    # Contract diff checkers: each compares a changed OpenAPI / protobuf file
    # with its base text (`engine/contract_diff.py`), not one corpus.
    oasdiff = "oasdiff"
    buf = "buf"


class ToolMode(StrEnum):
    """How a tool's findings reach the review.

    ``hint`` (the default for every tool): findings become an untrusted HINTS
    block the model confirms, contextualises, or discards, so every tool takes
    one path and the model sees each hit in context. ``finding`` skips the model
    entirely and posts the tool's result as a review comment.

    ``finding`` is a per-tool opt-in through ``static_analysis.tool_mode``, for a
    tool whose claims need no interpretation: in hint mode the model can discard
    a real hit, such as a committed secret. Defaults live in
    ``engine.static_analysis``.
    """

    hint = "hint"
    finding = "finding"


class StaticAnalysisConfig(_Strict):
    """Static-analysis fusion: deterministic tool findings as LLM grounding.

    On by default: the installed tools run over the already-fetched
    changed-file texts (sandboxed subprocess, scrubbed environment, no network,
    never a checkout) and, in the default ``hint`` mode, their findings enter
    each lens prompt as untrusted HINTS ("confirm, contextualise, or discard"),
    raising recall on the deterministic bugs models miss without posting raw
    linter noise. A tool that isn't installed is skipped silently, so the
    feature degrades to nothing on a minimal install.
    """

    # Global switch. On by default: a minimal install has no tools, so it
    # degrades to nothing; an install with the tools (the Action image, or the
    # `static-analysis` extra) grounds every review. `--no-static-analysis` or
    # Action input `static_analysis: false` turns it off.
    enabled: bool = True
    # Tools to run when enabled (each skipped silently if not installed).
    # `default=` (not default_factory) on purpose, like ReviewConfig.categories:
    # pydantic copies it per instance and it reaches the generated docs schema.
    tools: list[StaticAnalysisTool] = Field(default=list(StaticAnalysisTool))
    # Floor on the MAPPED severity of tool findings (ruff → low; bandit
    # LOW/MEDIUM/HIGH → low/medium/high; semgrep INFO/WARNING/ERROR →
    # info/medium/high; mypy error → medium, note → info). Hints below it are
    # dropped before prompting.
    min_severity: Severity = Severity.info
    # Per-tool overrides of `min_severity` — e.g. keep every bandit hit but
    # take only medium+ from ruff. A tool without an entry uses the global
    # floor; a tool's own entry always wins, in either direction.
    tool_min_severity: dict[StaticAnalysisTool, Severity] = Field(default_factory=dict)
    # Per-tool overrides of how findings reach the review (hint vs finding). A
    # tool without an entry uses the built-in default, `hint` for every tool
    # (`engine.static_analysis._DEFAULT_MODE`); `{gitleaks: finding}` makes that
    # one tool post directly with no model call.
    tool_mode: dict[StaticAnalysisTool, ToolMode] = Field(default_factory=dict)
    # Local semgrep rules file/dir passed as --config. Unset runs the bundled
    # MIT rule pack (`static_analysis.bundled_semgrep_rules`) — never the
    # registry configs (`--config auto`), which fetch over the network the
    # sandbox forbids.
    semgrep_rules: str | None = None
    # Local ast-grep rule file/dir. ast-grep ships no rules of its own, so it is
    # SKIPPED when unset — this is the deterministic sibling of `extra_lenses`:
    # your own structural rules, matched on code shape rather than by a model.
    ast_grep_rules: str | None = None


class RiskConfig(_Strict):
    """Risk of change: a deterministic low/medium/high/critical verdict per PR.

    Built from the change's blast radius (how many workspace files import each
    changed file, via an ast-grep scan), the High Impact path signals, change
    size, and whether code changed without a test changing. No model call, so
    the verdict is free, stable across re-runs, and something a gate can read.
    """

    # On by default: the verdict rides the summary line every review already
    # posts, so it costs one line and no call.
    enabled: bool = True
    # Globs naming modules the importer scan can't see as central — config
    # loaders, plugin registries, anything reached by dynamic import. A changed
    # file matching one is at least `high`, whatever its importer count.
    # YAML-only, like `spec_paths`.
    core_paths: list[str] = Field(default_factory=list)


ProjectStage = Literal["prototype", "production", "regulated"]


class ProjectProfile(_Strict):
    """What the repository is, so a review can be calibrated to the workload.

    A weekend prototype and a regulated payments service should not get the
    same review. ``stage`` sets defaults for existing settings (a prototype
    raises the ``min_severity`` default to ``medium``; a regulated workload
    floors the risk verdict of any change that isn't only docs and tests at
    ``medium``), and an explicitly configured setting always wins. All three
    fields also render one short trusted paragraph in the shared review
    preamble. Empty (the default) is byte-identical to a review without the
    feature.

    Structured on purpose: reading AGENTS.md or similar wholesale brings
    coding-agent instructions the reviewer has no use for, and usually more
    text than the context budget takes.
    """

    stage: ProjectStage | None = None
    # A short label: "payments", "healthcare", "internal tooling".
    domain: str | None = Field(default=None, max_length=80)
    # Free text the reviewer should know. Capped so it stays a paragraph in
    # the preamble every lens call carries; a longer value fails validation.
    notes: str = Field(default="", max_length=1000)


class ReviewFinding(_Strict):
    """A single inline review comment the model wants to post."""

    path: str
    # 1-based diff line. A 0/negative value is degenerate model output that maps to
    # no real changed line (re-anchoring finds nothing) or mis-posts on GitHub, so
    # reject it at the boundary — like a non-integer line, this drops the finding
    # (logged) rather than posting a comment on a nonsensical line.
    line: int = Field(ge=1)
    side: Side = "RIGHT"
    severity: Severity
    title: str
    body: str
    # Concrete causal evidence for defect findings: the trigger, changed
    # behaviour, and observable impact. The engine requires a non-blank value
    # for built-in defect categories after it stamps `category`; gap and custom
    # findings may leave it None.
    failure_scenario: str | None = None
    suggestion: str | None = None
    # The verbatim text of the changed line this finding is about (no +/- marker).
    # The model can't count diff lines reliably, so the engine re-anchors `line`
    # to the real changed line whose content matches this — see engine._snap_findings.
    anchor: str | None = None
    # Engine-derived placement confidence (the model's value is ignored). True when
    # `line` is trustworthy — the model gave no anchor (we trust its line) or the
    # anchor matched a changed line. False when an anchor was given but matched no
    # changed line, so `line` is a guess: the GitHub adapter then demotes the
    # finding to the review summary rather than posting it inline on a wrong line.
    anchored: bool = True
    # Engine-derived (the model's value is ignored, like `anchored`). True when the
    # reflection pass judged this a BROAD change — a redesign, infrastructure or
    # API/contract change, or one needing independent verification — rather than a
    # safe, self-contained edit. The GitHub adapter renders broad findings in a
    # collapsed "Broader observations" section instead of inline, so the must-fix
    # list stays tight without dropping the observation.
    broad: bool = False
    # Copied during re-anchoring and reflection, never part of the wire schema.
    _audit_id: int | None = PrivateAttr(default=None)
    # Reflection-derived confidence that this finding is real (0 = certainly a
    # false positive, 10 = certain), set by the self-reflection auditor's verdict
    # — never self-reported by the reviewing model. None when reflection is off
    # or the auditor omitted a score. Findings scoring below
    # `ReviewConfig.min_confidence` are dropped; the score is surfaced in output.
    confidence: int | None = Field(default=None, ge=0, le=10)
    # Engine-derived: the id of the lens (built-in ReviewCategory value or
    # custom lens id) whose call produced this finding — the model's own value
    # is overwritten. Drives the security label and category-matched
    # finding_rules; surfaced in JSON output. None only for legacy inputs.
    category: str | None = None

    @field_validator("severity", mode="before")
    @classmethod
    def _normalise_severity(cls, value: object) -> object:
        """Accept model-supplied severity in any case ("High", "MEDIUM", " low ").

        Models routinely capitalise severities. The Severity enum is lower-case,
        so an un-coerced "High" fails validation — and because findings are parsed
        as a batch, one mis-cased item would drop its valid siblings. Lower-casing
        here keeps the whole batch.
        """
        if isinstance(value, str):
            return value.strip().lower()
        return value


class FindingValidationStatus(StrEnum):
    """A follow-up verdict for one previously posted finding."""

    fixed = "fixed"
    still_open = "still_open"
    uncertain = "uncertain"


class ActiveFinding(_Strict):
    """One unresolved lgtmaybe finding root read back from GitHub."""

    thread_id: str
    comment_id: int | None = None
    path: str
    body: str
    fingerprint: str | None = None
    identity: str | None = None
    outdated: bool = False


class FindingValidation(_Strict):
    """The model's explicit follow-up verdict for one active thread."""

    thread_id: str
    status: FindingValidationStatus
    reason: str

    @field_validator("reason")
    @classmethod
    def _reason_is_nonblank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("validation reason must not be blank")
        return cleaned


class FindingValidationResult(_Strict):
    """Structured-output envelope for follow-up finding validation."""

    verdicts: list[FindingValidation]


_BUILTIN_LENS_IDS: frozenset[str] = frozenset(c.value for c in ReviewCategory)

# Category prefix stamped on a finding that came from a deterministic tool
# rather than a lens. Keeps `finding_rules` able to target a specific scanner,
# and keeps scan findings out of the built-in defect categories whose
# failure_scenario gate they'd fail. Lives here, not in the engine, so the
# CustomLens id validator can reserve it without importing the engine.
SCAN_CATEGORY_PREFIX = "scan:"

# Category of a broken co-change rule (``ReviewConfig.co_change``). Under the
# scan prefix because it is a deterministic check, not a model's judgement: it
# skips the reflection audit, and no lens can claim it. Never a real tool name.
CO_CHANGE_CATEGORY = f"{SCAN_CATEGORY_PREFIX}co-change"


class CustomLens(_Strict):
    """A user-defined review lens — a "skill file" run alongside the built-ins.

    The engine fans it out as its own focused LLM call (same pipeline as a
    built-in ``ReviewCategory``) and merges its findings with the rest. A lens is
    declared in **trusted** config (``.lgtmaybe.yml`` or a file referenced by
    ``lens_paths``), never from PR-author content, so its text is safe to put in
    the system prompt. Supplying a worked example (``example_diff`` +
    ``example_finding``) is optional but sharply improves a small model's output.
    """

    id: str
    instructions: str
    title: str = ""
    example_diff: str | None = None
    example_finding: ReviewFinding | None = None

    @field_validator("id")
    @classmethod
    def _id_is_valid(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("custom lens id must be a non-empty string")
        if cleaned in _BUILTIN_LENS_IDS:
            raise ValueError(f"custom lens id {cleaned!r} collides with a built-in category")
        # The engine keys "did a deterministic tool produce this?" on the `scan:`
        # category prefix, and treats such findings differently: they skip the
        # reflection audit and are dropped when they land off the diff. A lens
        # must not be able to claim that status for a model's output.
        if cleaned.startswith(SCAN_CATEGORY_PREFIX):
            raise ValueError(
                f"custom lens id {cleaned!r} is reserved: the "
                f"{SCAN_CATEGORY_PREFIX!r} prefix marks deterministic tool findings"
            )
        return cleaned

    @model_validator(mode="after")
    def _example_is_paired(self) -> CustomLens:
        if (self.example_diff is None) != (self.example_finding is None):
            raise ValueError("example_diff and example_finding must be provided together")
        return self


class ReviewResult(_Strict):
    """Structured-output envelope: the model returns ``{"findings": [...]}``.

    Many providers' JSON-schema mode (litellm ``response_format``) requires a
    top-level object, not a bare array, so the findings list is wrapped. Used to
    constrain model output to valid JSON; the parser also accepts a bare array.
    """

    findings: list[ReviewFinding]
    # One-round deferral (mid-review retrieval): file path(s) — and/or symbol
    # names — this lens must READ before it can decide. When non-empty and
    # `mid_review_retrieval` is on, the engine fetches that text read-only,
    # redacts it, and re-runs THIS lens once with it appended to the lens's
    # (uncached) block; the findings of both calls are merged. Optional with a
    # back-compat default, so a model that omits it — every model, when the
    # feature is off and the prompt never asks — still validates.
    needs: list[str] = Field(default_factory=list)


class Withdrawal(_Strict):
    """One earlier finding a mid-review retrieval re-run takes back, and why.

    ``index`` points into the numbered list of the first call's findings the
    re-run was shown. The engine checks it against that list and refuses any
    finding it protects (see ``engine/withdraw.py``); this model only fixes the
    shape. A blank reason fails validation, so a bare "withdraw 0" is ignored.
    """

    index: int = Field(ge=0)
    reason: str

    @field_validator("reason")
    @classmethod
    def _reason_is_nonblank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("withdrawal reason must not be blank")
        return cleaned


class RerunResult(ReviewResult):
    """Structured-output envelope for a mid-review retrieval re-run.

    The first call's envelope plus ``withdraw``. Only the re-run asks for it, so
    the first call's schema (``ReviewResult``) never changes. The re-run is told
    its earlier findings are kept, so ``findings`` holds only new ones and
    ``withdraw`` the earlier ones the fetched code proves wrong. A subclass, so
    every route that handles ``ReviewResult`` (native ``response_format``, the
    forced schema tool call, Bedrock's pruned schema) derives this schema the
    same way, from the class.
    """

    withdraw: list[Withdrawal] = Field(default_factory=list)


class Verdict(_Strict):
    """One reflection verdict: keep or drop the finding at ``index``."""

    index: int
    keep: bool
    # The auditor's actionability call: True when fixing this needs a broad change
    # (redesign / infra / API-contract / independent verification) rather than a
    # safe self-contained edit. Optional with a back-compat default so a model that
    # omits it still validates; the engine copies it onto the kept finding's
    # `broad` flag for collapsed rendering.
    broad: bool = False
    # Deferral (Track D): file path(s) — and/or symbol names — the auditor needs to
    # SEE before it can decide this verdict. When non-empty the engine fetches that
    # text read-only, redacts it, and re-judges the finding with it in context
    # (bounded to engine.retrieve.MAX_HOPS hops), instead of dropping a finding
    # merely because the referenced code wasn't in the diff. Optional with a
    # back-compat default so a model that omits it still validates.
    needs: list[str] = Field(default_factory=list)
    # The auditor's 0-10 confidence that a KEPT finding is real (0 = certainly a
    # false positive, 10 = certain). Optional with a back-compat default so a
    # model that omits it still validates; an unscored kept finding survives any
    # `min_confidence` threshold (safe default — never drop for a missing score).
    confidence: int | None = Field(default=None, ge=0, le=10)


class ReflectionResult(_Strict):
    """Structured-output envelope for the reflection pass: ``{"verdicts": [...]}``.

    A fixed-shape object (not a dynamic-key map) so it can be enforced as a JSON
    schema via litellm ``response_format``, the same way reviews are.
    """

    verdicts: list[Verdict]


class FindingRuleMatch(_Strict):
    """The selector of a finding rule. Every specified field must match (AND).

    An empty match selects every finding. ``path`` is an fnmatch glob against
    the repo-relative path (a ``**/`` prefix also matches at the repo root,
    like the path filters); ``category`` is the originating lens id;
    ``title_contains`` is a case-insensitive substring; ``min_severity``
    selects findings at or above that severity.
    """

    path: str | None = None
    category: str | None = None
    title_contains: str | None = None
    min_severity: Severity | None = None


class FindingRuleAction(_Strict):
    """What a matched rule does: drop the finding, or remap its severity."""

    drop: bool = False
    set_severity: Severity | None = None

    @model_validator(mode="after")
    def _has_an_effect(self) -> FindingRuleAction:
        if not self.drop and self.set_severity is None:
            raise ValueError("a finding rule action must drop or set_severity")
        return self


class FindingRule(_Strict):
    """One declarative post-processing rule, applied in list order.

    The safe alternative to arbitrary user hooks: rules can only filter or
    re-grade findings — no user code ever executes.
    """

    match: FindingRuleMatch = Field(default=FindingRuleMatch())
    action: FindingRuleAction


class CoChangeRule(_Strict):
    """Files that should change together: a ``when`` glob and its ``expect`` globs.

    The rule is broken when a changed (not deleted) file matches ``when`` and no
    changed file matches any ``expect`` glob. The globs are the path filters'
    (fnmatch against the repo-relative path, a ``**/`` prefix also matching at
    the root). Trusted configuration only, like ``finding_rules``.
    """

    when: str
    expect: list[str] = Field(min_length=1)
    severity: Severity = Severity.low

    @field_validator("when")
    @classmethod
    def _when_is_a_glob(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("co_change `when` must be a non-empty glob")
        return cleaned

    @field_validator("expect")
    @classmethod
    def _expect_are_globs(cls, value: list[str]) -> list[str]:
        cleaned = [glob.strip() for glob in value]
        if not all(cleaned):
            raise ValueError("co_change `expect` must list non-empty globs")
        return cleaned


class CoChangeBreak(_Strict):
    """A broken co-change rule and the changed files that matched its ``when``."""

    rule: CoChangeRule
    matched: list[str] = Field(min_length=1)


class DirectoryRule(_Strict):
    """Extra review instructions and context scoped to part of the repo.

    A monorepo is not uniform: ``payments/**`` wants strictness that would be
    noise in ``tests/**``, and reviewing ``src/**`` well may need a design doc
    the diff never shows. Each rule names the paths it applies to (fnmatch globs
    against the repo-relative path, a ``**/`` prefix also matching at the repo
    root — the same matcher the path filters use; an EMPTY list applies the rule
    everywhere, mirroring ``FindingRuleMatch``), free-text ``instructions``, and
    ``context_files`` read from the checked-out workspace.

    Both are trusted configuration: on ``pull_request_target`` the workspace is
    the BASE branch, so neither the instructions nor the context text is ever
    PR-author content.
    """

    paths: list[str] = Field(default_factory=list)
    instructions: str = ""
    context_files: list[str] = Field(default_factory=list)


class ProviderResult(_Strict):
    """The normalised return of one LLM completion, with token usage."""

    text: str
    input_tokens: int
    output_tokens: int
    # Prompt-cache accounting, when the provider reports it: tokens read from a
    # previously cached prefix, and tokens written to create one. Zero on
    # providers/models without prompt caching (back-compat default).
    cache_read_tokens: int = 0
    cache_creation_tokens: int = 0
    # Tokens the model spent thinking before it wrote a word of the answer, when
    # the route reports them. A SUBSET of `output_tokens`, never an addition to
    # it — the two are added nowhere, or the budget double-counts.
    #
    # It is on the success path for a reason: read only off truncated calls (where
    # it was first surfaced, to name the cause) the number cannot answer the
    # question it exists for, because such a call has reasoning + findings >=
    # max_tokens by definition and so offers no healthy call to compare against.
    # None, not 0: "the route reported no breakdown" and "the model did no
    # thinking" are different claims, and a 0 in the profile table asserts the
    # second one. ProviderTruncated has always drawn that line; the success path
    # drew it as a zero, which is the path a healthy run is judged from.
    reasoning_tokens: int | None = None
    # The output ceiling this request actually carried (`max_tokens`), or None
    # when none was configured. Stamped here because only the adapter knows it —
    # it is resolved per provider and overridable per call — and because the
    # reasoning SHARE, not either raw count, is what says whether the ceiling has
    # headroom. A share needs a denominator that was really sent.
    output_ceiling: int | None = None
    # Completion attempts the adapter made to produce this result (1 = first try).
    # Feeds the timing instrumentation so a call that burned its retry budget is
    # distinguishable from one that was merely slow.
    attempts: int = Field(default=1, ge=1)
    # The model that actually produced this text, as the adapter resolved it —
    # NOT the one the caller asked for. The two differ whenever a fallback
    # answered, and only the adapter knows: it owns both the switch and the
    # litellm model string, neither of which leaves that module. Without this a
    # review rescued by a second model is indistinguishable from one the primary
    # answered, which is the measurement any comparison of routing rules needs.
    # None, not the requested model, for back-compat: a fake or an older adapter
    # that does not stamp it must not be read as asserting the primary answered.
    model: str | None = None
    # The adapter's estimate of what this call cost, from its own pricing map —
    # None when it declines to price (a model it doesn't know, or a genuinely
    # free one). Money is the unit the token counts are a proxy for, and the
    # adapter is the one place that holds both the resolved model string and the
    # usage the price is computed from.
    cost_usd: float | None = None
    # What THIS call lost on the way to the model, reported per call so the
    # engine can tally it into the review that made the call. Per call rather
    # than as a "dropped this run" flag on the adapter: one adapter serves every
    # review in the process, and a flag there would leak one review's drop into
    # another's summary. `schema_dropped`: the caller asked for structured output
    # (`response_format`) and the request that produced this text carried no
    # schema mechanism at all (a forced tool call still counts as carrying it).
    # `temperature_dropped`: a configured temperature did not reach the model —
    # withheld before the request, stripped by the route, or refused and re-sent
    # without it. False from a fake or an adapter that cannot tell, which is the
    # claim "nothing was lost" only an adapter that knows should contradict.
    schema_dropped: bool = False
    temperature_dropped: bool = False


# A FAILED call has no ProviderResult to carry `attempts` home on, so the adapter
# stamps the count onto the exception instead and the instrumentation reads it
# back. Without this a call that burned its whole retry budget was recorded as
# `attempts=0` — indistinguishable from one that never retried at all, which is
# exactly the wrong impression when the failure is a timeout.
_ATTEMPTS_ATTR = "lgtmaybe_attempts"


def stamp_attempts(exc: BaseException, attempts: int) -> None:
    """Record on *exc* how many completion attempts the failed call cost.

    Best effort: an exception type that refuses attributes (``__slots__``) is not
    worth failing a review over — it just reports the attempts as unknown.
    """
    with suppress(Exception):
        setattr(exc, _ATTEMPTS_ATTR, attempts)


def attempts_of(exc: BaseException) -> int:
    """Attempts burned by the call that raised *exc*; 0 when unknown.

    0 means the failure never reached the adapter's retry loop (or the exception
    could not be stamped) — not "was not retried".
    """
    value = getattr(exc, _ATTEMPTS_ATTR, 0)
    return value if isinstance(value, int) and value > 0 else 0


# Whether the adapter judged a failure UNRECOVERABLE: bad credentials, exhausted
# quota, spent prepaid credit, a request the model refuses. No later attempt in
# this run can succeed, so nothing downstream should spend a billed call finding
# that out again. Carried on the exception for the same reason as the attempt
# count above — a failure has no result object to ride home on — and deliberately
# NARROWER than the adapter's own "don't retry this immediately" rule: a blown
# wall clock is not retried in place (the identical request has the identical
# budget) yet a stalled upstream may well answer a genuinely later request, so it
# is not stamped.
_UNRECOVERABLE_ATTR = "lgtmaybe_unrecoverable"


def stamp_unrecoverable(exc: BaseException) -> None:
    """Mark *exc* as a failure no later attempt in this run can fix.

    Best effort, exactly like :func:`stamp_attempts`: an exception type that
    refuses attributes is not worth failing a review over — it just reports the
    failure as possibly-transient, which costs at most one extra call.
    """
    with suppress(Exception):
        setattr(exc, _UNRECOVERABLE_ATTR, True)


def is_unrecoverable(exc: BaseException) -> bool:
    """True when the adapter said no later attempt at *exc*'s call can succeed."""
    return getattr(exc, _UNRECOVERABLE_ATTR, False) is True


# The same two facts as ``ProviderResult.schema_dropped`` / ``temperature_dropped``,
# for a FAILED call: a call can lose its schema before it fails (a route that
# takes none, then a timeout), and that drop is the likeliest cause of the
# failure, so it must reach the review's notices as surely as a success's does.
_SCHEMA_DROPPED_ATTR = "lgtmaybe_schema_dropped"
_TEMPERATURE_DROPPED_ATTR = "lgtmaybe_temperature_dropped"


def stamp_degradation(
    exc: BaseException, *, schema_dropped: bool, temperature_dropped: bool
) -> None:
    """Record on *exc* what the failed call lost on the way to the model.

    Best effort, exactly like :func:`stamp_attempts`: an exception type that
    refuses an attribute just reports that loss as absent. Each is stamped on
    its own, so refusing one never costs the other.
    """
    with suppress(Exception):
        setattr(exc, _SCHEMA_DROPPED_ATTR, schema_dropped)
    with suppress(Exception):
        setattr(exc, _TEMPERATURE_DROPPED_ATTR, temperature_dropped)


def schema_dropped_on(exc: BaseException) -> bool:
    """True when the call that raised *exc* had given up its schema."""
    return getattr(exc, _SCHEMA_DROPPED_ATTR, False) is True


def temperature_dropped_on(exc: BaseException) -> bool:
    """True when the configured temperature never reached the call that raised *exc*."""
    return getattr(exc, _TEMPERATURE_DROPPED_ATTR, False) is True


RiskLevel = Literal["low", "medium", "high", "critical"]


class RiskReason(_Strict):
    """One reason a risk verdict is at its level.

    ``factor`` names the rule that fired and ``key`` what makes it distinct from
    another reason of the same factor (the High Impact area, or the factor
    itself): two distinct ``high`` reasons make a change ``critical``, while two
    Terraform files are one reason. ``text`` is rendered Markdown, paths already
    backtick-stripped.
    """

    factor: Literal["blast_radius", "area", "size", "untested", "scope", "profile"]
    key: str
    level: RiskLevel
    text: str


class RiskAssessment(_Strict):
    """A change's risk verdict: its level, the ranked reasons, and the gaps.

    ``level`` None means the assessment itself failed and nothing is claimed.
    ``unassessed`` lists changed code files whose blast radius was not measured,
    so a ``low`` verdict can never pass for a measured clean result.
    """

    level: RiskLevel | None
    reasons: list[RiskReason] = Field(default_factory=list)
    unassessed: list[str] = Field(default_factory=list)


class StackLayer(_Strict):
    """Another pull request in the same stack: its number, title and changed files.

    Written by whoever opened that PR, so untrusted like a diff: the engine
    redacts and wraps it before it reaches a model.
    """

    number: int = Field(ge=1)
    title: str = ""
    files: list[str] = Field(default_factory=list)


class PRStack(_Strict):
    """Where a pull request sits in a stack of pull requests, each built on the last.

    ``position`` counts from the bottom (1 is the layer that targets
    ``base_ref``, the branch the whole stack lands on). ``below`` and ``above``
    are the other open layers, each ordered bottom to top. A layer's diff shows
    only its own changes, so what the other layers change is not shown to it.
    """

    position: int = Field(ge=1)
    size: int = Field(ge=1)
    base_ref: str
    below: list[StackLayer] = Field(default_factory=list)
    above: list[StackLayer] = Field(default_factory=list)
    # False when the stack's ends were not found (a chain walk cut short by the
    # layer cap, an ambiguous step or a cycle): ``position`` and ``size`` are
    # then lower bounds and ``base_ref`` is only where the walk stopped, so they
    # are never presented to the model as facts.
    complete: bool = True


class WorkItem(_Strict):
    """One issue the change closes or is part of. Untrusted text, like the description."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    number: int = Field(ge=1)
    title: str
    body: str


class LinkedWorkItems(_Strict):
    """The issues read for one change, and whether any lookup failed."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    items: tuple[WorkItem, ...] = ()
    incomplete: bool = False


class PRContext(_Strict):
    """Everything the engine needs about a PR — fetched via API, never checkout."""

    diff: str
    changed_files: list[str]
    base_sha: str
    head_sha: str
    repo: str
    pr_number: int
    # Head-revision text of reviewable changed files, keyed by path. Populated by
    # the gateway so the engine can pad hunks with surrounding lines; empty when
    # unavailable (the engine then reviews the bare diff).
    file_contents: dict[str, str] = Field(default_factory=dict)
    # The PR's stated intent: title + description on GitHub, commit names (the
    # first line of each commit message) everywhere. Attacker-controlled text —
    # the engine redacts it and wraps it as untrusted data before it reaches the
    # model, and only the intent lens carries it. Empty intent skips that lens.
    title: str = ""
    description: str = ""
    commit_messages: list[str] = Field(default_factory=list)
    # The PR's head branch name (``git rev-parse --abbrev-ref HEAD`` locally).
    # Read by the spec lens only, to match a PR against the committed spec it is
    # delivering: Spec Kit names the branch after the spec directory, and an
    # OpenSpec change-id usually matches it too. Attacker-controlled on a fork,
    # so it is only ever compared against directory names already on disk — it
    # never reaches a prompt. Empty when unavailable.
    head_branch: str = ""
    # Dependency manifests and lockfiles fetched for DETERMINISTIC SCANNING ONLY.
    # Separate from `file_contents` on purpose: that dict feeds hunk expansion,
    # suppression pragmas and reflection grounding, all of which end in a prompt,
    # and a resolved dependency tree belongs in none of them. Only the static
    # analysis runner reads this. Empty unless static analysis is enabled.
    scan_contents: dict[str, str] = Field(default_factory=dict)
    # Fingerprints of our own findings an authorised reviewer reacted 👎 to on a
    # previous run (read from GitHub each run — no local persistence). Suppression
    # drops matching findings, except high/critical security findings, which a
    # downvote can never hide. Populated by the CLI, empty by default.
    feedback_downvotes: frozenset[str] = frozenset()
    # How many of our OWN finding conversations from earlier runs are still
    # unresolved on this PR. Not findings of this run — they are the business
    # this run's count cannot see, because an incremental run may not re-review
    # their files at all. Reported so a "0 findings" result is never dressed up
    # as a clean PR while earlier findings sit unaddressed. Populated by the
    # GitHub gateway, 0 for the local CLI (no conversations to track).
    open_finding_threads: int = Field(default=0, ge=0)
    # The risk-of-change verdict, assessed once on the FULL pull request before
    # incremental, triage or file-cap scoping narrows `diff`, so every surface
    # (summary, labels, overview) reports the same level. None = not assessed
    # yet; the engine assesses on demand when a caller did not.
    risk: RiskAssessment | None = None
    # The broken co-change rules, judged once on the FULL pull request before
    # incremental scoping narrows `diff` (deletions are read from it), so a
    # test added in an earlier commit still counts. None = not judged yet; the
    # engine judges on demand when a caller did not.
    co_change: list[CoChangeBreak] | None = None
    # Where this PR sits in a stack of pull requests, when it is in one (GitHub's
    # native stacks, or a chain of PRs each based on the one below). None for a
    # standalone PR and on every forge that does not report stacks.
    stack: PRStack | None = None
    # The issues this PR closes or says it is part of, read from its own
    # repository. None when none were requested (the spec lens is off, or the
    # forge does not serve them).
    work_items: LinkedWorkItems | None = None

    @property
    def is_local(self) -> bool:
        """Whether this is a local review, which has no pull request number.

        Its workspace is the developer's own checkout of the reviewed branch, not
        a trusted checkout of the base branch.
        """
        return self.pr_number == 0


class ReviewSubmission(_Strict):
    """Everything one ``ReviewGateway.post_review`` call acts on, in one value.

    It replaces the setters a gateway used to be primed with before posting
    (issue #833). Those had to run in an order the port could not express, and
    they left per-review state on the gateway, where a later failure notice
    could read it. A gateway reads the fields its host supports and ignores the
    rest.

    ``completed_sha`` is the head this run reviewed completely. It is None for
    a partial run or any notice, and such a post never stamps completion and
    never resolves a thread: findings a failed call never produced are not
    evidence of fixes.

    ``diff`` is the full PR diff the findings anchor to (None: the adapter
    fetches it when there is anything to anchor). ``diff_fingerprint`` is
    stamped beside the watermark and only with it. ``incremental_scope`` lists
    the files an incremental run re-reviewed; resolve-on-fix stays inside them
    (None: a full review, no limit). ``validated_fixed_threads`` is the
    allowlist follow-up validation proved fixed (None: no validation ran).
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    findings: list[ReviewFinding] = Field(default_factory=list)
    summary: str
    diff: str | None = None
    completed_sha: str | None = None
    diff_fingerprint: str | None = None
    incremental_scope: frozenset[str] | None = None
    validated_fixed_threads: frozenset[str] | None = None

    @model_validator(mode="after")
    def _fingerprint_needs_completion(self) -> ReviewSubmission:
        if self.diff_fingerprint is not None and self.completed_sha is None:
            raise ValueError("a diff fingerprint is stamped only with a completed head")
        return self


class BatchingConfig(_Strict):
    """How the diff becomes model calls: which files, how much of each, how much
    context around a hunk, and the per-call input budget.

    Read by the preparation stages that filter, cap, expand and split the diff,
    and wherever a later pass sizes its own prompt against ``max_input_tokens``.
    Each key can also be set flat at the top level of the config (see
    ``ReviewConfig``).
    """

    include_paths: list[str] = Field(default_factory=list)
    exclude_paths: list[str] = Field(default_factory=list)
    max_files: int = 50
    # Per-file diff-size cap: a single file whose patch is longer than this many
    # lines is dropped before any model call, and named in the summary notice.
    #
    # The name-based skip filter (`is_reviewable`) can only catch generated files
    # that ADMIT it in their name. It cannot catch a hand-named data blob — a
    # 154,000-line `clause_index.json`, an 18,000-line snapshot corpus — and those
    # are exactly the files that dominate a review's token bill while yielding
    # nothing worth commenting on. Size is the deterministic signal left, and
    # spending it here costs nothing: the file never reaches the provider, and the
    # recursive walk never splits it into hundreds of per-hunk calls.
    #
    # 2000 sits well above a real hand-written file change (a 2000-line single-file
    # patch is already past what any human reviews in one sitting) and far below
    # the generated artefacts above, so the default catches blobs without ever
    # silently dropping honest work. 0 disables the cap.
    max_file_diff_lines: int = Field(default=2000, ge=0)
    max_input_tokens: int = 100_000
    # RLM-style recursive walk: when a single file's diff exceeds
    # max_input_tokens, split it into per-hunk review calls instead of sending it
    # whole (where the model's context drops the tail). Nothing is dropped and
    # each call's context stays small — better recall on big files, especially for
    # smaller models. Files within budget are reviewed whole (context preserved).
    recursive: bool = True
    # Ceiling on surrounding context lines added around each hunk. The engine
    # uses min(context_lines, what the token budget allows); 0 disables it.
    context_lines: int = 20
    # Extend each hunk's LEADING pad up to the enclosing function/class
    # signature when ast-grep can cheaply find it (bounded reach; PR-Agent's
    # enclosing-scope expansion) — the signature explains a change better than
    # an arbitrary cut. Falls back to the fixed-line pad for unsupported
    # languages or any ast-grep failure. Off = fixed-line padding only.
    function_context: bool = True


class LimitsConfig(_Strict):
    """Whole-run ceilings: wall clock, billable tokens, findings per call, and
    how many calls run at once.

    Read by the run state every call shares and by the fan-out pool. Each key
    can also be set flat at the top level of the config.
    """

    # Soft wall-clock ceiling for one review run, in seconds. Once it passes,
    # no further model calls are dispatched: in-flight calls finish, their
    # findings post, and the summary carries the existing "results may be
    # incomplete" notice naming the skipped calls. It can never turn a total
    # failure into a silent LGTM — a run where every call failed or was
    # skipped still fails loud. Generous by default (60 minutes — 2× the
    # generous per-call timeout, so one slow gateway/local call can't eat the
    # whole review budget); 0 disables the ceiling entirely.
    max_review_seconds: int = Field(default=3600, ge=0)
    # Soft billable-token ceiling for one review run (input + output summed
    # across every model call: lens fan-out, triage, reflection). Behaves
    # exactly like max_review_seconds — once passed, no further model calls are
    # dispatched, in-flight calls finish, their findings post, and the summary
    # carries a notice naming this knob. It can never turn a total failure into
    # a silent LGTM.
    #
    # 0 (the default) disables it. Unlike the wall-clock ceiling there is no
    # safe generous default: token spend scales with diff size, lens count and
    # batch count, so any figure that protects a small repo silently truncates
    # a large one's review. Measurement is always on (`--profile`, and the
    # structured `provider call` log lines) — read a real run's total, then set
    # this above it. See docs/how-to/reduce-review-cost.md.
    max_review_tokens: int = Field(default=0, ge=0)
    # Ceiling on the findings ONE (batch, lens) call may contribute. This is a
    # backstop against a degenerate response rather than a review budget. A model
    # under structured output can restate one claim across every line it sees:
    # measured, a single lens returned 319 of a review's 323 findings on a diff
    # with nothing wrong in it, each at a distinct (path, line), so the location
    # dedupe collapsed none of them. `max_tokens` bounds a response that decodes
    # without terminating; this bounds one that stays within its token budget and
    # repeats itself.
    #
    # When it fires the highest-severity findings are kept, and the summary names
    # the lens and how many were dropped so the truncation is visible. 50 is far
    # above any per-lens yield observed (a busy security lens on a large batch
    # runs to a dozen), so an ordinary review does not reach it; 0 disables the
    # bound.
    max_findings_per_lens: int = Field(default=50, ge=0)
    # Ceiling on concurrent review calls across the WHOLE fan-out (every
    # (batch, lens) task shares one pool). None means 6 for every provider.
    # Local throughput is set on the server; use 1 here for a serial local run.
    max_concurrency: int | None = Field(default=None, ge=1)


class RequestConfig(_Strict):
    """How each completion request is shaped: its timeout, sampling, output and
    reasoning budget, and ollama's context window.

    Read only where the provider client is built. Each key can also be set flat
    at the top level of the config.
    """

    # Per-request timeout (seconds) for each provider completion call. None means
    # "auto": the factory picks a provider-aware default (long for providers that
    # may front a slow model — ollama, openai-compatible, openrouter — short for
    # direct cloud providers). An explicit value always wins.
    timeout: int | None = None
    # Sampling temperature for completions. Defaults to 0.0 for deterministic,
    # reproducible reviews (and steadier instruction-following on small models).
    temperature: float = 0.0
    # Ceiling on the tokens each model call may GENERATE (the findings JSON) — the
    # output counterpart to max_input_tokens. None (default) resolves per provider
    # (`factory.resolve_max_tokens`): ollama gets a finite ceiling, because a local
    # model under structured output can decode until the 30-minute timeout stops
    # it, and every hosted route keeps the model's own ceiling so a long findings
    # payload is never truncated. `0` turns any ceiling off explicitly.
    #
    # Set it on a PREPAID route (OpenRouter and friends), which reserves
    # prompt + max_tokens against the balance BEFORE generating and falls back to
    # the model's full output ceiling when the request omits the cap — so an
    # uncapped review can be refused ("requires more credits ... you requested up
    # to 65536 tokens, but can only afford N") for credit it was never going to
    # spend. A cap sized to a real findings payload shrinks that reservation to
    # what the review actually costs.
    #
    # Sized too low it truncates the JSON mid-object and the call parses as a
    # failed lens, which is why it is not defaulted on the hosted routes:
    # reasoning models spend this budget on thinking tokens too, so a value that
    # suits a plain model can starve a reasoning one.
    max_tokens: int | None = Field(default=None, ge=0)
    # How much of the output budget the model may spend THINKING before it
    # writes an answer — the knob `max_tokens` cannot express, because it caps
    # reasoning and findings TOGETHER and the model spends the reasoning first.
    #
    # Measured on this repo's own dogfood review: 5 of 9 lens calls burned
    # 32k-35k reasoning tokens — at or above the whole 32,768 `max_tokens`
    # ceiling — before writing a single finding, and the one large success wrote
    # ~733 tokens of findings after 28,909 tokens of thought. Raising the cap
    # from 16k to 32k did not fix it; reasoning simply expanded to fill the new
    # ceiling. That is the case for a separate lever rather than a bigger cap.
    #
    # None (default) sends nothing, so a route that does not accept the param is
    # unaffected. Values are litellm's normalised set — validated here so a typo
    # fails at config load rather than as a 400 on every lens call mid-review.
    reasoning_effort: (
        Literal["none", "minimal", "low", "medium", "high", "xhigh", "max", "default"] | None
    ) = None
    # Ollama's context window (num_ctx). Ollama only — hosted providers manage
    # their own context window server-side and litellm won't forward this, so it
    # is ignored for them. None keeps the factory default (32768); raise it so a
    # large multi-file diff plus the emitted findings isn't truncated.
    num_ctx: int | None = None

    @field_validator("timeout")
    @classmethod
    def _timeout_is_positive(cls, value: int | None) -> int | None:
        # 0 reads as "off" for every other duration knob, but a 0s per-call
        # timeout fails every request at once, so reject it at the boundary.
        if value is not None and value <= 0:
            raise ValueError(
                f"timeout must be a positive number of seconds (got {value}); "
                "leave it unset for the provider-aware default"
            )
        return value


#: ReviewConfig's grouped settings: the field each group lives under, and its
#: model. A flat key naming any member is lifted into its group on validation.
_CONFIG_GROUPS: dict[str, type[_Strict]] = {
    "batching": BatchingConfig,
    "limits": LimitsConfig,
    "request": RequestConfig,
}
#: Each grouped flat key, mapped to the group it belongs to.
_GROUP_OF_FLAT_KEY: dict[str, str] = {
    key: group for group, model in _CONFIG_GROUPS.items() for key in model.model_fields
}


def group_model_for_flat_key(key: str) -> type[BaseModel] | None:
    """The config group model that owns flat *key*, or None for a top-level one."""
    group = _GROUP_OF_FLAT_KEY.get(key)
    return _CONFIG_GROUPS[group] if group is not None else None


def _lift_flat_keys(data: dict[str, Any]) -> dict[str, Any]:
    """Return *data* with every flat grouped key moved under its group.

    Flat and nested keys of one group merge, so a user layer's ``max_files`` and
    a repo file's ``batching: {context_lines: 5}`` both survive. A key given
    both ways is ambiguous and rejected by name. A group passed as a model
    instance contributes only the fields it set, so a defaulted field stays
    defaulted (``model_fields_set``) after the merge.
    """
    flat = [key for key in data if key in _GROUP_OF_FLAT_KEY]
    if not flat:
        return data
    lifted = {key: value for key, value in data.items() if key not in _GROUP_OF_FLAT_KEY}
    for key in flat:
        group = _GROUP_OF_FLAT_KEY[key]
        nested = lifted.get(group, {})
        if isinstance(nested, BaseModel):
            nested = nested.model_dump(exclude_unset=True)
        if not isinstance(nested, Mapping):
            # Leave a malformed group for field validation to reject by type.
            continue
        if key in nested:
            raise ValueError(
                f"{key!r} is set both at the top level and under {group!r}; set it once"
            )
        lifted[group] = {**nested, key: data[key]}
    return lifted


class ReviewConfig(_Strict):
    """How to run one review: provider/model, severity floor, filters, caps.

    Settings one stage reads together live in a group (``batching``, ``limits``,
    ``request``, like ``static_analysis`` and ``risk``), so a reader names the
    group it depends on: ``cfg.batching.max_input_tokens``. Every surface that
    sets config still speaks the flat keys (``max_input_tokens: 40000`` in
    ``.lgtmaybe.yml``, ``lgtmaybe config set``, CLI flags, Action inputs,
    ``ReviewConfig(max_input_tokens=...)``): ``_lift_groups`` moves each into
    its group before validation. ``flat_fields`` is that flat key set.
    """

    provider: Provider
    model: str
    api_base: str | None = None
    # Severity floor: findings below this are dropped before posting. Defaults to
    # `low` (not `info`) so pure-info narration — a finding that merely restates
    # the diff ("X was removed") — never reaches the PR. Raise it to `medium` for
    # a weak/fast model that still over-reports.
    min_severity: Severity = Severity.low
    # Stricter floor applied only to UNANCHORED findings — ones whose verbatim
    # anchor matched no changed line, so the engine could not place them. A failed
    # anchor is a low-confidence signal (a weak model miscounting), so only a
    # high/critical guess is worth surfacing (demoted to the review body, never
    # posted on a line we can't stand behind); anything weaker is dropped.
    unanchored_min_severity: Severity = Severity.high
    # Merge-gate threshold. When set, after posting the review the GitHub adapter
    # creates a Check Run whose conclusion is `failure` if any surviving finding
    # is at or above this severity or the review is incomplete, else `success`
    # — so a team can make lgtmaybe a required check in branch protection.
    # Enforcement rides the Check Run, never PR approval state (lgtmaybe never
    # sets approval state). None (default) = off, non-breaking: no check run is
    # created. When set, a review is never narrowed to the commits since the
    # last one (see `incremental`).
    fail_on: Severity | None = None
    # Grouped settings, each also settable by its flat key. `default=` (not
    # default_factory) so the defaults reach the JSON schema the config
    # reference renders, as with `risk` and `static_analysis`.
    batching: BatchingConfig = Field(default=BatchingConfig())
    limits: LimitsConfig = Field(default=LimitsConfig())
    request: RequestConfig = Field(default=RequestConfig())
    # Extra output can cost up to 49,152 tokens per truncated lens call.
    retry_raised_ceiling: bool = False
    # Mid-review retrieval: let a review LENS defer once for bounded, read-only
    # codebase context. The shared rules tell every lens to hedge or omit a claim
    # that hinges on code outside the diff; with this on it may instead answer
    # `needs` (paths/symbols), and the engine fetches them (redacted, capped at
    # engine.retrieve.MAX_FETCH_FILES files and a quarter of max_input_tokens)
    # and re-runs that one lens with them. Bounded to ONE extra call per (batch,
    # lens) — which is exactly why it defaults OFF: a weak model defers
    # constantly and the recall win is unmeasured. Needs an injected file reader
    # (the GitHub gateway, or the local worktree), and reuses the same read-only
    # fetch path reflection's deferral uses. See docs/how-to/reduce-review-cost.md.
    mid_review_retrieval: bool = False
    # Related-test discovery: find the existing test files that reference the
    # functions the diff changes (ast-grep names the changed functions in the head
    # text, then searches the trusted corpus, the base checkout or the local
    # worktree, for test files using those names) and show them, redacted and
    # capped at engine.related_tests.MAX_RELATED_TEST_FILES files, to the tests
    # lens and to reflection. A coverage finding about them is then verifiable
    # instead of pruned as unseen. On by default where a trusted corpus exists.
    related_tests: bool = True
    # Feature-completeness review: when the diff adds a member to a set (an enum
    # value, a constant in a group, a key in a literal mapping), find the
    # unchanged files in the trusted corpus (the base checkout or the local
    # worktree) that name most of the set's other members but not the new one,
    # and ask one focused call whether each needs the new member. On by default
    # and gated on evidence: a PR that adds no member, or whose member no file
    # lists, makes no call and sends no bytes. Its findings post in the review
    # body, at most `medium` and at most three per review. A forge with no base
    # checkout (GitLab, Gitea, Azure DevOps) skips it silently. Listing
    # `categories` without `feature-completeness` turns it off too.
    feature_completeness: bool = True
    # Cross-file symbol resolution during reflection: when the auditor defers a
    # finding because it needs to see a SYMBOL (function/class/type) defined outside
    # the diff, ast-grep locates that symbol's file in the corpus (the local
    # worktree, or a checkout of the trusted base branch) so the auditor re-judges
    # with the real definition instead of guessing. Needs the ast-grep binary (a
    # bundled dependency) and a corpus; degrades to the path-only fetch otherwise.
    symbol_resolution: bool = True
    # Run the self-reflection pass that filters low-confidence findings. Disable
    # it (--no-reflect) when a weaker model drops valid findings during reflection.
    reflect: bool = True
    # Model used for the self-reflection (false-positive audit) pass. None falls
    # back to `model`. Point it at a stronger model so a weaker reviewer's findings
    # get audited by a better judge. Same provider/credentials as `model` — only
    # the model id changes (the provider client is built once).
    reflect_model: str | None = None
    # Model to re-run a call on when `model` cannot answer it. The last rung of
    # the truncation ladder — tried only after the remedy the token counts
    # actually named has been tried on `model` itself (a smaller payload, or a
    # lower `reasoning_effort`) — and the adapter's own rescue for any other
    # failure. Same provider/credentials as `model`; only the model id changes.
    #
    # Here rather than only on the CLI/Action because it describes the review,
    # not one invocation of it: "this model, that one when it fails" is a policy
    # a repo holds. `--fallback-model` still wins, like `--api-base` does.
    #
    # This is the routing rule worth reaching for before one keyed on diff size.
    # Truncation does not track size — measured on this repo, a fifteen-line diff
    # truncates at the same ceiling as a large multi-file one, because the ceiling
    # goes on THINKING (see `reasoning_effort` above) — so a size threshold sends
    # the strong model to the diffs that were already fine. A fallback is keyed on
    # the failure itself, and costs the second model nothing until one happens.
    fallback_model: str | None = None
    # Human language for the reviewer's prose. When set, finding `title`/`body`
    # (and the describe/diagram prose) are written in this language, while the
    # structural fields (`path`, `line`, `side`, `severity`, `anchor`) and the
    # `suggestion` code stay untranslated. None (default) = English, and emits
    # the pre-language prompts byte-for-byte (the prompt-cache contract depends
    # on that default staying stable).
    language: str | None = None
    # Declarative finding post-processing, applied in order just before
    # posting: each rule's match (path glob / category / title substring /
    # severity floor, ANDed) selects findings and its action drops them or
    # remaps their severity. A safe alternative to arbitrary user hooks — no
    # user code ever runs. Empty (default) = no post-processing.
    finding_rules: list[FindingRule] = Field(default_factory=list)
    # Directory-scoped review instructions and context files: each rule's path
    # globs select the files it applies to (empty = everywhere), its
    # `instructions` are handed to every lens reviewing a batch that touches
    # them, and its `context_files` are read from the checked-out workspace and
    # included alongside. Both are trusted configuration (on
    # pull_request_target the workspace is the base branch, never the PR head).
    # Empty (default) = one uniform review across the whole repo. YAML-only,
    # like finding_rules and extra_lenses.
    directory_rules: list[DirectoryRule] = Field(default_factory=list)
    # Declared co-change rules: when a changed file matches a rule's `when`
    # glob and no changed file matches any of its `expect` globs, the review
    # reports it as one deterministic finding in the review body (category
    # `scan:co-change`, the rule's `severity`). No model call. Judged on the
    # whole pull request, so an incremental run counts earlier commits; a PR
    # that only deletes `when` files breaks nothing. Trusted config only.
    # Empty (default) = no check. YAML-only, like finding_rules.
    co_change: list[CoChangeRule] = Field(default_factory=list)
    # Spec lens: when the repository drives its work from a committed
    # specification (OpenSpec, GitHub Spec Kit, Kiro), check the diff against the
    # spec it is delivering — requirements it falls short of, task-list entries
    # it ticks off without doing, and behaviour the spec never covers. On by
    # default, but gated on DETECTION: with no spec matching this PR and no
    # linked issue, the lens is dropped before the fan-out, so such a PR pays no
    # call and no prompt bytes. When it does run it is a lens of its own (a sixth
    # call under the fast preset). A linked issue is one of the PR's own repository
    # that it closes or says it is part of (GitHub, GitLab and Gitea, three at
    # most): the lens checks that the change gives the results the issue expects.
    # False turns off both, and no issue is read.
    spec_review: bool = True
    # Extra directory globs to search for specs, for a house layout the three
    # known systems do not describe (e.g. `docs/rfcs/*`). Each match is treated
    # as a spec directory. YAML-only, like directory_rules.
    spec_paths: list[str] = Field(default_factory=list)
    # Custom template for the review summary line. Placeholders: {count}
    # (findings posted), {provider}, {model}, {version} (the running lgtmaybe
    # release), {risk} (the risk-of-change segment), {stack} (the PR's layer in a
    # stack of pull requests) and {temperature} ("temperature not sent" when the
    # route dropped the configured temperature); the last three are empty when
    # there is nothing to say. None (default) keeps the built-in
    # line, which names all of them; a template that fails to format falls back
    # to it too.
    summary_template: str | None = None
    # PR labels (every forge whose adapter claims `SupportsLabels`): attach a
    # review-effort/1-5 size estimate, a possible-security-issue flag when a
    # high/critical security-lens finding posts, and a consider-splitting hint
    # when the diff sprawls across many unrelated top-level directories.
    # Derived entirely from data the review already computes — no extra model
    # calls. Best-effort (a label failure never fails the review). Default off.
    pr_labels: bool = False
    # Description section of the change overview: title, change type, summary,
    # per-file walkthrough, and (when the PR states an intent) an intent check,
    # from its own model call. Heads the overview comment `auto_diagram` posts,
    # so it refreshes on every push rather than only on open. Best-effort — a
    # describe failure renders an "unavailable" line and never blocks the rest.
    # Default on. `/describe` posts its own standalone comment regardless.
    auto_describe: bool = True
    # Auto-diagram: posts the change overview — description, High Impact Areas,
    # a Mermaid flowchart of the components the PR touches and a sequence
    # diagram of the run-time flow it alters (each with a text rendering) — when
    # a PR is opened, reopened, or updated. One comment, updated in place on
    # later pushes and /diagram runs. A required completion step: its diagram
    # call failing leaves the head incomplete, so a re-run redoes it. Default on
    # — no yaml needed; set false to opt out of the whole overview.
    auto_diagram: bool = True
    # High Impact Areas section of the change overview: the changes a reviewer
    # must not miss — infrastructure, security posture, production-outage risk,
    # data migrations, backups and recovery, compatibility, observability,
    # dependencies, cost, compliance. Its own model call, grounded by
    # deterministic path signals which also floor the output, so a sensitive
    # file is named even when the model says nothing about it. Best-effort.
    # Default on; set false to drop the section and its call.
    high_impact: bool = True
    # Model used for the High Impact Areas call. None falls back to `model`. The
    # section is one call per overview, so a stronger model here costs far less
    # than moving the whole review to it. Same provider/credentials as `model`.
    high_impact_model: str | None = None
    # Risk of change: a deterministic low/medium/high/critical verdict with its
    # reasons, on the summary line, in the change overview and (with
    # `pr_labels`) as a `risk/<level>` label. See `RiskConfig`.
    risk: RiskConfig = Field(default=RiskConfig())
    # What the repository is (stage, domain, notes) — calibrates defaults and
    # adds one trusted paragraph to the review preamble. See `ProjectProfile`.
    # YAML-only, like directory_rules.
    project: ProjectProfile = Field(default_factory=ProjectProfile)
    # Two-stage triage routing: when set, this cheap model runs FIRST over the
    # compressed per-file diffs, skipping files that plainly need no review
    # (pure formatting, trivial renames, generated content that slipped the
    # filter) and ranking the rest by risk — the strong `model` then reviews
    # only the survivors, riskiest first. A deterministic floor always
    # escalates security-relevant files (auth/crypto/IaC/CI paths, security
    # tokens in the patch, static-analysis hits, large hunks) — triage can
    # never skip them. Same provider/credentials as `model` (an all-ollama
    # setup pays nothing). None (default) disables triage entirely.
    # Trade-off: cheaper reviews at the risk of the triage model under-rating
    # a subtle file; the floor + review-when-unsure prompt bound that risk.
    triage_model: str | None = None
    # Drop findings the reflection auditor scores below this confidence (0-10).
    # Default 5: on the Dec 2026 benchmark re-score, findings scored 4 or less
    # were 43% precise on small changes and 6% on large diffs. 0 disables
    # numeric filtering — reflection then prunes only via its keep/drop
    # verdicts. Findings the auditor keeps but doesn't score always survive
    # the threshold, and `reflect: false` scores nothing, so drops nothing.
    min_confidence: int = Field(default=5, ge=0, le=10)
    # Drop findings the reflection auditor marks `broad` (the fix needs a
    # redesign, an infrastructure or contract change, or verification the diff
    # cannot give), except intent, spec and feature-completeness findings,
    # whose true positives are mostly broad by nature. The summary names every
    # drop. Measured on the Dec 2026 benchmark re-score, broad findings were 9%
    # precise on large diffs. No-op under `reflect: false` (nothing is marked
    # broad). Default on; set false to post them in "Broader observations".
    drop_broad_findings: bool = True
    # Finding fingerprints to permanently suppress — a team dismissing a known-fine
    # pattern. Each entry is a finding_fingerprint(path, title) hex id (surfaced in
    # the inline comment's hidden marker). Findings matching one are dropped before
    # reflection and posting. Set it in .lgtmaybe.yml; an inline `# lgtmaybe: ignore`
    # comment on (or just above) a flagged line suppresses that finding too, unless
    # it is a high/critical security finding (the pragma is PR-authored text).
    ignore_fingerprints: list[str] = Field(default_factory=list)
    # Feedback learning (GitHub posting only): on a re-run, suppress a finding a
    # human reacted 👎 (thumbs-down) to on its inline comment last time. The 👎
    # reactions live on GitHub and are re-read each run (no new persistence); a
    # downvoted finding's fingerprint is merged into ignore_fingerprints and
    # dropped before reflection and posting. Resolving a thread is NOT a suppress
    # signal — that means "fixed" and is handled by resolve-on-fix. Default on.
    learn_feedback: bool = True
    # Static-analysis fusion: run installed deterministic linters (ruff,
    # bandit, semgrep-with-local-rules) over the changed files and feed their
    # findings into the lens prompts as untrusted hints to confirm or discard.
    # Default off — see StaticAnalysisConfig.
    static_analysis: StaticAnalysisConfig = Field(default=StaticAnalysisConfig())
    # Commit-scoped incremental review: on a re-run, review only the diff of
    # the commits pushed since the last completed review (read back from a
    # hidden watermark in the summary comment) instead of the whole PR.
    # None means auto: on when the GitHub Action is triggered by a synchronize
    # push and for every `gitlab-ci` merge request pipeline, off everywhere else
    # (a from-scratch review is always full). Falls
    # back to a full review when there is no watermark, the branch was
    # force-pushed/rebased, or the compare fails. Findings on files outside
    # the increment stay open — they are only resolved when a run that
    # re-reviewed their file no longer produces them. `/review full` forces a
    # full re-review on demand. With `fail_on` set the whole PR is reviewed
    # whatever this says, because the check run is a verdict on the PR head.
    incremental: bool | None = None
    # Auto-resolve a previously-posted review conversation once its finding is
    # fixed: on a re-run, when a finding lgtmaybe flagged is no longer produced
    # and the code under it changed (GitHub's outdated flag, or the file compared
    # on hosts without one), lgtmaybe resolves the conversation. GitHub, GitLab,
    # Azure DevOps and Gitea 1.26+; ignored by the local CLI review, which has no
    # conversations to resolve.
    resolve_fixed: bool = True
    # Call-count preset (see ReviewPreset): `fast` (default) covers all ten
    # everyday categories in five calls, one per concern — security,
    # correctness, code health, artefacts, architecture — the same five on
    # every provider; `full` runs one call per lens. An explicit `categories`
    # list overrides it.
    preset: ReviewPreset = ReviewPreset.fast
    # Review lenses to run. Each is asked in its own concurrent LLM call and the
    # findings are merged + deduped. Defaults to all of them (grouped per the
    # preset above); narrowing it to an explicit list disables the preset
    # grouping and runs exactly those lenses, one call each. `default=` (not
    # default_factory) on purpose: pydantic copies it per instance, and only a
    # plain default reaches the JSON schema that docs/generate_reference.py
    # renders.
    categories: list[ReviewCategory] = Field(default=list(ReviewCategory))
    # User-defined ("BYO") lenses run alongside the built-in categories — each
    # fans out as its own focused call and merges into the same findings. Loaded
    # from .lgtmaybe.yml (inline) or skill files via the loader's `lens_paths`.
    extra_lenses: list[CustomLens] = Field(default_factory=list)
    # Constrain model output to the findings JSON schema via litellm
    # response_format (provider-native JSON mode). Keeps models from returning
    # prose/reasoning instead of findings. Disable for a model/provider that
    # doesn't support it (the lenient parser is the fallback).
    structured_output: bool = True
    # When a review call's reply can't be parsed into findings, send the reply
    # back once — with the schema, without the diff — asking for it in the
    # required shape. A model that answered with real review in the wrong
    # wrapper has done the work and is billed for it either way; without this
    # all of it is discarded. Costs nothing on a healthy run: it fires only on a
    # call that already failed and already returned nothing. Bounded to one
    # attempt, never recursive, and it can only ever add findings.
    repair_unparseable: bool = True
    # Last resort when a reply won't parse AND the cheap reformat above couldn't
    # fix it: re-run that one lens without response_format, on the theory that
    # provider-native schema enforcement is what broke a reply the prompt would
    # otherwise have got right (the prompt asks for JSON regardless, and the
    # parser is lenient). Bounded to one re-run per (batch, lens), never
    # recursive, and only offered to a call that actually sent the schema — so a
    # run with structured_output off pays nothing and never re-sends an
    # identical request. A re-run that works marks the model, so later calls
    # skip the schema instead of failing the same way.
    retry_without_schema: bool = True

    @model_validator(mode="before")
    @classmethod
    def _lift_groups(cls, data: Any) -> Any:
        return _lift_flat_keys(data) if isinstance(data, dict) else data

    @classmethod
    def flat_fields(cls) -> dict[str, FieldInfo]:
        """Every flat config key and its field: the top-level fields, with each
        group replaced by its members. What a key-by-key surface (the user
        store, the Action inputs) enumerates and coerces against."""
        fields: dict[str, FieldInfo] = {}
        for name, info in cls.model_fields.items():
            group = _CONFIG_GROUPS.get(name)
            fields.update(group.model_fields if group is not None else {name: info})
        return fields

    def model_copy(self, *, update: Mapping[str, Any] | None = None, deep: bool = False) -> Self:
        # model_copy skips validation, so a flat grouped key would become an
        # orphan attribute no reader looks at. Make the caller name the group.
        for key in update or {}:
            if key in _GROUP_OF_FLAT_KEY:
                group = _GROUP_OF_FLAT_KEY[key]
                raise ValueError(
                    f"{key!r} lives under {group!r}: update it with "
                    f"model_copy(update={{{group!r}: cfg.{group}.model_copy(update=...)}})"
                )
        return super().model_copy(update=update, deep=deep)

    @model_validator(mode="after")
    def _apply_project_stage(self) -> ReviewConfig:
        # Only a default moves: a floor the user set is theirs, whatever the stage.
        if self.project.stage == "prototype" and "min_severity" not in self.model_fields_set:
            self.min_severity = Severity.medium
        return self

    @model_validator(mode="after")
    def _lens_ids_are_unique(self) -> ReviewConfig:
        ids = [lens.id for lens in self.extra_lenses]
        if len(ids) != len(set(ids)):
            raise ValueError("extra_lenses ids must be unique")
        return self
