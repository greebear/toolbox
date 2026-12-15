# Codex Suggest 构建与使用指南

[← Codex Suggest](README.md) · **简体中文** · [English](GUIDE.en.md)

这个独立的 `codex-suggest` 命令给 [Codex CLI 0.177.4](https://github.com/openai/codex/tree/rust-v0.177.4) 加了一项输入辅助功能。主会话成功回复后，如果输入框空闲，可能出现一行灰色草稿。普通 `codex` 命令保持原样。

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

第一步下载并校验两项 [官方发布组件](https://github.com/openai/codex/releases/tag/rust-v0.177.4) 和源码，准备固定提交的 rusty_v8，应用补丁并运行过滤测试。组件为 `codex-code-mode-host` 和 `codex-exec-server`，由 [bin/fetch-hosts](bin/fetch-hosts) 处理，无需预装同版 Codex。第二步包含第一步，还会编译 Release 版，检查更新提示并用模拟模型运行终端测试。预期版本输出为 `codex-cli 0.177.4`。

- 已下载文件放在本目录的 `.build/`，Cargo 和 rustup 还会使用自己的缓存。不要直接修改解压后的源码，重新准备时会重置补丁涉及的文件。
- 如果 SHA-256 校验失败，先核对版本和来源，将报错的归档移出缓存后再试。不要跳过校验。
- 如果链接器或工具链报错，请确认使用 ARM64 版 rustup，并在 `.build/src/codex-rs/` 下运行 `rustc -vV` 检查主机架构和版本。构建时固定三个并行任务，关闭跨 crate 链接时优化。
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

<a name="verify"></a>

## 4. 原理和验证

[tui.patch](tui.patch) 接入主线程的回合事件、输入框和按键。[suggestion.rs](suggestion.rs) 通过 [thread/sample](https://github.com/openai/codex/blob/rust-v0.177.4/codex-rs/app-server/src/thread_sample.rs) 请求短草稿，30 秒超时，丢弃过期结果。[filter.rs](filter.rs) 过滤空文本、NONE、多行、控制字符、以 `!` 或 `/` 开头的内容和超过 120 字符的结果。没有出现建议可能是正常情况。

构建后可以独立重跑以下验证。终端测试使用临时 HOME、伪终端和回环地址上的模拟服务，检查按键、编辑及回车前不发送。更新测试使用临时版本缓存。两个测试都不需要真实模型凭证。

```sh
python3 -B tests/test_update.py
python3 -B tests/test_terminal.py
```

原版的更新提示不会自动升级定制版。升级补丁时需要同步检查上游版本、源码和组件校验值、V8 提交、事件接口和交互测试。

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
