"""验证 CI 路由和文件识别，无需真实 Git 仓库。"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from checks import TOOLS, language, selected  # noqa: E402


class CheckTests(unittest.TestCase):
    def test_scoped(self):
        """检查单工具、多工具和跨目录重命名的两端。"""
        self.assertEqual(selected(["git-identity/identity.py"]), {"git-identity"})
        self.assertEqual(selected(["codex-suggest/a", "terminal-demo/b"]), {"codex-suggest", "terminal-demo"})

    def test_shared(self):
        """公共文件、新工具和未知范围都执行全部测试。"""
        for paths in (
            [],
            ["new-tool/test"],
            [".github/workflows/checks.yml"],
            ["scripts/x", "git-identity/x"],
        ):
            self.assertEqual(selected(paths), set(TOOLS))

    def test_docs(self):
        """文档和图片只跑公共检查，脚本仍按工具运行。"""
        self.assertEqual(selected(["README.md", "assets/demo.gif", "terminal-demo/GUIDE.md"]), set())
        self.assertEqual(selected(["README.md", "codex-suggest/bin/fetch-hosts"]), {"codex-suggest"})

    def test_language(self):
        """无扩展名的 Bash 脚本也须检查，Node 入口不交给 ShellCheck。"""
        self.assertEqual(language("tool/bin/example", b"#!/usr/bin/env bash\n"), "bash")
        self.assertEqual(language("terminal-demo/bin/terminal-demo", b"#!/usr/bin/env node\n"), "js")
        self.assertEqual(language("code.rs", b""), "rs")


if __name__ == "__main__":
    unittest.main()
