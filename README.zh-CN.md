# Toolbox

[English](README.md) · **简体中文** · [贡献指南](CONTRIBUTING.zh-CN.md) · [问题反馈](https://github.com/greebear/toolbox/issues/new/choose) · [![Checks](https://github.com/greebear/toolbox/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/greebear/toolbox/actions/workflows/checks.yml)

两个独立的命令行工具，分别用于管理 Git 提交身份和在 Codex 终端预览下一条输入。每个工具均提供手动配置指南、隔离测试和 AI 执行说明。

| 工具 | 使用场景 | 适用环境 | 使用方式 |
| --- | --- | --- | --- |
| [Git Identity](git-identity/README.zh-CN.md) | 根据远程域名自动切换工作与个人提交邮箱。 | Git 2.36+ | [配置](git-identity/GUIDE.zh-CN.md#setup) · [AI](git-identity/GUIDE.zh-CN.md#agent) |
| [Codex Suggest](codex-suggest/README.zh-CN.md) | 预览下一句，按 Tab 接受并编辑，按 Esc 放弃。 | Apple Silicon Mac | [构建](codex-suggest/GUIDE.zh-CN.md#setup) · [AI](codex-suggest/GUIDE.zh-CN.md#agent) |

### 本地试跑

```sh
git clone https://github.com/greebear/toolbox.git
cd toolbox
python3 -B git-identity/tests/test_identity.py
python3 -B codex-suggest/tests/test_hosts.py
```

两项测试均应输出 `OK`。测试使用临时文件，不修改本机 Git 配置，也不调用模型。
