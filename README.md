# ![Toolbox](assets/toolbox.svg)

**简体中文** · [English](README.en.md) · [贡献指南](CONTRIBUTING.md) · [问题反馈](https://github.com/greebear/toolbox/issues/new/choose) · [![Checks](https://github.com/greebear/toolbox/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/greebear/toolbox/actions/workflows/checks.yml)

**把反复摸索的开发技巧，变成下次直接能用的工具。**

Toolbox 收录可以独立使用的开发工具。每个工具都提供源码、设计说明、可复现的操作指南和 AI 提示词。按需选择，自己动手或交给编程助手执行。

| 分类 | 工具 | 解决什么问题 | 快速入口 |
| --- | --- | --- | --- |
| 版本控制 | [Git Identity](git-identity/README.md) | 按远程域名自动切换工作与个人提交邮箱，已有仓库和新克隆的仓库都适用。 | [配置](git-identity/GUIDE.md#setup) · [AI](git-identity/GUIDE.md#agent) |
| AI 编程 | [Codex Suggest](codex-suggest/README.md) | 在 Codex 终端预览下一句，按 Tab 接受，编辑后再发送。 | [构建](codex-suggest/GUIDE.md#setup) · [AI](codex-suggest/GUIDE.md#agent) |

## 从哪里开始

- **想直接使用**　点击表格里的配置或构建入口，先确认平台要求和可能产生的费用，再按步骤操作。每份指南都包含验证与撤销方法。
- **想交给 AI**　点击对应的 AI 入口，复制该工具的专用提示词。凭证和私人参数只在本机输入。
- **想研究实现**　点击工具名称，查看真实场景、程序设计和源码目录。每个工具都能独立安装，无需安装整个工具集。

## 在本地阅读和验证

```sh
git clone https://github.com/greebear/toolbox.git
cd toolbox
python3 -B tests/test_docs.py
```

这条命令检查双语文档、示例和本地链接，不会安装工具。功能测试和平台要求见各工具的 README。

## 仓库结构

```text
toolbox/
├── <工具名>/          每个工具独立一个目录
│   ├── README.md      功能、设计与源码导航
│   ├── GUIDE.md       安装、验证、撤销与 AI 提示词
│   └── tests/         工具自身的测试
├── assets/            首页与工具插图
├── tests/             仓库级文档检查
└── .github/           自动检查与协作模板
```

默认文档为简体中文，英文版使用 `.en.md` 后缀。[文档测试](tests/test_docs.py)会自动发现工具目录并核对中英文入口。新增工具请参考[贡献指南](CONTRIBUTING.md)。
