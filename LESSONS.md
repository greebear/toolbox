# 研发经验

**简体中文** · [English](LESSONS.en.md)

遇到重复问题时补充证据和回归测试。能自动验证的规则优先加入 CI。记录风险不代表问题已修复。

| 现象 | 评审时检查 |
| --- | --- |
| 相邻方法调整导致补丁失效 | 独立添加访问器，在目标函数内唯一定位。区分源码回测与实际构建。[测试](codex-suggest/tests/test_adapter.py) |
| 升级后旧进程没有用量记录 | 验证重启与恢复会话，无样本显示未知。[统计测试](codex-suggest/tests/test_stats.py) |
| 恢复历史会话会稀释建议占比 | 比较前核对分子、分母起点，明确披露计量范围。[占比测试](codex-suggest/tests/test_shares.py) |
| Git 默认身份可能影响其他项目 | 在隔离目录测试匹配和未匹配的远程地址，验证撤销。[身份测试](git-identity/tests/test_identity.py) |
| 发布任务成功不代表能创建 PR | 核验实际发布 PR 和标签，单独记录权限缺口。[发布指南](RELEASING.md) |

```sh
python3 -B codex-suggest/tests/test_stats.py
python3 -B codex-suggest/tests/test_shares.py
python3 -B git-identity/tests/test_identity.py
```
