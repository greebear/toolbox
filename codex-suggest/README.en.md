# Codex Suggest

[← Toolbox](../README.en.md) · [简体中文](README.md) · **English**

Preview a suggested follow-up in the Codex terminal. **Tab** or **→** copies it into an editable draft. **Esc** dismisses it. Only **Enter** sends the draft.

![Illustration of a suggested prompt becoming an editable draft when Tab is pressed](composer.svg)

**Apple Silicon Mac** · Third-party build of Codex CLI 0.177.4. Each eligible turn may send one extra request with session context to your model provider. Usage charges may apply.

Prepare the source and verify the patch from the Toolbox root. This downloads dependencies and stops before compilation.

```sh
cd codex-suggest
./build.sh --prepare-only
```

[Build](GUIDE.en.md#setup) · [Usage and removal](GUIDE.en.md#usage) · [Tests](GUIDE.en.md#verify) · [Agent prompt](GUIDE.en.md#agent)
