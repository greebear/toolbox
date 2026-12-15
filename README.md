# ![Toolbox](assets/toolbox.svg)

**简体中文** · [English](README.en.md) · [贡献指南](CONTRIBUTING.md) · [问题反馈](https://github.com/greebear/toolbox/issues/new/choose) · [![Checks](https://github.com/greebear/toolbox/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/greebear/toolbox/actions/workflows/checks.yml)

**切换项目，Git 自动选对身份。继续对话，Codex 帮你起草下一句。**

Toolbox 把这两件日常小事做成了独立工具。可以只用其中一个，自己照着指南配置，或者把准备好的提示词交给 AI。

| 工具 | 适合你的场景 | 快速入口 |
| --- | --- | --- |
| **[Git Identity](git-identity/README.md)** | 公司 GitLab 和个人 GitHub 混在同一目录，希望新旧仓库都能自动选对提交邮箱。 | [配置](git-identity/GUIDE.md#setup) · [AI 提示词](git-identity/GUIDE.md#agent) |
| **[Codex Suggest](codex-suggest/README.md)** | 在 Codex 终端里预览下一条消息，用 Tab 接受草稿，编辑后再发送。 | [构建](codex-suggest/GUIDE.md#setup) · [AI 提示词](codex-suggest/GUIDE.md#agent) |

## 从一次实际操作看设计

**上午改工作项目，下午给开源项目提 PR。** Git Identity 把身份选择交给 Git 原生的 `includeIf`。Python 脚本只在配置时运行，日常提交无需启动额外进程。它适用于 Git 2.36 及以上版本，要求工作与个人仓库使用不同域名。[查看身份匹配规则](git-identity/README.md)

**Codex 刚修完一个问题，你准备让它补个回归测试。** Codex Suggest 在本轮完成后尝试生成一条可编辑建议。你可以继续打字，也可以按 Esc 放弃。它是面向 Apple Silicon Mac 的独立构建，使用当前会话上下文，可能产生额外模型费用。[查看建议如何进入输入框](codex-suggest/README.md)

## 本地试跑

```sh
git clone https://github.com/greebear/toolbox.git
cd toolbox
python3 -B git-identity/tests/test_identity.py
python3 -B codex-suggest/tests/test_hosts.py
```

两项测试均应输出 `OK`。第一项在临时仓库里验证身份切换与恢复，第二项验证构建脚本会拒绝损坏的依赖包。它们不会修改你的 Git 配置，也不调用模型。

## 代码目录

```text
toolbox/
├── git-identity/      Git 配置生成、备份与撤销
├── codex-suggest/     Codex 终端补丁、构建脚本与模拟测试
├── assets/            README 矢量插图
├── tests/             双语导航、命令示例与资源检查
└── .github/           自动检查和协作模板
```

两个工具没有共用的运行时。想了解实现，可以从 [identity.py](git-identity/identity.py) 和 [suggestion.rs](codex-suggest/suggestion.rs) 开始。每个目录的 README 介绍工作原理，GUIDE 提供安装、验证和撤销步骤。

[文档测试](tests/test_docs.py) 会比对中英文命令和配置示例。[GitHub Actions](.github/workflows/checks.yml) 还会运行 Git 隔离测试、构建脚本检查和 Rust 过滤器测试。完整 macOS 构建与终端交互需要[在 Mac 上单独验证](codex-suggest/GUIDE.md#verify)。
