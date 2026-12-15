# ![Toolbox](assets/toolbox.svg)

[简体中文](README.md) · **English** · [Contributing](CONTRIBUTING.en.md) · [Issues](https://github.com/greebear/toolbox/issues/new/choose) · [![Checks](https://github.com/greebear/toolbox/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/greebear/toolbox/actions/workflows/checks.yml)

**Turn the setup you figured out today into a tool you can use tomorrow.**

Toolbox collects independent developer tools with source code, design notes, reproducible instructions and prompts for coding agents. Pick a tool and run it yourself or with an agent.

| Category | Tool | What it does | Get started |
| --- | --- | --- | --- |
| Version control | [Git Identity](git-identity/README.en.md) | Switch between work and personal commit emails by remote host, including new clones. | [Setup](git-identity/GUIDE.en.md#setup) · [AI](git-identity/GUIDE.en.md#agent) |
| AI coding | [Codex Suggest](codex-suggest/README.en.md) | Preview the next prompt in the Codex terminal. Press Tab to accept, then edit before sending. | [Build](codex-suggest/GUIDE.en.md#setup) · [AI](codex-suggest/GUIDE.en.md#agent) |

## Choose your starting point

- **Run it yourself.** Follow the setup or build link. Check platform requirements and potential costs first. Each guide includes verification and removal steps.
- **Use a coding agent.** Select the AI link and copy the prompt for that tool. Enter credentials and private values only in your local terminal.
- **Explore the implementation.** Select a tool name for examples, design decisions and a code map. Install only the tools you need.

## Read and verify locally

```sh
git clone https://github.com/greebear/toolbox.git
cd toolbox
python3 -B tests/test_docs.py
```

This checks the bilingual guides, examples and local links without installing any tools. Each tool’s README covers its own tests and platform requirements.

## Repository layout

```text
toolbox/
├── <tool-name>/       One directory per tool
│   ├── README.md      Features, design and code map
│   ├── GUIDE.md       Setup, verification, removal and agent prompt
│   └── tests/         Tool-specific tests
├── assets/            Project and tool illustrations
├── tests/             Repository documentation checks
└── .github/           Automation and contribution templates
```

Simplified Chinese is the default. English documents use the `.en.md` suffix. [Documentation tests](tests/test_docs.py) automatically discover tool directories and verify navigation in both languages. See [Contributing](CONTRIBUTING.en.md) to add a tool.
