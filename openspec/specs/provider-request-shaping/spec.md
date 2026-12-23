# provider-request-shaping Specification

## Purpose

How the litellm adapter (`providers/`) shapes each request for the route
it is sent to: which params the route accepts, how structured output
degrades when a schema is refused, and how a configured setting that never
reaches the model is disclosed rather than dropped in silence.

## Requirements

### Requirement: A rejected request param degrades, it does not fail the review

The adapter SHALL degrade refused parameters and retry once. Cache outcomes only for
that model's later calls and announce schema loss once. Suppress litellm's stdout
banner. These refusals surface in errors because `drop_params` strips none of them.
<!-- anchor: provider.param-drop -->

#### Scenario: Matching refusal fields
- **WHEN** the model accepts only default temperature or rejects `prompt_cache_key`
- **THEN** drop the refused parameter. Match `reasoning_effort` refusals before the
  schema so `output_config.effort` cannot be misclassified. When a different
  effort is configured, a refused per-call effort is dropped for that call only.

#### Scenario: Schema translation
- **WHEN** the route rejects Anthropic `output_config.format` or Converse
  `outputConfig`
- **THEN** degrade `response_format`. Treat a refused tool field the same only with
  a response format in flight and neither caller nor adapter supplying tools, since
  litellm may implement schema as a tool.

#### Scenario: litellm converted the schema into its own forced tool
- **WHEN** a Bedrock model with no native structured-output support 400s on
  `toolConfig`, the tool having been built by litellm rather than the adapter
- **THEN** the review degrades to prompt-instructed JSON, not a permanent 400

#### Scenario: another model shares the provider
- **WHEN** one model rejects the schema while a second model — a fallback, or
  the triage or reflect slot — is served by the same client
- **THEN** the second model keeps sending `response_format`, rather than losing
  it to a refusal from a model it never ran

#### Scenario: an unrelated error arrives on the same call
- **WHEN** a failure under those params names neither a rejected param nor a
  rejected value
- **THEN** it propagates unchanged, rather than being retried bare and masked

#### Scenario: a provider error is mapped during a machine-readable run
- **WHEN** litellm maps a provider error while `--format json` is in force
- **THEN** nothing is printed to stdout, so the findings array stays parseable

### Requirement: Structured output degrades one rung at a time

Every trigger that doubts a model's structured output SHALL step it down ONE
rung — schema, then the SAME schema as a forced tool call, then
prompt-instructed JSON — never straight to the floor. Reaching the floor SHALL
retire the tool with it.
<!-- anchor: provider.schema-ladder -->

#### Scenario: Evidence for a downgrade
- **WHEN** a 400 names the field, schema mode decodes to nothing or the engine
  reports well-formed non-findings
- **THEN** count one observation against the current mechanism. Require two
  for the floor unless `response_format` has no JSON Schema or the route
  already refused a tool.

#### Scenario: Shared fan-out
- **WHEN** multiple lenses share a provider
- **THEN** keep each downgrade per model for the run. One empty reply must
  preserve available tool enforcement, including Bedrock Converse's
  forced-tool implementation.

#### Scenario: one lens gets an empty reply under the schema
- **WHEN** a schema-mode call returns an empty body
- **THEN** it is re-sent as a forced tool call, and the rest of the fan-out stays
  schema-enforced rather than dropping to prompt-instructed JSON

#### Scenario: the engine reports a reply that was not findings
- **WHEN** the engine asks the adapter to stop trusting the schema mode
- **THEN** the model steps down to the forced tool call, and only a second such
  ask gives the schema up

#### Scenario: the rung does not exist
- **WHEN** the model's `response_format` carries no JSON Schema, so no tool could
  enforce it
- **THEN** the drop goes straight to the floor rather than leaving the model
  sending the shape that was just rejected

### Requirement: The schema mechanism is chosen for the route before the first call

The adapter SHALL consult the same supported-params list litellm's
`drop_params` consults, once per model, before the first request that carries
a schema: a route that omits `response_format` but takes `tools` gets the
schema as the forced tool call up front, a route with neither drops it up
front and announces the downgrade, and a lookup failure leaves the schema on
so the request-level recoveries still apply.
<!-- anchor: provider.schema-route -->

#### Scenario: Silent transforms
- **WHEN** a route strips listed parameters
- **THEN** treat them as omitted (chatgpt strips `response_format`,
  `temperature` and `max_tokens`)

#### Scenario: Prompt-only schemas
- **WHEN** a route lists both parameters but prompts for JSON Schema without
  `supports_response_schema` (zai or Vertex OpenAPI Gemini)
- **THEN** force a tool call so enforcement cannot silently disappear without
  a 400 or empty body

#### Scenario: the route lists tools but not response_format
- **WHEN** the first schema-carrying call on such a route is made
- **THEN** it goes out as a forced tool call, `sends_response_format` stays true,
  and no round-trip is spent learning it

#### Scenario: the route would send the schema only as a prompt
- **WHEN** the first schema-carrying call for an unflagged zai model is made
- **THEN** it goes out as a forced tool call, while a flagged model and every
  route that forwards json_schema natively keep `response_format` unchanged

#### Scenario: the route lists response_format but strips it
- **WHEN** the first schema-carrying call for a chatgpt model is made
- **THEN** it goes out as a forced tool call, and the unsent temperature is
  disclosed

#### Scenario: the route lists neither
- **WHEN** a route takes no structured-output mechanism at all
- **THEN** the schema is dropped before the first call and the drop is announced

### Requirement: A Claude request that turns thinking on carries no temperature

