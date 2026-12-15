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
