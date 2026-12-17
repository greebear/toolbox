# Agent Scope

[README](README.en.md) · [简体中文](GUIDE.md) · **English**

<a name="setup"></a>

## Build and configure

Use macOS or Linux, Rust 1.99.1, a C compiler, Node 22+ and npm in the tool directory. Builds download locked dependencies. Preview first and keep the executable in place.

```sh
(cd ui && npm ci --ignore-scripts && npm run build)
cargo +1.99.1 build --release --locked
S=./target/release/agent-scope
"$S" install --dry-run
```

The following changes all three user configurations. Backups precede edits. Existing callbacks are retained and a removable feedback instruction is appended. Merge symlinks or incompatible JSON manually. Substitute install --enhanced for install to enable tool events. Restart clients and review new Codex entries in /hooks.

```sh
"$S" install
"$S" start
"$S" status
"$S" open
"$S" import --days 7
"$S" tools
"$S" sessions
```

Open loopback port 17862 and test with a fictional lookup. Status detects configuration only. Claude uses PostToolUseFailure for failures. Restart the service after login.

## Focus on external tools

Issues, timeline and health share a scope selector. The default shows explicit Skill invocations, recognized skill scripts, MCP calls and locally selected tools. Choose all calls for built-ins and unidentified commands. Use `issues --external`, `tools --external` or `sessions --external` in the terminal. Omit the flag to list all calls.

Add command names to `tools.json` in the local data directory, for example `["order-cli", "report-cli"]`. Tools with aliases or custom rules are included automatically. Personal settings stay local.

`skill:` denotes explicit activation. `script:` denotes direct execution under a skill's scripts or bin directory. One task can run several scripts, so script counts do not measure activations. Reading instructions alone does not count. Missing metadata and complex wrappers can hide calls. Previously imported names are not backfilled automatically.

## Privacy, cost and rules

The user directory contains .agent-scope. SQLite retains session and call IDs, tool names, labels and timings without raw transcripts or output. Backups may contain secrets. Keep them private. The loopback UI has no user authentication. Avoid untrusted shared machines. Collection sends no model requests. Instructions and descriptions may add tokens.

Add tool, Rust regex and category tuples to rules.json in the data directory. Restart for new results. Keep real rules outside the repository.

```json
[["order-cli", "(?i)^DEMO_LOCKED$", "authentication"]]
```

## How L3 links feedback

Installation and upgrades add the same short instruction to each client. Merge manually edited blocks by hand. The instruction asks the agent to mention the actual tool name, problem and impact or action once per issue per turn in an existing progress update.

“Authentication failed” lacks a tool name. “order-cli authentication failed, switched to backup” attributes the fallback to order-cli. Matching considers recorded calls in the current turn and skips ambiguous tool names. For retries it prefers the latest call with failure evidence, then the most recent call. The inferred link leaves L1 and L2 unchanged.

Add shorthand names to aliases.json in the data directory. Restart the collector for new feedback.

```json
{"order-cli":["ORD"]}
```

## Personal rules for each user

All three files are optional. Keep them in the local user directory under `.agent-scope/`, outside repositories and synced folders. Matching runs locally. Rules are never added to prompts or bundled with the program. Each client's own conversation transport depends on its settings.

- `rules.json` matches L2 tool output. Allowed labels are `authentication`, `permission`, `rate_limit`, `upstream`, `request_error`, `business_error`, `partial`, `verified`.
- `aliases.json` maps actual tool names to shorthand.
- `feedback.json` matches clauses in public L3 responses. Each entry contains the actual tool name, Rust regex and fixed label. The same turn must mention the tool or alias. Hypothetical and negative statements are filtered. This example matches “ORD only accepts one record”.

```json
[["order-cli", "only accepts one record", "batch limit?"]]
```

Allowed L3 labels are `batch limit?`, `docs?`, `incomplete?`, `auth reported`, `permission reported`, `timeout reported`, `failure reported`, `fallback reported`.

