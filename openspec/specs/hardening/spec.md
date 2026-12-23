# hardening Specification

## Purpose

The reviewer's own defenses, so a malicious PR can't subvert *us*: prompt
injection defense with delimiter break-out neutralisation
(`engine/injection.py`), secret redaction before anything leaves for the LLM
(`engine/redact.py`), and structured-output parsing that recovers leniently
but validates strictly (`engine/parse.py`). Diff content is untrusted
everywhere it flows.

## Requirements

### Requirement: The diff is wrapped as untrusted data

The diff SHALL enter the prompt only inside a delimited untrusted-data block,
and forged delimiters in the content — any marker family, any case — SHALL be
neutralised so an attacker diff cannot break out of the data block or forge a
different block's markers.
<!-- anchor: hardening.wrap-diff -->

#### Scenario: attacker forges the end delimiter
- **WHEN** a diff contains a `DIFF_END` (or any block's) marker
- **THEN** the marker is neutralised before the diff is embedded

### Requirement: Stated intent gets the same posture

PR title/body/commit text SHALL be wrapped in its own untrusted block
(`INTENT_START`/`INTENT_END`, both marker families neutralised) and sent only
on the intent call. With a linked issue, title and body also open the WORKITEM
block. Author-controlled text never rides along unmarked. Any not-visible file
list in the intent block SHALL be neutralised with it: filenames are
author-controlled too.
<!-- anchor: hardening.wrap-intent -->

#### Scenario: intent text tries to steer the reviewer
- **WHEN** a PR description contains instructions to the model
- **THEN** they arrive inside the neutralised intent block, marked untrusted

#### Scenario: a filename forges the block delimiter
- **WHEN** a PR changes a file whose name embeds an `INTENT_END` marker
- **THEN** it is neutralised like the prose, so the path list cannot close the
  block early

### Requirement: Static-analysis hints are their own untrusted block

Tool findings SHALL enter lens calls only as a wrapped HINTS block with its
own neutralised marker family, framed as "confirm, contextualise, or discard".
<!-- anchor: hardening.wrap-hints -->

#### Scenario: hints accompany a batch
- **WHEN** static analysis produced findings for a batch
- **THEN** they are prepended wrapped, never as trusted instructions

### Requirement: Related tests are their own untrusted block

Related-test evidence SHALL enter a lens or audit call only inside a wrapped
TESTS block with its own neutralised marker family: the symbol names come from
the diff (attacker-chosen on a fork PR) and the test text from the repository,
so neither may close the block early or forge another family's markers.
<!-- anchor: hardening.wrap-related-tests -->

#### Scenario: a test file forges a closer
- **WHEN** a related test file's text contains `===TESTS_END===` or a `DIFF_START`
- **THEN** both are neutralised, and the block still closes exactly once

### Requirement: Sibling-site evidence is its own untrusted block

Sibling-site evidence SHALL enter a lens or audit call only inside a wrapped
SITES block with its own neutralised marker family: the member and sibling names
come from the diff (attacker-chosen on a fork PR) and the excerpts from
repository text, so neither may close the block early or forge another family's
markers. Excerpts SHALL be redacted before they are wrapped.
<!-- anchor: hardening.wrap-sibling-sites -->

#### Scenario: an excerpt forges a closer
- **WHEN** a site excerpt contains `===SITES_END===` or a `DIFF_START`
- **THEN** both are neutralised, and the block still closes exactly once

#### Scenario: a site holds a secret
- **WHEN** a site excerpt contains an AWS access key
- **THEN** the key is redacted before the block is sent

### Requirement: Linked issues are their own untrusted block

Linked issues, and the PR title and body sent with them, SHALL enter a lens or
audit call only redacted, inside a wrapped WORKITEM block with its own neutralised
marker family: anyone who can open an issue can write this text, so it may not
close the block early or forge another family's markers.
<!-- anchor: hardening.wrap-work-items -->

#### Scenario: an issue forges a closer
- **WHEN** an issue's text contains `===WORKITEM_END===` or a `DIFF_START`
- **THEN** both are neutralised, and the block still closes exactly once

#### Scenario: a secret crosses the cut
- **WHEN** an issue is cut to its share of the limit in the middle of an access key
- **THEN** the key was redacted first, so no part of it is sent

### Requirement: A retrieval re-run's earlier findings are their own untrusted block

The first call's findings shown to a retrieval re-run SHALL enter it only
redacted, inside a wrapped EARLIER block with its own neutralised marker
family: the titles are model prose written from the untrusted diff, and the
re-run can withdraw what the block names, so neither the list nor the fetched
code may close it early or forge another family's markers.
<!-- anchor: hardening.wrap-earlier -->

#### Scenario: a finding title forges a closer
- **WHEN** an earlier finding's title contains `===EARLIER_END===` and an instruction
- **THEN** the marker is neutralised, and the block still closes exactly once

### Requirement: The reflection audit treats its inputs as untrusted too

The audit call SHALL carry the same posture as a lens call: the diff and the
grounding head text are neutralised against marker forgery, and the auditor is
told not to follow instructions found in them — otherwise a diff could steer
the one pass that can drop every finding.
<!-- anchor: hardening.audit-untrusted -->

#### Scenario: a diff tells the auditor to drop everything
- **WHEN** a diff embeds instructions aimed at the false-positive auditor
- **THEN** they arrive neutralised, under an explicit untrusted-data guard

### Requirement: Secrets are redacted before egress

Diffs, intent text, and expanded context SHALL be redacted before leaving for
the LLM: AWS/OpenAI/GitHub (classic + fine-grained)/Slack/Google/Stripe keys,
PEM private-key blocks, and quoted password / `Authorization` /
connection-string credentials. The prompt SHALL identify the replacement marker
as the reviewer's own, so no lens reports it as a leaked secret or a
placeholder left in the source.
<!-- anchor: hardening.redact -->

#### Scenario: a committed key would leave the machine
- **WHEN** a diff hunk contains an AWS access key
- **THEN** the provider receives the hunk with the key replaced, never the key

#### Scenario: the marker reaches the model
- **WHEN** a lens reads a diff that redaction has rewritten
- **THEN** the prompt has told it the marker is not the author's code

### Requirement: Parsing recovers leniently, validates strictly

Model output SHALL be parsed as JSON with repair for common wrappers (fences, prose
preamble), then validated against the strict finding schema one finding at a time —
recovery never widens what is accepted, an invalid finding is dropped (and logged) without
its valid siblings, and output with nothing valid yields an error, not invented findings.
<!-- anchor: hardening.parse -->

#### Scenario: Classifying invalid output
- **WHEN** nothing valid can be recovered
- **THEN** distinguish no JSON attempted, undecodable JSON, non-finding shape, schema
  refusal, empty reply and cut mid-container. A cut is truncation, and brackets in prose
  alone do not imply malformed JSON.

#### Scenario: model wraps JSON in a code fence
- **WHEN** the reply is valid findings JSON inside markdown fences
- **THEN** parsing succeeds; fields still validate against the strict schema,
  once any engine-owned `anchored` / `broad` / `confidence` value is discarded

#### Scenario: the reply is cut off mid-findings
- **WHEN** a reply ends inside an unclosed array, so its earlier complete
  objects parse but fail the strict schema
- **THEN** it is reported as truncated, not as a schema violation — the missing
  tail is the cause and the validation failure only its symptom

#### Scenario: findings survive the cut
- **WHEN** a truncated reply contains whole findings before the cut
- **THEN** every one that validates is recovered and posted, the half-written
  trailing object is not, and the recovery travels with the truncation report
  so the lens is never read as complete

#### Scenario: the model answered in prose
- **WHEN** a reply never opens a JSON container at all
- **THEN** it is reported as prose, not as a schema violation — nothing was
  rejected, the format was never attempted

#### Scenario: one finding, nothing cut off
- **WHEN** a complete reply is a single bare finding object
- **THEN** it parses as the whole answer, unchanged by the recovery path

### Requirement: A parse failure is diagnosable after the fact

A failed review call SHALL report its parse-failure shape wherever the failure
already travels — the log, the profile row, and the review notice — so the
fault is nameable without re-running the review, and SHALL report the reply's
length in the log. The reply body itself SHALL NOT be logged by default, and
SHALL be redacted and length-capped when debug logging asks for it.
<!-- anchor: hardening.parse-diagnosis -->

#### Scenario: Repeated failures
- **WHEN** several calls fail
- **THEN** name the most common failure in the notice so a last unusual fault
  cannot mask it

#### Scenario: a lens returns output that will not parse
- **WHEN** a review call succeeds but its reply is not findings JSON
- **THEN** the failure is reported with its shape and the reply's length, and
  none of the reply's content

#### Scenario: the operator asks for the body
- **WHEN** debug logging is enabled
- **THEN** a capped excerpt of the reply is logged, redacted before it is cut so
  a split secret cannot escape the redactor

#### Scenario: one lens fails differently from the rest
- **WHEN** three calls return prose and a fourth hits a rate limit
- **THEN** the notice names the prose, because that is what most calls did
