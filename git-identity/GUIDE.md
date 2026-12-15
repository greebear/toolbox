# Git Identity setup guide

[← Git Identity](README.md) · **English** · [简体中文](GUIDE.zh-CN.md)

Choose your commit name and email from the repository’s remote URL. Work and personal projects can share a folder. The same local rules apply to existing repositories and future clones.

| Example remote | Commit identity |
| --- | --- |
| `git@git.example.org:team/service.git` | Work name and email |
| `https://git.example.org/team/service.git` | Work name and email |
| `git@github.com:octocat/demo.git` | Personal handle and GitHub noreply email |
| `https://github.com/octocat/demo.git` | Personal handle and GitHub noreply email |
| No matching remote | Git refuses to guess if no other identity is set |

> [!IMPORTANT]
> Requires Git 2.36+ and separate hosts. Git checks **all remotes**. If one repository matches both hosts, the last matching value wins, regardless of the push destination. For mixed remotes or two accounts on github.com, use repository-local settings or [gitdir conditions](https://git-scm.com/docs/git-config#_conditional_includes).

<a name="setup"></a>

## Option A · Guided setup

On macOS or Linux, start at the cloned repository root with Git and Python 3.9+. The test uses an isolated home directory.

```sh
cd git-identity
git --version
python3 -B tests/test_identity.py
python3 identity.py
```

The prompts are in Chinese. Enter the following values in order, only in your local terminal. Preview mode does not save your input.

1. Work Git hostname without scheme, port, or path
2. Work commit name
3. Work email
4. Personal commit name, such as your GitHub handle
5. Personal email, preferably the complete noreply address in [GitHub email settings](https://github.com/settings/emails)

To install, rerun with the following flag and enter the same values.

```sh
python3 identity.py --apply
```

The installer saves snapshots and the `work` and `personal` profiles under a private `~/.git-identity/` directory. It replaces `~/.gitconfig`, removing the global fallback name and email while preserving other settings. It also handles `ssh://git@host/...` and SSH ports. Use manual setup for existing includes, symlinks or nonstandard paths. The tool leaves remotes and authentication alone and never pushes.

### Undo guided setup

```sh
python3 identity.py --undo
```

Undo stops if the global configuration changed after installation, for example after setting up GitHub CLI. Compare `~/.git-identity/before` and `after` locally and reverse only the identity changes. If no config existed, there is no `before` file. Keep snapshots private.

<a name="manual"></a>

## Option B · Configure Git by hand

Choose one setup method. Back up your existing files, replace `git.example.org` with your work host, and merge the examples below. Remove unconditional `user.name` and `user.email` entries. Keep unrelated settings.

**~/.gitconfig**

```ini
[user]
    useConfigOnly = true

[includeIf "hasconfig:remote.*.url:*@git.example.org:*/**"]
    path = ~/.gitconfig-work
[includeIf "hasconfig:remote.*.url:https://git.example.org/**"]
    path = ~/.gitconfig-work

[includeIf "hasconfig:remote.*.url:*@github.com:*/**"]
    path = ~/.gitconfig-personal
[includeIf "hasconfig:remote.*.url:https://github.com/**"]
    path = ~/.gitconfig-personal
```

**~/.gitconfig-work**

```ini
[user]
    name = Work User
    email = work@example.org
```

**~/.gitconfig-personal**

```ini
[user]
    name = octocat
    email = 123456+octocat@users.noreply.github.com
```

Replace all sample names and emails. Keep remote URLs out of the identity files. Restore your own backups to undo manual setup.

<a name="verify"></a>

## Verify author and committer

Run these commands in one personal repository and one work repository. Inspect the output locally because it contains personal data.

```sh
git var GIT_AUTHOR_IDENT
git var GIT_COMMITTER_IDENT
git config --show-origin --get user.email
```

Both identities should match the intended profile. Check repository overrides, `GIT_AUTHOR_*`, `GIT_COMMITTER_*` and IDE settings if they differ. For SSH aliases or URL rewrites, inspect the stored URL with `git config --get remote.origin.url`. For a new repository, add a matching remote or set a local identity. Existing commits stay unchanged.

## Verify push access

Commit metadata and push credentials are independent. Keep existing work authentication. For HTTPS on GitHub, install [GitHub CLI](https://cli.github.com/) and confirm the personal account in the browser during login.

```sh
gh auth login --hostname github.com --git-protocol https --web
gh auth setup-git --hostname github.com
gh api user --jq .login
```

Replace OWNER and REPO to check write permission without pushing.

```sh
gh api repos/OWNER/REPO --jq .permissions.push
```

A result of `true` means repository write access. Branch protection can still restrict pushes. For SSH, use `ssh -T git@github.com` and check the username in the greeting. Follow [GitHub’s SSH guide](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/testing-your-ssh-connection) to verify the host fingerprint.

<a name="agent"></a>

## Run with an agent

```text
Read AGENTS.md and git-identity/GUIDE.md in https://github.com/greebear/toolbox.
Check Git and the configuration layout without printing private values, paths or URLs.
Run tests/test_identity.py in git-identity. Confirm separate hosts and one identity per repository.
If supported, preview identity.py and apply only with my permission. I will enter all five values locally.
If there is no interactive terminal, give me the local command. Check author and committer in both repositories.
Report only whether each matches, verify login separately, explain undo, and do not push.
```

Further reading · [Git configuration](https://git-scm.com/docs/git-config) · [Commit email](https://docs.github.com/en/account-and-profile/how-tos/email-preferences/setting-your-commit-email-address) · [GitHub CLI credentials](https://cli.github.com/manual/gh_auth_setup-git)
