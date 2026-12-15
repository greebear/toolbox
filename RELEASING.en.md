# Releasing Toolbox

[简体中文](RELEASING.md) · **English** · [Changelog](CHANGELOG.md)

All tools share one version. The first release is `v0.1.0`. The initial `0.0.0` is a placeholder. Each GitHub Release includes source archives and release notes. Local binaries stay out of releases.

## Writing commits

Use the following format for the final commit on main. Check the title in the squash dialog. Describe the user-visible change and omit private addresses and session data.

| Example | Starting at v0.1.0 |
| --- | --- |
| `fix(git-identity): preserve existing email` | v0.1.1 |
| `feat(codex-suggest): report usage by session` | v0.2.0 |
| `feat!: remove legacy flags` | v1.0.0 |

The changelog also covers `perf`, `revert` and `docs`. Routine `ci`, `test` and `chore` changes alone do not trigger releases. Unstructured commits may be omitted.

## Publishing

1. After [Checks](.github/workflows/checks.yml) passes on `main`, [Release](.github/workflows/release.yml) uses Release Please to open or update a release PR.
2. The release branch runs naming checks and the full suite separately. Automatic publishing requires a single verified, signed commit by `github-actions[bot]` from this repository’s `release-please--branches--main` branch, based directly on current main. The title must match `chore(main): release X.Y.Z`. The change must cover exactly `CHANGELOG.md`, `version.txt` and `.release-please-manifest.json`.
3. [Maintainer gate](.github/workflows/maintainers.yml) merges the checked SHA automatically. After the full suite passes again on main, the bot creates the `vX.Y.Z` tag and [GitHub Release](https://github.com/greebear/toolbox/releases).

Allow Actions to create PRs. External contributions require review before entering main. A PR created with the built-in token may show a run awaiting authorization. The release workflow separately dispatches read-only Checks. Verify the three required checks on the same commit.

To pause publishing, disable Release and cancel active release runs. Inspect [Release runs](https://github.com/greebear/toolbox/actions/workflows/release.yml) before resuming. If the bot branch falls behind with no change to the release notes, wait for the next releasable change to refresh it. Do not push extra commits to the release branch.
