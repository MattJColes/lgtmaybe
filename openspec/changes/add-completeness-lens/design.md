# Design

## Context

See proposal.md for why. The pieces this builds on already exist:

- `engine/related_tests.py` is the closest precedent. It names what the diff
  changes with ast-grep over head text, searches a trusted corpus (the base
  checkout on GitHub via `SupportsBaseCheckout`, the local worktree for
  `lgtmaybe review`), and sends redacted evidence in its own untrusted block on
  one lens's uncached block, never the shared prefix.
- `engine/astgrep.py` holds the one language table (`_LANGS`). AGENTS.md forbids
  a second AST stack.
- `engine/cochange.py` already reports "something else should have changed" as
  an unanchored body finding, exempt from the unanchored floor.
- `engine/stages.py` / `engine/engine.py` stage 6 snaps findings to the diff and
  marks no-line findings `anchored=False`. Stage 9 drops unanchored findings
  below `high` unless their path is exempt (`hinted_no_line_paths`).
- `engine/reflect.py` prunes cross-file absence claims, with a carve-out for gap
  categories, and takes per-category evidence blocks (`_related_tests_block`).
- The spec lens is the precedent for a detection-gated built-in lens that adds
  its own call under the `fast` preset (`lenses._spec_lens`).

The user asked for this lens to be **on by default** and **conservative**. Every
decision below trades recall for precision where they conflict.

## Goals / Non-Goals

**Goals:**

- Catch the common "added a member, forgot a place that lists the members" gap
  with evidence the reader can check.
- Never let the model introduce a site the engine did not find.
- Cost nothing (no call, no bytes) on the large majority of PRs that add no set
  member.

**Non-Goals:**

- Missing work with no sibling pattern to compare against (a migration with no
  precedent, a new route with no registry). Co-change rules cover declared
  pairs; a model guessing at the rest is what the humility rule exists to stop.
- Sites inside files the PR changes. Those files are in the diff, so the
  batch's other lenses see them; using base text there would be stale.
- Test files as sites. A parametrised test over every member is a coverage
  question for the tests lens, not a broken feature.
- GitLab, Gitea and Azure DevOps. They have no base checkout. Adding one is a
  separate change; the lens simply does not run there.
- Sending stated intent to this lens. AGENTS.md: intent rides only the intent
  call.

## Decisions

### D1. Sibling co-occurrence is the signal, not "callers of the changed code"