The factory SHALL withhold `temperature` from a request whose
`reasoning_effort` turns extended thinking on for a Claude model on the
anthropic, bedrock or vertex route, and SHALL say so: Anthropic refuses a
temperature beside thinking (`temperature` may only be set to 1 when thinking
is enabled) and litellm forwards both. An effort that switches thinking off
(`none`, `default`), no effort, or a non-Claude model keeps the temperature.
<!-- anchor: provider.thinking-sampling -->

#### Scenario: Unknown gateway
- **WHEN** Anthropic rejects the temperature through a gateway the factory
  missed
- **THEN** recognise Anthropic's wording in the adapter temperature-rejection
  matcher

#### Scenario: an effort is configured on the anthropic route
- **WHEN** `reasoning_effort: medium` and the default `temperature: 0.0` are set
- **THEN** the request carries the effort and no temperature, and the omission
  is logged

#### Scenario: the effort is `none`
- **WHEN** `reasoning_effort: none` is set on a Claude model
- **THEN** the temperature is sent, because thinking is off

### Requirement: A configured temperature that never reaches the model is disclosed

The adapter SHALL report, on each call's result (or a failed call's
exception), a configured `temperature` that did not reach the model — withheld
at build time, stripped by litellm's `drop_params` before the request, or
refused by the model and re-sent without it — and the schema likewise; never
as a "dropped this run" flag on the shared adapter. Detection SHALL NOT change
the request, and a failed lookup SHALL report nothing.
<!-- anchor: provider.temperature-reach -->

#### Scenario: Reporting determinism
- **WHEN** any call reports missing temperature
- **THEN** render `temperature not sent` beside the summary model
  (`{temperature}` in `summary_template`). Use a segment, never a notice, so
  clean reviews keep LGTM.

#### Scenario: Detecting a strip
- **WHEN** testing whether litellm strips temperature
- **THEN** compare `get_optional_params` mappings with and without
  temperature, including effort for gpt-5, instead of predicting from
  capabilities

#### Scenario: a Bedrock model that takes no sampling params
- **WHEN** `temperature: 0.0` is configured for a Converse model flagged
  `supports_sampling_params: false`
- **THEN** the request is unchanged, and the summary line carries
  `temperature not sent` beside the model — a clean review still opens with LGTM

#### Scenario: a route that takes the temperature
- **WHEN** the route forwards the configured temperature
- **THEN** nothing is flagged, and the summary is byte-identical

### Requirement: The bedrock schema is narrowed to the subset its validator takes

On the bedrock route the structured-output schema SHALL be pruned to the
keywords Bedrock's validator names — the OpenAI strict subset — rather than
stripped of the ones a bug report reached: anything outside it is an extra
input that 400s the whole request before the model ever runs. The structural
keywords SHALL survive, since a schema without its `$defs`, `$ref` or `enum`
constrains nothing.
<!-- anchor: provider.schema-subset -->

#### Scenario: Pruning per effective model
- **WHEN** building a Bedrock request
- **THEN** start from the exact dict litellm derives from the pydantic class.
  Remove unsupported keywords (including `minimum` and pydantic defaults),
  never similarly named properties or contents of literal values. Recheck all
  constraints with the original model on parse.

#### Scenario: Fallback changes dialect
- **WHEN** the effective model is outside Bedrock
- **THEN** keep the class so the fallback route derives its own dialect

#### Scenario: a bedrock model is asked for structured output
- **WHEN** a review call goes out to a bedrock model with a pydantic
  `response_format` whose fields carry `ge`/`le` bounds and defaults
- **THEN** the request carries the schema litellm would derive minus both, and
  the reply is still validated against the full model on parse

#### Scenario: the tool-mode fallback re-sends the schema
- **WHEN** the route refuses `response_format` and the schema is re-sent as a
  forced tool call
- **THEN** the tool's parameters carry the pruned schema too, so the same
  validator cannot reject the recovery

### Requirement: A configured param is never discarded in silence

The factory SHALL name at startup every param the user configured that
litellm's capability map says the resolved model will not accept.
`drop_params` is on so one unsupported param cannot fail a whole review; the
cost is that a knob which was never connected is otherwise indistinguishable
from one that did not help.
<!-- anchor: provider.param-support -->

#### Scenario: Which parameters to check
- **WHEN** consulting litellm's maps
- **THEN** check only OpenAI-vocabulary params. Native options like ollama's
  `num_ctx` are outside its control.

#### Scenario: OpenRouter exception
- **WHEN** litellm cannot forward the reasoning budget, or the budget is `max`,
  which litellm rewrites to `xhigh`
- **THEN** send OpenRouter's native top-level `reasoning` object alone.
  OpenRouter rejects it alongside the flat param.

#### Scenario: the model has no channel for a configured param
- **WHEN** a reasoning budget is configured for a model litellm's map says has
  no reasoning channel
- **THEN** the run names the ignored param up front, rather than the budget
  vanishing and leaving a truncated review to be blamed on the diff

#### Scenario: OpenRouter fronts a model litellm's map does not know
- **WHEN** a reasoning budget is configured on openrouter and litellm would drop
  it — its transformation forwards the flat param only for models already flagged
  reasoning-capable, which the newest models are not
- **THEN** the budget goes out in OpenRouter's native `reasoning` object, and the
  flat param is not sent alongside it

#### Scenario: the configured value has no equivalent on the route
- **WHEN** a configured value is outside the route's own vocabulary
- **THEN** it is reported as ignored rather than translated into a nearby value,
  which would buy a budget nobody asked for
