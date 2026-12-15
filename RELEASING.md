# 发布 Toolbox

**简体中文** · [English](RELEASING.en.md) · [更新日志](CHANGELOG.md)

整个仓库共用一个版本号。首次发布为 `v0.1.0`，此前的 `0.0.0` 仅作初始占位。发布内容为 GitHub Release、源代码归档和更新日志，不上传本机二进制文件。

## 提交变更

合并时让最终提交标题遵循下表。使用 Squash 时核对合并框里的标题。正文写明用户能观察到的变化，不包含内部地址或真实会话数据。

| 提交示例 | 从 v0.1.0 开始 |
| --- | --- |
| `fix(git-identity): 保留已有邮箱` | v0.1.1 |
| `feat(codex-suggest): 支持按会话统计` | v0.2.0 |
| `feat!: 删除旧参数` | v1.0.0 |

`perf`、`revert` 和 `docs` 也会写入更新日志。只有 `ci`、`test` 或 `chore` 的常规改动不发版。未采用约定格式的提交可能被略过。

## 发布流程

1. `main` 的 [Checks](.github/workflows/checks.yml) 成功后，[Release](.github/workflows/release.yml) 使用 Release Please 新建或更新发布 PR。
2. 维护者核对版本号、更新日志和兼容性。保留机器人生成的分支、标签和 PR 正文结构。暂不发布时保留 PR 即可。
3. 合并发布 PR 后，等待 `main` 检查再次通过。机器人会创建 `vX.Y.Z` 标签并发布 [GitHub Release](https://github.com/greebear/toolbox/releases)。

仓库需要允许 Actions 创建 PR。工作流使用内置令牌，不会审批或合并自己的 PR。机器人创建的 PR 可能不会自动触发其他检查，启用强制检查前应验证这一点。发布失败时先检查 [Release 运行记录](https://github.com/greebear/toolbox/actions/workflows/release.yml)，排除权限问题后重跑失败任务。暂停发布可禁用 Release 工作流。
