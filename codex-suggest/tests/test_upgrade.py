"""使用临时安装和模拟发布文件验证一键升级。"""

import hashlib
import json
import os
import pty
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import upgrade as u
import publish
from test_terminal import ROOT, wait_for

VERSION = "0.179.0"
DATA = b"#!/bin/sh\necho codex-cli 0.179.0\n"


class UpgradeTest(unittest.TestCase):
    def setUp(self):
        """创建隔离安装和模拟网络，测试后删除。"""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        for name, value in [("BASE", self.base), ("fetch", self.fetch)]:
            replacement = patch.object(u, name, value)
            replacement.start()
            self.addCleanup(replacement.stop)
        self.old = self.base / "bin/codex"
        self.old.parent.mkdir()
        self.old.write_bytes(DATA.replace(b"179", b"178"))
        self.old.chmod(0o755)
        for name in u.FILES[1:]:
            (self.old.parent / name).symlink_to(self.old)
        self.manifest = dict(version=VERSION, files=dict.fromkeys(u.FILES, hashlib.sha256(DATA).hexdigest()))

    def fetch(self, url, target, timeout):
        """将指定清单或程序写到模拟下载目标。"""
        target.write_bytes(json.dumps(self.manifest).encode() if url.endswith(".json") else DATA)

    def test_update_rollback(self):
        """验证切换整组程序、恢复本地版和防止自动重装。"""
        u.manage("update")
        self.assertEqual(u.binary().read_bytes(), DATA)
        self.assertEqual(set(p.name for p in u.binary().parent.iterdir()), set(u.FILES))
        u.manage("rollback")
        self.assertEqual(u.binary(), self.old)
        with patch("builtins.input", side_effect=AssertionError):
            u.manage("start")
        self.assertEqual(u.binary(), self.old)

    def test_integrity(self):
        """校验失败时保留旧版，拒绝部分切换。"""
        self.manifest["files"][u.FILES[-1]] = "0" * 64
        with self.assertRaises(ValueError):
            u.manage("update")
        self.assertEqual(u.binary(), self.old)

    def test_prompt(self):
        """暂缓、跳过和手动覆盖跳过都保持独立。"""
        for choice in ("2", "3"):
            with patch("builtins.input", return_value=choice):
                u.manage("start")
            self.assertEqual(u.binary(), self.old)
        with patch("builtins.input", side_effect=AssertionError):
            u.manage("start")
        u.manage("update")
        self.assertNotEqual(u.binary(), self.old)

    def test_enter_and_second_release(self):
        """确认升级后再升级一次，回滚应恢复上一个发布包。"""
        with patch("builtins.input", return_value=""):
            u.manage("start")
        first = u.binary()
        self.assertNotEqual(first, self.old)
        self.manifest["version"] = "0.180.0"
        with self.assertRaises(ValueError):
            u.manage("update")
        self.assertEqual(u.binary(), first)
        with patch.object(u, "version", side_effect=[VERSION, "0.180.0"]):
            u.manage("update")
        u.manage("rollback")
        self.assertEqual(u.binary(), first)

    def test_version(self):
        """拒绝预发布、路径穿越及按字典顺序降级。"""
        for value in ("../etc", "0.180.0-alpha", "1.2.3\n"):
            with self.assertRaises(ValueError):
                u.number(value)
        self.assertGreater(u.number("0.180.0"), u.number("0.99.0"))

    def test_launcher(self):
        """隔离启动器只拦截精确子命令，保留普通参数。"""
        with patch.object(u, "manage") as manage, patch.object(os, "execv") as launch:
            u.main(["exec", "update"])
            manage.assert_not_called()
            self.assertEqual(launch.call_args.args[1][-2:], ["exec", "update"])

    def prepare_launcher(self):
        """复制启动器并用临时下载器模拟固定渠道，返回命令路径和隔离环境。"""
        root = self.base / "checkout"
        root.mkdir()
        (root / ".build").symlink_to(self.base, target_is_directory=True)
        (root / "bin").mkdir()
        for name in ("bin/codex-suggest", "upgrade.py"):
            shutil.copy(ROOT / name, root / name)
        (root / "release").write_bytes(DATA)
        (root / "manifest").write_text(json.dumps(self.manifest))
        curl = root / "curl"
        curl.write_text(
            '#!/bin/sh\nwhile [ "$1" != "-o" ]; do shift; done\n'
            'case "$3" in *.json) cp manifest "$2";; *) cp release "$2";; esac\n'
        )
        curl.chmod(0o755)
        env = dict(HOME=str(root), PATH=f"{root}:{os.environ['PATH']}", LANG="en_US.UTF-8")
        return root, env

    def test_terminal_upgrade(self):
        """真实伪终端按一次回车，验证无需第二次启动即可运行新版。"""
        root, env = self.prepare_launcher()
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        with subprocess.Popen(
            [root / "bin/codex-suggest"], cwd=root, env=env, stdin=slave, stdout=slave, stderr=slave
        ) as proc:
            try:
                wait_for(master, "Enter", 6)
                os.write(master, b"\r")
                wait_for(master, "codex-cli 0.179.0", 8)
                self.assertEqual(proc.wait(5), 0)
            finally:
                if proc.poll() is None:
                    proc.kill()

    def test_alias(self):
        """日常快捷命令携带前置开关时仍能升级，版本查询不联网。"""
        flag = "--dangerously-bypass-approvals-and-sandbox"
        with patch.object(u, "manage") as manage, patch.object(os, "execv") as launch:
            u.main([flag, "update"])
            manage.assert_called_once_with("update")
            launch.assert_not_called()
            with (
                patch.object(u, "startup") as startup,
                patch("sys.stdin.isatty", return_value=True),
                patch("sys.stdout.isatty", return_value=True),
            ):
                u.main([flag, "--version"])
                startup.assert_not_called()

    def test_check_interval(self):
        """成功后两小时才重查，兼容旧版空时间戳。"""
        with patch.object(u, "manage") as manage:
            u.startup()
            stamp = u.BASE / "updates/checked"
            now = stamp.stat().st_mtime
            with patch.object(u.time, "time", side_effect=[now + 7199, now + 7200]):
                u.startup()
                manage.assert_called_once()
                u.startup()
                self.assertEqual(manage.call_count, 2)

    def test_offline(self):
        """首次离线后十五分钟内不重复等待，手动检查仍能重试。"""
        with patch.object(
            u, "fetch", side_effect=u.subprocess.CalledProcessError(22, ["curl", u.CHANNEL])
        ) as fetch:
            u.startup()
            u.startup()
            self.assertEqual(fetch.call_count, 1)
            self.assertEqual(u.main(["update"]), 1)
            self.assertEqual(fetch.call_count, 2)
            now = (u.BASE / "updates/checked").stat().st_mtime
            with patch.object(u.time, "time", side_effect=[now + 899, now + 900]):
                u.startup()
                self.assertEqual(fetch.call_count, 2)
                u.startup()
                self.assertEqual(fetch.call_count, 3)
        self.assertEqual(u.binary(), self.old)

    def test_manifest(self):
        """发布端和下载端的文件摘要契约一致。"""
        for name in u.FILES:
            (self.base / name).write_bytes(DATA)
        self.assertEqual(publish.manifest(self.base, VERSION), self.manifest)

    def test_bad_digest(self):
        """上游缺失校验值时禁止发布。"""
        with self.assertRaises(ValueError):
            publish.asset_hash([], "codex-exec-server")


if __name__ == "__main__":
    unittest.main()
