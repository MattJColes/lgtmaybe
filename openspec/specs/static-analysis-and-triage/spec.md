# static-analysis-and-triage Specification

## Purpose

The stages that run before the lens fan-out: sandboxed static-analysis
tools whose output becomes a hint or a posted finding by mode
(`engine/static_analysis.py`), the scan-only channel for lockfiles and
manifests, and two-stage triage (`engine/triage.py`) with its security
floor.

## Requirements

### Requirement: Triage never skips past the security floor

With `triage_model` set, a cheap model SHALL rank files and skip
plainly-non-substantive ones — but a deterministic floor (security
paths/tokens, static-analysis hits, large hunks) always escalates past triage,
any triage failure reviews everything, and skips are named in the summary.
<!-- anchor: engine.triage -->

#### Scenario: triage tries to skip a security-sensitive file
- **WHEN** a file the cheap model would skip matches the security floor
- **THEN** the strong model reviews it anyway

### Requirement: Static analysis runs sandboxed

Installed tools SHALL run sandboxed when static analysis is enabled, which is
the default: scrubbed env, no network, hard timeout, throwaway temp dir, never
a checkout, and rules read only from a local path — bundled with the package
or configured — never a network rule registry. Paths MUST be canonical
forward-slash repository paths. No tool MAY take its config, ignore files or
inline ignore pragmas from the PR-authored corpus.
<!-- anchor: engine.static-analysis -->

#### Scenario: Windows sandbox
- **WHEN** building the scrubbed environment on Windows
- **THEN** pass through process-critical system variables and pin user config
  and profile directories inside the sandbox

#### Scenario: Unavailable analyzer
- **WHEN** a tool is absent or fails
- **THEN** skip missing tools and treat failures as no output from that tool
  without failing review

#### Scenario: a PR adds a scanner config that hides its own bug
- **WHEN** a PR adds `sgconfig.yml`, `.ignore`, `.bandit`, `.semgrepignore`,
  `zizmor.yml`, `.gitleaks.toml` or `osv-scanner.toml` beside a flagged line
- **THEN** the tool still reports that line, including under `.github/`

#### Scenario: a rules-driven tool has no rules
- **WHEN** static analysis runs a rules-driven tool for which no rules exist,
  neither bundled nor configured
- **THEN** that tool does not run at all (never a network rule registry)

#### Scenario: a Windows tool reports a backslash path
- **WHEN** static analysis reports `.\src\app.py`
- **THEN** the finding is associated with the canonical diff path `src/app.py`

#### Scenario: static analysis runs on Windows
- **WHEN** a child analyzer starts under Windows
- **THEN** it receives the minimal process-critical system variables and empty,
  temp-rooted user directories without inheriting cloud credentials

### Requirement: Tool home directories hold no PR file

Every sandboxed tool SHALL start with a home directory that holds no PR file,
and with the Python user site off.
<!-- anchor: engine.scrubbed-env -->

#### Scenario: a PR adds a file under a home directory path
- **WHEN** a PR adds a file such as a user-site `.pth` and a Python tool starts
- **THEN** that file does not run

### Requirement: A failed dependency scan is not a clean one

A dependency scan that fails wholly or partly SHALL be named in the review
summary and, in `finding` mode, SHALL leave the review incomplete.
<!-- anchor: engine.failed-scan -->

#### Scenario: an offline database is missing for an ecosystem
- **WHEN** osv-scanner lacks a database a changed manifest needs, exits with a
  status other than 0, 1 or 128, or times out
- **THEN** the scan has failed and none of its output is reported

#### Scenario: a manifest cannot be parsed
- **WHEN** a stderr line starts `Error during extraction:`
- **THEN** the scan has failed, and advisories from other manifests still report

#### Scenario: a hinting scan fails
- **WHEN** the scan fails and osv-scanner is in `hint` mode
- **THEN** the review is complete and carries the notice

