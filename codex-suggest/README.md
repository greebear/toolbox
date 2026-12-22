<div align="center">

# Codex Suggest

[← Toolbox](../README.md) · **简体中文** · [English](README.en.md)

根据本轮对话预填下一条消息，省去从头输入追问的步骤。按 **Tab** 或 **→** 接受草稿，编辑后按 **Enter** 发送，按 **Esc** 放弃。

[构建指南](GUIDE.md#setup) · [使用与卸载](GUIDE.md#usage) · [Token 用量](GUIDE.md#stats) · [测试说明](GUIDE.md#verify) · [AI 执行说明](GUIDE.md#agent)

[Windows 桌面助手（实验性）](GUIDE.md#windows)

</div>

**54 条建议中，15 条被采纳为草稿。相对主会话，token 用量增加 10.84%。** 2026 年 12 月 15 日本机实测，5 个会话的 68 次建议请求均有用量记录。

| 实测用量 | 仅主会话 | 主会话 + Suggest | Suggest 额外消耗 |
|---|---:|---:|---:|
| 总 token | 73,732,465 | 81,726,303 | **+7,993,838** |
| 未缓存输入 token | 761,201 | 1,150,286 | **+389,085** |

Suggest 占合计用量的 **9.78%**，其输入中 **95.13%** 命中缓存。每个会话从首次记录建议请求的回合开始计算。[查看统计方法，测算自己的用量](GUIDE.md#stats)

![按 Tab 接受灰色建议，再补充跨年测试条件](../assets/codex-suggest-demo.gif)

<sub>基于真实终端输出回放，模型回复来自本地模拟服务。缩放和按键提示为演示效果。</sub>

<details>
<summary>查看逐步操作说明</summary>

| 你的操作 | 输入框里的内容 | 是否发送 |
| --- | --- | --- |
| 等待本轮回复结束 | 灰色建议「补一条回归测试」 | 否 |
| 按 Tab | 可编辑草稿「补一条回归测试」 | 否 |
| 补充边界条件 | 「补一条回归测试，覆盖跨年日期」 | 否 |
| 按 Enter | 将编辑后的完整消息交给 Codex | 是 |
| 按 Esc 放弃下一条建议 | 输入框恢复为空，未发送新消息 | 否 |

</details>

**适用范围**　这是基于 Codex CLI 0.178.0 的第三方构建，面向 Apple Silicon Mac。独立命令与原版共用登录和会话，保留原版 `codex`。

**[一键升级](GUIDE.md#updates)** · Apple Silicon 预编译包通过测试并发布后，启动时按回车即可更新。用 `codex-suggest rollback` 恢复上一版。

> [!IMPORTANT]
> 每个符合条件的回合最多会向当前模型提供商多发一次包含会话上下文的采样请求，可能产生费用。即使最后没有显示建议，采样也可能已经发生。建议不代表用户授权。

## 设计原理

1. **识别有效回合。** [adapter.py](adapter.py) 监听前台主会话的 `TurnStarted` 和 `TurnCompleted`。只有观察到同一轮开始并成功结束，且输入框为空、没有弹窗、未启用 Vim 模式时，才启动预测。Persistent 回合不采样，Tab 保留给原生引导操作。
2. **异步请求草稿。** [suggestion.rs](suggestion.rs) 把线程 ID 和预期回合 ID 传给 `thread/sample`。切换到新回合会丢弃旧接收端。接收端关闭或等待超过 30 秒时，客户端会请求取消采样。返回结果的回合 ID 不匹配时直接丢弃。
3. **显示前再次检查。** [filter.rs](filter.rs) 排除空结果、`NONE`、多行文本、控制字符、以 `!` 或 `/` 开头的内容和超过 120 个字符的建议。输入框失焦、用户已开始输入或任务仍在运行时，界面不会显示建议。
4. **接受只写草稿。** `suggestion_key()` 将选中的文字插入输入框。发送仍由正常的回车事件处理。

## 代码目录

```text
codex-suggest/
├── build.sh             准备源码、应用补丁、编译和验证
├── bin/
│   ├── codex-suggest    独立启动器
│   ├── fetch-hosts      下载并校验官方配套组件
│   └── rustc-link       编译时为指定目标选择链接器
├── adapter.py            主会话事件和输入框接入点
├── suggestion.rs        采样、取消、重绘和按键处理
├── usage.rs             记录本地采样事件和 token 数
├── stats.py             统计覆盖率、会话用量和接受率
├── filter.rs            候选文本过滤
└── tests/               Rust 单元测试和 Python 终端测试
```

[构建脚本](build.sh) 在 `.build/` 中准备固定版本的上游源码，并把新增 Rust 模块复制到输入框模块下。候选程序通过版本提示和模拟终端测试后，才会替换本目录中的构建产物。

## 先检查补丁，再决定是否编译

从 Toolbox 根目录执行。此步骤需要联网下载依赖并验证校验值，完成后停在编译之前。

```sh
cd codex-suggest
./build.sh --prepare-only
```

按[构建指南](GUIDE.md#setup)完成编译后，可选择正常启动、恢复会话，或仅为本次进程关闭预测。

```sh
./bin/codex-suggest
./bin/codex-suggest resume
CODEX_SUGGEST=0 ./bin/codex-suggest
```

**如何验证不会自动发送？** [终端测试](tests/test_terminal.py) 用临时 HOME、伪终端和本地模拟服务记录请求。它分别按下 Tab、右箭头和 Esc，检查编辑期间请求数不变，再按 Enter 核对收到的完整消息。测试无需真实模型凭证。
