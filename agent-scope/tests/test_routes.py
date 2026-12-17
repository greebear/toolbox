"""只用独立测试进程检查深链接、分页和调用证据。"""

import json
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from urllib.request import ProxyHandler, build_opener
from test_scope import BIN


class Routes(unittest.TestCase):
    def setUp(self):
        """生成最旧一条才包含目标指纹的样本。"""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        h = Path(folder.name)
        p = h / ".codex/sessions/rollout-demo.jsonl"
        p.parent.mkdir(parents=True)
        with p.open("w") as stream:
            for i in range(505):
                msg = "Connection refused DEMO_SECRET" if i == 0 else "Permission denied"
                item = dict(type="CommandExecution", id=str(i), command=["demo"], exit_code=1, stderr=msg)
                print(json.dumps(dict(payload=dict(type="item_completed", item=item))), file=stream)
        self.log = p
        self.server = subprocess.Popen([BIN, "serve"], env={"HOME": str(h), "AGENT_SCOPE_PORT": "17863"})
        self.addCleanup(self.stop)
        self.api = build_opener(ProxyHandler({}))
        for _ in range(100):
            time.sleep(0.03)
            self.assertIsNone(self.server.poll())
            if (h / ".agent-scope/run.sock").exists():
                break

    def stop(self):
        """仅停止本测试启动的进程。"""
        if self.server.poll() is None:
            self.server.terminate()
        self.server.wait()

    def get(self, path):
        """读取隔离服务，检查隐私。"""
        with self.api.open("http://127.0.0.1:17863/" + path) as res:
            body = res.read()
        self.assertNotIn(b"DEMO_SECRET", body)
        return body

    def test_deep(self):
        """验证深链接和超过单页的错误筛选。"""
        for page in ("tools", "sessions/test", "issues/test", "calls/test", "settings"):
            self.assertIn(b"/app.js", self.get(page))
        path = "api?page=overview&kind=*&scope=all"
        for _ in range(100):
            data = json.loads(self.get(path))
            if len(data["errors"]) == 2:
                break
            time.sleep(0.05)
        fp = next(r[3] for r in data["errors"] if r[4] == 1)
        rows = json.loads(self.get(path + "&fp=" + fp))["rows"]
        self.assertEqual([r[7] for r in rows], ["0"])
        key = rows[0][-1]
        result = json.loads(self.get("api/calls/" + key))
        self.assertEqual(result["row"][7], "0")
        self.assertIn("Connection refused", result["message"])
        self.assertEqual(result["context"], [])
        self.assertTrue(result["advice"])
        report = json.loads(self.get("api?page=signals&scope=all"))
        self.assertEqual(report["hints"], [])
        self.assertEqual(len(report["groups"]), 1)
        self.log.unlink()
        missing = json.loads(self.get("api/calls/" + key))
        self.assertIn("本机日志缺失", missing["message"])
        self.assertEqual(missing["row"], result["row"])
        self.assertEqual(len(json.loads(self.get(path + "&offset=500"))["rows"]), 5)


if __name__ == "__main__":
    unittest.main()
