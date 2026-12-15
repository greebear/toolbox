<div align="center">

# Terminal Demo

[← Toolbox](../README.md) · **简体中文** · [English](README.en.md)

**让终端演示跟着代码一起更新。** 命令变了，改一行 YAML 就能重新生成 README 动图。

[快速开始](GUIDE.md#setup) · [动作参考](GUIDE.md#steps) · [AI 提示词](GUIDE.md#agent)

</div>

用 **Node.js** 读取 YAML，**`@napi-rs/canvas`** 绘制终端、按键和聚焦框，**`gifenc`** 将未变化的像素标为透明。脚本可随代码一起评审，安装后全程离线渲染，无需录屏或调用模型。

> [!TIP]
> **8.25 秒 · 147 KiB · [比完整帧编码小 70.3%](#size)**
>
> 下方演示先放大测试结果，再用蓝框标出构建产物。两种效果都能直接在 [YAML](examples/demo.yaml) 里调整。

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
## 动图为什么更小

终端里输入一个字符时，背景和大部分文字都没变。[渲染器](src/render.js)只在首帧写入完整画面，后续帧把不变的像素标为透明，让播放器保留上一帧的内容。

| 同一脚本，两种编码 | 每帧完整编码 | 差分编码 | 体积减少 |
|---|---:|---:|---:|
| [完整演示](examples/demo.yaml) · 37 帧 | 505,351 B | 150,096 B | **70.3%** |
| [首页预览](examples/preview.yaml) · 23 帧 | 335,145 B | 135,285 B | **59.6%** |

本机对照测试固定了 1000 × 462 分辨率、调色板和时间轴，只切换差分编码。用 ImageMagick 还原后逐帧核对，像素和停留时间均一致。实际压缩幅度取决于画面变化，固定镜头框选通常比大范围缩放更省空间。

## 渲染设计

[时间轴](src/timeline.js)按可见字符模拟输入，静止时延长当前帧的停留时间。[渲染器](src/render.js)复用背景，直接读取画布像素，每帧之间让出事件循环，减少临时内存占用。放大时根据目标行宽度限制倍率，避免文字被裁掉。

```text
terminal-demo/
├── bin/terminal-demo    命令入口与 YAML 校验
├── src/timeline.js      逐字输入、停留和缩放时序
├── src/render.js        终端绘制与循环 GIF 编码
├── examples/            完整演示与首页预览
└── tests/               时间轴测试和命令行隔离测试
```

适合演示确定的操作步骤。画面只包含脚本里的内容，不采集真实终端、ANSI 控制序列或交互式程序状态。
