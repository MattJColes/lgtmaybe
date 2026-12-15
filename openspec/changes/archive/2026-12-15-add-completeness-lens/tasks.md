# Tasks

TDD throughout: each task's test is written first and seen failing before the
code that passes it.

## 1. Config Surface

- [x] 1.1 Add `ReviewCategory.feature_completeness` and `ReviewConfig.feature_completeness: bool = True`; verify `tests/test_models.py` covers the default, `extra=forbid`, and that the default `categories` list now includes `feature-completeness`
- [x] 1.2 Load `feature_completeness:` from `.lgtmaybe.yml`, add `--feature-completeness/--no-feature-completeness` to the CLI and the `feature_completeness` input to `action.yml` with `INPUT_FEATURE_COMPLETENESS` wiring; verify CLI and loader tests show each reaches `cfg.feature_completeness` and an empty input keeps the default
- [x] 1.3 Regenerate `docs/reference/config.md` with `docs/generate_reference.py`; verify `tests/docs/test_reference_fresh.py` passes

## 2. Member Detection

- [x] 2.1 Add a `containers` entry to `_LangSpec` in `engine/astgrep.py` and a rule builder that returns each container's member names and spans; verify one test per language (in `tests/engine/test_feature_completeness.py`) (Python class body and dict keys, TS/TSX/JS enum and object keys, Go const block, Java enum, Rust enum, Ruby hash keys) against real ast-grep
- [x] 2.2 `feature_completeness.new_members(diff, file_contents)` returning each added member with its container, file, line, string value and siblings; verify tests in `tests/engine/test_feature_completeness.py` for every scenario under "New set members are detected deterministically", including the two-sibling container, the modified value and a test-file container
- [x] 2.3 Spelling expansion (as written, snake, kebab, SCREAMING, camel, Pascal, identifier-like string value) and the boundary match; verify table-driven tests including `fallback_model` ↔ `fallback-model` ↔ `FALLBACK_MODEL` and a negative where the name is a substring of a longer identifier

## 3. Sibling-Site Discovery

- [x] 3.1 Bounded corpus walk with the D3 skips and caps; verify tests on a `tmp_path` tree that `.git`, lockfiles, vendored files, test files, changelogs, oversize files and changed files are never read, and that injected low caps stop the scan and log
- [x] 3.2 Site qualification and ranking (D4 coverage bar, 4 per member, 8 per review, 25-file genericity skip); verify tests for every scenario under "Sibling sites are unchanged files that name most siblings but not the member" and "Discovery is bounded and degrades to silence"
- [x] 3.3 Any exception in discovery yields no evidence; verify a test where the reader raises and the review completes with byte-identical prompts
- [x] 3.4 Exclude the whole PR's changed files under incremental review: check whether `PRContext.changed_files` is already whole-PR; if not, carry the full list on `PRContext` beside `co_change`; verify the "a site fixed in an earlier commit" scenario in a CLI-level test

## 4. Evidence Block And Injection Hardening

- [x] 4.1 Add the `SITES` family to `injection._FAMILIES` and `wrap_sibling_sites` with its preamble; verify `tests/engine/test_injection.py` covers a forged `===SITES_END===` and a forged `DIFF_START` inside an excerpt, and that every other family's forged markers are neutralised inside SITES
- [x] 4.2 Build the manifest and numbered, merged, redacted excerpts within `max_input_tokens // 8`, shrinking then omitting sites that do not fit; verify tests that a secret in an excerpt is redacted (`tests/engine/test_redact.py` pattern), that an over-budget site shrinks to sibling lines, and that a site that still cannot fit is absent from the block

## 5. Lens And Prompt

- [x] 5.1 Write `_FEATURE_COMPLETENESS_SECTION` and its worked example with a real hunk header in `engine/prompt.py`; verify `tests/engine/test_prompt.py` asserts the section's bar (explicit per-sibling handling, stay silent on default branch / subset / history / unsure, `medium` cap, `failure_scenario` required, empty answer expected) and the example's hunk header
- [x] 5.2 Gate the lens in `lenses._build_lenses` on evidence and the switch under every preset, with `_Lens.only_paths`; verify `tests/engine/test_preset.py` shows `fast` is still five calls with no evidence, six with evidence (the architecture lens made `fast` five since this was written), and `full` adds the call only with evidence
- [x] 5.3 Add the feature-completeness stage in `engine/stages.py` (after related tests, before batching, so the budget reserves room) and skip the lens per batch in the call builder when `only_paths` misses the batch; verify `tests/engine/test_stages.py` and an engine test with two batches where only the batch holding the member file makes the call, and that the shared prefix is byte-identical with and without the lens
- [x] 5.4 Name `feature-completeness` in the lenses marker only when it ran; verify a `tests/engine/test_notices.py` case for both shapes

