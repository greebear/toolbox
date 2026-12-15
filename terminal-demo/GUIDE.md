# Terminal Demo 使用指南

[工具概览](README.md) · **简体中文** · [English](GUIDE.en.md)

<a name="setup"></a>
## 生成第一张 GIF

需要 Node.js 22 或更新版本、npm 和系统等宽字体。中文内容需要系统有中文字体。首次安装会从 npm 下载依赖，包含当前平台的 Canvas 原生组件。渲染无需联网、模型凭证或录屏权限。

从 Toolbox 根目录执行。首次安装在工具目录内创建 node_modules，再次运行 npm ci 会重建该目录。

```sh
cd terminal-demo
npm ci --ignore-scripts --no-audit --no-fund
./bin/terminal-demo render examples/demo.yaml
```

打开 examples/demo.gif 查看效果。另存首页预览时，使用下列命令。

```sh
./bin/terminal-demo render examples/preview.yaml -o preview.gif
```

可选地将命令链接到个人 PATH 中的目录。以下命令不会替换同名文件。

```sh
mkdir -p "$HOME/.local/bin"
ln -s "$PWD/bin/terminal-demo" "$HOME/.local/bin/terminal-demo"
```

<a name="steps"></a>
## 编排动作

从 [demo.yaml](examples/demo.yaml) 复制一份。顶层可设置 title，steps 按顺序播放，每步只写一种动作。含冒号、井号或纯数字的展示文字请用引号包裹。

| 动作 | 效果 | 时间 |
|---|---|---|
| `type: npm test` | 新增命令行，逐字输入 | 默认每个可见字符 50 ms |
| `key: Enter` | 显示按键提示，不发送按键 | 默认 400 ms |
| `output: "PASS"` | 新增一行结果 | 默认 800 ms |
| `focus: last` | 框选最后一行，也可用从 1 开始的行号 | 默认 1500 ms |
| `wait: 900` | 保留当前文字，移除按键和聚焦效果 | 参数本身是毫秒数 |

前四种动作可在同一步加 ms 指定总时长，以 50 ms 为单位。打字至少给每个字符 50 ms。聚焦可加 zoom，范围 1 到 2，默认 1。放大再还原至少需要 450 ms，想让蓝框停留更久就增加该步的 ms。

每份 YAML 最多 64 KiB、60 秒。画面为 1000 × 462 像素，最多同时显示六行，超过会滚动。行太长请拆成多步。示例里的文字会直接出现在动图里，请使用虚构数据。

## 依赖自动更新

[Dependabot](../.github/dependabot.yml) 每周一北京时间 09:00 检查 npm 依赖并提交升级 PR。[兼容性测试](../.github/workflows/terminal-demo.yml) 覆盖 Node.js 22、24、26。机器人提交的 PR 还会在同一台 Node.js 24 运行器上，用升级前后的依赖分别渲染两份示例。

[自动合并](../.github/workflows/merge-demo-patch.yml)仅限 Canvas、gifenc 或 yaml 的单个稳定补丁版本，且只允许对应的清单和锁文件变化。提交须基于最新 main，并通过所有检查。次版本、主版本和无法确认的更新保留人工审核。

逐帧像素或停留时间发生变化会阻止自动合并。每份示例各渲染三次，比较中位数。耗时上限为基线的 1.5 倍加 0.5 秒，峰值内存上限为基线的 1.3 倍加 25 MiB。

更新只作用于仓库，不会自动修改本机 Node.js 和已安装的依赖。拉取最新代码后，可在工具目录按锁文件重新安装并验证。

```sh
npm ci --ignore-scripts --no-audit --no-fund
npm test
```

维护者可停用 **Merge Terminal Demo patch** 暂停自动合并。如需回退，撤销对应的升级 PR，再按恢复后的锁文件重装。

## 验证和撤销

测试还需要 Python 3.9 或更新版本。测试在临时目录检查循环 GIF、错误输入、文件保护以及命令不会执行。

```sh
npm test
```

撤销时删除自己生成的 GIF 和工具目录下的 node_modules。若创建了快捷命令，回到工具目录，确认链接目标一致后移除。

```sh
if [ "$(readlink "$HOME/.local/bin/terminal-demo")" = "$PWD/bin/terminal-demo" ]; then
  unlink "$HOME/.local/bin/terminal-demo"
fi
```

<a name="agent"></a>
## 给 AI 的提示词

> 阅读 terminal-demo/GUIDE.md。根据我提供的步骤，用虚构数据编写不超过 10 秒的 YAML 演示。只框选最重要的结果，文字太小时再放大。用工具目录中的命令输出到新 GIF，核对时长和关键帧。不要运行演示中的命令、读取真实历史、安装全局命令或覆盖已有文件。
