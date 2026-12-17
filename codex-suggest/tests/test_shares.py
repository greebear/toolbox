"""用本地合成的累计快照验证建议占比与终端高亮。"""

import datetime
import hashlib
import json
import os
import pty
import select
from pathlib import Path
import subprocess
import tempfile
import time
import unittest
import uuid

from test_stats import CLI, events


def snapshot(n, cached, output, age=0):
    """构建指定时间的累计用量，只使用虚构数字。"""
    stamp = datetime.datetime.fromtimestamp(time.time() - age, datetime.timezone.utc).isoformat()
    usage = dict(input_tokens=n, cached_input_tokens=cached, output_tokens=output, total_tokens=n + output)
    return dict(
        timestamp=stamp,
        type="event_msg",
        payload=dict(type="token_count", info=dict(total_token_usage=usage)),
    )


def marker(kind, ts, turn="a"):
    """按给定秒数生成虚构回合边界事件，返回日志字典。"""
    stamp = datetime.datetime.fromtimestamp(ts, datetime.timezone.utc).isoformat()
    return dict(timestamp=stamp, type="event_msg", payload=dict(type=kind, turn_id=turn))


class ShareTest(unittest.TestCase):
    def setUp(self):
        """每个用例分配独立主目录，不访问账户。"""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)

    def session(self, rows, snapshots, directory="sessions"):
        """按真实文件名关联匿名预测和主会话快照，返回会话指纹。"""
        thread = str(uuid.uuid4())
        key = hashlib.sha256(thread.encode()).hexdigest()[:16]
        with (self.home / "suggest-usage.jsonl").open("a") as log:
            for row in rows:
                if row["event"] == "start":
                    row["session"] = key
                print(json.dumps(row), file=log)
        folder = self.home / directory
        folder.mkdir(exist_ok=True)
        path = folder / f"rollout-2026-12-15T12-00-00-{thread}.jsonl"
        if rows and snapshots and all(r["payload"]["type"] == "token_count" for r in snapshots):
            ts = rows[0]["ts"]
            snapshots = [marker("task_started", ts - 2), *snapshots, marker("task_complete", ts + 0.99)]
        path.write_text("".join(json.dumps(s) + "\n" for s in snapshots))
        return key

    def stats(self, *args, text=False):
        """运行隔离命令，读取 JSON 或无颜色的终端文本。"""
        env = dict(HOME=str(self.home), PATH=os.environ["PATH"], CODEX_HOME=str(self.home))
        flags = [] if text else ["--json"]
        result = subprocess.check_output([CLI, "stats", *flags, *args], env=env, text=True)
        return result if text else json.loads(result)

    def test_resumed(self):
        """首个建议对应的整个回合与后续无建议回合均计入，剔除恢复前用量。"""
        rows = events("a", age=10, input=9, cached=5, output=1)
        ts = rows[0]["ts"]
        self.session(
            rows,
            [
                snapshot(1000, 800, 100, 60),
                marker("task_started", ts - 20),
                snapshot(1050, 830, 105, 20),
                snapshot(1080, 850, 106, 12),
                marker("task_complete", ts - 0.1),
                snapshot(1100, 860, 110),
            ],
        )
        for flags in ([], ["--days", "7"]):
            data = self.stats(*flags)
            self.assertEqual(data["main_total"], 110)
            self.assertEqual(data["main_uncached"], 40)
            self.assertEqual(data["suggest_share"], 10 / 120)

    def test_uncertain_boundary(self):
        """回合冲突或缺少匹配起点时隐藏占比，保留实测建议量。"""
        rows = events("a", input=9, cached=5, output=1)
        ts = rows[0]["ts"]
        self.session(
            rows, [marker("task_started", ts - 2), snapshot(80, 50, 3), marker("task_complete", ts, "other")]
        )
        self.assertIsNone(self.stats()["suggest_share"])
        self.assertEqual(self.stats()["total"], 10)

    def test_prior_attempt(self):
        """首次请求早于查询窗口时仍计入窗口内后续未触发建议的用量。"""
        rows = events("a", age=100000, input=90, cached=5, output=1)
        rows += events("b", input=9, cached=5, output=1)
        ts = rows[0]["ts"]
        self.session(
            rows,
            [
                marker("task_started", ts - 10),
                snapshot(80, 50, 3, 100001),
                marker("task_complete", ts),
                snapshot(100, 60, 4, 300),
                snapshot(120, 65, 5),
            ],
        )
        self.assertEqual(self.stats("--days", "1")["main_total"], 42)

    def test_weighted(self):
        """先加总再相除，按会话去重，忽略无关会话，支持归档目录。"""
        first = snapshot(100, 80, 2)
        a = self.session(events("a", input=100, cached=80, output=5), [first, first, snapshot(200, 128, 7)])
        self.session(events("b", input=4, cached=1, output=1), [snapshot(80, 50, 3)], "archived_sessions")
        self.session([], [snapshot(10000, 0, 10)])
        data = self.stats("--by-session")
        self.assertEqual(data["combined_total"], 400)
        self.assertAlmostEqual(data["suggest_share"], 110 / 400)
        self.assertAlmostEqual(data["uncached_input_share"], 23 / 125)
        self.assertAlmostEqual(data["overhead"], 110 / 290)
        self.assertAlmostEqual(data["sessions"][a]["suggest_share"], 105 / 312)
        plain = self.stats("--by-session", text=True)
        self.assertIn("27.50%", plain.splitlines()[0])
        self.assertIn("33.65%", plain)
        self.assertNotIn("\033", plain)

    def test_highlight(self):
        """在伪终端确认总占比与分会话比例均高亮，NO_COLOR 可以关闭颜色。"""
        self.session(events("a", input=100, cached=80, output=5), [snapshot(200, 128, 7)])
        master, slave = pty.openpty()
        self.addCleanup(os.close, master)
        self.addCleanup(os.close, slave)
        env = dict(HOME=str(self.home), CODEX_HOME=str(self.home), PATH=os.environ["PATH"], TERM="xterm")
        for color in (True, False):
            if not color:
                env["NO_COLOR"] = "1"
            subprocess.run([CLI, "stats", "--by-session"], stdout=slave, env=env, check=True, timeout=5)
            out = b""
            while select.select([master], [], [], 0.1)[0]:
                out += os.read(master, 8192)
            expected = b"\x1b[1;96m33.65%\x1b[0m" if color else b"[33.65%]"
            self.assertEqual(out.count(expected), 2)
            self.assertEqual(b"\x1b" in out, color)

    def test_window(self):
        """跨时间边界只用区间内的增量，缓存缺失时仅隐藏相应比例。"""
        self.session(
            events("a", input=9, cached=None, output=1),
            [
                snapshot(100, 50, 5, age=100000),
                marker("task_started", int(time.time()) - 5),
                snapshot(188, 85, 7),
                marker("task_complete", int(time.time())),
            ],
        )
        data = self.stats("--days", "1")
        self.assertEqual(data["main_total"], 90)
        self.assertEqual(data["suggest_share"], 0.1)
        self.assertIsNone(data["uncached_input_share"])

    def test_missing(self):
        """任一方缺计量时保留已知小计，绝不显示推算百分比。"""
        self.session(events("a", input=4, cached=0, output=3), [])
        self.assertIsNone(self.stats()["suggest_share"])
        self.session(events("b", "cancel"), [snapshot(20, 10, 1)])
        self.assertIsNone(self.stats()["suggest_share"])
        self.assertEqual(self.stats()["total"], 7)

    def test_main_without_cache(self):
        """主会话缺少缓存明细时，总量占比仍可计算。"""
        entry = snapshot(200, 0, 7)
        del entry["payload"]["info"]["total_token_usage"]["cached_input_tokens"]
        self.session(events("a", input=100, cached=80, output=5), [entry])
        s = self.stats()
        self.assertEqual(s["suggest_share"], 105 / 312)
        self.assertIsNone(s["uncached_input_share"])

    def test_reset(self):
        """累计值倒退时不可将最后的快照当作完整用量。"""
        self.session(
            events("a", input=10, cached=0, output=1), [snapshot(300, 100, 15), snapshot(200, 50, 10)]
        )
        self.assertIsNone(self.stats()["suggest_share"])


if __name__ == "__main__":
    unittest.main()
