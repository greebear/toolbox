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
2. 发布分支独立运行命名检查和全量测试。只有本仓库的 `github-actions[bot]` 从 `release-please--branches--main` 提交、以当前 main 为唯一父提交的单个已验证签名提交，才有资格自动发布。标题须为 `chore(main): release X.Y.Z`，只允许变更 `CHANGELOG.md`、`version.txt` 和 `.release-please-manifest.json` 三个文件。
3. [Maintainer gate](.github/workflows/maintainers.yml) 在检查通过后按提交 SHA 自动合并。机器人会再次运行 main 全量检查，通过后创建 `vX.Y.Z` 标签和 [GitHub Release](https://github.com/greebear/toolbox/releases)。

仓库需要允许 Actions 创建 PR。外部贡献的审批发生在代码合入 main 之前。内置令牌创建的 PR 可能显示等待授权的运行，发布流程会单独调度只读 Checks。请核对同一提交上的三项必需检查。

如需暂停发布，禁用 Release 并取消正在运行的发布任务。恢复前检查 [Release 运行记录](https://github.com/greebear/toolbox/actions/workflows/release.yml)。若机器人分支落后且更新日志未变化，等待下一次可发布变更刷新分支。不要手动向发布分支追加提交。
