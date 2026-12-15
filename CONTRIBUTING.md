# 贡献指南

[← Toolbox](README.md) · **简体中文** · [English](CONTRIBUTING.en.md) · [发布流程](RELEASING.md)

欢迎改进文档、翻译和独立工具。每个 PR 聚焦一个改动，方便其他人复现。

## 新增或修改工具

1. 使用 `git-identity` 这样的简短目录名，把源码、测试和安装说明放在一起。
2. 写清依赖、改动范围、可能的费用、验证和撤销方法，同时提供手动步骤和可复制的 AI 提示词。
3. 默认使用简体中文（`README.md`、`GUIDE.md`），英文版使用 `.en.md` 后缀。README 首屏展示用途、示例或使用入口，正文说明设计、边界和源码目录。详细安装与撤销步骤放进两份 GUIDE。翻译说明和提示词，`sh` 与 `ini` 代码块保持相同，目录链接指向对应语言。
4. 每个工具在中英文首页各占一行。左侧写用途、指南和 AI 提示词入口，右侧用循环 GIF 展示关键操作，点击进入对应语言的工具 README。完整演示放在工具页，首页标志不包含具体工具。
5. [文档测试](tests/test_docs.py)会通过一级子目录中的 `GUIDE.md` 自动发现工具，检查中英文入口。为工具本身在 [scripts/runner.py](scripts/runner.py) 中添加隔离测试。

## 本地验证

依赖、范围与排错见[开发速查](CODE_STANDARDS.md)。在仓库根目录运行以下命令。

```sh
./scripts/check --setup
./scripts/check
```

以上检查不编译 macOS 版本。若修改补丁或终端交互，请按 [Mac 指南](codex-suggest/GUIDE.md)实际验证，并注明跑过哪些测试。

## 发布前

在本机检查 `git diff --cached`、`git var GIT_AUTHOR_IDENT` 和 `git var GIT_COMMITTER_IDENT`。示例使用虚构数据。不要在 Issue 或提交中附带凭证、内部域名、个人路径、日志或编译产物。保留上游版权声明。

## 编码规范

每个工具独立维护源码、测试和使用说明。新增工具时更新 [测试范围](scripts/checks.py)、[runner](scripts/runner.py) 和 [负责人](.github/CODEOWNERS)。行为变更同步中英文文档。公共接口说明输入、输出、失败方式和副作用。

| 范围 | 规则 |
| --- | --- |
| Python | Ruff 0.9.5，110 列。解析与文件读写分开，缺失数据不能当作零。 |
| Rust | rustfmt，Edition 2024。显式处理错误和取消，异步结果写回前检查所属会话。补丁模块按文件格式化。 |
| Bash | shfmt 3.10.0，4 空格，ShellCheck 0.10.0。引用路径，保留失败退出码，写配置前提供恢复方式。 |
| JavaScript | Node.js 22+，2 空格。提交依赖锁文件，运行语法检查与离线测试。 |

## 分支和 PR 标题

从最新 main 建分支。分支名用 `类型/简短名称`，PR 标题用 `类型(范围): 说明`。名称和范围使用小写英文字母、数字和单个连字符。范围可省略，省略时去掉括号。破坏性变更在冒号前加 `!`。英文冒号后空一格，说明可用中文或英文。

`feat` · `fix` · `docs` · `refactor` · `perf` · `test` · `build` · `ci` · `chore` · `style` · `revert`

```sh
python3 -B scripts/pr_naming.py feat/windows-desktop-suggest 'feat(codex-suggest): add Windows desktop helper'
python3 -B scripts/pr_naming.py fix/git-identity-email 'fix(git-identity): 修复邮箱匹配问题'
```

必需检查 **PR naming** 会在修改标题后重新运行。仅本仓库 Release Please 和 Terminal Demo 的 Dependabot 专用分支豁免分支命名检查，标题仍需合规。开发时的临时提交不限格式。Squash Merge 默认使用 PR 标题，合并时保留该标题。

## 提交与评审

1. 从最新 main 建分支，一个 PR 解决一个问题。修复先复现并写失败测试，再修改实现。人和 AI 遵守相同规则，提交者负责复核每一处变更。
2. [Checks](.github/workflows/checks.yml) 每次检查代码、敏感信息和双语文档。PR 按目录执行工具测试，跨工具改动取并集。纯文档和图片跳过工具测试。公共代码、新目录、main 和手动运行执行全套。
3. 评审人沿用户输入到最终结果核对行为、同类调用方和失败路径。涉及身份、配置、费用或日志时，核对默认值、脱敏和撤销。对照 [研发经验](LESSONS.md) 检查已有风险。阻塞意见给出文件位置、复现步骤和通过标准。
4. 解决所有讨论并通过必需检查后合并，仅允许 Squash Merge，遵循[发布约定](RELEASING.md)。收到外部 PR 时先检查工作流和依赖，再决定是否允许运行。

### 谁可以批准和合并

**新增或移除维护者**只需向 [维护者名单](.github/maintainers.yml) 提交 PR。每行按 `  - username` 填写 GitHub 登录名，不加 @。仓库所有者始终有权限。名单仅在合入 main 后生效，账号改名时请及时更新。维护者可以通过自己的 fork 贡献和评审，无需仓库写权限。

| 变更 | Maintainer review 通过条件 |
| --- | --- |
| 普通代码和文档 | 所有者或维护者从自己的仓库提 PR，或由其中一人批准其他人的 PR |
| 名单、工作流、审批脚本、公共测试和发布配置等[受保护路径](.github/scripts/maintainers.py) | 仅所有者本人提交或批准 |
| Release Please 发布 PR | 仅[符合发布规则](RELEASING.md)的机器人 PR 自动合并 |

请使用 **Review changes → Approve**。评论不算批准，追加提交后须重新批准。代码 PR 通过检查、同步 main 并解决讨论后自动 Squash Merge。Terminal Demo 的 Dependabot 补丁遵循[独立校验规则](terminal-demo/GUIDE.md)。若解决讨论后仍在等待，可在 **Actions → Maintainer gate → Run workflow** 选择 main 重新检查所有开放 PR，符合条件的 PR 会自动合并。
