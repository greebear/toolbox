# Toolbox

**English** · [简体中文](README.zh-CN.md) · [Contributing](CONTRIBUTING.md) · [Issues](https://github.com/greebear/toolbox/issues/new/choose) · [![Checks](https://github.com/greebear/toolbox/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/greebear/toolbox/actions/workflows/checks.yml)

Two independent command-line tools for managing Git commit identities and reviewing suggested prompts in Codex. Each includes a manual guide, isolated tests and instructions for coding agents.

| Tool | Use case | Platform | Get started |
| --- | --- | --- | --- |
| [Git Identity](git-identity/README.md) | Select a work or personal commit email by remote host. | Git 2.36+ | [Setup](git-identity/GUIDE.md#setup) · [AI](git-identity/GUIDE.md#agent) |
| [Codex Suggest](codex-suggest/README.md) | Preview the next message and edit it before sending. | Apple Silicon Mac | [Build](codex-suggest/GUIDE.md#setup) · [AI](codex-suggest/GUIDE.md#agent) |

### Try the isolated tests

```sh
git clone https://github.com/greebear/toolbox.git
cd toolbox
python3 -B git-identity/tests/test_identity.py
python3 -B codex-suggest/tests/test_hosts.py
```

Both tests should print `OK`. They use temporary files and leave your Git settings and model account untouched.