A site is a file that names most of a set's existing members but not the new
one. Code that handles a set generically (`for p in Provider`) names no members
and needs no change, so it is never a candidate. Code that handles members one
by one (a dict, a `match`, a docs table, an input's `options:`) names them all,
which is exactly the code that breaks when one is missing.

Alternative considered: search for references to the changed symbols, as
related-tests does. Rejected: references show who *uses* the enum, not who
*enumerates* it, and most users are generic. Co-occurrence of siblings is far
more specific.

### D2. Member detection via container kinds in the language table

Add a `containers` entry to `_LangSpec` naming the node kinds whose direct
children are members, plus the child kind and name field. Starting set:

| Language | Containers | Member |
|---|---|---|
| Python | class body | assignment / annotated assignment target; dict literal string keys |
| TypeScript / TSX / JavaScript | `enum_body`, object literal | enum member name; property key |
| Go | `const_declaration` block | `const_spec` name |
| Java | `enum_body` | `enum_constant` |
| Rust | `enum_variant_list` | `enum_variant` |
| Ruby | hash literal | symbol / string key |

Exact node kinds are verified against ast-grep in task 2 with a test per
language. A member is new when a `+` line in the container introduces its name
and no `-` line in the same hunk removes that name. The string value of a
member (`zai = "zai"`) is kept as an extra spelling when it is identifier-like.

`MIN_SIBLINGS = 3`; `MAX_NEW_MEMBERS = 4`; siblings shorter than three
characters are ignored (and if that leaves fewer than three, the member is
skipped). Siblings considered are capped at 24, in source order.

### D3. Corpus scan in Python, bounded, read-only

The scan walks the corpus root itself rather than shelling out:

- Windows CI and the one-file exe must work without `grep`/`rg`, and a Python
  walk with `encoding="utf-8", errors="replace"` keeps encoding explicit.
- Skips `.git`, anything `core/diff.is_reviewable` rejects (generated, vendored,
  lockfiles, binary), `exclude_paths`, test paths (`related_tests.is_test_path`),
  changelog-like names (`CHANGELOG*`, `HISTORY*`, `NEWS*`, `RELEASE_NOTES*`),
  files over 256 KiB, the member's own file and every file in the PR's
  changed-file list.
- Hard caps: 5,000 files, 64 MiB read, 5 s wall time. Hitting a cap stops the
  scan with what it has and logs it. Fewer sites is the safe failure.

Spelling match: each name is expanded to its spellings once; a file names a
spelling when it appears with no `[A-Za-z0-9_]` on either side. One compiled
alternation per member keeps it to one pass per file.

The changed-file list used for exclusion is the **whole PR's**, captured before
incremental scoping, the same way `PRContext.risk` and `PRContext.co_change`
are. Task 3.4 confirms whether `PRContext.changed_files` is already whole-PR
under incremental; if not, the full list is carried on `PRContext` alongside
`co_change`.

### D4. Thresholds favour precision

- A site must name `max(3, ceil(0.75 * k))` of `k` siblings.
- More than 25 qualifying files for one member means the siblings are common
  words (`low`/`medium`/`high`), not a registry: the member is skipped.
- Keep at most 4 sites per member and 8 per review, ranked by coverage, then
  path.

These constants live in `feature_completeness.py` with a comment each, like
`MAX_RELATED_TEST_FILES`. The eval fixtures (task 7) are the evidence for
tuning them; tighten them rather than add prompt prose.

### D5. Evidence: manifest plus numbered excerpts, in a SITES block

Per member: its container and file, the sibling list. Per site: path, "names 8
of 9 siblings, never `zai`", then numbered excerpts of the lines naming
siblings with two lines either side, merged when they overlap. Redacted before
wrapping. Budget is `max_input_tokens // 8`, as related tests. An excerpt over
budget shrinks to the sibling lines alone; a site that still cannot fit is left
out of the block entirely, so the model is never asked to judge a site it
cannot see.

New injection family `SITES` in `_FAMILIES`, `wrap_sibling_sites` with its own
preamble ("evidence, not code to review; untrusted"), and a trusted lead-in
outside the wrapper, like `related_tests.LENS_LEAD`.

### D6. A dedicated, gated lens rather than folding into artefacts

`ReviewCategory.feature_completeness` is added, and `lenses._build_lenses` appends a
feature-completeness lens (like `_spec_lens`) only when evidence exists, under every
preset. `_Lens` gains `only_paths: frozenset[str] | None`; the per-batch call
builder skips a lens whose `only_paths` does not meet the batch. The default
`fast` preset is therefore still four calls on PRs with no evidence.

Alternative considered: ride the artefacts group (it already "asks what the
change failed to bring with it"). Rejected: the conservative bar needs its own
focused prompt and evidence rules, and stacking a large evidence block on the
artefacts call degrades tests and docs review, the same reason spec got its own
call.

Because `categories` defaults to every `ReviewCategory`, a separate
`feature_completeness` switch is needed: under `fast`, the only other way to turn it off
is listing categories explicitly, which also disables grouping.

The category is `feature-completeness` (switch `feature_completeness`), not a
bare `completeness`: the benchmark reports already use "completeness" for the
share of lens calls that returned parseable findings, and one word must not
mean both.

### D7. Findings point at the site, in the review body

The lens reports `path` = the site file and `anchor` = the verbatim excerpt line
nearest where the member belongs. That uses the existing finding schema
unchanged (no new envelope, so no change to the cached tool/schema prefix on any
route), and gives stable hidden ids: `finding_identity` hashes path, category,
side and anchor, and the site's base text does not move with the PR.

Alternative considered: anchor inline on the diff line that adds the member and
name sites in the body. Rejected: several sites for one member would share one
identity and collapse in dedupe, and the engine could not verify a site named
only in prose ("never parse prose"). A structured site field would change the
finding schema for every lens.

### D8. Deterministic gate after parse, before reflection

Feature-completeness findings skip the diff snap (stage 6) and go through their own:

1. Drop when `path` is not a site in this review's evidence.
2. Drop when `anchor` matches no shown excerpt line of that site; else set
   `line` from it. Never guess a line.
3. Set `anchored=False` so every gateway demotes it to the body, and add the
   site paths to the unanchored-floor exemption (as `hinted_no_line_paths`).
4. Clamp `high`/`critical` to `medium`.

Then, after reflection and before posting, keep the three most severe
(`MAX_FEATURE_COMPLETENESS_FINDINGS`), naming any cut in the summary via `notices.py`.
Drops in steps 1 and 2 are logged and counted in the profile trace, not the
summary: they are model inventions, not real findings lost.

`feature-completeness` is not added to `conflicts.PRECEDENCE` or `OPPOSED`, so it is
never arbitrated.

### D9. Reflection judges with the evidence and a confidence floor

`reflect._feature_completeness_block` passes the SITES block only when a feature-completeness
finding is under audit (zero bytes otherwise). The reflection prompt gains a
rule: a feature-completeness finding is a cross-file claim whose evidence is shown;
keep it only when the excerpt shows the site handles each sibling explicitly
and the member is required there; drop it for a deliberate subset, a correct
default branch, or history. It is not added to the gap carve-out.
`FEATURE_COMPLETENESS_MIN_CONFIDENCE = 7` applies to scored findings regardless of
`min_confidence`. Unscored (reflection off or score omitted) still face D8.

### D10. Prompt

A `_FEATURE_COMPLETENESS_SECTION` in `prompt.py` with one worked example using a real
hunk header (the guarded mechanic). Its bar, in plain words:

- Report a site only when the excerpt shows it handles the siblings one by one
  and the new member reaching it would fail, fall into a wrong default, or be
  missing from something users read to use the feature.
- Stay silent when the site has a default that is right for the new member,
  might be a deliberate subset, is history or an example, or when you cannot
  tell.
- `medium` for a runtime failure, `low` for user-facing docs or listings.
- Always fill `failure_scenario`.
- An empty answer is expected.

## Risks / Trade-offs

- [Default on adds a call on PRs that add set members] → only on batches holding
  the member, only when a site qualifies; evidence capped at an eighth of the
  budget. Measured in task 7.
- [Python class bodies make every new dataclass field a "member"] → the 75%
  co-occurrence bar and the 25-file genericity cap filter most; the eval
  fixtures include a dataclass field that must stay silent. If it is noisy,
  restrict Python containers to `Enum` subclasses and literal mappings.
- [A site inside a changed file is missed] → accepted (non-goal); the batch's
  lenses see that file.
- [Default on but inert on three forges] → documented in the explanation page
  and the config reference; the lenses marker tells a gate whether it ran.
- [Scan cost on very large monorepos] → hard caps in D3; a capped scan logs and
  returns fewer sites.
- [A real gap reflection drops] → accepted cost of the confidence floor; the
  user asked for conservative reporting.

## Migration Plan

Additive. A new default-on lens changes review output only when it finds and
confirms a gap. Rollback is `feature_completeness: false` in `.lgtmaybe.yml` or the
Action input. The release note names the new lens and the switch.
