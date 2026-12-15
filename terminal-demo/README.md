<div align="center">

# Terminal Demo

[← Toolbox](../README.md) · **简体中文** · [English](README.en.md)

用 YAML 编排逐字输入、按键提示、框选和缩放，为 README 和技术文档生成终端演示 GIF。

[快速开始](GUIDE.md#setup) · [动作参考](GUIDE.md#steps) · [AI 提示词](GUIDE.md#agent)

</div>

**离线渲染，0 Token。** 原脚本和 Terminal Demo 都在本地生成动图，渲染过程无需调用模型。

| 本机实测 | 优化前（Before） | 优化后（After） | 降幅 |
|---|---:|---:|---:|
| 峰值内存 · 原渲染脚本 → 优化版 | 696 MiB | 248 MiB | **64%** |
| GIF 体积 · 完整帧编码 → 差分编码 | 494 KiB | 147 KiB | **70.3%** |

[查看两组测试方法](#size) · 内存优化前后的文件逐字节一致。切换编码后，每帧的像素和停留时间均保持一致。

![输入测试和构建命令，放大通过的测试数，框选构建产物](../assets/terminal-demo.gif)

<sub>命令和结果都是脚本中的示例文字。渲染时不会执行命令，也不会读取你的终端历史。</sub>

## 从脚本到动图

在工具目录[安装依赖](GUIDE.md#setup)后运行以下命令。输出默认保存在 YAML 旁边，已有文件不会被覆盖。

```sh
./bin/terminal-demo render examples/demo.yaml
```

[首页预览](examples/preview.yaml)只保留一次操作。编辑下面的文字和停留时间就能换成自己的示例。

```yaml
title: demo.yaml  →  demo.gif
steps:
  - type: npm test
    ms: 800
  - key: Enter
  - output: "PASS  12 tests"
    ms: 350
  - focus: last
    zoom: 1.75
    ms: 2500
```

<a name="size"></a>
## 两组对照测试怎么做

原来每段演示都要单独写 JavaScript。现在把内容和时序写进可随代码一起评审的 [YAML](examples/demo.yaml)，由 Node.js 编排动画，`@napi-rs/canvas` 绘制终端，`gifenc` 编码 GIF。

**峰值内存节省 448 MiB。** 在同一台 Mac 上，用原脚本和优化版分别渲染同一段 [Codex Suggest 演示](../assets/codex-suggest-demo.gif)，通过 `/usr/bin/time -l` 记录峰值常驻内存。原脚本在同步循环中逐帧复制像素。优化版直接读取画布像素，并在帧与帧之间让出事件循环。Terminal Demo 沿用了这两项优化。

**GIF 体积对比。** 原脚本已支持差分编码。这里单独测试当前渲染器的两种编码方式。差分编码把未变化的像素标为透明，让播放器沿用上一帧的内容。

| 同一脚本，两种编码 | 每帧完整编码 | 差分编码 | 体积减少 |
|---|---:|---:|---:|
| [完整演示](examples/demo.yaml) · 37 帧 | 505,351 B | 150,096 B | **70.3%** |
| [首页预览](examples/preview.yaml) · 23 帧 | 335,145 B | 135,285 B | **59.6%** |

本机对照测试固定了 1000 × 462 分辨率、调色板和时间轴，只切换差分编码。用 ImageMagick 还原后逐帧核对，像素和停留时间均一致。实际压缩幅度取决于画面变化，固定镜头框选通常比大范围缩放更省空间。

## 渲染设计

[时间轴](src/timeline.js)按可见字符模拟输入，静止时延长当前帧的停留时间。[渲染器](src/render.js)复用静态背景，放大时根据目标行宽度限制倍率，避免文字被裁掉。

```text
terminal-demo/
├── bin/terminal-demo    命令入口与 YAML 校验
├── src/timeline.js      逐字输入、停留和缩放时序
├── src/render.js        终端绘制与循环 GIF 编码
├── examples/            完整演示与首页预览
└── tests/               时间轴测试和命令行隔离测试
```

适合演示确定的操作步骤。画面只包含脚本里的内容，不采集真实终端、ANSI 控制序列或交互式程序状态。
