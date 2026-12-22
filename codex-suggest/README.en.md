<div align="center">

# Codex Suggest

[← Toolbox](../README.en.md) · [简体中文](README.md) · **English**

Turn the latest Codex reply into an editable follow-up without typing from scratch. Press **Tab** or **→** to edit, **Enter** to send and **Esc** to dismiss.

[Build](GUIDE.en.md#setup) · [Usage and removal](GUIDE.en.md#usage) · [Token usage](GUIDE.en.md#stats) · [Tests](GUIDE.en.md#verify) · [Agent prompt](GUIDE.en.md#agent)

[Experimental Windows desktop companion](GUIDE.en.md#windows)

</div>

**15 drafts accepted from 54 suggestions · 10.84% more tokens than main usage.** A local snapshot on Dec 15, 2026 covered all 68 requests across five sessions. Accepting a draft leaves you in control of what gets sent.

| Measured usage | Main only | Main + Suggest | Added by Suggest |
|---|---:|---:|---:|
| Total tokens | 73,732,465 | 81,726,303 | **+7,993,838** |
| Uncached input tokens | 761,201 | 1,150,286 | **+389,085** |

Suggest accounted for **9.78%** of combined tokens. **95.13%** of its input came from cache. Each session starts with the turn that triggered its first recorded suggestion request. [Check your own usage](GUIDE.en.md#stats)

![A grey suggestion and the draft after Tab and editing](../assets/codex-suggest-demo.en.gif)

<sub>Terminal replay with a local mock model. Zoom and key indicators were added for clarity.</sub>

<details>
<summary>Read the interaction step by step</summary>

| Action | Composer | Sent? |
| --- | --- | --- |
| Wait for the turn to finish | Grey suggestion “Add a regression test” | No |
| Press Tab | Editable draft “Add a regression test” | No |
| Specify the edge case | “Add a regression test for New Year” | No |
| Press Enter | Codex receives the complete edited message | Yes |
| Press Esc on the next suggestion | The composer returns to its empty state | No |

</details>

**Compatibility** · A third-party build of Codex CLI 0.178.0 for Apple Silicon Macs. The separate launcher shares login and sessions with the original `codex` command, which remains available.

**[One-key updates](GUIDE.en.md#updates)** · Once a tested Apple Silicon package is published, press Enter at startup to install it. Use `codex-suggest rollback` to restore the previous installation.

> [!IMPORTANT]
> Each eligible turn can send one extra request with session context to your current model provider. Charges may apply even if no suggestion appears. A prediction never grants permission.

## How it works

1. **Identify the turn.** [adapter.py](adapter.py) listens for `TurnStarted` and `TurnCompleted` on the foreground main thread. Prediction requires a matching start and successful completion, an empty composer, no popup and Vim mode off. Persistent turns skip sampling so Tab remains available for steering.
2. **Request a draft asynchronously.** [suggestion.rs](suggestion.rs) passes the thread ID and expected turn ID to `thread/sample`. A new turn drops the old receiver. The client requests cancellation if the receiver closes or the 30-second timer expires. Results tagged with a different turn are discarded.
3. **Check again before display.** [filter.rs](filter.rs) rejects empty results, `NONE`, multiline text, control characters, drafts starting with `!` or `/` and suggestions longer than 120 characters. A busy, unfocused or nonempty composer hides the suggestion.
4. **Insert the draft.** `suggestion_key()` copies accepted text into the composer. The normal Enter handler sends the message.

## Code map

```text
codex-suggest/
├── build.sh             Prepare, patch, compile and validate
├── bin/
│   ├── codex-suggest    Standalone launcher
│   ├── fetch-hosts      Download and verify official companions
│   └── rustc-link       Select the linker for specific targets
├── adapter.py            Main-thread and composer integration
├── suggestion.rs        Sampling, cancellation, redraw and keys
├── usage.rs             Local sampling events and token counts
├── stats.py             Coverage, session totals and acceptance rate
├── filter.rs            Candidate text validation
└── tests/               Rust unit tests and Python terminal tests
```

The [build script](build.sh) prepares pinned upstream source under `.build/` and copies the Rust modules into the composer source tree. A candidate binary must pass the update notice and mock terminal tests before replacing the local build.

## Check the patch before compiling

Run from the Toolbox root. This downloads dependencies, verifies checksums and stops before compilation.

```sh
cd codex-suggest
./build.sh --prepare-only
```

After completing the [build guide](GUIDE.en.md#setup), start a session, resume one or disable predictions for one process.

```sh
./bin/codex-suggest
./bin/codex-suggest resume
CODEX_SUGGEST=0 ./bin/codex-suggest
```

**How do we check that drafts stay unsent?** The [terminal test](tests/test_terminal.py) records requests using a temporary HOME, a pseudo-terminal and a local mock server. It exercises Tab, Right and Esc, verifies the request count stays unchanged while editing, then checks the exact text received after Enter. No model credentials are needed.
