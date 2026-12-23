# Changelog

## [0.5.1](https://github.com/greebear/toolbox/compare/v0.5.0...v0.5.1) (2026-12-23)


### 修复 / Fixes

* **codex-suggest:** 缩短更新检查和失败重试间隔 ([#29](https://github.com/greebear/toolbox/issues/29)) ([e4029c4](https://github.com/greebear/toolbox/commit/e4029c4e0037786c17c95de0ce37b494b0f2c89a))

## [0.5.0](https://github.com/greebear/toolbox/compare/v0.4.2...v0.5.0) (2026-12-22)


### 新功能 / Features

* **codex-suggest:** 支持预编译版本一键升级和回滚 ([#27](https://github.com/greebear/toolbox/issues/27)) ([5483092](https://github.com/greebear/toolbox/commit/5483092006c3b8b4aff4fba6700e411e89ef950d))

## [0.4.2](https://github.com/greebear/toolbox/compare/v0.4.1...v0.4.2) (2026-12-17)


### 文档 / Documentation

* **agent-scope:** 精简首页功能说明并为演示添加灰色细边 ([#25](https://github.com/greebear/toolbox/issues/25)) ([4d9733b](https://github.com/greebear/toolbox/commit/4d9733bef508dc94e80c6effc3369d723fb2b071))

## [0.4.1](https://github.com/greebear/toolbox/compare/v0.4.0...v0.4.1) (2026-12-17)


### 文档 / Documentation

* **agent-scope:** 用连续缩放演示工具异常排查 ([#23](https://github.com/greebear/toolbox/issues/23)) ([4151a29](https://github.com/greebear/toolbox/commit/4151a29da0e7a60a9d961575522b9bbab3536a26))

## [0.4.0](https://github.com/greebear/toolbox/compare/v0.3.0...v0.4.0) (2026-12-17)


### 新功能 / Features

* **agent-scope:** 新增本地 Agent 工具可观测与异常诊断中心 ([#21](https://github.com/greebear/toolbox/issues/21)) ([fb1c66c](https://github.com/greebear/toolbox/commit/fb1c66ce8b410b14a92576ee5ec133ab6a466efd))

## [0.3.0](https://github.com/greebear/toolbox/compare/v0.2.0...v0.3.0) (2026-12-17)


### 新功能 / Features

* **codex-suggest:** 支持跨版本自动适配并升级至 Codex 0.178.0 ([#19](https://github.com/greebear/toolbox/issues/19)) ([8018618](https://github.com/greebear/toolbox/commit/801861895a49144136608494ed6cce0cf359e2ed))

## [0.2.0](https://github.com/greebear/toolbox/compare/v0.1.3...v0.2.0) (2026-12-17)


### 新功能 / Features

* **codex-suggest:** add Windows desktop helper ([#1](https://github.com/greebear/toolbox/issues/1)) ([9ee1a27](https://github.com/greebear/toolbox/commit/9ee1a274d18896f6c555405b0846702888cd7866))

## [0.1.3](https://github.com/greebear/toolbox/compare/v0.1.2...v0.1.3) (2026-12-15)


### 修复 / Fixes

* **codex-suggest:** 从首次记录建议请求的回合统计主会话用量 ([#16](https://github.com/greebear/toolbox/issues/16)) ([8c9c340](https://github.com/greebear/toolbox/commit/8c9c340504a51e6ca2d100fa70fe82baf516b93c))

## [0.1.2](https://github.com/greebear/toolbox/compare/v0.1.1...v0.1.2) (2026-12-15)


### 文档 / Documentation

* **codex-suggest:** 展示实测采纳率与额外 token 用量 ([#14](https://github.com/greebear/toolbox/issues/14)) ([1c83aea](https://github.com/greebear/toolbox/commit/1c83aea5564851928cc3fd1038dae6f63767cdcd))

## [0.1.1](https://github.com/greebear/toolbox/compare/v0.1.0...v0.1.1) (2026-12-15)


### 修复 / Fixes

* **ci:** 仅为已验证的发布提交启动原生 PR 检查 ([#12](https://github.com/greebear/toolbox/issues/12)) ([63e8b5e](https://github.com/greebear/toolbox/commit/63e8b5ee990c3afe051f5f28479345ba26f37123))

## 0.1.0 (2026-12-15)


### 修复 / Fixes

* **ci:** 在主分支检查通过后直接调用发布流程 ([#10](https://github.com/greebear/toolbox/issues/10)) ([ce7ff41](https://github.com/greebear/toolbox/commit/ce7ff41f8ce0e10f6b79d68a1d2641c3cadc0511))
* **ci:** 等待发布检查终态并容忍短暂的查询失败 ([#11](https://github.com/greebear/toolbox/issues/11)) ([1e14867](https://github.com/greebear/toolbox/commit/1e14867490a26d3419a63425553741c3b017eaff))


### 文档 / Documentation

* **terminal-demo:** 前置渲染内存和 GIF 体积实测对比，区分两组测试基准 ([050c274](https://github.com/greebear/toolbox/commit/050c274ec57c900ab59b912d7a6f371838e2933e))
* **terminal-demo:** 展示离线渲染优势与 GIF 差分编码实测结果 ([f5aaedc](https://github.com/greebear/toolbox/commit/f5aaedcac711056f7c7f733ae2017622379044df))
* 说明维护者授权与自动发布流程 ([#9](https://github.com/greebear/toolbox/issues/9)) ([9a536d7](https://github.com/greebear/toolbox/commit/9a536d7f39cf4d9541acaff173b18c5c7e973405))

## 更新日志 / Changelog

[GitHub Releases](https://github.com/greebear/toolbox/releases) · [发布流程](RELEASING.md) · [Release guide](RELEASING.en.md)

## 首次发布前 / Before the first release

- [Git Identity](git-identity/) · 按远程地址选择提交身份 / Select a Git identity by remote URL.
- [Codex Suggest](codex-suggest/) · 预览下一条消息并统计用量 / Preview the next message and measure usage.
- [Terminal Demo](terminal-demo/) · 从 YAML 生成终端动图 / Render terminal GIFs from YAML.
