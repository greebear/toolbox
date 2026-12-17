"""以虚构用户和离线事件验证维护者权限、审批和合并。"""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".github/scripts"))
import maintainers as m  # noqa: E402


def review(user, state="APPROVED", sha="current"):
    """构造绑定提交的模拟评审，不访问 GitHub。"""
    return dict(user={"login": user}, state=state, commit_id=sha)


def proposal(user="guest", source=None):
    """构造来自作者自己仓库的普通 PR，可覆盖来源。"""
    return dict(user={"login": user}, head={"sha": "current", "repo": {"owner": {"login": source or user}}})


class MaintainersTest(unittest.TestCase):
    def test_release_dispatch(self):
        """机器人调度的检查不能依赖 workflow_run 继续触发发布或合并。"""
        workflows = ROOT / ".github/workflows"
        checks = (workflows / "checks.yml").read_text()
        release = (workflows / "release.yml").read_text()
        self.assertIn("needs: checks", checks)
        self.assertIn("uses: ./.github/workflows/release.yml", checks)
        self.assertIn("workflow_call:", release)
        self.assertIn("github.ref == 'refs/heads/main'", release)
        self.assertNotIn("gh run watch", release)
        self.assertIn("actions/runs/$run_id", release)
        self.assertLess(
            release.index('[[ "$result" == success ]]'), release.index("gh workflow run maintainers.yml")
        )

    @patch("maintainers.time.sleep")
    @patch("maintainers.api")
    def test_release_run(self, api, sleep):
        """仅对同仓同 SHA 的发布机器人检查授权，等待成功，拒绝来源变化。"""
        run = dict(
            id=42,
            head_repository={"id": 9},
            head_branch=m.RELEASE_BRANCH,
            event="pull_request",
            head_sha="current",
            actor={"login": m.RELEASE_BOT},
            conclusion="action_required",
        )
        head = dict(sha="current", repo={"id": 9}, ref=m.RELEASE_BRANCH)
        for other in (
            {"head_sha": "other"},
            {"head_repository": {"id": 8}},
            {"actor": {"login": "other"}},
            {"head_branch": "feature"},
            {"event": "push"},
            {"conclusion": "failure"},
        ):
            api.reset_mock()
            api.return_value = {"workflow_runs": [dict(run, **other)]}
            self.assertFalse(m.release_checks(head))
            self.assertEqual(api.call_count, 1)
        api.side_effect = [
            {"workflow_runs": [run]},
            {},
            dict(run, conclusion=None),
            dict(run, conclusion="success"),
        ]
        self.assertTrue(m.release_checks(head))
        self.assertEqual(api.call_args_list[-3].args, ("actions/runs/42/approve", "-X", "POST"))

    def test_config(self):
        """只允许简单用户名列表，拒绝 Owner 覆盖和错误配置。"""
        self.assertTrue(m.roster((ROOT / ".github/maintainers.yml").read_text()) is not None)
        self.assertEqual(m.roster("maintainers:\n  - Dev-1\n"), {"dev-1"})
        for bad in ["", "maintainers:\n  - *", "owner: other", "maintainers:\n  - a\n  - A"]:
            with self.assertRaises(ValueError):
                m.roster(bad)

    def allowed(self, user, reviews=(), paths=("src/file",), source=None):
        """在固定的主分支权限下计算候选变更能否合并。"""
        return m.allowed(proposal(user, source), "owner", {"dev"}, paths, reviews)

    @patch("maintainers.api")
    def test_release(self, api):
        """发布只接受同仓机器人从最新 main 生成的签名版本提交。"""
        pr = proposal("github-actions[bot]")
        pr["head"].update(ref="release-please--branches--main", repo={"full_name": "owner/repo"})
        pr.update(title="chore(main): release 0.1.0", commits=1)
        files = {".release-please-manifest.json", "version.txt", "CHANGELOG.md"}
        api.return_value = dict(
            author=pr["user"], parents=[{"sha": "base"}], commit={"verification": {"verified": True}}
        )

        def valid(paths=files):
            """对可变样例执行同一发布校验。"""
            return m.release(pr, "owner/repo", "base", paths)

        self.assertTrue(valid())
        self.assertFalse(valid(files | {"scripts/check"}))
        self.assertFalse(valid(files - {"version.txt"}))
        api.return_value["commit"]["verification"]["verified"] = False
        self.assertFalse(valid())
        api.return_value["commit"]["verification"]["verified"] = True
        api.return_value["parents"] = [{"sha": "old"}]
        self.assertFalse(valid())
        api.return_value["parents"] = [{"sha": "base"}]
        pr["head"]["repo"]["full_name"] = "other/repo"
        self.assertFalse(valid())

    def test_people(self):
        """Owner 和维护者自己的分支免审，其他贡献必须经可信人员批准。"""
        for user in ["owner", "dev"]:
            self.assertTrue(self.allowed(user))
            self.assertTrue(self.allowed("guest", [review(user)]))
            self.assertFalse(self.allowed(user, source="guest"))
        self.assertFalse(self.allowed("guest", [review("guest"), review("stranger")]))
        self.assertFalse(self.allowed("dev", [review("owner", "CHANGES_REQUESTED")]))

    def test_sensitive(self):
        """维护者不能自行授予权限、替换检查、改发布脚本或通过改名绕过。"""
        for name in [
            ".github/maintainers.yml",
            ".github/workflows/x.yml",
            "scripts/check",
            "tests/test_runner.py",
            "release-please-config.json",
            "AGENTS.md",
        ]:
            self.assertFalse(self.allowed("dev", paths=[name]))
            self.assertFalse(self.allowed("guest", [review("dev")], [name]))
            self.assertTrue(self.allowed("guest", [review("owner")], [name]))
            self.assertTrue(self.allowed("owner", paths=[name]))
        self.assertIn(
            ".github/maintainers.yml",
            m.names([dict(filename="x", previous_filename=".github/maintainers.yml")]),
        )

    def test_new_commits_and_dismissals(self):
        """新提交、撤销或要求修改均使旧批准失效，普通评论不能充当批准。"""
        self.assertFalse(self.allowed("guest", [review("owner", sha="old")]))
        for state in ["DISMISSED", "CHANGES_REQUESTED"]:
            self.assertFalse(self.allowed("guest", [review("dev"), review("dev", state)]))
        self.assertFalse(self.allowed("guest", [review("dev", "COMMENTED")]))
        self.assertTrue(self.allowed("guest", [review("dev"), review("dev", "COMMENTED")]))

    @patch("maintainers.api")
    def test_success_only(self, api):
        """只允许最新同源、同提交、同分支且成功的 Checks 触发自动合并。"""
        pr = proposal()
        pr["head"].update(ref="feat/ok", repo={"id": 10})
        run = dict(
            head_sha="current", head_branch="feat/ok", head_repository={"id": 10}, conclusion="success"
        )
        for override in (
            {"head_sha": "old"},
            {"head_branch": "other"},
            {"conclusion": "failure"},
            {"conclusion": "cancelled"},
            {"head_repository": {"id": 11}},
        ):
            api.return_value = {"workflow_runs": [dict(run, **override), run]}
            self.assertFalse(m.checked(pr))
        api.return_value = {"workflow_runs": [run]}
        self.assertTrue(m.checked(pr))

    @patch("maintainers.merge")
    @patch("maintainers.publish")
    @patch("maintainers.api")
    def test_no_approval(self, api, publish, merge):
        """取详情而非列表里的不完整信息，审批缺失时只写等待状态。"""
        pr = proposal()
        pr.update(number=1, draft=False, state="open", base={"ref": "main", "sha": "base"}, changed_files=1)
        api.side_effect = [pr, [[{"filename": "a.py"}]], [[]], pr, {"sha": "base"}]
        self.assertFalse(m.process({"number": 1, "head": {"sha": "current"}}, "owner/repo", "base", set()))
        publish.assert_called_once_with("current", False)
        merge.assert_not_called()

    @patch("maintainers.api")
    def test_stale(self, api):
        """主分支或头提交改变后禁止写入合并请求。"""
        api.return_value = {"sha": "different"}
        self.assertFalse(m.merge(12, "main-sha", "current"))
        self.assertEqual(api.call_count, 1)

    @patch("maintainers.api")
    def test_merge(self, api):
        """合并须锁定已审 SHA、强制 squash 并显式触发主分支检查。"""
        api.side_effect = [{"sha": "main-sha"}, {"merged": True}, {}]
        self.assertTrue(m.merge(12, "main-sha", "current"))
        self.assertIn("sha=current", api.call_args_list[1].args)
        self.assertIn("merge_method=squash", api.call_args_list[1].args)
        self.assertIn("ref=main", api.call_args_list[2].args)


if __name__ == "__main__":
    unittest.main()
