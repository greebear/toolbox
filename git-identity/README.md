<div align="center">

# Git Identity

[← Toolbox](../README.md) · **简体中文** · [English](README.en.md)

根据远程域名自动选择 Git 提交姓名和邮箱。配置一次，已有仓库和新克隆的仓库都会生效。

[自动配置与撤销](GUIDE.md#setup) · [纯 Git 手动配置](GUIDE.md#manual) · [验证身份](GUIDE.md#verify) · [AI 执行说明](GUIDE.md#agent)

</div>

![切换仓库，同一条 Git 命令返回不同的提交邮箱](../assets/git-identity-demo.gif)

<sub>同一条命令，两个不同的提交邮箱。演示使用临时仓库和虚构身份，展示实际 Git 输出。</sub>

## 一套规则，三种结果

假设你把工作项目和个人项目都放在 `~/projects`。提交时，Git 会根据当前仓库里的地址选择身份。

| 仓库保存的远程地址 | 命中的配置 | 提交邮箱示例 |
| --- | --- | --- |
| `git@git.example.org:team/api.git` | 工作身份 `work` | `work@example.org` |
| `https://github.com/octocat/demo.git` | 个人身份 `personal` | `123+octocat@users.noreply.github.com` |
| 未添加远程，或域名未匹配 | 不加载上述身份 | 没有其他显式身份时，Git 拒绝提交 |

**适用范围**　Git 2.36 及以上。工作和个人仓库使用不同域名，每个仓库只需要一种身份。提交身份决定历史记录中显示的姓名和邮箱。推送权限仍由 HTTPS 凭证或 SSH 密钥决定。

## 先预览，再安装

在 macOS 或 Linux 上，从 Toolbox 根目录运行以下命令，需要 Python 3.9 及以上版本。

```sh
python3 -B git-identity/tests/test_identity.py
python3 git-identity/identity.py
```

第一条命令使用临时仓库。第二条命令在本地读取工作域名和两组姓名、邮箱，只展示变更计划。确认后再按[安装指南](GUIDE.md#setup)执行 `--apply`。已经有条件配置或使用自定义 Git 配置路径时，请选择[手动合并](GUIDE.md#manual)。

## 设计原理

**配置时由 Python 生成规则，提交时由 Git 原生执行。** 工具无需常驻后台，也不依赖 Git Hook 或网络请求。

1. **检查环境。** `check_layout()` 检查 Git 版本、现有 include、软链接和配置来源。`read_profiles()` 拒绝相同的工作与个人邮箱。
2. **生成配置。** `prepare()` 在临时目录保留原配置，移除全局默认姓名与邮箱，开启 `user.useConfigOnly`。`add_profile()` 分别生成 HTTPS、常见 SSH 和带端口的 SSH 匹配规则。
3. **应用与恢复。** `install()` 在替换 `~/.gitconfig` 前再次比对原文件。`undo()` 只在当前配置仍与安装后的快照一致时自动恢复，以保护后续修改。

安装后的文件关系如下。日常运行 `git commit` 时，Git 读取条件配置并检查 `remote.*.url`。

```text
~/.gitconfig
└── includeIf "hasconfig:remote.*.url:..."
    ├── git.example.org  → ~/.git-identity/work
    └── github.com       → ~/.git-identity/personal
```

> [!IMPORTANT]
> Git 会检查**所有远程地址**。如果同一仓库同时匹配两个平台，后加载的值会覆盖前面的值。两个账号都在 github.com 时也无法靠域名区分。以上情况请使用仓库级配置或按目录匹配。仓库本地设置和环境变量也可能改变最终身份。

## 代码目录与验证

| 文件 | 从这里可以看到什么 |
| --- | --- |
| [identity.py](identity.py) | 从 `main()` 进入预览、安装或撤销，所有配置读写都在这个文件里。 |
| [tests/test_identity.py](tests/test_identity.py) | 通过临时 HOME 和真实 Git 验证多种地址、作者与提交者、配置恢复和错误信息脱敏。 |
| [GUIDE.md](GUIDE.md) | 手动配置示例、GitHub 登录、推送权限检查和 AI 执行步骤。 |

安装后，在工作仓库和个人仓库分别执行以下命令。两行都应显示当前仓库预期的身份。输出包含个人信息，请仅在本机查看。

```sh
git var GIT_AUTHOR_IDENT
git var GIT_COMMITTER_IDENT
```
