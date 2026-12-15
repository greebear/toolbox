# Toolbox

把日常开发中反复用到的操作做成可复现的小工具。每个目录包含源码、测试、手动步骤和一段可以直接交给 AI 的任务说明。

| 想解决的问题 | 工具 | 适用环境 |
| --- | --- | --- |
| 在公司 GitLab 和个人 GitHub 之间切换，避免用工作邮箱公开提交 | [Git 双身份](git-identity/README.md) | Git 2.36+，自动配置需 Python 3.9+ |
| 在 Codex 终端里预览下一句，按 Tab 接受，编辑后再发送 | [Codex Suggest](codex-suggest/README.md) | Apple Silicon Mac，Codex CLI 0.177.4 定制构建 |

## 先试一下

```sh
git clone https://github.com/greebear/toolbox.git
cd toolbox
python3 -B git-identity/tests/test_identity.py
```

这条测试只用临时仓库。选择上表中的工具后，按对应 README 操作即可。两个工具相互独立。

## 交给 AI

复制下面一段，把括号内的工具名换成你需要的那个。

> 阅读 https://github.com/greebear/toolbox 的 AGENTS.md 和所选工具（git-identity 或 codex-suggest）的 README。检查平台和依赖，先跑隔离测试，再按该工具的“交给 AI”一节执行。只处理我选的工具。告诉我改了什么、如何验证和如何撤销。不要把本机凭证、真实邮箱、内部域名或路径发到聊天或仓库。

## 维护约定

每个工具放在单独的目录里，写明适用版本、依赖、执行步骤、预期结果和退出方法。示例使用虚构数据。提交前检查 Git 身份、暂存区和新增文件，避免把本地配置、构建缓存或会话记录一起发布。
