<div align="center">

# Terminal Demo

[← Toolbox](../README.en.md) · [简体中文](README.md) · **English**

Turn a YAML script into a terminal GIF for your README. When a command changes, edit one line and render again.

[Quick start](GUIDE.en.md#setup) · [Step reference](GUIDE.en.md#steps) · [Agent prompt](GUIDE.en.md#agent)

</div>

![Zoom in on passing tests and frame the build artifact](../assets/terminal-demo.gif)

[This 8.25-second script](examples/demo.yaml) zooms in on a test result and frames the build size in blue. Commands and results are scripted text. After installation, rendering runs offline without executing commands or calling a model.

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

## Rendering design

The [timeline](src/timeline.js) types one grapheme at a time and represents a pause with a single frame. The [renderer](src/render.js) reads the canvas directly and encodes unchanged pixels as transparent. The viewport scrolls as needed and limits zoom to keep the selected line visible.

```text
terminal-demo/
├── bin/terminal-demo    CLI and YAML validation
├── src/timeline.js      Typing, pauses and zoom timing
├── src/render.js        Terminal drawing and GIF encoding
├── examples/            Full demo and homepage preview
└── tests/               Timeline and isolated CLI tests
```

Use this for scripted walkthroughs. It does not capture a live terminal, ANSI sequences or interactive program state.
