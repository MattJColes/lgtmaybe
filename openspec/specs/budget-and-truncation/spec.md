# budget-and-truncation Specification

## Purpose

How the engine (`engine/engine.py`, its recovery ladder in
`engine/recovery.py`) keeps each model call inside the model's limits: the batching budget fitted to the model's window, the
hunk-by-hunk walk of an over-budget file, and the truncation ladder that
remedies a cut-off answer on the user's own model before it escalates to
`fallback_model`. Every rung degrades loudly, never silently.

## Requirements

### Requirement: The batching budget is fitted to the model's window

The engine SHALL cap a defaulted `max_input_tokens` at the prompt budget the
provider reports for its model (feature-detected `input_budget()`; the litellm
adapter reads litellm's model map, or ollama's `num_ctx`, less the output
ceiling it sends), before batching. A value the user configured SHALL be left
alone, a provider with no method or no opinion SHALL change nothing, and the
fit is only ever downward — the default is also a spend ceiling.
<!-- anchor: engine.input-budget -->

#### Scenario: Small context window
- **WHEN** a default 100k batch would exceed a 65k model window
- **THEN** the engine shrinks the batch before refusal or silent ollama
  truncation

#### Scenario: the model's window is smaller than the default
- **WHEN** `max_input_tokens` is unset and the provider reports a smaller budget
- **THEN** batches are built against the reported budget, and the fit is logged

#### Scenario: the user set a budget
- **WHEN** `max_input_tokens` is configured (flat or under `batching`), even above
  what the provider reports
- **THEN** the configured value is used unchanged, while setting only another
  `batching` key leaves the budget defaulted and fitted

### Requirement: Over-budget files walk hunk-by-hunk

When one file's diff exceeds `max_input_tokens`, the engine SHALL decompose it
into per-hunk mini-diffs (each keeping its file header so line/side still bind
to the real diff) and batch those normally — nothing is dropped and each
call's context stays small. A hunk still over budget on its own SHALL be cut
further into budget-sized slices, each given a recomputed `@@` header. Files
within budget are reviewed whole.
<!-- anchor: engine.recursive-walk -->

#### Scenario: single file exceeds the budget
- **WHEN** a file's patch alone is over `max_input_tokens` and `recursive` is on
- **THEN** each of its hunks is reviewed as its own mini-diff

#### Scenario: a brand-new file is one enormous hunk
- **WHEN** the file has no hunk boundary to cut at and is over budget
- **THEN** the hunk itself is sliced to fit, line numbers still binding

#### Scenario: a patch contains a tokenizer marker
- **WHEN** a changed line includes the literal spelling of a special token
- **THEN** the engine counts it as ordinary text and keeps the line in the review

### Requirement: An oversized batch is retried smaller, never repeated

A lens call over its per-request budget SHALL retry the batch in smaller
concurrent pieces, splitting only once and disclosing the shrink in the
summary. Three budgets trigger it: the wall clock, the answer's `max_tokens`
ceiling, and context-window refusal (`ProviderInputTooLarge`, nothing to
salvage). Findings completed before truncation SHALL be kept. The lens fails.
<!-- anchor: engine.timeout-split -->

#### Scenario: a multi-file batch times out
- **WHEN** a lens call on a batch of several files exceeds its wall-clock budget
- **THEN** the batch is halved by file and each half reviewed in its own call, and
  the summary reports that a batch was shrunk

#### Scenario: a single-file batch times out
- **WHEN** the timed-out batch holds one file
- **THEN** its hunks are divided into two groups, one review call each, so an
  oversized lone file still shrinks

#### Scenario: a call runs past its output ceiling, or its context window
- **WHEN** a lens call's answer stops at the `max_tokens` ceiling, or its prompt
  is refused for the window (which alone may also slice inside a lone hunk)
- **THEN** the batch is split the same way; findings finished before a cut are kept

#### Scenario: a piece exhausts its budget as well
- **WHEN** a piece of an already-split batch times out or truncates again
- **THEN** it fails as an ordinary failed call naming `max_tokens` — no recursion,
  and no escalation of its own: that is the whole batch's to spend

#### Scenario: one piece answers and another fails
- **WHEN** part of a split batch is reviewed and part fails
- **THEN** the findings are kept AND the failure is reported, so the summary never
  claims a shrunk batch was reviewed when some of it was not

#### Scenario: the pieces are reviewed
- **WHEN** a batch is split
- **THEN** its pieces run together in an executor of their own, bounded by the
  backend's concurrency — never resubmitted into the pool this call occupies

