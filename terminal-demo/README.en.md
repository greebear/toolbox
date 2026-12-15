<div align="center">

# Terminal Demo

[← Toolbox](../README.en.md) · [简体中文](README.md) · **English**

Generate terminal GIFs for READMEs and technical guides from YAML. Script typing, keycaps, highlights and zoom.

[Quick start](GUIDE.en.md#setup) · [Step reference](GUIDE.en.md#steps) · [Agent prompt](GUIDE.en.md#agent)

</div>

**Offline rendering · 0 tokens.** The original scripts and Terminal Demo both render locally without calling a model.

| Local benchmark | Before | After | Savings |
|---|---:|---:|---:|
| Peak memory · original vs. optimized renderer | 696 MiB | 248 MiB | **64%** |
| GIF size · full frames vs. delta frames | 494 KiB | 147 KiB | **70.3%** |

[How we measured](#size) · The memory test produced byte-identical files. The encoding test preserved every pixel and frame duration.

![Zoom in on passing tests and frame the build artifact](../assets/terminal-demo.gif)

<sub>Commands and results are scripted text. Rendering never runs the commands or reads your terminal history.</sub>

## From script to GIF

[Install dependencies](GUIDE.en.md#setup) in the tool directory, then run the command below. The GIF appears next to the YAML file. Existing files are preserved.

```sh
./bin/terminal-demo render examples/demo.yaml
```

The [homepage preview](examples/preview.yaml) focuses on one action. Change the text and timing to tell your own story.

```yaml
title: demo.yaml  →  demo.gif
steps:
  - type: npm test
    ms: 800
  - key: Enter
  - output: "PASS  12 tests"
    ms: 350
  - focus: last
    zoom: 1.75
    ms: 2500
```

<a name="size"></a>
## How we measured the improvements

The original demos used custom JavaScript for each animation. Terminal Demo moves timing and content into version-controlled [YAML](examples/demo.yaml). Node.js runs the timeline, `@napi-rs/canvas` draws the terminal, and `gifenc` encodes the GIF.

**Peak memory.** We rendered the same [Codex Suggest demo](../assets/codex-suggest-demo.gif) twice on one Mac and measured peak resident memory with `/usr/bin/time -l`. The original script copied pixel data for each frame in a synchronous loop. Reading canvas pixels directly and yielding between frames cut peak memory by **448 MiB**. Terminal Demo uses both changes.

**GIF size.** The original scripts already supported delta encoding. For this separate test, we compared full and delta frames in the current renderer. Delta frames mark unchanged pixels as transparent so the player can reuse the preceding image.

| Same script, two encodings | Full frames | Delta frames | Size reduction |
|---|---:|---:|---:|
| [Full demo](examples/demo.yaml) · 37 frames | 505,351 B | 150,096 B | **70.3%** |
| [Homepage preview](examples/preview.yaml) · 23 frames | 335,145 B | 135,285 B | **59.6%** |

The local comparison used the same 1000 × 462 canvas, palette and timing. Only delta encoding changed. After coalescing the frames with ImageMagick, every frame matched in pixels and duration. Savings vary with motion. A stationary highlight usually compresses better than a large zoom.

## Rendering design

The [timeline](src/timeline.js) types one grapheme at a time and holds a single frame during pauses. The [renderer](src/render.js) reuses the background and adjusts zoom to fit the selected line.

```text
terminal-demo/
├── bin/terminal-demo    CLI and YAML validation
├── src/timeline.js      Typing, pauses and zoom timing
├── src/render.js        Terminal drawing and GIF encoding
├── examples/            Full demo and homepage preview
└── tests/               Timeline and isolated CLI tests
```

Use this for scripted walkthroughs. It does not capture a live terminal, ANSI sequences or interactive program state.