#### Scenario: nothing to scan
- **WHEN** osv-scanner exits 128 with no extraction error
- **THEN** the review adds no notice

### Requirement: Scan-only file texts never reach a prompt

Dependency manifests and lockfiles fetched for scanning SHALL travel in their
own context channel, separate from reviewed file texts. Their text MUST NOT
enter the diff, any prompt, a hint block, or the reflection pass (only a
scanner's own redacted hint about them may), and they are fetched only when a
scanner will read them.
<!-- anchor: engine.scan-manifests -->

#### Scenario: a PR changes a lockfile
- **WHEN** a reviewed PR changes a lockfile and static analysis is enabled
- **THEN** the scanner reads it and no model call contains any of its content

#### Scenario: static analysis is off
- **WHEN** static analysis is disabled
- **THEN** no dependency manifest is fetched at all

### Requirement: Tool findings ground or post, by mode

Each tool's findings SHALL reach the review by its configured mode: `hint` wraps them as
untrusted grounding for the lens calls, while `finding` maps them onto review findings
posted with no model call. Every tool MUST default to `hint`; `finding` is a per-tool
opt-in.
<!-- anchor: engine.tool-findings -->

#### Scenario: Direct posting
- **WHEN** a tool opts into `finding`
- **THEN** redact and categorise as `scan:<tool>`. Apply normal re-anchoring, dedupe,
  suppression and rule filters without reflection because no model judged it. Use the scan
  corpus diff even if triage or file caps later narrow it. Drop anchors missing changed
  lines and count them in the summary. Cap most severe first only after diff scoping.

#### Scenario: a scanner runs with the default mode
- **WHEN** gitleaks reports a credential and no `tool_mode` is configured
- **THEN** the hit reaches the lens calls as a hint and nothing posts without
  the model

#### Scenario: a hint is about a file no batch holds
- **WHEN** a `hint`-mode tool reports an advisory against a lockfile
- **THEN** it rides the first batch's security lens (else correctness, else the
  summary names the drop) once, on that lens's own block, and a confirmed
  finding renders in the review body

#### Scenario: a scanner hits a line the PR changed
- **WHEN** a `finding`-mode tool reports a credential on a changed line
- **THEN** the review posts it without any model call, and no raw secret value
  appears in the finding

#### Scenario: a scanner hits pre-existing code
- **WHEN** a `finding`-mode tool reports an issue on an unchanged line
- **THEN** the finding is dropped and the summary states how many were skipped

#### Scenario: a dependency advisory has no line to anchor to
- **WHEN** a vulnerability scanner reports an advisory against a lockfile the
  review never anchors against
- **THEN** the finding is exempt from that drop and renders in the review body

### Requirement: Contract diff tools compare a spec with its own base

oasdiff and buf SHALL compare each changed OpenAPI or protobuf file with its
base text, rebuilt by reverse-applying the PR's own patch to the head text, and
report each break as a tool finding. A new file, or a patch that does not fit
the head text, MUST NOT be compared. Neither tool MAY follow an external
reference or adopt a PR-authored config.
<!-- anchor: engine.contract-diff -->

#### Scenario: a PR removes a required response field
- **WHEN** a changed OpenAPI spec drops a required property from a response
- **THEN** oasdiff reports a hint on that spec's head file, which the
  api-design lens treats as proof of a break

#### Scenario: a PR adds an optional field
- **WHEN** a spec or proto change only adds an optional field
- **THEN** no contract tool reports anything

#### Scenario: a PR renumbers a proto field
- **WHEN** a changed proto gives an existing field a new number
- **THEN** buf reports a hint on that proto's head file

#### Scenario: a proto imports an unchanged file
- **WHEN** buf cannot compile a changed proto because an import is absent
- **THEN** the run yields no hints and the review continues

#### Scenario: main moved on after the branch was cut
- **WHEN** the base branch added a field the PR's branch never had
- **THEN** the comparison uses the PR's merge base, so no break is reported
