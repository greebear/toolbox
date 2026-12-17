"""用临时 HOME 和真实 Git 验证作者选择，不联网或改动本机配置。"""

import os
import subprocess
import shutil
import shlex
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "identity.py"
ANSWERS = "git.example.org\nWork User\nw@example.org\nPublic User\np@example.org\n"
ORIGINAL = b"[user]\n name = Old\n email = old@example.org\n[color]\n ui = auto\n"


class IdentityTest(unittest.TestCase):
    def setUp(self):
        """创建临时仓库与隔离的配置文件，测试结束清理目录。"""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.config = self.root / ".gitconfig"
        self.config.write_bytes(ORIGINAL)
        self.call("git", "init", "-q")

    def call(self, *args, data="", ok=True):
        """在隔离目录执行命令并返回标准输出，检查退出状态是否符合预期。"""
        env = dict(HOME=str(self.root), PATH=os.environ["PATH"], GIT_CONFIG_NOSYSTEM="1")
        proc = subprocess.run(args, input=data, text=True, capture_output=True, env=env, cwd=self.root)
        self.assertEqual(proc.returncode == 0, ok, proc.stderr)
        return proc.stdout

    def tool(self, *args, data=ANSWERS, ok=True):
        """按指定参数与输入启动工具，返回命令输出。"""
        return self.call(sys.executable, SCRIPT, *args, data=data, ok=ok)

    def test_routing(self):
        """检查两种身份、不同协议和未匹配时的作者与提交者。"""
        self.tool("--apply")
        self.assertEqual(self.call("git", "config", "color.ui").strip(), "auto")
        self.call("git", "var", "GIT_AUTHOR_IDENT", ok=False)
        for url in (
            "gitlab@git.example.org:a/b/c",
            "https://git.example.org/a/b",
            "ssh://git@git.example.org:2222/a/b",
            "git@github.com:a/b",
            "https://github.com/a/b",
            "ssh://git@github.com/a/b",
        ):
            self.call("git", "config", "remote.origin.url", url)
            expected = "Public User <p@example.org>" if "github" in url else "Work User <w@example.org>"
            for field in ("GIT_AUTHOR_IDENT", "GIT_COMMITTER_IDENT"):
                self.assertTrue(self.call("git", "var", field).startswith(expected), url)
        self.call("git", "config", "remote.origin.url", "https://github.com.example.org/u/repo")
        self.call("git", "var", "GIT_AUTHOR_IDENT", ok=False)

    def test_preview_and_recovery(self):
        """确认预览不写入、安装无重复、撤销恢复原文。"""
        preview = self.tool()
        self.assertNotIn("p@example.org", preview)
        self.assertEqual(self.config.read_bytes(), ORIGINAL)
        self.tool("--apply")
        self.tool("--apply", ok=False)
        self.tool("--undo")
        self.assertEqual(self.config.read_bytes(), ORIGINAL)
        self.tool("--apply")
        self.call("git", "config", "--global", "color.ui", "false")
        self.tool("--undo", ok=False)
        self.assertEqual(self.call("git", "config", "color.ui").strip(), "false")

    def test_manual_examples(self):
        """验证手动配置示例经替换后也能在真实 Git 中工作。"""
        doc = (SCRIPT.parent / "GUIDE.md").read_text()
        snippets = [part.split("```", 1)[0] for part in doc.split("```ini\n")[1:]]
        self.assertEqual(len(snippets), 3)
        for name, content in zip((".gitconfig", ".gitconfig-work", ".gitconfig-personal"), snippets):
            (self.root / name).write_text(content)
        for url, name in (("git@git.example.org:x/y", "Work User"), ("git@github.com:x/y", "octocat")):
            self.call("git", "config", "remote.origin.url", url)
            self.assertEqual(self.call("git", "config", "user.name").strip(), name)

    def test_no_private_input_in_error(self):
        """验证 Git 写入异常时不会把填写的私人字段回显给调用者。"""
        wrapper = self.root / "git"
        real = shlex.quote(shutil.which("git"))
        wrapper.write_text(f"""#!/bin/sh
case "$*" in
    *w@example.org*) echo "failed: $*" >&2; exit 3 ;;
esac
exec {real} "$@"
""")
        wrapper.chmod(0o700)
        env = dict(HOME=str(self.root), PATH=f"{self.root}:{os.environ['PATH']}", GIT_CONFIG_NOSYSTEM="1")
        proc = subprocess.run(
            [sys.executable, SCRIPT, "--apply"],
            input=ANSWERS,
            text=True,
            capture_output=True,
            env=env,
            cwd=self.root,
        )
        self.assertNotEqual(proc.returncode, 0)
        self.assertNotIn("w@example.org", proc.stderr)
        self.assertEqual(self.config.read_bytes(), ORIGINAL)

    def test_clean_home(self):
        """验证原先无配置时能安装和完整撤销。"""
        self.config.unlink()
        self.tool("--apply")
        self.tool("--undo")
        self.assertFalse(self.config.exists())

    def test_reject_bad_input(self):
        """阻止无效域名、同域名、重复邮箱或现有条件配置被覆盖。"""
        for host in ("github.com", "*.invalid", "https://host", "a/b"):
            self.tool("--apply", data=ANSWERS.replace("git.example.org", host), ok=False)
        self.tool("--apply", data=ANSWERS.replace("w@example.org", "p@example.org"), ok=False)
        self.assertEqual(self.config.read_bytes(), ORIGINAL)
        self.config.write_bytes(ORIGINAL + b'[includeIf "gitdir:~/old/"]\n path = old\n')
        self.tool("--apply", ok=False)


if __name__ == "__main__":
    unittest.main()
