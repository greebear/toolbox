# Codex Suggest 构建与使用指南

[← Codex Suggest](README.md) · **简体中文** · [English](GUIDE.en.md)

这个独立的 `codex-suggest` 命令给 [Codex CLI 0.178.0](https://github.com/openai/codex/tree/rust-v0.178.0) 加了一项输入辅助功能。主会话成功回复后，如果输入框空闲，可能出现一行灰色草稿。普通 `codex` 命令保持原样。

| 操作 | 结果 |
| --- | --- |
| Tab 或 → | 将建议放进输入框，仍然可以编辑 |
| Esc | 丢弃当前建议 |
| 直接打字 | 隐藏建议，保留自己的文字 |
| Enter | 发送已确认的输入 |

> [!IMPORTANT]
> **使用前先了解成本和隐私。** 每个符合条件的回合最多额外请求一次模型采样，使用当前提供商和会话上下文，可能计入用量。推测的文字不代表用户授权。长建议可能被终端截断，接受后请检查全文再发送。仅支持本地持久主会话，跳过历史回放、子代理与 Vim 模式。这里提供的是第三方源码补丁，适用范围限于下列版本。

<a name="setup"></a>

## 1. 检查环境

在 Apple Silicon Mac 的原生 ARM64 终端执行。准备好 Xcode 命令行工具、Git、Python 3、[rustup](https://rustup.rs/) 和充足磁盘空间。首次编译需要下载源码、官方组件和 Rust 依赖，预留至少 10 GB 空间较为稳妥。

```sh
cd codex-suggest
uname -sm                 # Darwin arm64
xcode-select -p
git --version
python3 --version
rustup --version
df -h .
```

如果缺少命令行工具，先运行 `xcode-select --install`。安装 rustup 后，新开终端确认 `rustc` 和 `cargo` 可用。上游源码指定 Rust 1.99.1。可以提前运行以下命令。

```sh
rustup toolchain install 1.99.1 --component clippy,rustfmt,rust-src
```

## 2. 准备与构建

```sh
./build.sh --prepare-only
./build.sh
./bin/codex-suggest --version
```

第一步下载并校验两项 [官方发布组件](https://github.com/openai/codex/releases/tag/rust-v0.178.0) 和源码，准备固定提交的 rusty_v8，应用补丁并运行过滤测试。组件为 `codex-code-mode-host` 和 `codex-exec-server`，由 [bin/fetch-hosts](bin/fetch-hosts) 处理，无需预装同版 Codex。第二步包含第一步，还会编译 Release 版，检查更新提示并用模拟模型运行终端测试。预期版本输出为 `codex-cli 0.178.0`。

- 源码和配套组件按版本缓存到 `.build/0.178.0/`，Cargo 和 rustup 还会使用自己的缓存。不要直接修改解压后的源码，重新准备时会重置补丁涉及的文件。
- 如果 SHA-256 校验失败，先核对版本和来源，将报错的归档移出缓存后再试。不要跳过校验。
- 如果链接器或工具链报错，请确认使用 ARM64 版 rustup，并在 `.build/0.178.0/src/codex-rs/` 下运行 `rustc -vV` 检查主机架构和版本。构建时固定三个并行任务，关闭跨 crate 链接时优化。
- 如果只想验证补丁能否应用，第一步结束即可。仅准备成功时还不能启动新命令。

<a name="usage"></a>

## 3. 使用与退出

```sh
./bin/codex-suggest
./bin/codex-suggest resume
CODEX_SUGGEST=0 ./bin/codex-suggest
```

启动器固定加上 `--no-daemon`，与普通 Codex 共用登录和会话。首次实际使用可能需要登录。最后一条命令仅对本次进程关闭额外采样。返回原版直接运行 `codex` 即可。

可选安装快捷命令。先确认 `~/.local/bin` 在 PATH 中，若同名入口已存在则保留原入口。

```sh
mkdir -p "$HOME/.local/bin"
ln -s "$PWD/bin/codex-suggest" "$HOME/.local/bin/codex-suggest"
```

卸载快捷命令时，先在本目录核对软链接目标。以下命令只移除指向本目录的链接。需要释放磁盘时再单独清理本目录的 `.build/`。

```sh
link="$HOME/.local/bin/codex-suggest"
if [ -L "$link" ] && [ "$(readlink "$link")" = "$PWD/bin/codex-suggest" ]; then
    unlink "$link"
fi
```

<a name="updates"></a>

### Apple Silicon 一键升级

使用本目录的启动器，需 Python 3.9+ 和 curl。首个预编译包发布后，第一条命令也可用于首次安装，无需 Rust。以下命令在工具目录按需单独运行。第三条回滚一级，最后一条仅本次跳过启动检查。

```sh
./bin/codex-suggest update
./bin/codex-suggest --version
./bin/codex-suggest rollback
CODEX_SUGGEST_UPDATE=0 ./bin/codex-suggest
```

交互启动、恢复和分叉会话成功检查后间隔 2 小时、失败后间隔 15 分钟再检查 Toolbox 公开发布清单。回车安装，输入 2 暂缓，输入 3 跳过此版本。手动更新会忽略时间限制和跳过记录。每版下载三个程序，合计约 500 MB，逐个校验 SHA-256 并检查 CLI 版本后再切换。断网或校验失败保留原版。已运行的会话重启后才切换。各版本独立保留，不修改官方 CLI。

[发布工作流](../.github/workflows/suggest.yml) 在 main 每 2 小时检查上游，编译和模拟测试通过后先发布版本包，再更新 suggest-channel 清单。此方式信任 Toolbox 发布仓库，清单没有独立签名。首次发布前可使用源码构建。更新只覆盖三个程序，启动器变更需另行同步仓库。要恢复源码构建，确认没有升级任务后移走 `.build/updates`，本地构建仍保留在 `.build/bin`。

<a name="stats"></a>

### Suggest 额外用了多少 token？

**5 个会话中，Suggest 额外消耗了 7,993,838 token。** 2026 年 12 月 15 日按最近 7 天统计，68 次请求全部计量。共展示 54 条建议，其中 **15 条被采纳为草稿（27.78%）**。采纳后可以继续编辑，按 Enter 才发送。

| 首行高亮指标 | 计算方式 | 实测结果 |
|---|---|---:|
| 相对主会话增幅 | 建议 7,993,838 ÷ 主会话 73,732,465 | **+10.84%** |
| Suggest 总占比 | 建议 7,993,838 ÷ 合计 81,726,303 | **9.78%** |
| 未缓存输入占比 | 建议未缓存输入 389,085 ÷ 双方未缓存输入合计 1,150,286 | **33.83%** |

建议请求共输入 7,991,842 token，其中 **7,602,757 命中缓存（95.13%）**，另有 1,996 个输出 token。未展示建议的请求也计入消耗。以上比例只反映 token 用量，无法直接换算成费用增幅。

**查看自己的用量**

重新构建后，用新版启动或恢复会话。从工具目录执行以下命令即可查看记录。已安装快捷命令时可省去 `./bin/`。查询只读本地文件，不会向模型发送请求。

```sh
./bin/codex-suggest stats
./bin/codex-suggest stats --days 7 --by-session
./bin/codex-suggest stats --json
```

**统计范围**　只统计所选时段内发起过建议请求的会话。每个会话从首次记录建议请求的回合开始，计入该回合的完整用量及后续回合，即使后续没有触发建议。若首次请求早于查询窗口，则只计窗口内的增量。跨会话先加总再计算占比。

日志记录请求时间，精确到秒，没有单独记录功能开启时间。工具在首次请求的同一秒及前一秒查找唯一的回合完成事件，按回合 ID 找到开始事件，再扣除该回合开始前的累计用量。需要定位起点却无法唯一匹配时，相关比例显示为 `—`。

`--by-session` 在每行开头高亮该会话的总占比。设置 `NO_COLOR=1` 或重定向输出时用方括号突出比例。JSON 的 `suggest_share`、`uncached_input_share` 和 `overhead` 是小数。主会话缺失、计量不完整或分母为零时，相关比例显示 `—`，JSON 返回 `null`。即使返回 `NONE` 或按 Esc，已计量的采样仍计入用量。

| 指标 | 统计口径 |
| --- | --- |
| 建议用量 | 每次 `thread/sample` 返回的 `inputTokens + outputTokens` 之和。缓存已包含在输入中。主回复、其他工具和子代理用量不计入。 |
| 缓存命中率 | 已计量请求的缓存输入总数除以输入总数。上游 CLI 可能将缺失的缓存明细报告为 0，此时无法确认实际命中率。 |
| 接受率 | 按 Tab 或 → 的次数除以展示次数。一次建议重复重绘只算一次。接受后无需发送。 |
| 每次接受平均 token | 所有采样的合计除以接受次数。用量不完整或无人接受时显示 `—`。 |
| 时间与会话 | `--days 7` 选最近 168 小时内发起的请求。`--by-session` 按会话指纹列出最近发起时间、已计量数、发起数和已知 token。`--en` 切换英文输出。 |

**如何识别缺口**　`missing` 表示未返回有效用量，`cancel`、`timeout`、`error` 分别表示取消、超时和请求失败，`unfinished` 表示仍在处理或记录中断。有缺口时只显示已知小计，JSON 中 `complete` 为 `false`。没有有效样本时总量为 `null`。统计仅覆盖成功记录的请求，不推算过去的会话、内部重试或实际账单。

[usage.rs](usage.rs) 在过滤前记录用量。[stats.py](stats.py) 按请求 ID 去重。记录文件位于 `$CODEX_HOME/suggest-usage.jsonl`，默认是 `~/.codex/suggest-usage.jsonl`，新建权限为 `0600`。只记录时间、随机请求 ID、会话 ID 的哈希前缀、事件和计数。退出全部 Suggest 进程后可删除该文件以清空统计。用 `CODEX_SUGGEST=0` 启动可同时关闭预测和新增记录。

<a name="verify"></a>

## 4. 原理和验证

[adapter.py](adapter.py) 接入主线程的回合事件、输入框和按键。[suggestion.rs](suggestion.rs) 通过 [thread/sample](https://github.com/openai/codex/blob/rust-v0.178.0/codex-rs/app-server/src/thread_sample.rs) 请求短草稿，30 秒超时，丢弃过期结果。[filter.rs](filter.rs) 过滤空文本、NONE、多行、控制字符、以 `!` 或 `/` 开头的内容和超过 120 字符的结果。没有出现建议可能是正常情况。

构建后可以独立重跑以下验证。终端测试使用临时 HOME、伪终端和回环地址上的模拟服务，检查按键、编辑及回车前不发送。更新测试使用临时版本缓存。两个测试都不需要真实模型凭证。

```sh
python3 -B tests/test_stats.py
python3 -B tests/test_shares.py
python3 -B tests/test_update.py
python3 -B tests/test_terminal.py
```

原版的更新提示不会自动升级定制版。升级补丁时需要同步检查上游版本、源码和组件校验值、V8 提交、事件接口和交互测试。

### 历史版本源码回测

在工具目录运行以下命令。第一条检查 0.174.0 到 0.178.0 的八个样本，第二条指定单个版本。需要联网、curl 和 Rust 1.99.1 的 rustfmt。下载的源文件只用于生成和语法检查，不执行、不安装。通过后仍需对目标版运行完整构建与模拟终端测试。

```sh
python3 -B replay.py
python3 -B replay.py 0.178.0
```

[upstream.conf](upstream.conf) 固定构建版本、校验值和 V8 提交。适配器依据源码选择线程接口，定位失败或接口未知时停止。请先核对上游差异并补充回归测试。需要回退时在独立目录构建上一发布标签，或直接运行官方 `codex`。

<a name="agent"></a>

## 交给 AI

```text
请先阅读 https://github.com/greebear/toolbox 的 AGENTS.md 与 codex-suggest/GUIDE.md。
检查 Apple Silicon、磁盘空间、Xcode、Python 和 rustup，说明额外采样的费用和隐私影响。
在 codex-suggest 目录运行 ./build.sh --prepare-only，授权后执行 ./build.sh 和 ./bin/codex-suggest --version。
报告版本和隔离测试结果。保留原版命令、已有软链接和全局配置，不请求真实模型。
如果失败，请指出具体步骤，不跳过校验，不上传日志。
```

本目录保留上游 [LICENSE](LICENSE) 和 [NOTICE](NOTICE)。补丁修改了 Codex 的 TUI 事件处理、草稿显示与按键行为。仓库仅提供补丁、辅助代码和测试，不分发编译产物。

<a name="windows"></a>

## Windows 桌面助手（实验性）

独立的 Python 进程在 Windows 桌面输入框上方显示浮动建议，保留 Mac CLI 和桌面安装。适配 x64 Windows、64 位 Python 3.13 和 0.177.4 桌面后台。依赖本地 state_5.sqlite 索引、JSONL 事件、配套后台程序和 UI 自动化控件名称。升级后识别可能失效。

**隐私和费用。** 带下方参数启动即允许每个符合条件的回合额外请求一次模型。独立的临时只读 Codex CLI 请求忽略用户配置，使用默认模型和登录，提供商可能与当前聊天不同。发送范围为末条用户消息前 1200 字和末条回复后 2400 字。凭据检测无法覆盖所有敏感信息，处理敏感会话前请停止助手。隔离测试不请求模型。

在仓库根目录用 PowerShell 运行前四行安装和测试。接受上述模型用量后再运行最后一行。

```powershell
cd codex-suggest/windows
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B test_suggest.py
.\.venv\Scripts\python.exe -B suggest.py --enable-prediction
```

启动后，在新回复完成的 15 分钟内聚焦空输入框。标题需唯一匹配本地会话。未显示时查看 status.txt。在同一对话中阅读、复制或翻页时，只要空输入框仍可见，建议和预测结果提示都会保留。先点回输入框再使用快捷键。status.txt 仅保留最近 20 条状态变化，不记录对话内容。切换窗口后回到同一轮空输入框，可恢复尚未处理的建议。仅在建议显示期间启用键盘钩子。Tab 或右箭头写入草稿，Esc 放弃，Enter 由用户操作。可用虚构对话检查草稿是否可编辑。自动测试模拟按键并检查 Unicode 事件，不向真实窗口输入。

停止时在同目录另开 PowerShell 运行 `.\.venv\Scripts\python.exe stop.py`。如有请求正在进行，最多等待约 35 秒。退出后可清理专用虚拟环境、status.txt 和 stop.flag。未设置开机启动。

**AI 提示词** — 请审查 Windows 助手代码，在专用虚拟环境运行隔离测试，说明成本和隐私影响。等我授权后再启用模型请求，保留 Mac 构建和全局设置。