The first matching private rule for the tool wins over defaults. Migrate any free-form labels to listed values. Restart after editing or removing files. Changes affect new records only. Invalid configurations prevent loading. The database and local UI contain tool names and session IDs. Keep the data directory private. Build from this tool directory and check before distribution.

```sh
python3 -B tests/test_scope.py
cargo package --list --allow-dirty
```

## Navigation and storage

Open a group from the overview, then a call and its session. Use Back, Forward, Escape in the drawer or the parent link. Reloading a local link restores its view. Free text stays in browser history state. Links use opaque identifiers and work only with the same local dataset.

Opening a call reads the corresponding local log on demand for up to 30 days. The response contains only recognized diagnostic phrases, codes and masked frame locations. Missing, ambiguous or expired evidence is indicated explicitly. No raw output is saved.

Large imports compress sessions with Zstandard. The panel builds temporary indexes in memory. Before upgrading, stop the service and back up the data directory locally. To repack an existing database, run `agent-scope compact` while stopped and restart. Older binaries cannot read compressed sessions. To roll back, stop the service, keep the new directory separately and restore the backup and matching binary.

<a name="diagnosis"></a>

## Diagnostics and leads

- New means first observed in the selected period for the current client scope. Repeated means two or more occurrences of a tool and issue pair in that period. Reopened means a new occurrence after the latest resolved mark. Groups can overlap.
- L1 distinguishes interruption from user cancellation. L2 recognizes explicit protocol status, `success`, `ok` and partial failure. Arbitrary numeric business codes remain unknown. L3 uses public feedback in the same turn.
- A subsequent call within 60 seconds of a known failure can suggest a retry or tool switch. Missing durations, overlaps, tied starts and other turns are excluded. Pending calls older than five minutes are also leads. Leads do not add to the issue total.
- Details show up to three calls on either side in the same turn, or nearby AGY steps if the turn is unknown. Navigate within the current page or locate the exact call in the full session. Copy includes only sanitized diagnostics.
- For a resolved mark, compare failure counts with total calls across clients in the seven days before and after. Fewer than ten calls on either side means insufficient evidence.
- Local `advice.json` accepts entries like `[["order-cli","authentication","Check demo login"]]`. The first matching tool and layer label wins. Up to 240 characters are displayed locally and excluded from storage and copying. Missing or malformed files fall back to built-in advice. Keep credentials out.
- Read-only `GET /api?page=signals&scope=external` accepts time, agent and offset filters for groups and leads. `GET /api/calls/:key` adds context, attribution basis, advice, before and after counts and session offset. Missing calls return 404.

<a name="errors"></a>

## Inspect errors

Select a tool or issue to see fingerprint counts, distinct sessions and all matching calls, filtered before pagination in pages of 500. The timeline also shows summaries. The terminal lists errors with retained evidence from the last 30 days. The last command resets import cursors and backfills existing local logs after an upgrade. It merges by session and call ID without executing tools again.

```sh
"$S" errors --external
"$S" errors order-cli
"$S" import --replay --days 30
```

For execution or business failures the collector checks stderr, JSON error fields and stack traces in memory. A summary is limited to 1 KB and contains only recognized protocol and system codes, predefined reasons and up to two file extensions and line numbers without paths. No tokens, cookies, passwords or raw output enter the summary. Unrecognized failures retain their existing classification. Fingerprints group by tool, code and normalized reason. Different causes may share a fingerprint.

Summaries expire 30 days after the call and are pruned when the database opens and during background scans. Statistics and dispositions remain. Logs without timestamps use file modification time. Processing stays local.

## Undo

```sh
"$S" stop
"$S" uninstall
```

Only managed settings are removed. After checking the configuration you may manually remove the data directory including backups.

<a name="agent"></a>

## AI prompt

> Read the guide, build and verify installation and removal using a temporary HOME and isolated CODEX_HOME with fictional data. Preserve live settings.
