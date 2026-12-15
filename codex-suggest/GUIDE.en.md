# Codex Suggest build and usage guide

[← Codex Suggest](README.en.md) · [简体中文](GUIDE.md) · **English**

The standalone `codex-suggest` command adds editable next-message predictions to [Codex CLI 0.177.4](https://github.com/openai/codex/tree/rust-v0.177.4). After a successful turn, a suggestion may appear in the idle composer. The original `codex` command stays available.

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

The first command verifies the source and two [official release artifacts](https://github.com/openai/codex/releases/tag/rust-v0.177.4), prepares a pinned rusty_v8 revision, applies the patch and tests the filter. [bin/fetch-hosts](bin/fetch-hosts) downloads `codex-code-mode-host` and `codex-exec-server`. You can stop here to check patch compatibility without compiling. The second command repeats preparation, builds the release binary and tests update notifications and terminal behavior against a mock model. Expect `codex-cli 0.177.4` from the final command.

- Keep changes in the patch and source files in this directory. Preparation resets the patched files under `.build/`. Cargo and rustup also use their own caches.
- If a SHA-256 check fails, verify the version and source, then move the affected archive out of the cache and retry. Keep integrity checks enabled.
- For linker failures, verify ARM64 rustup and run `rustc -vV` under `.build/src/codex-rs/`. The build uses three jobs and disables cross-crate link-time optimization.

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

<a name="verify"></a>

## 4. Implementation and verification

[tui.patch](tui.patch) connects main-thread events, keyboard handling and the composer. [suggestion.rs](suggestion.rs) requests a draft via [thread/sample](https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/app-server/src/thread_sample.rs), discards stale results and times out after 30 seconds. [filter.rs](filter.rs) rejects empty responses, NONE, multiline text, control characters, drafts starting with `!` or `/` and text longer than 120 characters. Some turns produce no suggestion.

After building, rerun the tests below. They use a temporary home directory, a mock model on localhost, a pseudo-terminal and a temporary update cache. They check editing, dismissal and the absence of automatic sends. No model credentials are required.

```sh
python3 -B tests/test_update.py
python3 -B tests/test_terminal.py
```

The official update notification does not update this build. When porting the patch, review the upstream version, checksums, V8 revision, event interfaces and interaction tests together.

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