### Requirement: A truncation is remedied however it was detected

A response cut off mid-answer SHALL enter the same remedy ladder whether the
adapter raised on it or the parser found its body unterminated. The salvage,
the reasoning-bound decision, the split, the effort step-down and the model
escalation SHALL be the same on both paths.
<!-- anchor: engine.truncation-detection -->

#### Scenario: Routes report different finish reasons
- **WHEN** a route declares `length` or spends our ceiling
- **THEN** the adapter detects the cut. If litellm cannot map the finish
  reason and the response looks clean, the parser catches the unclosed JSON
  instead. Both paths preserve the lens's chance to recover.

#### Scenario: the route declares the cut
- **WHEN** a lens call fails with a truncation the adapter raised
- **THEN** the batch is split and its pieces reviewed

#### Scenario: only the unterminated body shows the cut
- **WHEN** a lens call returns a body that stops mid-object while its route
  reports a clean finish and spends no ceiling
- **THEN** the same split runs, and findings completed before the cut are kept

#### Scenario: the split covers the batch
- **WHEN** the pieces of a parser-detected cut are all reviewed
- **THEN** the lens counts as answered and no incomplete notice fires

#### Scenario: a cut the route called clean names no ceiling
- **WHEN** such a truncation is reported
- **THEN** the notice SHALL NOT claim a `max_tokens` hit, because nothing
  measured one — it names the tokens written before the body stopped instead

### Requirement: A split is only attempted when covering less can help

A truncation that spent essentially the whole ceiling reasoning SHALL NOT be
split: smaller payloads would spend the same thinking budget repeatedly. It
SHALL suggest both lower `reasoning_effort` and higher `max_tokens`, since
counts cannot distinguish thinking that fills any ceiling from thinking that
outgrew this one.
<!-- anchor: engine.reasoning-ceiling -->

#### Scenario: Classifying a cut
- **WHEN** the engine assesses a truncation
- **THEN** it uses only the two counts, never messages, dividing by the
  request ceiling rather than the model's actual output. Keep completed
  findings. Never split failures without size evidence.

#### Scenario: the ceiling went on thinking
- **WHEN** a lens call truncates having spent nearly the whole ceiling reasoning
- **THEN** no pieces are reviewed, the salvage is kept, and the notice names both
  levers, since the counts alone cannot say which one is the fix

#### Scenario: the ceiling went on the answer
- **WHEN** a truncated call spent only a small share of the ceiling reasoning
- **THEN** the batch is split as usual — that call really did have more to say
  than one response could hold

#### Scenario: the route reports no reasoning count
- **WHEN** a truncation carries no reasoning breakdown at all
- **THEN** the batch is split as usual, because silence is not evidence of thinking

#### Scenario: the failure says nothing about size
- **WHEN** a lens call fails for any other reason (quota, bad key, unparseable)
- **THEN** no split happens, because nothing suggests the payload was the problem

### Requirement: An optional retry gives reasoning more room

The engine SHALL retry a lens once at a higher ceiling before lowering effort
only if `retry_raised_ceiling` is enabled (default off), the adapter supports
it and reasoning filled the default output cap. It SHALL NOT raise a configured
cap or ollama's, change model or effort, or skip the deadline, token budget
and interrupt checks. Other adapters keep their existing recovery steps.
<!-- anchor: engine.raised-ceiling -->

#### Scenario: the higher ceiling fits
- **WHEN** the retry answers
- **THEN** its findings join the review, no effort is lowered, and the summary
  names the lens and suggests a higher `max_tokens`

#### Scenario: the higher ceiling does not help
- **WHEN** the retry is cut again, refused, unparseable or times out
- **THEN** the step-down below runs. One attempt raises a call at most once and
  never raises a recovery re-ask; a rescue re-run starts the ladder again

#### Scenario: the user chose the ceiling
- **WHEN** `max_tokens` is configured, `0` included
- **THEN** no call goes above it, and the step-down is the first remedy

#### Scenario: the review is near a limit
- **WHEN** four times the cut call's duration would pass the deadline, or the
  remaining budget cannot cover both prompts and both output ceilings
- **THEN** the higher ceiling is skipped, so the step-down keeps its turn

### Requirement: A reasoning-bound truncation is retried once at a lower effort

Only reasoning-bound truncations SHALL retry once at the nearest lower
`reasoning_effort` allowed by litellm's map, merging salvage. When silent,
use low, high and max for OpenRouter Mistral 5 Flash and Nano, any rung otherwise.
Without configured effort, use a named floor below any mapped default.
Report the original failure if the route would discard the override.
These judgments fail open. Recheck deadline, token budget and interrupt first.
<!-- anchor: engine.reasoning-step-down -->

