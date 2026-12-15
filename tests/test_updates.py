"""只用虚构的 PR 和锁文件验证更新策略。"""

import sys
from unittest.mock import patch as mock_patch
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github/scripts"))
from updates import ready, eligible, patch, trusted, passed
from compare_demo import check


def fixture(version):
    """按给定版本构造最小的 npm 清单与锁文件。"""
    root = {"dependencies": {"yaml": version, "gifenc": "1.0.3"}}
    item = {
        "version": version,
        "integrity": "sha512-fixture",
        "resolved": f"https://registry.npmjs.org/yaml/-/yaml-{version}.tgz",
    }
    return root, {"lockfileVersion": 3, "packages": {"": root, "node_modules/yaml": item}}


class UpdateTest(unittest.TestCase):
    def test_patch(self):
        """只允许单个直接依赖的稳定补丁升级。"""
        self.assertTrue(eligible(fixture("2.9.1"), fixture("2.9.2")))
        for v in ("2.9.1", "2.9.0", "2.10.0", "3.0.0", "2.9.2-beta", "^2.9.2"):
            self.assertFalse(patch("2.9.1", v))
            self.assertFalse(eligible(fixture("2.9.1"), fixture(v)))

    def test_tampering(self):
        """额外脚本、包、元数据或非官方来源都须转人工。"""
        for key, value in (("resolved", "https://example.org/a.tgz"), ("hasInstallScript", True)):
            after = fixture("2.9.2")
            after[1]["packages"]["node_modules/yaml"][key] = value
            self.assertFalse(eligible(fixture("2.9.1"), after))
        after = fixture("2.9.2")
        after[0]["scripts"] = {"test": "echo example"}
        self.assertFalse(eligible(fixture("2.9.1"), after))
        after = fixture("2.9.2")
        after[1]["packages"]["node_modules/extra"] = {}
        self.assertFalse(eligible(fixture("2.9.1"), after))

    def test_source(self):
        """拒绝第三方、草稿、过期提交和不完整的检查结果。"""
        pr = dict(
            user={"login": "dependabot[bot]"},
            draft=False,
            state="open",
            base={"ref": "main", "sha": "base"},
            head={"sha": "head", "repo": {"full_name": "a/b"}},
            changed_files=2,
            commits=1,
        )
        self.assertTrue(trusted(pr, "a/b", "base", "head"))
        for key, value in (
            ("draft", True),
            ("commits", 2),
            ("changed_files", 3),
            ("user", {"login": "guest"}),
        ):
            self.assertFalse(trusted({**pr, key: value}, "a/b", "base", "head"))
        self.assertFalse(trusted(pr, "c/d", "base", "head"))
        self.assertFalse(trusted(pr, "a/b", "base", "stale"))
        run = dict(
            conclusion="success",
            head_repository={"full_name": "a/b"},
            head_sha="head",
            head_branch="dep",
            event="pull_request",
            actor={"login": "dependabot[bot]"},
        )
        self.assertTrue(passed([run], "a/b", "dep", "head"))
        for status in (None, "cancelled", "failure", "skipped"):
            self.assertFalse(passed([{**run, "conclusion": status}, run], "a/b", "dep", "head"))

    @mock_patch("updates.api")
    def test_jobs(self, api):
        """即使外层工作流成功，也要求各 Node 版本和渲染对比都真正执行。"""
        run = dict(
            id=7,
            conclusion="success",
            head_repository={"full_name": "a/b"},
            head_sha="head",
            head_branch="dep",
            event="pull_request",
            actor={"login": "dependabot[bot]"},
        )
        jobs = [
            dict(name=name, conclusion="success")
            for name in ("test (22)", "test (24)", "test (26)", "compare")
        ]
        for status in ("success", "skipped", "failure"):
            jobs[-1]["conclusion"] = status
            api.side_effect = [{"workflow_runs": [run]}, {"workflow_runs": [run]}, {"jobs": jobs}]
            self.assertEqual(ready("a/b", "dep", "head"), status == "success")

    def test_regression(self):
        """检测画面或时间变化以及明显的耗时和内存回退。"""
        base = ("frames", 1, 100)
        check(base, base)
        for candidate in (("changed", 1, 100), ("frames", 4, 100), ("frames", 1, 200)):
            with self.assertRaises(ValueError):
                check(base, candidate)


if __name__ == "__main__":
    unittest.main()
