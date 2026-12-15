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
2. Review the version, notes and compatibility. Keep the generated branch, labels and PR body structure. Leave the PR open to defer publication.
3. Merge the release PR. Once checks pass again on `main`, the bot creates a `vX.Y.Z` tag and publishes a [GitHub Release](https://github.com/greebear/toolbox/releases).

The repository must allow Actions to create PRs. The workflow uses the built-in token and never approves or merges its own PR. Bot-created PRs may not start other workflows automatically. Verify this before requiring checks. Inspect [Release runs](https://github.com/greebear/toolbox/actions/workflows/release.yml) and rerun failed jobs after resolving permissions. Disable Release to pause publishing.
