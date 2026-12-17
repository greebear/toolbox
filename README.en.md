<div align="center">

# ![Toolbox](assets/toolbox.svg) Toolbox

[简体中文](README.md) · **English** · [Contributing](CONTRIBUTING.en.md) · [Quick checks](CODE_STANDARDS.en.md) · [Issues](https://github.com/greebear/toolbox/issues/new/choose) · [![Checks](https://github.com/greebear/toolbox/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/greebear/toolbox/actions/workflows/checks.yml)

Developer tools you can run yourself or set up with a coding agent.

<sub>Click a tool name or animation for the full demo and setup guide.</sub>

</div>

<table>
<tr>
<td width="42%" valign="middle">

### [Git Identity](git-identity/README.en.md)

Commit with the right email when you switch projects. Git picks the profile from the remote host.

[Setup](git-identity/GUIDE.en.md#setup) · [Agent prompt](git-identity/GUIDE.en.md#agent)

</td>
<td width="58%" valign="middle">

[![Two projects, two commit emails](assets/git-identity-preview.gif)](git-identity/README.en.md)

</td>
</tr>
<tr>
<td width="42%" valign="middle">

### [Codex Suggest](codex-suggest/README.en.md)

Preview a follow-up in Codex CLI. Press Tab to edit it, Enter to send, or Esc to dismiss.

- **15 of 54** suggestions accepted as editable drafts.
- **+10.84%** tokens over main usage across five sessions.

[See measured usage and scope](codex-suggest/GUIDE.en.md#stats)

[Build](codex-suggest/GUIDE.en.md#setup) · [Agent prompt](codex-suggest/GUIDE.en.md#agent)

</td>
<td width="58%" valign="middle">

[![A grey suggestion and the draft after Tab and editing](assets/codex-suggest-preview.en.gif)](codex-suggest/README.en.md)

</td>
</tr>
<tr>
<td width="42%" valign="middle">

### [Terminal Demo](terminal-demo/README.en.md)

Turn YAML into a terminal GIF for your README. **Offline rendering · 0 tokens.**

- Renderer peak memory · 696 → 248 MiB **(−64%)**
- Delta-encoded GIF · 494 → 147 KiB **(−70.3%)**

[Renderer and encoding benchmarks](terminal-demo/README.en.md#size)

[Quick start](terminal-demo/GUIDE.en.md#setup) · [Agent prompt](terminal-demo/GUIDE.en.md#agent)

</td>
<td width="58%" valign="middle">

[![Typing npm test, pressing Enter and zooming in on the result](assets/terminal-demo-preview.gif)](terminal-demo/README.en.md)

</td>
</tr>
<tr>
<td width="42%" valign="middle">

### [Agent Scope](agent-scope/README.en.md)

View external tool and skill calls across Codex, Claude Code and Antigravity CLI in one place. Filter by errors, timeouts or slow calls, then open the related session and inspect the error details.

[Setup](agent-scope/GUIDE.en.md#setup) · [AI prompt](agent-scope/GUIDE.en.md#agent)

</td>
<td width="58%" valign="middle">

[![Agent Scope](assets/agent-scope-preview.webp)](agent-scope/README.en.md)

</td>
</tr>
</table>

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
├── assets/            Logo, terminal previews and demos
├── tests/             Repository documentation checks
└── .github/           Automation and contribution templates
```

Simplified Chinese is the default. English documents use the `.en.md` suffix. [Documentation tests](tests/test_docs.py) automatically discover tool directories and verify navigation in both languages. See [Contributing](CONTRIBUTING.en.md) to add a tool.
