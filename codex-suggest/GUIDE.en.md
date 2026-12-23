# Codex Suggest build and usage guide

[← Codex Suggest](README.en.md) · [简体中文](GUIDE.md) · **English**

The standalone `codex-suggest` command adds editable next-message predictions to [Codex CLI 0.178.0](https://github.com/openai/codex/tree/rust-v0.178.0). After a successful turn, a suggestion may appear in the idle composer. The original `codex` command stays available.

| Input | Effect |
| --- | --- |
| Tab or → | Copy the suggestion into the draft for editing |
| Esc | Dismiss it |
| Type | Hide the suggestion and keep your own text |
| Enter | Send the draft |

> [!IMPORTANT]
> **Cost and privacy.** Each eligible turn may send one additional request to your model provider using the current conversation context. Usage charges may apply. A suggestion never grants approval. Review the full draft before sending because long suggestions may be clipped. This third-party patch targets local, persistent main sessions. It skips replay, subagents and Vim mode.

<a name="setup"></a>

## 1. Check your environment

Start at the repository root in a native ARM64 terminal on an Apple Silicon Mac. Install Xcode Command Line Tools, Git, Python 3 and [rustup](https://rustup.rs/). Allow at least 10 GB of free space for downloads, Rust dependencies and the build.

```sh
cd codex-suggest
uname -sm                 # Darwin arm64
xcode-select -p
git --version
python3 --version
rustup --version
df -h .
```

If needed, run `xcode-select --install`. After installing rustup, open a new terminal and verify that `rustc` and `cargo` are on your PATH. The upstream source pins Rust 1.99.1. To install it in advance, run the following command.

```sh
rustup toolchain install 1.99.1 --component clippy,rustfmt,rust-src
```

## 2. Prepare and build

```sh
./build.sh --prepare-only
./build.sh
./bin/codex-suggest --version
```

The first command verifies the source and two [official release artifacts](https://github.com/openai/codex/releases/tag/rust-v0.178.0), prepares a pinned rusty_v8 revision, applies the patch and tests the filter. [bin/fetch-hosts](bin/fetch-hosts) downloads `codex-code-mode-host` and `codex-exec-server`. You can stop here to check patch compatibility without compiling. The second command repeats preparation, builds the release binary and tests update notifications and terminal behavior against a mock model. Expect `codex-cli 0.178.0` from the final command.

- Keep changes in the patch and source files in this directory. Preparation resets patched files in the version-specific cache under `.build/0.178.0/`. Cargo and rustup also use their own caches.
- If a SHA-256 check fails, verify the version and source, then move the affected archive out of the cache and retry. Keep integrity checks enabled.
- For linker failures, verify ARM64 rustup and run `rustc -vV` under `.build/0.178.0/src/codex-rs/`. The build uses three jobs and disables cross-crate link-time optimization.

<a name="usage"></a>

## 3. Run or disable

```sh
./bin/codex-suggest
./bin/codex-suggest resume
CODEX_SUGGEST=0 ./bin/codex-suggest
```

The launcher passes `--no-daemon` and shares the standard Codex login and sessions. First use may require signing in. The last command disables predictions for that process. Use `codex` to return to the official CLI.

For an optional shortcut, check that `~/.local/bin` is on PATH and the name is free. Run these commands from the tool directory.

```sh
mkdir -p "$HOME/.local/bin"
ln -s "$PWD/bin/codex-suggest" "$HOME/.local/bin/codex-suggest"
```

To uninstall the shortcut, run this from the same directory. It removes only a symlink pointing to this launcher. To reclaim space you can also remove this tool’s `.build/` directory.

```sh
link="$HOME/.local/bin/codex-suggest"
if [ -L "$link" ] && [ "$(readlink "$link")" = "$PWD/bin/codex-suggest" ]; then
    unlink "$link"
fi
```

<a name="updates"></a>

### One-key updates on Apple Silicon

Use this checkout’s launcher with Python 3.9+ and curl. After the first package is published, the first command below can also install it without Rust. Run commands individually from the tool directory. The third restores one previous installation. The last skips the startup check once.

```sh
./bin/codex-suggest update
./bin/codex-suggest --version
./bin/codex-suggest rollback
CODEX_SUGGEST_UPDATE=0 ./bin/codex-suggest
```

Interactive starts, resume and fork check the public Toolbox release manifest after 2 hours on success or 15 minutes on failure. Enter installs, 2 defers and 3 skips that version. Manual update ignores the delay and skip. Each installation downloads three executables (about 500 MB total), verifies SHA-256 and checks the CLI version before switching. Downloads and old versions stay separate from the official CLI. Network or validation failures keep the last selection. Restart other sessions to use the new version.

The [workflow](../.github/workflows/suggest.yml) checks upstream every 2 hours on main. It publishes a versioned package after compilation and mock tests, then updates the suggest-channel manifest. This trusts the publishing repository. The manifest is not independently signed. Before the first release, use the source build. Updates cover the three executables only. Refresh this checkout for launcher changes. To restore source selection, move `.build/updates` aside while no update is in progress. The original build remains in `.build/bin`.

<a name="stats"></a>

### How many extra tokens did Suggest use?

**Suggest used 7,993,838 extra tokens across five sessions.** A seven-day snapshot on Dec 15, 2026 captured usage for all 68 requests. Of 54 suggestions shown, **15 were accepted as drafts (27.78%)**. Acceptance puts text in the editor. Only Enter sends it.

| Highlighted metric | Calculation | Result |
|---|---|---:|
| Over main | 7,993,838 ÷ 73,732,465 main tokens | **+10.84%** |
| Suggest share | 7,993,838 ÷ 81,726,303 combined tokens | **9.78%** |
| Uncached input share | 389,085 ÷ 1,150,286 combined uncached input tokens | **33.83%** |

Suggest used 7,991,842 input tokens, including **7,602,757 cached (95.13%)**, plus 1,996 output tokens. The totals include requests that produced no visible suggestion. These ratios describe token usage, not billing.

**Check your own usage**

Rebuild and start or resume a session with the new binary. Run these commands from the tool directory. Omit `./bin/` if you installed the shortcut. Reports read local files without making model requests.

```sh
./bin/codex-suggest stats
./bin/codex-suggest stats --days 7 --by-session
./bin/codex-suggest stats --json
```

**Scope** includes only sessions with requests in the selected period. For each session, counting starts with the entire turn that triggered the first recorded request. Later turns without suggestions count too. If tracking predates the selected window, only usage within the window counts. Percentages use pooled totals.

The log records requests to the second, with no enablement timestamp. To locate the first turn, the report looks for a unique completion in that second or the preceding second, matches the start by turn ID and subtracts the preceding cumulative token count. Missing or ambiguous boundaries leave the share blank.

`--by-session` highlights each session’s share at the start of its row. With `NO_COLOR=1` or redirected output, brackets replace color. JSON returns decimal fractions in `suggest_share`, `uncached_input_share` and `overhead`. Missing main usage, incomplete metering or a zero denominator yields `—` or JSON `null` for the affected metric. A filtered `NONE` or an Esc dismissal still counts toward measured usage.

| Metric | Definition |
| --- | --- |
| Suggestions | Sum of `inputTokens + outputTokens` returned by each `thread/sample`. Input already includes cached tokens. Excludes main replies, other tools and subagents. |
| Cache hit rate | Cached input divided by total input across measured requests. The upstream CLI may report absent cache details as zero. In that case the actual hit rate is unknown. |
| Acceptance rate | Tab or → acceptances divided by suggestions shown. Repaints count once. Acceptance does not require sending. |
| Tokens per acceptance | All suggestion tokens divided by acceptances. Shown as `—` for incomplete coverage or zero acceptances. |
| Time and sessions | `--days 7` selects requests started in the last 168 hours. `--by-session` lists the latest attempt time, measured requests, attempts and known tokens per session fingerprint. Use `--en` for English labels. |

**Coverage gaps** include unavailable usage (`missing`), cancellation (`cancel`), timeout (`timeout`), failure (`error`) and an in-flight or interrupted request (`unfinished`). With gaps, the report shows a known subtotal and JSON sets `complete` to `false`. With no measured requests, the total is `null`. Only recorded attempts are covered. Earlier sessions, internal retries and billing cannot be reconstructed.

[usage.rs](usage.rs) records usage before filtering. [stats.py](stats.py) deduplicates by request ID. The file at `$CODEX_HOME/suggest-usage.jsonl` (default `~/.codex/suggest-usage.jsonl`) is created with mode `0600`. It contains only timestamps, random request IDs, hashed session ID prefixes, events and counts. To reset, close all Suggest processes and remove that file. Start with `CODEX_SUGGEST=0` to disable predictions and new records.

<a name="verify"></a>

## 4. Implementation and verification

[adapter.py](adapter.py) connects main-thread events, keyboard handling and the composer. [suggestion.rs](suggestion.rs) requests a draft via [thread/sample](https://github.com/openai/codex/blob/rust-v0.178.0/codex-rs/app-server/src/thread_sample.rs), discards stale results and times out after 30 seconds. [filter.rs](filter.rs) rejects empty responses, NONE, multiline text, control characters, drafts starting with `!` or `/` and text longer than 120 characters. Some turns produce no suggestion.

After building, rerun the tests below. They use a temporary home directory, a mock model on localhost, a pseudo-terminal and a temporary update cache. They check editing, dismissal and the absence of automatic sends. No model credentials are required.

```sh
python3 -B tests/test_stats.py
python3 -B tests/test_shares.py
python3 -B tests/test_update.py
python3 -B tests/test_terminal.py
```

The official update notification does not update this build. When porting the patch, review the upstream version, checksums, V8 revision, event interfaces and interaction tests together.

### Source compatibility replay

Run these commands from the tool directory. The first checks eight samples from 0.174.0 through 0.178.0. The second selects one version. Both require network access, curl and rustfmt from Rust 1.99.1. Replay generates and parses code without executing or installing it. Build and run the mock terminal tests separately for the target release.

```sh
python3 -B replay.py
python3 -B replay.py 0.178.0
```

[upstream.conf](upstream.conf) pins the build version, checksums and V8 commit. The adapter selects the thread API from source and stops on unknown or ambiguous matches. Check upstream changes and add regression tests before retrying. To roll back, build the previous release tag separately or run the official `codex`.

<a name="agent"></a>

## Run with an agent

```text
Read AGENTS.md and codex-suggest/GUIDE.en.md in https://github.com/greebear/toolbox.
Check Apple Silicon, storage, Xcode tools, Python and rustup. Explain the extra model request and privacy impact.
In codex-suggest, run ./build.sh --prepare-only. With permission, run ./build.sh and ./bin/codex-suggest --version.
Report the version and isolated test results. Preserve the original CLI, symlinks and global settings.
Do not call a real model, upload logs or bypass checks. Identify the failing step if anything stops.
```

This directory retains the upstream [LICENSE](LICENSE) and [NOTICE](NOTICE). The patch modifies TUI events, draft rendering and key handling. This repository distributes source changes, helpers and tests only.

<a name="windows"></a>

## Windows desktop companion (experimental)

This optional Python process displays a floating suggestion above the Windows desktop composer. It leaves the Mac CLI and the desktop installation unchanged. It targets x64 Windows, Python 3.13 x64 and the 0.177.4 desktop backend. It depends on the local state_5.sqlite index, JSONL events, the bundled backend and UI Automation control names. Updates may break detection.

**Privacy and cost.** Starting with the flag below allows an extra model request per eligible turn. A separate, read-only, ephemeral Codex CLI invocation ignores user configuration and uses the default model and sign-in. Its provider may differ from your chat. It receives up to the first 1,200 characters of your last message and the last 2,400 characters of the reply. Credential detection is incomplete. Stop before working with sensitive chats. No prediction is sent by the isolated test.

From the repository root in PowerShell, run the first four commands for setup and testing. Run the last command only if you accept the model usage above.

```powershell
cd codex-suggest/windows
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B test_suggest.py
.\.venv\Scripts\python.exe -B suggest.py --enable-prediction
```

After a new reply, focus the empty composer within 15 minutes. The title must match one local chat. Check status.txt if no suggestion appears. Suggestions and result notices stay visible while you read or copy text in the same chat, provided the empty composer remains visible. Refocus the composer to use shortcuts. The last 20 status changes are kept in status.txt without chat contents. Returning to the same turn restores a pending suggestion. A temporary keyboard hook is active only while the suggestion is visible. Tab or Right inserts a draft, Esc dismisses it, and Enter remains under your control. Test with a fictional chat and check that the draft stays editable. The automated test simulates the keys and verifies the Unicode events without typing into a real window.

To stop, run `.\.venv\Scripts\python.exe stop.py` in another PowerShell window in the same directory. Allow up to 35 seconds for an active request. After exit, remove the dedicated virtual environment, status.txt and stop.flag if no longer needed. There are no startup entries.

**Agent prompt** — Review the Windows companion and run the isolated tests in its own virtual environment. Explain costs and privacy. Wait for my approval before enabling model requests. Leave the Mac build and global settings untouched.
