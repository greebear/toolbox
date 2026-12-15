# ![Toolbox](assets/toolbox.svg)

[简体中文](README.md) · **English** · [Contributing](CONTRIBUTING.en.md) · [Issues](https://github.com/greebear/toolbox/issues/new/choose) · [![Checks](https://github.com/greebear/toolbox/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/greebear/toolbox/actions/workflows/checks.yml)

**Switch projects without switching Git identities by hand. Pick up a Codex conversation with a draft already in reach.**

Toolbox contains two independent developer tools. Install either one with a step-by-step guide or hand its setup prompt to a coding agent.

| Tool | When to use it | Get started |
| --- | --- | --- |
| **[Git Identity](git-identity/README.en.md)** | Work GitLab and personal GitHub projects share a directory. You want the right email for every commit, including new clones. | [Setup](git-identity/GUIDE.en.md#setup) · [Agent prompt](git-identity/GUIDE.en.md#agent) |
| **[Codex Suggest](codex-suggest/README.en.md)** | Preview a follow-up in the Codex terminal. Press Tab to accept it, then edit before sending. | [Build](codex-suggest/GUIDE.en.md#setup) · [Agent prompt](codex-suggest/GUIDE.en.md#agent) |

## How the tools fit into your day

**Work on a private service in the morning and send an open-source PR in the afternoon.** Git Identity generates native `includeIf` rules. Python runs during setup only. Git 2.36+ handles each commit locally when work and personal projects use separate hosts. [See how matching works](git-identity/README.en.md)

**Codex just fixed a bug and you want a regression test.** Codex Suggest can draft a follow-up after the turn ends. Keep typing or press Esc to ignore it. The separate Apple Silicon Mac build uses the current session context and may incur additional model charges. [See how a suggestion reaches the composer](codex-suggest/README.en.md)

## Try the isolated tests

```sh
git clone https://github.com/greebear/toolbox.git
cd toolbox
python3 -B git-identity/tests/test_identity.py
python3 -B codex-suggest/tests/test_hosts.py
```

Both commands should print `OK`. The first checks identity selection and recovery in a temporary repository. The second checks that the build rejects a corrupt archive. Neither changes your Git settings or calls a model.

## Repository layout

```text
toolbox/
├── git-identity/      Git configuration, backups and recovery
├── codex-suggest/     Codex terminal patch, build and mock tests
├── assets/            README illustrations
├── tests/             Navigation, examples and asset checks
└── .github/           Automation and contribution templates
```

The tools have independent runtimes. Start with [identity.py](git-identity/identity.py) or [suggestion.rs](codex-suggest/suggestion.rs). Each README explains the implementation. Its companion GUIDE covers setup, verification and removal.

[Documentation tests](tests/test_docs.py) compare commands and configuration examples across languages. [GitHub Actions](.github/workflows/checks.yml) also checks Git behavior, build scripts and the Rust filter. The full macOS build and terminal tests [run separately on a Mac](codex-suggest/GUIDE.en.md#verify).
