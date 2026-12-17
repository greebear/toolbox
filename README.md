<div align="center">

# ![Toolbox](assets/toolbox.svg) Toolbox

**简体中文** · [English](README.en.md) · [贡献指南](CONTRIBUTING.md) · [开发速查](CODE_STANDARDS.md) · [问题反馈](https://github.com/greebear/toolbox/issues/new/choose) · [![Checks](https://github.com/greebear/toolbox/actions/workflows/checks.yml/badge.svg?branch=main)](https://github.com/greebear/toolbox/actions/workflows/checks.yml)

开发工具集，附源码、操作指南和可直接交给 AI 的配置步骤。

<sub>点击工具名或动图，查看完整演示和配置指南。</sub>

</div>

<table>
<tr>
<td width="42%" valign="middle">

### [Git Identity](git-identity/README.md)

同一台电脑，工作和个人仓库各用各的提交邮箱。按远程域名自动选择身份，新克隆的仓库也能生效。

[配置指南](git-identity/GUIDE.md#setup) · [AI 提示词](git-identity/GUIDE.md#agent)

</td>
<td width="58%" valign="middle">

[![切换仓库，同一条 Git 命令返回不同的提交邮箱](assets/git-identity-preview.gif)](git-identity/README.md)

</td>
</tr>
<tr>
<td width="42%" valign="middle">

### [Codex Suggest](codex-suggest/README.md)

在 Codex 终端预览下一条消息。按 Tab 接受并编辑，按 Enter 发送，按 Esc 放弃。

- 展示 54 条建议，**15 次直接采纳为草稿**。
- 5 个会话实测，建议使 token 用量**增加 10.84%**。

[查看实测用量与统计范围](codex-suggest/GUIDE.md#stats)

[构建指南](codex-suggest/GUIDE.md#setup) · [AI 提示词](codex-suggest/GUIDE.md#agent)

</td>
<td width="58%" valign="middle">

[![按 Tab 接受灰色建议，再补充跨年测试条件](assets/codex-suggest-preview.gif)](codex-suggest/README.md)

</td>
</tr>
<tr>
<td width="42%" valign="middle">

### [Terminal Demo](terminal-demo/README.md)

用 YAML 生成适合 README 的终端演示 GIF。**离线渲染，0 Token。**

- 渲染优化后，峰值内存 **降低 64%**（696 → 248 MiB）。
- 启用差分编码，示例 GIF **缩小 70.3%**（494 → 147 KiB）。

[查看渲染与编码两组对照测试](terminal-demo/README.md#size)

[快速开始](terminal-demo/GUIDE.md#setup) · [AI 提示词](terminal-demo/GUIDE.md#agent)

</td>
<td width="58%" valign="middle">

[![输入 npm test，回车后放大测试结果](assets/terminal-demo-preview.gif)](terminal-demo/README.md)

</td>
</tr>
<tr>
<td width="42%" valign="middle">

### [Agent Scope](agent-scope/README.md)

集中查看 Codex、Claude Code 和 Antigravity CLI 的外接工具与 Skill 调用，筛选报错、超时和慢调用，追溯到具体会话和错误详情。

[配置指南](agent-scope/GUIDE.md#setup) · [AI 提示词](agent-scope/GUIDE.md#agent)

</td>
<td width="58%" valign="middle">

[![Agent Scope](assets/agent-scope-preview.webp)](agent-scope/README.md)

</td>
</tr>
</table>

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
├── assets/            项目标志、终端预览与动图
├── tests/             仓库级文档检查
└── .github/           自动检查与协作模板
```

默认文档为简体中文，英文版使用 `.en.md` 后缀。[文档测试](tests/test_docs.py)会自动发现工具目录并核对中英文入口。新增工具请参考[贡献指南](CONTRIBUTING.md)。
