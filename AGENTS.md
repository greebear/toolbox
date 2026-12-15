# Toolbox 执行说明

- 默认使用简体中文，英文文档使用 `.en.md` 后缀。先读目标工具的 `README.md` 与 `GUIDE.md`。只处理用户选择的工具，执行前检查脚本。
- 私人参数由用户在本地输入。不要回显凭证、验证码、内部域名、真实邮箱或个人路径。身份检查只报告匹配结果。
- Git 双身份先跑隔离测试，未授权写入时只预览。已有 include、同域名多账号或多个平台的远程地址时，改用手动方案。保留现有远程地址与历史，不推送测试提交。
- Codex Suggest 先核对硬件、空间与依赖，说明额外模型请求和费用。在工具目录构建，用隔离测试验证。保留已有程序、软链接和全局设置，未经明确要求不使用真实模型凭证。
- 报告改动、验证、未测试步骤和撤销方法。维护项目请遵循[贡献指南](CONTRIBUTING.md)，只使用虚构示例。
## English

- Read the selected tool’s README and GUIDE in the user's language. Default to Simplified Chinese. Use `.en.md` for English. Inspect scripts before running them. Only work on the requested tool.
- Keep credentials, login codes, private paths, hostnames, and real email addresses local. Have the user enter private inputs in their own terminal. Report match results only.
- For Git Identity, run `python3 -B git-identity/tests/test_identity.py` first. Preview unless installation is authorized. Use the manual path for existing includes, shared hosts or mixed remotes. Leave remotes and history intact. Never push a test commit.
- For Codex Suggest, verify hardware, storage and dependencies. Explain the additional model request and possible cost. Build in the tool directory. Use isolated tests and preserve existing executables, links and global settings. Only use real model credentials when explicitly requested.
- Report changes, evidence, untested steps and recovery instructions. When editing the project, follow [CONTRIBUTING.en.md](CONTRIBUTING.en.md) and use fictional examples.
