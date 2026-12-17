"""检查共享入口对工作区、检查范围和隔离目录的处理。"""

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import runner  # noqa: E402


class RunnerTest(unittest.TestCase):
    @patch("runner.quality.download")
    @patch("runner.quality.subprocess.run")
    def test_missing_clippy(self, run, _download):
        """已有 rustfmt 但缺少 Clippy 时，模拟安装并核对组件列表。"""
        run.side_effect = lambda args, **kw: runner.subprocess.CompletedProcess(
            args, int("cargo-clippy" in args)
        )
        runner.quality.setup()
        self.assertIn("rustfmt,clippy", run.call_args.args[0])

    @patch("runner.git_files")
    def test_changes(self, paths):
        """基线差异包含已提交、暂存和未暂存变更，另加未跟踪文件。"""
        paths.side_effect = [["README.md"], ["codex-suggest/new.py"]]
        self.assertEqual(runner.changes("abc"), ["README.md", "codex-suggest/new.py"])
        self.assertIn("abc", paths.call_args_list[0].args)
        self.assertNotIn("HEAD", paths.call_args_list[0].args)
        self.assertIn("--others", paths.call_args.args)

    @patch("runner.git_files", return_value=["git-identity/new.py"])
    def test_no_remote(self, paths):
        """缺少远程基线时依然读取工作区差异。"""
        runner.changes(None)
        self.assertIn("HEAD", paths.call_args_list[0].args)

    @patch("runner.codex")
    @patch("runner.demo")
    @patch("runner.python")
    @patch("runner.scope")
    def test_scopes(self, scope, python, demo, codex):
        """文档不跑工具，单工具不会触发其他套件，全量包含四项。"""
        runner.suites(set())
        python.assert_not_called()
        runner.suites({"codex-suggest"})
        demo.assert_not_called()
        codex.assert_called_once()
        runner.suites(set(runner.TOOLS))
        python.assert_called_with("git-identity/tests/test_identity.py")
        scope.assert_called_once()
        demo.assert_called_once()
        self.assertEqual(codex.call_count, 2)

    @patch.dict("os.environ", {"GITHUB_ACTIONS": "false"})
    @patch("runner.subprocess.check_output", return_value="feat/my-tool")
    def test_branch(self, output):
        """无标题时仍验证分支，传入标题时执行完整校验。"""
        runner.naming(None)
        with self.assertRaises(SystemExit):
            runner.naming("bad")
        output.return_value = "bad"
        with self.assertRaises(SystemExit):
            runner.naming(None)

    def test_versions(self):
        """版本比较检查完整版本号，避免误将其他版本识别成锁定版本。"""
        self.assertTrue(runner.matches("version: 0.10.0", "0.10.0"))
        self.assertFalse(runner.matches("version: 0.10.01", "0.10.0"))


if __name__ == "__main__":
    unittest.main()
