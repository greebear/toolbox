# Agent Scope

[Toolbox](../README.en.md) · [简体中文](README.md) · **English**

Trace tool calls across Codex, Claude Code and Antigravity CLI on your machine. See what slowed down, what failed and how the agent responded.

[Setup and removal](GUIDE.en.md#setup) · [AI prompt](GUIDE.en.md#agent) · [Local rules](GUIDE.en.md#diagnosis)

![A zero exit code hides an HTTP 401 and a backup tool succeeds](../assets/agent-scope-preview.webp)

**Exit code 0, but the lookup failed.** Filter by Codex and open the OrderCLI authentication error to see the HTTP 401 and the successful fallback.

<details>
<summary>Step through the demo (fictional data, Chinese UI). Click any image to enlarge.</summary>

**Start with impact**　Select Codex in the distribution chart and see which tools affected the most sessions.

[![Start with impact](../assets/agent-scope-overview.webp)](../assets/agent-scope-overview.webp)

**Find recurring failures**　OrderCLI had 24 authentication failures. Open one call to compare the exit code with the response.

[![Find recurring failures](../assets/agent-scope-issues.webp)](../assets/agent-scope-issues.webp)

**Check the rest of the turn**　The process exited cleanly (L1) but returned HTTP 401 (L2). The agent reported switching to BackupCLI (L3). Follow the next call to verify the fallback.

[![Check the rest of the turn](../assets/agent-scope-context.webp)](../assets/agent-scope-context.webp)

</details>

The Rust collector runs locally, makes no additional model calls and never syncs rules or conversations. Optional feedback instructions use a few prompt tokens.

## One query, three kinds of evidence

Fictional enhanced-mode example. Hooks are local callbacks triggered by the client.

```text
User requests an order lookup
  │
  ├── Model #1
  ├── PreToolUse             Start timer
  ├── Call #1  OrderCLI
  ├── PostToolUse
  │   ├── L1  Process exit?   Clean · exit 0 · 1.07 s
  │   └── L2  Order found?    Authentication failed · HTTP 401
  │
  ├── Model #2               “OrderCLI failed, switched to backup”
  ├── PreToolUse             Start timer
  ├── Call #2  BackupCLI
  ├── PostToolUse
  │   ├── L1  Process exit?   Clean · exit 0 · 0.82 s
  │   └── L2  Order found?    Confirmed · success=true
  │
  ├── Model #3               Returns order details
  └── Stop                   End of turn
      └── L3  Task impact?    Agent reports a workaround

Issues     2 calls · 1 authentication issue · 0 extra model requests
```

L1 tracks execution and timing. L2 requires explicit evidence of business success. L3 captures reported impact, which may need verification. For example, individual lookups may all succeed while the agent reports missing batch support. A question mark indicates an unverified signal.

## Inspect an issue

[Error details and backfill](GUIDE.en.md#errors)

The overview defaults to seven calendar days and prioritizes open issues by distinct affected sessions. The time filter applies to the overview only. Select a client on the left to filter the overview and details. Select it again to clear. Source counts remain visible for comparison. Select a layer on the right to narrow the list further. Open an issue to see every signal for the same call.

| Layer | Evidence | Examples |
|---|---|---|
| L1 Execution | Process or tool outcome | Failed process, timeout |
| L2 Business | Tool response | Authentication failure, permission denied, rejected request |
| L3 Agent feedback | Agent-reported impact | Missing batch support, switching tools |
| Performance | Measured latency | Slow call ≥ 30 seconds |

Each call counts once in order of L2, L1, L3 and performance. Exit 0 with HTTP 401 and an agent report counts under L2. Details retain the other evidence. Missing days do not establish availability.

Select a bar to filter the list by date. Shift-click another bar to extend the range. Select the same interval again to clear it. Click an issue for tool-specific evidence. Resolving a group preserves historical counts. New occurrences reopen the issue.

The flow shows issue counts by agent. The ranking counts distinct affected sessions per tool. Select a tool to inspect all its issues or a category to filter the list. Each row's share uses all calls to that tool in the period as its denominator. Mean and maximum latency use only timed calls with that issue. Each sparkline scales to its own peak.

Run after building. The default lookback is seven days. Click a tool and then a session to inspect related calls.
```sh
./target/release/agent-scope open
./target/release/agent-scope issues
```

Standard mode reads incremental transcripts and uses Stop only. Enhanced mode adds tool callbacks. Events depend on client support. Interruptions, truncated outputs and incomplete transcripts can yield unknown states or missing calls.

[Adapters](src/input.rs) · [Rules](src/model.rs) · [Service](src/service.rs) · [Demo](demo.yaml)

### Local navigation

`/ → /issues/:key → /calls/:key → /sessions/:key`

Use Back or Forward to revisit a selection. Open a call to see sanitized local diagnostics. See [storage and rollback](GUIDE.en.md).

### From issue to diagnosis

```text
Issues   New · Repeated · Reopened   │ Separate leads
  └─ Select an issue → Select one call
      ├─ L1  Exit 0     L2  Auth failure    L3  Reported fallback
      ├─ Same turn      order-cli → backup-cli
      └─ Suggested step Check credential expiry → Full session
```

A tool change alone is a lead. Reported fallback requires public agent feedback. See [rules and private advice](GUIDE.en.md#diagnosis).

## Reproduce the benchmark

On one macOS release build, importing a synthetic 502 MB Codex session with 10,000 calls to one tool took 0.24 s. The first tool response arrived 79.7 ms after startup. The next 100 local requests took 0.75 ms at P95 including JSON decoding. This sample excludes browser rendering. Results vary with hardware and session mix.

After building, run this from the tool directory using an isolated temporary home.

```sh
python3 -B tests/benchmark.py
```
