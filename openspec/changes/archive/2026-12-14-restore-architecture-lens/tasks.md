# Tasks

## 1. Category and Config

- [x] 1.1 Write failing tests: `ReviewCategory.architecture` exists, a config listing `architecture` selects it with no warning, and a custom lens with id `architecture` fails validation naming the collision (`tests/core/`, `tests/config/`); confirm they fail for the expected reason
- [x] 1.2 Add the enum member and remove `_RETIRED_CATEGORY` and its shim from `config/loader.py`; verify the 1.1 tests pass and `uv run pytest tests/core tests/config` is green
- [x] 1.3 Regenerate `docs/reference/config.md` and the `ReviewConfig` schema snapshot; verify `tests/docs/test_reference_fresh.py` passes

## 2. Prompt and Fast Preset

- [x] 2.1 Write failing `tests/engine/test_prompt.py` tests: the section covers the three checks and names none of misplaced responsibility, sharp edges or SOLID principles; it requires both ends shown, the one-sentence change scenario, omit-don't-hedge and one finding per crossing; its example has a real hunk header and a matching category; `failure_scenario` is null; the section names no other lens
- [x] 2.2 Write failing `tests/engine/test_preset.py` and `test_engine.py` tests: `fast` makes five calls whatever the worker count, and the shared preamble is byte-identical to before this change
- [x] 2.3 Add `_ARCHITECTURE_SECTION` (about half the 2.x length) and the trimmed Stripe example to `engine/prompt.py`, register the lens in `engine/lenses.py` and the fast groups, and set its severity ceiling to `medium`; verify 2.1 and 2.2 pass
- [x] 2.4 Add an ast-grep rule for the `prompt.architecture` anchor in `openspec/specs/prompt-and-lenses/anchors.yml` that matches the `_ARCHITECTURE_SECTION` assignment once; verify `uv run pytest tests/specs -q` resolves it
- [x] 2.5 Update `docs/explanation/what-gets-reviewed.md` (Architecture section, five-call counts, When Lenses Disagree) and `ATTRIBUTION.md`; verify `uv run pytest tests/docs` passes, including readability

## 3. Reflection, Gates and Arbitration

- [x] 3.1 Write failing `tests/engine/test_reflect.py` tests: the carve-out protects an architecture finding when both ends are in front of the auditor and not otherwise, and an unparseable verdict still keeps everything
- [x] 3.2 Write failing tests that architecture findings with null `failure_scenario` pass the eligibility gate (`test_engine.py`) and that a medium ceiling clamps a `high` (`test_severity_ceiling.py`)
- [x] 3.3 Write failing `tests/engine/test_conflicts.py` tests: `PRECEDENCE` places architecture after tests and before complexity, `OPPOSED` contains `{ponytail, architecture}`, and the backstop drops a nearby ponytail cut beside an architecture finding
- [x] 3.4 Update `engine/reflect.py`, the failure-scenario exempt set and `engine/conflicts.py`; verify 3.1 to 3.3 pass, then add architecture back to the arbitrate stage in `docs/explanation/architecture.md` and to the `pack:design` row in `docs/how-to/add-a-custom-lens.md`

## 4. Eval Fixture

- [x] 4.1 Write failing `tests/evals/test_fixtures.py` coverage for an `architecture` fixture, then add `evals/fixtures/architecture/` with two planted catches (domain imports adapter; override raises where its shown base says it does not) and three `forbidden` traps (single-caller seam, Liskov against an unshown base, misplaced-responsibility nit on a correct change); verify `uv run pytest tests/evals` passes

## 5. Counts and Docs

- [x] 5.1 Update four-to-five and nine-to-ten counts in `README.md`, `AGENTS.md`, `ARCHITECTURE.md`, `DEVELOPMENT.md`, `action.yml`, `--preset` help, the docs homepage and the how-tos; verify `grep -rn "four calls\|nine everyday\|nine categories"` returns nothing stale and `uv run pytest tests/docs tests/cli` passes
- [x] 5.2 Regenerate `docs/llms.txt` and `docs/llms-full.txt` with `uv run python docs/generate_llms_txt.py`; verify `tests/docs/test_llms_txt_fresh.py` passes and `mkdocs build --strict` succeeds

## 6. Integration Checks

- [x] 6.1 Run the full `uv run pytest`, `ruff check`, `ruff format --check`, `mypy` and `uv lock --check`; confirm a clean result
- [x] 6.2 Fold the deltas into `openspec/specs`, then verify `uv run pytest tests/specs -q` and `npx -y @fission-ai/openspec@latest validate --specs` pass
- [x] 6.3 (Maintainer, live model) Run `python -m evals.run --provider … --model … --fixtures architecture clean-change cross-file-fp unshown-code-fp counter-advice` and record parse rate, recall and clean status on the PR
- [x] 6.4 (Maintainer, live model) In `lgtmaybe-benchmarks`, run `breadth-validated-v2` (MattJColes/lgtmaybe-benchmarks#144) on one model against the last release and again with `--lgtmaybe` pointing at this branch's build, then `uv run bench compare --baseline … --variant …`; record architecture recall, false positives on the seven `*-design-clean-v1` cases and the other clean cases, tokens and time on the PR
- [x] 6.5 Decide from 6.3 and 6.4: keep the lens in `fast` if the clean bar holds, clean-change false positives do not rise and both planted catches are found; otherwise move it out of `fast` to opt-in and record why in the PR

Tasks 6.3 to 6.5 moved to the 4.0.0 release: the maintainer runs the evals and `breadth-validated-v2` against the released build and keeps the lens in `fast` unless those results say otherwise.

## Workflow follow-up

- Archive the change once 6.5 is decided and the PR merges. Task 6.2 already folded the deltas into `openspec/specs`, so archive with `--skip-specs`.
- Close task 4.2 of `remove-architecture-lens` with a pointer to the 6.3 results.
