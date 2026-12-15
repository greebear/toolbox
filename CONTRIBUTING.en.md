# Contributing to Toolbox

[← Toolbox](README.en.md) · [简体中文](CONTRIBUTING.md) · **English** · [Release guide](RELEASING.en.md)

Small fixes, translations, and standalone tools are welcome. Pick one change per pull request so reviewers can reproduce it.

## Add or update a tool

1. Use a short directory name such as `git-identity`. Keep source, tests, and setup instructions together.
2. Document prerequisites, side effects, costs, verification, and undo steps. Include a copyable agent prompt and a manual path.
3. Use `README.md` and `GUIDE.md` for Simplified Chinese by default. Use `.en.md` for English. Lead with the use case and setup links. Explain design decisions, limits and the code layout below the overview. Keep installation and recovery steps in the two GUIDE files. Translate prose and agent prompts. Keep `sh` and `ini` blocks identical. Link each translation to its own language.
4. Add one row per tool to both homepages. Keep the description and guide links on the left. On the right, link a short, looping GIF of the key interaction to the matching tool README. Use a short demo on the tool page and keep the project logo independent of the catalog.
5. [Documentation tests](tests/test_docs.py) discover tools by looking for `GUIDE.md` in top-level directories and check both languages. Add an isolated test for the tool to [Checks](.github/workflows/checks.yml).

## Check locally

From the repository root, run the relevant checks. The filter tests require `rustc`.

```sh
python3 -B tests/test_docs.py
python3 -B git-identity/tests/test_identity.py
python3 -B codex-suggest/tests/test_hosts.py
for file in codex-suggest/build.sh codex-suggest/bin/*; do bash -n "$file"; done
tmp=$(mktemp -d)
rustc --test codex-suggest/tests/suggestion.rs -o "$tmp/filter-tests"
"$tmp/filter-tests"
git diff --check
```

These checks skip the macOS build. For changes to the patch or terminal behavior, follow the [Mac guide](codex-suggest/GUIDE.en.md) and report which tests you ran.

## Before publishing

Review `git diff --cached`, `git var GIT_AUTHOR_IDENT` and `git var GIT_COMMITTER_IDENT` locally. Use fictional examples. Keep credentials, private domains, personal paths, logs and built binaries out of issues and commits. Preserve upstream notices.

## Code standards

Keep source, tests and usage notes with each tool. Register new tools in [test selection](scripts/checks.py), [CI](.github/workflows/checks.yml) and [CODEOWNERS](.github/CODEOWNERS). Update both languages for behavior changes. Document inputs, outputs, failures and side effects for public interfaces.

| Scope | Rules |
| --- | --- |
| Python | Ruff 0.9.5, 110 columns. Separate parsing from file I/O. Preserve unknown values. |
| Rust | rustfmt, Edition 2024. Handle errors and cancellation. Check session ownership before applying async results. Format patch modules individually. |
| Bash | shfmt 3.10.0, four spaces, ShellCheck 0.10.0. Quote paths, preserve error status and provide recovery before writing configuration. |
| JavaScript | Node.js 22+, two spaces. Commit the lockfile and run syntax checks and offline tests. |

With these tools installed, run the following from the root. Use `--fix` for formatting and inspect the diff before committing.

```sh
python3 -B scripts/checks.py
python3 -B tests/test_checks.py
gitleaks git --redact --no-banner .
```

## Branches and PR titles

Start from current main. Use `type/short-name` for the branch and `type(scope): description` for the PR. Use lowercase letters, digits and single hyphens in the name and optional scope. Omit the parentheses if there is no scope. Insert `!` before the colon for a breaking change. Descriptions can be in English or Chinese.

`feat` · `fix` · `docs` · `refactor` · `perf` · `test` · `build` · `ci` · `chore` · `style` · `revert`

```sh
python3 -B scripts/pr_naming.py feat/windows-desktop-suggest 'feat(codex-suggest): add Windows desktop helper'
python3 -B scripts/pr_naming.py fix/git-identity-email 'fix(git-identity): 修复邮箱匹配问题'
```

The required **PR naming** check runs again on title edits. Only the repository's Release Please and Terminal Demo Dependabot branches get a branch-name exception. Their titles are checked too. Intermediate commits are unrestricted. Squash Merge uses the PR title by default. Keep that title when merging.

## Pull requests and review

1. Branch from current main and keep each PR focused. Reproduce bugs with a failing test before fixing them. The same rules apply to people and agents. Authors verify every change.
2. [Checks](.github/workflows/checks.yml) always verifies code quality, secrets and bilingual docs. PRs test all affected tools. Documentation and images alone skip tool tests. Shared code, unknown directories, main and manual runs trigger the full suite.
3. Trace inputs to results, including related callers and failures. Check defaults, redaction and recovery for changes involving identity, configuration, costs or logs. Consult [lessons](LESSONS.en.md). Give a location, reproduction steps and acceptance criteria for blocking feedback.
4. Resolve discussions and pass required checks before merging. Use Squash Merge only and follow [release conventions](RELEASING.en.md). Review workflows and dependencies before authorizing external runs. Require one approval once a second maintainer has write access.
