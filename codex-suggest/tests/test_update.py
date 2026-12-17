"""在独立的 Codex 主目录验证官方更新提示，避免读取或改写用户的版本缓存。"""

import datetime
import fcntl
import json
import os
import pty
import struct
import subprocess
import tempfile
import termios
from pathlib import Path

from test_terminal import ROOT, setup, wait_for


def prepare(home):
    """为测试目录写入新鲜的虚构高版本缓存，返回隔离进程环境。"""
    env = setup(home, 1)
    config = Path(home, "config.toml")
    config.write_text(config.read_text().replace("on_startup = false", "on_startup = true"))
    cache = dict(
        latest_version="9.99.99", last_checked_at=datetime.datetime.now(datetime.timezone.utc).isoformat()
    )
    Path(home, "version.json").write_text(json.dumps(cache))
    return env


def verify_version(binary, home, env):
    """在临时主目录核对候选程序版本，防止旧缓存通过更新提示测试。"""
    actual = subprocess.check_output([binary, "--version"], cwd=home, env=env, timeout=10)
    lines = (ROOT / "upstream.conf").read_text().splitlines()
    version = dict(line.split("=", 1) for line in lines if "=" in line)["version"]
    if actual.strip() != f"codex-cli {version}".encode():
        raise AssertionError(actual)


def verify(home):
    """在临时目录启动待测 CLI，确认出现新版本提示，然后关闭测试进程。"""
    env = prepare(home)
    binary = os.environ.get("SUGGEST_TEST_BIN", ROOT / "bin/codex-suggest")
    verify_version(binary, home, env)
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 42, 140, 0, 0))
    proc = subprocess.Popen(
        [binary, "--no-alt-screen"],
        stdin=slave,
        stdout=slave,
        stderr=slave,
        cwd=home,
        env=env,
        start_new_session=True,
    )
    try:
        wait_for(master, "9.99.99", 8)
        print("PASS: official update notice for cached test version 9.99.99")
    finally:
        proc.kill()
        os.close(slave)
        os.close(master)
        proc.wait(timeout=15)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        verify(str(Path(tmp).resolve()))
