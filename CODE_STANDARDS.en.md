# Quick checks

[← Toolbox](README.en.md) · [简体中文](CODE_STANDARDS.md) · **English** · [Contributing and review](CONTRIBUTING.en.md)

Run from the repository root. Use `./scripts/check` during development. GitHub [Checks](.github/workflows/checks.yml) uses the same entry point.

| Command | Behavior |
| --- | --- |
| `./scripts/check --setup` | Install or update pinned quality tools |
| `./scripts/check` | Check repository quality and bilingual docs, then test affected tools |
| `./scripts/check --all` | Run the baseline suites for all four tools, including two temporary GIF renders |
| `./scripts/check --fix` | Reformat Python, Rust and Bash across the repository and run static checks. Inspect the edits and rerun checks |

## First run

Supported on macOS and Linux, x64 and ARM64. Install Git, Bash, Python 3.9+ with venv and pip, curl, tar, rustup, a C compiler, Node.js 22+ and npm. The main CI job uses Node.js 24.

```sh
./scripts/check --setup
./scripts/check --all
```

Setup downloads tools from the Python package index and GitHub Releases into `.build/quality/`. It uses rustup to install a missing toolchain. See [quality.py](scripts/quality.py) for versions. Remove `.build/quality/` to clear the local install. Rustup keeps its own toolchains. Render tests run `npm ci --ignore-scripts` in a temporary directory and may download dependencies. Your node_modules stays intact. No model credentials are needed.

## Before submitting

Use `type/short-name` such as `fix/git-identity-email`. The local check validates topic branches. Supply `--title` to preview title validation. GitHub checks the actual title and bot identity separately.

```sh
git fetch origin main
./scripts/check --title 'fix(git-identity): 保留已有邮箱'
```

- **Scope** compares the working tree to the merge base with `origin/main`, including staged, unstaged and non-ignored new files. Override with `--base <commit>`. Documentation and image changes alone skip tool suites. Shared changes, no changes or a missing base select all suites.
- **Common checks** cover Ruff, rustfmt, shfmt, ShellCheck, Node syntax, Git whitespace, Gitleaks, bilingual docs and check runner tests. Keep secrets, private logs, internal information and personal paths out of commits.
- **Differences** include GitHub's merge result, branch protection, Node matrix and dependency comparisons. For a full macOS client build, supplement `--all` with the [Mac guide](codex-suggest/GUIDE.en.md).
- **Troubleshooting** starts with the first failing command. Run `--setup` again for mismatched versions. Reproduce bugs in a failing test, update both languages, and report test results and untested platforms in the PR.
