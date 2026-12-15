# Codex Suggest

[← Toolbox](../README.zh-CN.md) · [English](README.md) · **简体中文**

在 Codex 终端预览下一条输入建议。按 **Tab** 或 **→** 将建议放入草稿，按 **Esc** 放弃。编辑完成后按 **Enter** 发送。

![交互示意图，按 Tab 将建议放入可编辑的草稿](composer.svg)

**Apple Silicon Mac** · 基于 Codex CLI 0.177.4 的独立定制构建。每个符合条件的回合最多额外发送一次包含会话上下文的模型请求，可能产生费用。

从仓库根目录下载构建依赖并验证补丁。以下命令不会编译或替换原版 Codex。

```sh
cd codex-suggest
./build.sh --prepare-only
```

[构建指南](GUIDE.zh-CN.md#setup) · [使用与卸载](GUIDE.zh-CN.md#usage) · [测试说明](GUIDE.zh-CN.md#verify) · [AI 执行说明](GUIDE.zh-CN.md#agent)
