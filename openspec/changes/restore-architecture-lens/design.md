# Design

## Context

See proposal.md for why. The 2.x lens (#734, `_ARCHITECTURE_SECTION` at commit `111d3df`) covered six areas in about 45 prompt lines: coupling, dependency direction, Liskov, misplaced responsibility, sharp edges and leaky ports. Its evidence bar let a claim about unshown code through if it was hedged and graded `info` or `low`. #877 removed it along with its prompt section, example, reflection carve-out, severity ceiling, ladder rung, opposed pair and eval fixture, and added the worth-raising bar to the shared rules and reflection rule (d). Those two bars now apply to every lens, so a restored lens inherits them without new machinery.

## Goals / Non-Goals

**Goals:**

- A prompt section about half the old length, with three checks a reader can verify from the shown code.
- No change to the shared prefix, so the prompt cache keeps hitting across all five calls.
- A measured go/no-go before the lens ships as a default.

**Non-Goals:**

- A deterministic layer check (a `layers:` config with an import-graph scan). It may still be worth building, but it needs a new config surface and its own proposal. This change keeps to the model lens.
- Changing `pack:design`. Shallow modules, information leakage and wrong abstraction stay opt-in.
- Gating the architecture call on batch content (such as skipping docs-only batches). See Open Questions.

## Decisions

**Reuse the `architecture` id.** Configs and lens-marker gates written for 2.x work again, and the loader's retired-name shim goes away instead of lingering until the next major. The alternative, a new id such as `boundaries`, avoids the break for anyone who took the free id since 3.0.0. We chose continuity over that narrow case, and the release is a major anyway because the default call count and marker change.

**Its own call, not a code-health member.** Inside the code-health group, cheaper nits crowd it out, which is the argument #734 made. The extra call reuses the cached shared prefix, so its marginal input cost is the lens block plus output. Cost is accepted for now. The eval reports it so the decision rests on numbers.

**Three checks, named by what the diff shows:**

1. Dependency direction: an added import from domain or core code into an adapter, framework or I/O client package the repository already has, or an import that closes a cycle in the shown files.
2. Reaching across a boundary: another package's private names, a concrete class behind an existing port, or vendor types (ORM rows, SDK objects, HTTP responses) crossing a port.
3. Broken contract: an override or implementation that accepts less, promises less, raises where the shown base says it does not, or turns a base method into a no-op.

Dropped from 2.x: misplaced responsibility, sharp edges, "stable depends on volatile", and `isinstance` ladders. Each is a judgement about future change with no fixed anchor in the diff, and those findings were the speculative ones #877 complained about.

**Omit, don't hedge.** The 2.x bar let a hedged `info`/`low` claim through when the other end was unshown. The restored lens omits it. A boundary counts as existing only when its layer shows in what the model has: a path segment (`adapters/`, `infra/`, `ports.py`), the imported module's path, or a project profile or directory rule that names the layers. This is stricter than the shared codebase-humility rule on purpose, because a design claim with no visible other end cannot be checked by the reader either.

**A one-sentence change scenario, no principle names.** The body opens with "Change scenario: …" (when X changes, Y must change with it), then the fix as a named refactoring (move the import behind the existing port, invert the dependency). Naming SRP, LSP or DIP adds lecture without evidence, so the prompt forbids it. `suggestion` stays null by default, because a structural fix is rarely a one-line edit.

**One finding per crossing, not per symbol.** Five imports from one adapter module are one decision, so the lens reports one finding anchored on the first. This keeps a refactor that moves several imports from posting a wall of comments.

**Severity ceiling `medium`.** A structural concern never blocks a merge on its own. Real breakage from a broken contract is correctness's job and ranks above it.

**Arbitration.** `PRECEDENCE` places architecture after tests and before complexity, as in 2.x. `OPPOSED` gains `{ponytail, architecture}`, so a ponytail cut that would collapse a port loses to the finding that relies on it. The ponytail prompt already says it never collapses an existing boundary, so this is a backstop.

**Example.** The 2.x Stripe example (domain `billing/invoice.py` importing `billing.adapters.stripe`) stays: it has a real hunk header, matches the category and shows the change scenario. Its body is trimmed to the new length.

**Eval as the gate.** Restore `evals/fixtures/architecture/` with two planted catches (domain imports adapter; override raises where its shown base says it does not) and three forbidden traps: a seam for a single-caller private helper, a Liskov claim against an unshown base, and a misplaced-responsibility comment on a correct change. Run alongside `clean-change`, `cross-file-fp`, `unshown-code-fp` and `counter-advice`. Then run `breadth-validated-v2` from `lgtmaybe-benchmarks` twice on one model, once on the last release and once on this branch (its hidden `--lgtmaybe` flag runs a local build), and compare with `bench compare`. That suite adds one architecture target and one clean design-trap case per core language. The lens stays default only if the clean bar holds on every fixture, false positives on the sixteen clean breadth changes do not rise, and the architecture targets are found.

## Risks / Trade-offs

- [The lens is noisy again] → It runs under the worth-raising bar and reflection rule (d), which 2.x lacked, plus the stricter omit-don't-hedge rule. The eval gate decides. If it fails, the fallback is to ship the same lens as opt-in (`categories` or `preset: full`) rather than drop it.
- [Five calls cost about 25% more] → Accepted by the maintainer. The shared prefix is cached, and the eval reports tokens and time so the cost is visible.
- [A custom lens named `architecture` breaks] → Validation names the collision. The migration note tells users to rename it.
- [Path-based layer inference misreads a repository] → Only paths and trusted config count as evidence, and a repository with no visible layering produces no dependency-direction findings at all.
- [Lens-marker gates fail on upgrade] → The release notes say a gate expecting four lenses must add `architecture`.

## Migration Plan

Default configs need nothing and gain the fifth call. Configs that list `architecture` under `categories` select it again with no warning. A custom lens with id `architecture` must be renamed. Gates on the hidden `lgtmaybe-lenses` marker must accept `architecture`. Rollback is a revert of this change. Posted comments stay valid because their hidden ids are not parsed back into `ReviewCategory`.

## Open Questions

- Should the architecture call skip a batch with no source file (docs, tests or config only)? That saves a call on those batches but needs a rule for how the lens marker reports a skipped lens. It does not change this design and can follow once the eval shows the per-call cost.