## 6. Gate, Reflection And Caps

- [x] 6.1 Route feature-completeness findings around the diff snap through the D8 gate (path in evidence, anchor matches a shown excerpt line, `anchored=False`, floor exemption, severity clamp); verify tests for every scenario under "Feature-completeness findings pass a deterministic gate" except the cap
- [x] 6.2 Pass the SITES block to reflection only when a feature-completeness finding is audited, add the reflection rule, and apply `FEATURE_COMPLETENESS_MIN_CONFIDENCE = 7`; verify `tests/engine/test_reflect.py` covers zero bytes without a feature-completeness finding, the deliberate-subset drop via a stubbed verdict, the confidence-6 drop and the `--no-reflect` path
- [x] 6.3 Cap at `MAX_FEATURE_COMPLETENESS_FINDINGS = 3` after reflection and name the cut in the summary; verify the "five confirmed sites" scenario and that the cap notice reads in plain words
- [x] 6.4 Confirm `feature-completeness` is absent from `conflicts.PRECEDENCE` and `OPPOSED`; verify a `tests/engine/test_conflicts.py` case that a feature-completeness finding near a ponytail finding is never dropped by arbitration

## 7. Evals

- [x] 7.1 Add `evals/fixtures/incomplete-feature/` (diff adding an enum member, `repo/` with a factory map and a docs table missing it, a generic loop and a deliberate-subset list that must stay silent as `forbidden`); verify `tests/evals/test_fixtures.py` loads it and maps it to the feature-completeness lens
- [x] 7.2 Add `evals/fixtures/complete-feature/` (every site updated in the diff, plus a new dataclass field whose siblings co-occur in one serialiser that does not need it) with any feature-completeness finding `forbidden`; verify the fixture test loads it
- [x] 7.3 (deferred by the maintainer to the 4.0.0 release benchmark run) Run `python -m evals.run` on the canonical benchmark models for both new fixtures plus `clean-change`, `cross-file-fp` and `unshown-code-fp`; verify all three gate bars pass, and record input-token cost with the lens on and off in `docs/how-to/reduce-review-cost.md`. If precision fails, tighten D4 constants or restrict Python containers (design Risks) before merging, never the default

## 8. Docs And Specs

- [x] 8.1 Write `docs/explanation/feature-completeness.md` (with a meta description) covering what counts as a site, the conservative gates, forge support and the switch; add the lens to `docs/explanation/what-gets-reviewed.md`; add "sibling site" to `docs/reference/glossary.md`; verify `tests/docs/test_readability.py` passes and `uv run --group docs mkdocs build --strict` succeeds
- [x] 8.2 Regenerate `docs/llms.txt` and `docs/llms-full.txt` with `uv run python docs/generate_llms_txt.py`; verify `tests/docs/test_llms_txt_fresh.py` passes
- [x] 8.3 Add a feature-completeness entry to AGENTS.md under Lenses (where it lives, switch and default, the gate rule that must not break); verify `tests/test_code_quality.py` and any AGENTS.md checks pass
- [x] 8.4 Add `openspec/specs/feature-completeness/anchors.yml` binding each anchor id to one code location, and the `hardening.wrap-sibling-sites` rule to `openspec/specs/hardening/anchors.yml`; verify `uv run pytest tests/specs -q` passes after sync

## 9. Integration

- [x] 9.1 Run `uv run pytest -q` with `PYTHONWARNDEFAULTENCODING=1`, `uv lock --check` and ruff; verify all pass on Linux, and on Windows CI via the PR
- [x] 9.2 (deferred by the maintainer to the 4.0.0 release benchmark run) Run `lgtmaybe review` locally against a branch that adds a `Provider` member without its factory entry; verify the review body carries one feature-completeness finding naming the factory file and line

## Workflow follow-up

- Delta specs synced into `openspec/specs/` in #947; change archived after merge.
- After the release that ships the lens, run the `breadth-validated-v2` benchmark suite, which holds the feature-completeness cases (MattJColes/lgtmaybe-benchmarks #145), on the leaderboard models. Its cases assume this design's thresholds (three siblings, three-quarters co-occurrence, spellings), so a change to those needs a matching benchmark case review.
