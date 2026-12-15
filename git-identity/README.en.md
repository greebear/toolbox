<div align="center">

# Git Identity

[← Toolbox](../README.en.md) · [简体中文](README.md) · **English**

Select the Git author and committer by remote host. One configuration covers existing projects and new clones.

[Setup and undo](GUIDE.en.md#setup) · [Git-only setup](GUIDE.en.md#manual) · [Verify](GUIDE.en.md#verify) · [Agent prompt](GUIDE.en.md#agent)

</div>

![Two projects, two commit emails](../assets/git-identity-demo.gif)

<sub>Same command, different repositories. Recorded from two temporary repositories using fictional identities.</sub>

## One configuration, three outcomes

Imagine keeping your work and personal projects together in `~/projects`. Here is how Git selects a profile when you commit.

| Stored remote URL | Selected profile | Example commit email |
| --- | --- | --- |
| `git@git.example.org:team/api.git` | `work` | `work@example.org` |
| `https://github.com/octocat/demo.git` | `personal` | `123+octocat@users.noreply.github.com` |
| Missing or unmatched remote | Neither profile | Git refuses to commit if no other explicit identity is available |

**Requirements** · Git 2.36+, different hosts for work and personal projects, and one identity per repository. Commit metadata determines the name and email in history. HTTPS credentials or SSH keys still determine push access.

## Preview before installing

On macOS or Linux, run these commands at the Toolbox root with Python 3.9+.

```sh
python3 -B git-identity/tests/test_identity.py
python3 git-identity/identity.py
```

The test uses a temporary repository. The second command asks for a work host and two name/email pairs in Chinese, then previews the plan without writing files. See the [prompt translations and installation steps](GUIDE.en.md#setup) before using `--apply`. Use [manual setup](GUIDE.en.md#manual) for existing conditional includes or custom configuration paths.

## How it works

**Python writes the rules once. Git evaluates them on every commit.** No background process, commit hook or network request is required.

1. **Check the environment.** `check_layout()` inspects the Git version, includes, symlinks and configuration sources. `read_profiles()` rejects duplicate email addresses.
2. **Prepare the configuration.** `prepare()` saves the original in a temporary directory, removes the global name and email defaults, and sets `user.useConfigOnly`. `add_profile()` generates patterns for HTTPS and common SSH forms, including explicit ports.
3. **Install and recover.** `install()` compares the original file again before replacing `~/.gitconfig`. To preserve later edits, `undo()` restores the previous file only if the active configuration matches the installed snapshot.

When you run `git commit`, Git evaluates `remote.*.url` against the conditional includes.

```text
~/.gitconfig
└── includeIf "hasconfig:remote.*.url:..."
    ├── git.example.org  → ~/.git-identity/work
    └── github.com       → ~/.git-identity/personal
```

> [!IMPORTANT]
> Git checks **all remotes**. When both hosts match, the last loaded value wins. Host rules also cannot distinguish two accounts on github.com. Use repository-local or directory-based configuration in those cases. Local settings and environment variables can override the selected identity.

## Code map and verification

| File | What to look for |
| --- | --- |
| [identity.py](identity.py) | Start at `main()` for the preview, install and undo paths. All configuration writes live here. |
| [tests/test_identity.py](tests/test_identity.py) | A temporary HOME and real Git exercise URL matching, author and committer selection, recovery and redaction of errors. |
| [GUIDE.en.md](GUIDE.en.md) | Manual setup, GitHub authentication, push permissions and an agent prompt. |

After installation, run both commands in a work repository and a personal one. Verify both identities locally. The output contains personal data.

```sh
git var GIT_AUTHOR_IDENT
git var GIT_COMMITTER_IDENT
```
