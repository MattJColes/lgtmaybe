# Proposal

## Why

Removing the architecture lens in 3.0.0 (#877) left no default check for design decisions that are expensive to reverse. The two cases a diff can show plainly, domain code importing an adapter and an override breaking its base contract, now go unreported unless a team opts into `pack:design` or writes a custom lens. The removal shipped in the same change as the "silence is the expected answer" rule, and the live eval was never run (task 4.2 of `remove-architecture-lens` is still open). So we cannot tell whether the lens itself was noisy or whether the missing worth-raising bar was. This change brings back a much narrower lens and makes its place in the default preset depend on a measured eval, not on judgement.

## What Changes

- **BREAKING**: restore `ReviewCategory.architecture` as a built-in everyday category. A custom lens with id `architecture`, allowed since 3.0.0, now fails validation because it collides with the built-in id.
- **BREAKING**: the `fast` preset makes five calls (security, correctness, code health, artefacts, architecture) instead of four. A review costs about 25% more calls. The shared prompt prefix does not change, so prompt caches still hit. The hidden `lgtmaybe-lenses` marker lists `architecture` again.
- The lens asks one question, "what will this change make hard to change?", and covers only three checks a diff can prove:
  - dependency direction across a boundary the repository already has (domain or core code importing an adapter, framework or I/O client; an import cycle the diff closes);
  - reaching across an existing boundary (another package's private internals, a concrete class behind a port, vendor types crossing a port);
  - a broken contract against a base class or protocol that is shown.
- Out of scope, so the lens stays light and less opinionated: misplaced responsibility, sharp edges, naming, "stable depends on volatile", and any proposal for a new abstraction. Teams who want those keep `pack:design` or a custom lens.
- Evidence bar: both ends of the relationship must be in front of the model (in the diff, the expanded context, or the path of the imported module). A claim that depends on unshown code is dropped, not hedged. Severity ceiling `medium`, `failure_scenario` null.
- Each finding opens with a one-sentence change scenario. It names no design principle.
- Reflection treats an architecture finding as a gap finding only when both ends are shown. The arbitration ladder ranks architecture above complexity, and ponytail is declared opposed to architecture.
- The config loader stops ignoring `architecture` in `categories`: listing it selects the lens again.
- Restore `evals/fixtures/architecture/` with planted catches and forbidden taste traps. The lens stays default only if a measured run shows no rise in false positives on the clean fixtures.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `core-contracts`: `ReviewCategory` gains `architecture`; `fast` makes five calls; a config that lists `architecture` selects it instead of being ignored.
- `review-pipeline`: the fan-out scenarios name five calls.
- `prompt-and-lenses`: the fast preset is five lenses; a new requirement for the architecture lens's scope and evidence bar; architecture joins the null-`failure_scenario` lenses.
- `finding-quality`: reflection's gap carve-out covers architecture only when both ends are shown; architecture is exempt from the failure-scenario gate; the arbitration ladder and opposed pairs include architecture.

## Impact

- Code: `core/models.py` (`ReviewCategory`, custom-lens id check), `config/loader.py` (retired-name shim removed), `engine/prompt.py` (section, example, fast groups), `engine/conflicts.py` (`PRECEDENCE`, `OPPOSED`), `engine/reflect.py` (carve-out), the lens severity ceilings, `engine/lenses.py`.
- Evals: `evals/fixtures/architecture/`, `tests/evals/test_fixtures.py`.
- Docs: `README.md`, `AGENTS.md`, `ARCHITECTURE.md`, `DEVELOPMENT.md`, `action.yml`, `docs/explanation/what-gets-reviewed.md`, `docs/explanation/architecture.md` (the arbitrate stage names architecture among ponytail's opposed lenses again), `docs/how-to/add-a-custom-lens.md` (the `pack:design` row compares itself with the built-in lens again), the how-tos that count calls, regenerated `docs/reference/config.md` and `docs/llms*.txt`.
- Cost: one extra model call per batch on the default preset.
- Release: a breaking change, so release-please cuts 4.0.0. Gates that pinned the four-lens marker must add `architecture`.
