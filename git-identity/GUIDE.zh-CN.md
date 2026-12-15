# Git 双身份配置指南

[← Git 双身份](README.zh-CN.md) · [English](GUIDE.md) · **简体中文**

在同一个目录里管理多个项目时，Git 可以读取每个仓库的远程地址，自动选择提交姓名和邮箱。已有仓库和以后克隆的仓库都适用。整个匹配过程在本地完成。

| 仓库地址示例 | 提交身份 |
| --- | --- |
| `git@git.example.org:team/service.git` | 工作姓名和邮箱 |
| `https://git.example.org/team/service.git` | 工作姓名和邮箱 |
| `git@github.com:octocat/demo.git` | 个人昵称和 GitHub 隐私邮箱 |
| `https://github.com/octocat/demo.git` | 个人昵称和 GitHub 隐私邮箱 |
| 无远程或未匹配 | 没有其他身份来源时，Git 拒绝推测身份 |

> [!IMPORTANT]
> **适用条件**　Git 2.36+，工作和个人仓库域名不同，单个仓库只属于其中一方。两个账号都在 github.com 时，按目录设置 [gitdir 条件](https://git-scm.com/docs/git-config#_conditional_includes) 或在仓库内单独配置。一个仓库若同时有两种远程地址，两组规则都会命中，后面的值会覆盖前面的值。条件检查所有 remote 的 URL，和当前准备推送到哪里无关。

<a name="setup"></a>

## 方式一 · 运行工具

自动安装面向 macOS 和 Linux，使用 Python 3.9+ 标准库和 Git。进入本目录，先运行隔离测试。

```sh
cd git-identity
git --version
python3 -B tests/test_identity.py
python3 identity.py
```

按顺序输入工作 Git 域名、工作提交名、工作邮箱、个人提交名、个人邮箱。最后两项建议填 GitHub 用户名和 [Emails 设置](https://github.com/settings/emails) 显示的完整 noreply 地址。请在自己的终端输入，避免共享屏幕和录屏。预览不会保存输入。

确认后重新输入一次。

```sh
python3 identity.py --apply
```

脚本将原配置和候选配置保存到权限受限的 `~/.git-identity/`，生成 `work` 与 `personal`，再替换 `~/.gitconfig`。原先全局默认姓名和邮箱将被移除，其他设置保留。它还支持 `ssh://git@host/...` 和带端口的 SSH 地址。已有 include、非标准配置文件位置或软链接时请手动合并。脚本不会登录、遍历仓库、修改仓库地址或推送。

### 撤销自动安装

```sh
python3 identity.py --undo
```

如果之后又改过全局配置（例如配置了 GitHub CLI），撤销会停止以免覆盖新改动。请在本机对照 `~/.git-identity/before` 与 `after`，只撤销工具添加的规则和身份改动。安装前没有文件时不会生成 `before`。快照可能包含私人配置，请勿上传。

<a name="manual"></a>

## 方式二 · 只用 Git 手动配置

只需选择一种安装方式。下面以 `git.example.org` 为虚构工作域名，替换为本机 Git 记录的实际域名。先备份现有配置和身份文件，合并以下内容。保留不相关设置，移除全局默认的 `user.name` 和 `user.email`。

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

以上姓名和邮箱均为示例。身份文件只放身份信息，不能再定义 remote URL。撤销手动配置时恢复自己的备份。

<a name="verify"></a>

## 验证提交身份

分别进入一个工作仓库和一个个人仓库，在本机运行以下命令。输出包含个人信息，请自行核对，避免贴进公开讨论。

```sh
git var GIT_AUTHOR_IDENT
git var GIT_COMMITTER_IDENT
git config --show-origin --get user.email
```

前两条都应显示预期的姓名与邮箱。若不一致，检查仓库级设置、环境变量 `GIT_AUTHOR_*` / `GIT_COMMITTER_*`、IDE 覆盖和其他配置来源。带自定义 SSH 别名或 URL 重写时，用 `git config --get remote.origin.url` 查看本地存储的原始地址。新建的空仓库可以先添加正确的远程地址，或为该仓库单独设置姓名与邮箱。已有提交不会变化。

## 验证推送账号

提交身份决定写入历史的姓名和邮箱。推送权限由 HTTPS 凭证或 SSH 密钥决定。原有公司认证可以保持不变。GitHub HTTPS 用户可安装 [GitHub CLI](https://cli.github.com/)，在浏览器里确认个人账号后执行以下流程。

```sh
gh auth login --hostname github.com --git-protocol https --web
gh auth setup-git --hostname github.com
gh api user --jq .login
```

查看指定仓库的写权限，将示例中的 OWNER 和 REPO 换成自己的值。

```sh
gh api repos/OWNER/REPO --jq .permissions.push
```

返回 `true` 表示账号有仓库写权限，分支保护仍可能限制直接推送。SSH 用户可用 `ssh -T git@github.com` 检查欢迎语中的账号。使用 [GitHub 的 SSH 测试指引](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/testing-your-ssh-connection) 核实主机指纹。

<a name="agent"></a>

## 交给 AI

```text
请先阅读 https://github.com/greebear/toolbox 的 AGENTS.md 与 git-identity/GUIDE.zh-CN.md。
检查 Git 版本和配置结构，不要输出私人信息、路径或远程地址。
在 git-identity 目录运行 tests/test_identity.py，确认每个仓库仅使用一个平台且工作与个人域名不同。
满足条件时运行 identity.py 预览，得到授权后再安装。五项参数由我在本地输入。
如果无法交互，请提供可在本机执行的命令。分别核实两个仓库的作者和提交者，只报告是否匹配。
单独检查推送账号，说明撤销方法，不要推送。
```

参考 [Git 条件加载与身份配置](https://git-scm.com/docs/git-config)、[GitHub 提交邮箱](https://docs.github.com/en/account-and-profile/how-tos/email-preferences/setting-your-commit-email-address) 和 [GitHub CLI 凭证配置](https://cli.github.com/manual/gh_auth_setup-git)。
