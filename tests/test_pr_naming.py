"""离线覆盖普通贡献、机器人分支和不合规标题。"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from pr_naming import errors  # noqa: E402


class NamingTest(unittest.TestCase):
    def test_examples(self):
        """接受中英文、可选作用域、破坏性变更和现有 Windows PR。"""
        for branch, title in [
            ("feat/windows-desktop-suggest", "feat(codex-suggest): add Windows desktop helper"),
            ("fix/git-identity-email", "fix(git-identity): 修复邮箱匹配"),
            ("docs/terminal-demo", "docs: 更新演示"),
            ("refactor/suggest-engine", "refactor(core)!: remove old option"),
            ("feat/new-api", "feat!: change API"),
        ]:
            self.assertEqual(errors(branch, title), [])

    def test_invalid(self):
        """拒绝缺少类型、格式错误或空白的说明。"""
        for branch in ["main", "feat/", "Feature/a", "fix/a_b", "ci/a/b", "test/-a", "fix/a--b"]:
            self.assertTrue(errors(branch, "fix: ok"), branch)
        for title in ["update", "foo: text", "fix(): text", "fix:   ", "fix:text", "fix: a\nb"]:
            self.assertTrue(errors("fix/demo", title), title)

    def test_automation(self):
        """机器人仅豁免受信任的分支名，仍校验标题。"""
        for branch, author, title in [
            ("release-please--branches--main", "github-actions[bot]", "chore(main): release 0.1.0"),
            ("dependabot/npm_and_yarn/terminal-demo/yaml-2.9.2", "dependabot[bot]", "chore(deps): bump yaml"),
        ]:
            self.assertEqual(errors(branch, title, author, True), [])
            self.assertTrue(errors(branch, title, "user", True))
            self.assertTrue(errors(branch, title, author, False))
            self.assertTrue(errors(branch, "bad", author, True))


if __name__ == "__main__":
    unittest.main()
