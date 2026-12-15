"""用合成采样事件验证 CLI 聚合，不启动 Codex 或访问真实账户。"""

import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
import unittest

CLI = Path(__file__).resolve().parents[1] / "bin/codex-suggest"
SESSION = "a" * 16


def events(key, outcome="result", age=0, **usage):
    """生成具有固定请求号和相对时间的一组测试事件。"""
    base = dict(id=key, ts=int(time.time()) - age)
    return [dict(base, event="start", session=SESSION), dict(base, event=outcome, **usage)]


class StatsTest(unittest.TestCase):
    def run_stats(self, rows, *args, bad=False):
        """在临时 HOME 调用统计命令，返回 JSON 或预期的错误。"""
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp, "suggest-usage.jsonl")
            if rows:
                path.write_text("".join(json.dumps(row) + "\n" for row in rows))
            env = dict(HOME=tmp, CODEX_HOME=tmp, PATH=os.environ["PATH"])
            proc = subprocess.run(
                [CLI, "stats", "--json", *args], env=env, capture_output=True, text=True, timeout=6
            )
            if bad:
                self.assertNotEqual(proc.returncode, 0)
                self.assertNotIn("private-data", proc.stderr)
                return
            self.assertEqual(proc.returncode, 0, proc.stderr)
            return json.loads(proc.stdout)

    def test_known(self):
        """缓存是输入子集，过滤掉的预测也消耗 token，重复行只能算一次。"""
        rows = events("a", input=100, cached=80, output=5)
        rows += [dict(rows[0], event=kind) for kind in ["shown", "accept"]]
        rows += events("b", input=50, cached=0, output=1)
        s = self.run_stats(rows + rows)
        self.assertTrue(s["complete"])
        self.assertEqual([s[k] for k in ("attempts", "measured", "shown", "accepted")], [2, 2, 1, 1])
        self.assertEqual(
            [s[k] for k in ("input", "cached", "uncached", "output", "total")], [150, 80, 70, 6, 156]
        )
        self.assertEqual(s["tokens_per_accept"], 156)

    def test_partial(self):
        """未知、取消、失败和进程中断均标为缺口，不能冒充完整用量。"""
        rows = events("a", input=100, cached=80, output=5) + events("b", input=None, cached=None, output=None)
        rows += sum((events(k, k) for k in ("cancel", "timeout", "error")), [])
        rows += events("dangling")[:1]
        s = self.run_stats(rows)
        self.assertFalse(s["complete"])
        self.assertEqual((s["attempts"], s["measured"], s["total"]), (6, 1, 105))
        self.assertEqual(sum(s["unknown"].values()), 5)
        self.assertIsNone(s["tokens_per_accept"])

    def test_groups_and_dates(self):
        """按发起时间过滤；缺少缓存明细时仍保留输入和输出总量。"""
        rows = events("a", input=40, cached=None, output=3) + events("b", age=90000)
        s = self.run_stats(rows, "--days", "1", "--by-session")
        self.assertEqual(s["sessions"][SESSION]["total"], 43)
        self.assertIsNone(s["uncached"])
        self.assertIsNone(self.run_stats([])["total"])

    def test_sessions(self):
        """两条并发会话按请求号独立关联，用发起时间辨别对应的会话。"""
        a = events("a", input=10, cached=2, output=1)
        b = events("b", input=20, cached=10, output=4)
        b[0]["session"] = "b" * 16
        report = self.run_stats([a[0], b[0], b[1], a[1]], "--by-session")
        self.assertEqual(report["total"], 35)
        self.assertEqual(report["sessions"][SESSION]["total"], 11)
        self.assertEqual(report["sessions"][SESSION]["last_attempt"], a[0]["ts"])

    def test_corrupt(self):
        """有矛盾的结果或格式错误时拒绝给出误导性总计，且不打印原文。"""
        rows = events("a", input=20, cached=10, output=5)
        self.run_stats(rows + [dict(rows[1], input=12)], bad=True)
        self.run_stats(rows + ["private-data"], bad=True)


if __name__ == "__main__":
    unittest.main()
