<div align="center">

# Terminal Demo

[← Toolbox](../README.md) · **简体中文** · [English](README.en.md)

把终端操作写进 YAML，一条命令生成 README 动图。更新示例时，改一行文字就能重新出图。

[快速开始](GUIDE.md#setup) · [动作参考](GUIDE.md#steps) · [AI 提示词](GUIDE.md#agent)

</div>

![输入测试和构建命令，放大通过的测试数，框选构建产物](../assets/terminal-demo.gif)

[这段 8.25 秒的脚本](examples/demo.yaml)用缩放强调测试结果，再用蓝框标出产物大小。命令和输出均为示例文字。安装依赖后，渲染完全离线，不会运行画面中的命令，也不会消耗模型 Token。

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

## 渲染设计

[时间轴](src/timeline.js)把打字拆成可见字符，停留期间只保留一帧。[渲染器](src/render.js)逐帧绘制终端，读取画布像素，把与上一帧相同的区域编码为透明。画面按需滚动，聚焦时自动限制放大倍率，保证目标行完整可见。

```text
terminal-demo/
├── bin/terminal-demo    命令入口与 YAML 校验
├── src/timeline.js      逐字输入、停留和缩放时序
├── src/render.js        终端绘制与循环 GIF 编码
├── examples/            完整演示与首页预览
└── tests/               时间轴测试和命令行隔离测试
```

适合演示确定的操作步骤。画面只包含脚本里的内容，不采集真实终端、ANSI 控制序列或交互式程序状态。
