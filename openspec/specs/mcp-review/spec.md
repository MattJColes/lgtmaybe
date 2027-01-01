# mcp-review Specification

## Purpose

Serve the local review engine to coding agents over MCP. Either a configured
provider or the coding session answers the engine's prompts.

## Requirements

### Requirement: Coding agents review over MCP

`lgtmaybe mcp` SHALL serve the local review to Model Context Protocol clients over stdio,
through the same engine path (`run_local_review`) and config layers as `lgtmaybe review`,
re-read on every call. stdout SHALL carry only the protocol. The SDK is the optional `mcp`
extra, imported only by the command, which names the extra when it is missing. The server
SHALL stop on SIGTERM rather than take the CLI's wind-down.
<!-- anchor: cli.mcp-server -->

#### Scenario: Read-only tools in provider mode
- **WHEN** a client specifies diff `mode` (branch, working, uncommitted) plus optional
  `base`, `min_severity` and `preset`
- **THEN** `review_changes` returns JSON-format findings, summary line and incomplete
  flag. `review_instructions` returns the `agent` format.

#### Scenario: Interpreting confidence
- **WHEN** a client reads the tool description or any `review_changes` result's
  `confidence_scale`
- **THEN** both explain 0 to 10, highest 10, null unscored

#### Scenario: Tool failure
- **WHEN** a review fails
- **THEN** return a tool error with the reason and keep serving

#### Scenario: an agent asks for a review of its edits
- **WHEN** a client calls `review_changes` with `mode: working`
- **THEN** it receives the findings as data, and stdout held only JSON-RPC

#### Scenario: the server runs outside a repository
- **WHEN** a tool call cannot build the git context
- **THEN** the call returns a tool error with the reason and the server serves on

#### Scenario: the extra is not installed
- **WHEN** `lgtmaybe mcp` runs without the MCP SDK
- **THEN** it exits non-zero with the `pip install 'lgtmaybe[mcp]'` hint

#### Scenario: an agent reads a maximum score
- **WHEN** a finding has confidence 10
- **THEN** the finding retains the number 10 and both text and structured results identify it as 10 out of 10

### Requirement: Coding agents answer review prompts

`lgtmaybe mcp --agent-native` SHALL run the local engine with the MCP client
answering each completion. It MUST require no provider setup and never resolve
model credentials or call a model backend. Only one review runs per server.
<!-- anchor: cli.agent-native -->

#### Scenario: Review through the coding session
- **WHEN** the client calls `start_review` with the usual diff options
- **THEN** it receives a pending task with ID, redacted messages and response schema,
  or the complete result when no task is needed

#### Scenario: Default model for delegated tasks
- **WHEN** the client discovers the agent-native tools
- **THEN** the instructions ask it to inherit the session provider and model by default
  and wait for the matching subagent result before submitting an answer

#### Scenario: Continue through reflection
- **WHEN** the client calls `submit_review` with the current ID and a valid JSON answer
- **THEN** it receives the next task or the final findings, summary and incomplete flag

#### Scenario: Invalid or stale answer
- **WHEN** the ID is stale or the answer fails validation
- **THEN** the tool returns an error without advancing the current task

#### Scenario: Abandoned review
- **WHEN** the client calls `cancel_review`, disconnects or leaves a task unanswered for ten minutes
- **THEN** the server releases the review and refuses any later answer to that task

### Requirement: Register agent-native reviews

`lgtmaybe mcp install [client]` SHALL register the agent-native server for
the user and prompt for the client when omitted. It MUST preserve unrelated
settings and reject conflicting registrations.
<!-- anchor: cli.mcp-install -->

#### Scenario: Install twice
- **WHEN** a user installs twice for claude, codex, omp, pi, opencode, hermes, dsh, antigravity, zcode, zed, vscode or webstorm
- **THEN** one lgtmaybe-reviewer entry starts the server without provider flags

#### Scenario: Parent controls OMP reviews
- **WHEN** a user installs OMP or reinstalls over an unchanged installer-created reviewer
- **THEN** the blocking lens has no MCP servers and the parent retains the review tools
- **AND** the installer preserves customised reviewers

#### Scenario: Remove the OMP registration
- **WHEN** the user runs `lgtmaybe mcp uninstall omp`
- **THEN** remove the registration and the unchanged blocking reviewer created by install
