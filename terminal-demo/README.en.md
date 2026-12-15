<div align="center">

# Terminal Demo

[← Toolbox](../README.en.md) · [简体中文](README.md) · **English**

**Keep terminal demos in sync with your code.** When a command changes, edit one line of YAML and render your README GIF again.

[Quick start](GUIDE.en.md#setup) · [Step reference](GUIDE.en.md#steps) · [Agent prompt](GUIDE.en.md#agent)

</div>

**Node.js** reads the YAML, **`@napi-rs/canvas`** draws the terminal, keycaps and highlights, and **`gifenc`** marks unchanged pixels as transparent. Review the script alongside your code. After setup, rendering works offline without screen capture or model calls.

> [!TIP]
> **8.25 seconds · 147 KiB · [70.3% smaller than full-frame encoding](#size)**
>
> The demo zooms in on the test result, then frames the build size in blue. Adjust both effects in [YAML](examples/demo.yaml).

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
## How the GIF stays small

Typing one character leaves most of the terminal unchanged. The [renderer](src/render.js) writes the first frame in full. In later frames, transparent pixels let the player keep the previous content.

| Same script, two encodings | Full frames | Delta frames | Size reduction |
|---|---:|---:|---:|
| [Full demo](examples/demo.yaml) · 37 frames | 505,351 B | 150,096 B | **70.3%** |
| [Homepage preview](examples/preview.yaml) · 23 frames | 335,145 B | 135,285 B | **59.6%** |

The local comparison used the same 1000 × 462 canvas, palette and timing. Only delta encoding changed. After coalescing the frames with ImageMagick, every frame matched in pixels and duration. Savings vary with motion. A stationary highlight usually compresses better than a large zoom.

## Rendering design

The [timeline](src/timeline.js) types one grapheme at a time and holds a single frame during pauses. The [renderer](src/render.js) reuses the background, reads canvas pixels directly and yields to the event loop between frames to reduce temporary memory use. Zoom adjusts to fit the selected line.

```text
terminal-demo/
├── bin/terminal-demo    CLI and YAML validation
├── src/timeline.js      Typing, pauses and zoom timing
├── src/render.js        Terminal drawing and GIF encoding
├── examples/            Full demo and homepage preview
└── tests/               Timeline and isolated CLI tests
```

Use this for scripted walkthroughs. It does not capture a live terminal, ANSI sequences or interactive program state.
