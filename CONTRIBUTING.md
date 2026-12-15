# 贡献指南

[← Toolbox](README.md) · **简体中文** · [English](CONTRIBUTING.en.md) · [发布流程](RELEASING.md)

欢迎改进文档、翻译和独立工具。每个 PR 聚焦一个改动，方便其他人复现。

## 新增或修改工具

1. 使用 `git-identity` 这样的简短目录名，把源码、测试和安装说明放在一起。
2. 写清依赖、改动范围、可能的费用、验证和撤销方法，同时提供手动步骤和可复制的 AI 提示词。
3. 默认使用简体中文（`README.md`、`GUIDE.md`），英文版使用 `.en.md` 后缀。README 首屏展示用途、示例或使用入口，正文说明设计、边界和源码目录。详细安装与撤销步骤放进两份 GUIDE。翻译说明和提示词，`sh` 与 `ini` 代码块保持相同，目录链接指向对应语言。
4. 每个工具在中英文首页各占一行。左侧写用途、指南和 AI 提示词入口，右侧用循环 GIF 展示关键操作，点击进入对应语言的工具 README。完整演示放在工具页，首页标志不包含具体工具。
5. [文档测试](tests/test_docs.py)会通过一级子目录中的 `GUIDE.md` 自动发现工具，检查中英文入口。为工具本身在 [Checks](.github/workflows/checks.yml) 中添加隔离测试。

## 本地验证

在仓库根目录运行相关检查。过滤器测试需要 `rustc`。

```sh
python3 -B tests/test_docs.py
python3 -B git-identity/tests/test_identity.py
python3 -B codex-suggest/tests/test_hosts.py
for file in codex-suggest/build.sh codex-suggest/bin/*; do bash -n "$file"; done
tmp=$(mktemp -d)
rustc --test codex-suggest/tests/suggestion.rs -o "$tmp/filter-tests"
"$tmp/filter-tests"
git diff --check
```

以上检查不编译 macOS 版本。若修改补丁或终端交互，请按 [Mac 指南](codex-suggest/GUIDE.md)实际验证，并注明跑过哪些测试。

## 发布前

在本机检查 `git diff --cached`、`git var GIT_AUTHOR_IDENT` 和 `git var GIT_COMMITTER_IDENT`。示例使用虚构数据。不要在 Issue 或提交中附带凭证、内部域名、个人路径、日志或编译产物。保留上游版权声明。
