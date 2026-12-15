# Terminal Demo guide

[Overview](README.en.md) · [简体中文](GUIDE.md) · **English**

<a name="setup"></a>
## Render your first GIF

Use Node.js 22 or later, npm and a system monospace font. Install a font with Chinese glyphs for Chinese scripts. Setup downloads npm packages including a native Canvas component for your platform. Rendering needs no network, model credentials or screen recording permissions.

Start at the Toolbox root. The first install creates node_modules inside the tool directory. Running npm ci again rebuilds that directory.

```sh
cd terminal-demo
npm ci --ignore-scripts --no-audit --no-fund
./bin/terminal-demo render examples/demo.yaml
```

Open examples/demo.gif to check the result. Use a separate destination for the homepage preview.

```sh
./bin/terminal-demo render examples/preview.yaml -o preview.gif
```

Optionally link the command into a directory on your PATH. This preserves existing files of the same name.

```sh
mkdir -p "$HOME/.local/bin"
ln -s "$PWD/bin/terminal-demo" "$HOME/.local/bin/terminal-demo"
```

<a name="steps"></a>
## Compose the timeline

Copy [demo.yaml](examples/demo.yaml). Set an optional title and list the steps in playback order, with one action per step. Quote display text containing colons, hash signs or numeric values.

| Action | Effect | Timing |
|---|---|---|
| `type: npm test` | Type a new command line | 50 ms per grapheme by default |
| `key: Enter` | Display a keycap without sending a keystroke | 400 ms by default |
| `output: "PASS"` | Add one output line | 800 ms by default |
| `focus: last` | Frame the last line or use a 1-based line number | 1500 ms by default |
| `wait: 900` | Keep text visible and clear keycaps and focus | Value in milliseconds |

Set ms on any of the first four actions for a total duration in multiples of 50 ms. Allow at least 50 ms per typed grapheme. A focus step accepts zoom from 1 to 2, defaulting to 1. Allow at least 450 ms to zoom in and out. Increase the focus duration to hold the frame longer.

Each YAML file is limited to 64 KiB and 60 seconds. The 1000 × 462 canvas scrolls after six lines. Split wide lines into separate steps. Use fictional data as the GIF displays your text directly.

## Dependency updates

[Dependabot](../.github/dependabot.yml) checks npm dependencies on Mondays at 09:00 Shanghai time. [CI](../.github/workflows/terminal-demo.yml) tests Node.js 22, 24 and 26. Dependabot PRs also render both examples on Node.js 24 and compare the base and candidate on the same runner.

The [merge workflow](../.github/workflows/merge-demo-patch.yml) accepts only a single stable patch to Canvas, gifenc or yaml with matching lockfile changes, current main as its parent, and successful checks. Minor and major upgrades, extra files and uncertain results require review. A pixel or timing change blocks automatic merging. For each example, three runs supply median limits of 1.5 × baseline time + 0.5 seconds and 1.3 × baseline peak memory + 25 MiB.

Updates apply to the repository. Local Node.js and installed packages stay unchanged. After updating a clean checkout, run the following from the tool directory to reinstall locked packages.

```sh
npm ci --ignore-scripts --no-audit --no-fund
npm test
```

Maintainers can disable **Merge Terminal Demo patch** to pause automatic merges. To roll back an upgrade, revert its PR and reinstall from the restored lockfile.

## Verify and remove

Tests also require Python 3.9 or newer. They check looping, invalid input, file protection and inert command text in a temporary directory.

```sh
npm test
```

Remove your generated GIFs and the tool’s node_modules directory to clean up. If you linked the CLI, run this from the tool directory to remove the matching link.

```sh
if [ "$(readlink "$HOME/.local/bin/terminal-demo")" = "$PWD/bin/terminal-demo" ]; then
  unlink "$HOME/.local/bin/terminal-demo"
fi
```

<a name="agent"></a>
## Agent prompt

> Read terminal-demo/GUIDE.en.md. Turn my steps into a YAML demo under ten seconds using fictional data. Frame the most important result and zoom only if necessary for readability. Use the local CLI to render a fresh GIF and check timing and key frames. Do not execute simulated commands, read live history, install global commands or overwrite files.