#### Scenario: the lower effort fits
- **WHEN** a reasoning-bound truncation is re-run one level down and answers
- **THEN** its findings join the review and the summary names the lens that
  needed the lower setting

#### Scenario: the lower effort truncates too
- **WHEN** the step-down retry is itself cut
- **THEN** no further graded step: a reasoning-bound cut leaves only off (below);
  a whole batch cut payload-bound is split once, every piece at the lower effort
#### Scenario: no effort was configured
- **WHEN** a reasoning-bound truncation comes from a run that set no effort
- **THEN** the retry goes out at the floor, in that provider's own effort shape

#### Scenario: the route would discard the override
- **WHEN** a floor would be sent to a route whose capability map omits the param
- **THEN** nothing is retried, rather than bill the identical request twice

#### Scenario: there is no step to take
- **WHEN** no level the model accepts sits below the configured effort (or its
  default), or the effort names no position on the ladder at all
- **THEN** nothing is retried and nothing is spent

#### Scenario: a ceiling was reached while the first call was finishing
- **WHEN** the deadline, token budget or a termination signal lands first
- **THEN** the retry is not issued and the truncation is reported as it stands

### Requirement: A step-down that is itself reasoning-bound is retried once with reasoning off

A step-down retry that spends its ceiling on reasoning again SHALL be re-run exactly once
with reasoning switched off, before any change of model, and only where the provider can
express "off" in its own shape and litellm's map does not declare a level set without it.
The off retry SHALL NOT be sent when the step-down already was off, when the step-down cut
for a reason other than reasoning, or past the deadline, token budget or interrupt.
<!-- anchor: engine.reasoning-off -->

#### Scenario: A model treats effort as a switch
- **WHEN** `low` and `minimal` still exhaust the ceiling
- **THEN** try off before fallback. GLM 5.3 via OpenRouter spent 12,288 tokens on thought
  in 10 of 11 retries, then the fallback did the same at ten times the price.

#### Scenario: Reporting recovery
- **WHEN** only reasoning off worked
- **THEN** name the lens separately in the summary from lenses recovered at lower effort

#### Scenario: off answers where the dial did not
- **WHEN** the step-down retry is reasoning-bound and the route can switch off
- **THEN** one more call goes out with reasoning off, its findings join the
  review, and the summary names the lens as answered without thinking

#### Scenario: off truncates too
- **WHEN** the reasoning-off retry is cut as well
- **THEN** it reports and stops on the primary; the model escalation, if
  configured, is the next and last rung

#### Scenario: the step-down already was off
- **WHEN** a configured `minimal` steps to `none` and that cut is reasoning-bound
- **THEN** nothing more is sent on the primary — a second call at `none` would
  be the request that just failed, billed twice

#### Scenario: the step-down cut for another reason
- **WHEN** the step-down retry's answer, not its thinking, outgrew the ceiling
- **THEN** the off switch is not tried, because thinking less cannot help; a
  whole batch is split at the lower effort instead (above)

### Requirement: A truncation escalates to a second model only as a last resort

Lens calls SHALL return truncations to the engine. After smaller payloads or
lower effort then reasoning off fail on the primary, retry once per batch on a
configured `fallback_model`. Switching last avoids repeating the same request
and ceiling too soon. Check deadline, token budget and interrupt first. Name
both lens and answering model in the summary for every switch.
<!-- anchor: engine.model-escalation -->

#### Scenario: the aimed remedy runs first
- **WHEN** a lens truncates and a fallback model is configured
- **THEN** the split or the step-down is attempted on the primary, and the
  fallback is reached only if that attempt failed as well

#### Scenario: the fallback answers
- **WHEN** the escalated call parses
- **THEN** its findings join the review, merged with the cut call's salvage, and
  the summary names the lens and the model that answered it

#### Scenario: the fallback truncates too
- **WHEN** the second model runs out of output tokens as well
- **THEN** it reports and stops — one second model, never a walk down a roster

#### Scenario: a split's pieces all failed
- **WHEN** every piece of a shrunk batch failed
- **THEN** the batch buys ONE escalation, not one per piece

#### Scenario: no fallback is configured
- **WHEN** the run names no second model
- **THEN** nothing is escalated and the requests are byte-identical to before

#### Scenario: the adapter switched model by itself
- **WHEN** a non-truncation failure was rescued by the adapter's own fallback
- **THEN** the summary discloses it too, read off the model that answered
