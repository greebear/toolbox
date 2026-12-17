# 开发速查

[← Toolbox](README.md) · **简体中文** · [English](CODE_STANDARDS.en.md) · [贡献与评审](CONTRIBUTING.md)

在仓库根目录运行。日常开发用 `./scripts/check`，GitHub 的 [Checks](.github/workflows/checks.yml) 也调用这个入口。

| 命令 | 作用 |
| --- | --- |
| `./scripts/check --setup` | 首次安装或更新固定版本的检查工具 |
| `./scripts/check` | 检查全仓质量和双语文档，按改动运行工具测试 |
| `./scripts/check --all` | 运行全部四个工具的基础测试，包括临时渲染两张 GIF |
| `./scripts/check --fix` | 对全仓 Python、Rust、Bash 自动排版并做静态检查。会改文件，之后请查看差异并重新运行检查 |

## 首次运行

支持 macOS 和 Linux 的 x64、ARM64。准备 Git、Bash、Python 3.9+（含 venv 和 pip）、curl、tar、rustup、C 编译器、Node.js 22+ 和 npm。主 CI 使用 Node.js 24。

```sh
./scripts/check --setup
./scripts/check --all
```

安装会联网，从 Python 包源和 GitHub Releases 下载工具到 `.build/quality/`，缺少 Rust 工具链时通过 rustup 补装。版本见 [quality.py](scripts/quality.py)。清理本仓安装可删除 `.build/quality/`，rustup 管理的工具链独立保留。渲染测试在临时目录运行 `npm ci --ignore-scripts`，可能下载依赖，保留原有 node_modules。无需模型凭证。

## 提交前

分支用 `类型/简短名称`，如 `fix/git-identity-email`。开发分支会检查分支名，提供 `--title` 可预检拟用的 PR 标题。GitHub 单独检查实际标题和机器人身份。

```sh
git fetch origin main
./scripts/check --title 'fix(git-identity): 保留已有邮箱'
```

- **范围** 取当前分支与 `origin/main` 的共同祖先到工作区的差异，含暂存、未暂存和未忽略的新文件。可用 `--base <commit>` 指定基线。纯文档或图片跳过工具套件。没有基线、没有改动或改动公共代码时跑全套。
- **公共检查** 包括 Ruff、rustfmt、shfmt、ShellCheck、Node 语法、Git 空白、Gitleaks、双语文档和检查脚本测试。不要提交真实日志、密钥、公司信息或个人路径。
- **差异** GitHub 在合并结果上运行，另有分支保护、Node 版本矩阵和依赖更新对比。`--all` 不编译完整 macOS 客户端，相关变更按 [Mac 指南](codex-suggest/GUIDE.md) 补测。
- **失败处理** 从第一条失败命令排查。工具版本不符时重跑 `--setup`。修复 Bug 先写能复现的测试，更新中英文用法，PR 写清验证结果和未测环境。
