"""用临时用户目录验证三个客户端的离线采集与配置恢复。"""

import json
import sqlite3
import subprocess
import tempfile
import unittest
from pathlib import Path

BIN = Path(__file__).resolve().parents[1] / "target/release/agent-scope"


class Scope(unittest.TestCase):
    def setUp(self):
        """隔离主目录，测试完成后删除样本。"""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)

    def cli(self, *args):
        """传入子命令并返回输出，不继承真实用户的配置目录。"""
        return subprocess.check_output([BIN, *args], env={"HOME": str(self.home)}, text=True)

    def error_fixture(self):
        """用两个会话构造同类错误、堆栈、凭证与正常输出。"""
        root = self.home / ".codex/sessions"
        root.mkdir(parents=True)
        for session in ("one", "two"):
            with (root / f"rollout-{session}.jsonl").open("w") as f:
                for i, out in enumerate(
                    [
                        json.dumps(
                            dict(
                                status=401,
                                error={"message": "Token expired, please login again"},
                                password="DEMO_PRIVATE",
                            )
                        ),
                        'Traceback\n  File "/demo/DEMO_PRIVATE.py", line 17\nPermissionError: Permission denied',
                        "Cookie: DEMO_PRIVATE\nAuthorization: Bearer DEMO_PRIVATE\nError: connection refused",
                        "success DEMO_PRIVATE",
                    ]
                ):
                    item = dict(
                        type="CommandExecution",
                        id=str(i),
                        command=["demo-cli get"],
                        exit_code=int(i in (1, 2)),
                        aggregated_output=out,
                    )
                    print(json.dumps({"payload": {"type": "item_completed", "item": item}}), file=f)

    def test_sanitized_errors(self):
        """聚合指纹按工具统计，重放不重复，也不保留原文。"""
        self.error_fixture()
        self.cli("import")
        self.cli("import", "--replay", "--days", "30")
        result = self.cli("errors")
        self.assertIn("HTTP 401", result)
        self.assertIn("Token expired", result)
        self.assertIn("Connection refused", result)
        self.assertEqual(len(result.splitlines()), 4)
        self.assertTrue(all("\t2\t2\t" in line for line in result.splitlines()[1:]))
        p = self.home / ".agent-scope/events.db"
        with sqlite3.connect(p) as db:
            self.assertEqual(db.execute("select count(*) from evidence").fetchone()[0], 6)
            self.assertIn("17", db.execute("select frame from evidence where id='1'").fetchone()[0])
        self.assertNotIn(b"DEMO_PRIVATE", p.read_bytes())

    def test_compact(self):
        """压缩后保留全部统计，回放能无损解冻并去重。"""
        self.error_fixture()
        self.cli("import")
        views = ("errors", "issues", "tools", "sessions")
        before = {view: sorted(self.cli(view).splitlines()) for view in views}
        self.cli("compact")
        self.assertEqual(before, {view: sorted(self.cli(view).splitlines()) for view in views})
        self.cli("import", "--replay")
        self.assertEqual(before, {view: sorted(self.cli(view).splitlines()) for view in views})

    def test_expiry(self):
        """超过三十天删除详情，保留历史统计。"""
        self.error_fixture()
        self.cli("import")
        with sqlite3.connect(self.home / ".agent-scope/events.db") as db:
            db.execute("update evidence set t=1")
        self.assertEqual(len(self.cli("errors").splitlines()), 1)
        self.assertIn("demo-cli", self.cli("issues"))

    def test_install(self):
        """安装两遍只加一组事件，卸载时保留原配置。"""
        p = self.home / ".claude/settings.json"
        p.parent.mkdir()
        p.write_text('{"hooks":{"Stop":[{"hooks":[]}]},"other":true}')
        self.cli("install", "--dry-run")
        self.assertFalse((self.home / ".codex/hooks.json").exists())
        for _ in range(2):
            self.cli("install", "--enhanced")
        self.assertEqual(len(json.loads(p.read_text())["hooks"]["Stop"]), 2)
        self.assertIn("PostToolUse", (self.home / ".gemini/config/hooks.json").read_text())
        self.cli("uninstall")
        self.assertEqual(json.loads(p.read_text()), {"hooks": {"Stop": [{"hooks": []}]}, "other": True})

    def test_import(self):
        """回放成功退出但认证失败的复合结果，检查去重与隐私。"""
        f = self.home / ".codex/sessions/rollout-demo.jsonl"
        f.parent.mkdir(parents=True)
        item = dict(
            type="CommandExecution",
            id="c1",
            command=["order-cli search"],
            exit_code=0,
            aggregated_output="HTTP 401 secret-abc",
            duration={"secs": 1},
        )
        evt = {"type": "event_msg", "payload": {"type": "item_completed", "item": item}}
        f.write_text(json.dumps(evt) + "\n")
        for _ in range(2):
            self.cli("import")
        result = self.cli("sessions")
        self.assertEqual(result.count("authentication"), 1)
        self.assertNotIn("secret-abc", result)
        self.assertIn("exit 0", result)

    def test_resume(self):
        """跨半行、重启和文件轮转关联回调；同一轮的不同工具独立计时。"""
        p = self.home / ".claude/projects/demo/s.jsonl"
        p.parent.mkdir(parents=True)
        calls = [dict(type="tool_use", name="Bash", id=k, input={"command": k}) for k in ("orders", "backup")]
        p.write_text(
            json.dumps({"type": "user", "message": {"content": "test"}})
            + "\n"
            + json.dumps({"type": "assistant", "message": {"content": calls}})
        )
        self.assertNotIn("orders", self.cli("import"))
        self.assertNotIn("orders", self.cli("sessions"))
        with p.open("a") as f:
            print(file=f)
            done = [
                dict(
                    type="tool_result",
                    tool_use_id=k,
                    content="HTTP 401" if k == "orders" else '{"success":true}',
                )
                for k in ("backup", "orders")
            ]
            print(json.dumps({"type": "user", "message": {"content": done}}), file=f)
            print(
                json.dumps(
                    {
                        "type": "assistant",
                        "message": {"content": [dict(type="text", text="orders 认证失败，已改用备用工具")]},
                    }
                ),
                file=f,
            )
        self.cli("import")
        self.assertIn("fallback reported", self.cli("sessions"))
        p.rename(p.with_suffix(".old"))
        p.write_text(
            '{"type":"assistant","message":{"content":[{"type":"tool_use","id":"third","name":"Read"}]}}\n'
        )
        self.assertIn("3 calls", self.cli("import"))

    def test_settings(self):
        """配置的更新不破坏后来追加的内容。"""
        self.cli("install")
        p = self.home / ".codex/AGENTS.md"
        p.write_text(p.read_text() + "local\n")
        self.cli("uninstall")
        self.assertEqual(p.read_text(), "local\n")

    def test_compound(self):
        """已配置工具的复合命令返回认证失败，读取示例不能计错。"""
        p = self.home / ".agent-scope"
        p.mkdir()
        (p / "rules.json").write_text('[["order-cli","DEMO_LOCKED","authentication"]]')
        log = self.home / ".codex/sessions/rollout-test.jsonl"
        log.parent.mkdir(parents=True)
        with log.open("w") as f:
            for k, cmd in enumerate(["X=demo; T=/tools/order-cli; $T query | head", "cat /tools/order-cli"]):
                item = dict(
                    type="CommandExecution",
                    id=str(k),
                    exit_code=0,
                    command=[cmd],
                    aggregated_output="blocked (DEMO_LOCKED)",
                )
                print(json.dumps({"payload": {"type": "item_completed", "item": item}}), file=f)
        self.cli("import")
        self.assertIn("order-cli\tauthentication\t1", self.cli("issues"))

    def test_preserve(self):
        """同一匹配器内新增的其他 Hook 不能随卸载删除。"""
        self.cli("install")
        p = self.home / ".claude/settings.json"
        data = json.loads(p.read_text())
        other = {"type": "command", "command": "example"}
        data["hooks"]["Stop"][0]["hooks"].append(other)
        p.write_text(json.dumps(data))
        self.cli("uninstall")
        self.assertIn(other, json.loads(p.read_text())["hooks"]["Stop"][0]["hooks"])

    def test_codex_feedback(self):
        """Codex 原生的 Text 进度块应与同一轮的异常调用关联。"""
        f = self.home / ".codex/sessions/rollout-demo.jsonl"
        f.parent.mkdir(parents=True)
        events = [
            dict(type="task_started", turn_id="one"),
            dict(
                type="item_completed",
                item=dict(
                    type="CommandExecution",
                    id="a",
                    command=["orders"],
                    exit_code=0,
                    duration={"nanos": 820000000},
                    aggregated_output="HTTP 401",
                ),
            ),
            dict(
                type="item_completed",
                item=dict(
                    type="AgentMessage", content=[dict(type="Text", text="orders 认证失败，已改用备用工具")]
                ),
            ),
        ]
        f.write_text("".join(json.dumps({"payload": event}) + "\n" for event in events))
        self.cli("import")
        self.assertIn("authentication\tfallback reported\t820", self.cli("sessions"))
        self.assertEqual(len(self.cli("issues").splitlines()), 2)

    def test_upgrade(self):
        """旧版托管提示可升级，三端指令一致且卸载保留用户内容。"""
        p = self.home / ".codex/AGENTS.md"
        p.parent.mkdir()
        p.write_text(
            "local\n<!-- agent-scope begin -->\n工具异常或能力不足时，在已有进度说明中简述工具名、问题及影响。\n<!-- agent-scope end -->\n"
        )
        self.cli("install")
        for f in (p, self.home / ".claude/CLAUDE.md", self.home / ".gemini/config/rules/agent-scope.md"):
            self.assertEqual(f.read_text().count("实际工具名"), 1)
        self.cli("uninstall")
        self.assertEqual(p.read_text(), "local")

    def test_attribution(self):
        """只关联同轮明确故障，区分备用工具、同名重试、示例和用户文字。"""
        self.cli("import")
        aliases = self.home / ".agent-scope/aliases.json"
        aliases.write_text('{"order-cli":["ORD"]}')
        self.replay("ORD 查询返回了认证错误，backup 已查到。")
        self.assertIn("authentication\tauth reported", self.cli("sessions"))
        self.assertEqual(self.cli("sessions").count("reported"), 1)

    def replay(self, note):
        """在隔离会话中回放失败、重试与备用工具返回，附带用户输入。"""
        p = self.home / ".claude/projects/demo/s.jsonl"
        p.parent.mkdir(parents=True)
        with p.open("w") as f:
            print(json.dumps(dict(type="user", message=dict(content="test"))), file=f)
            for i, name in enumerate(["order-cli", "order-cli", "backup"]):
                call = dict(type="tool_use", name=name, id=str(i))
                result = dict(type="tool_result", tool_use_id=str(i), content="HTTP 401" if not i else "ok")
                print(json.dumps(dict(type="assistant", message=dict(content=[call]))), file=f)
                extra = dict(type="text", text="backup 认证失败")
                print(json.dumps(dict(type="user", message=dict(content=[result, extra]))), file=f)
            text = dict(type="text", text=note)
            print(json.dumps(dict(type="assistant", message=dict(content=[text]))), file=f)
        self.cli("import")

    def test_ignore(self):
        """忽略否定、代码、歧义、计划和工具名子串。"""
        self.replay(
            "backup 并非认证失败。\n~~~\nbackup 认证错误\n~~~\nbackup-cli 认证失败。\n计划改用 backup。\norder-cli 和 backup 认证失败。"
        )
        self.assertNotIn("reported", self.cli("sessions"))

    def test_clause(self):
        """回指前一分句的工具，不将反馈归给备用工具。"""
        self.replay("使用 order-cli，它不支持批量。backup did not fail: permission denied")
        text = self.cli("sessions")
        self.assertIn("batch limit?", text)
        self.assertNotIn("permission reported", text)

    def test_progress(self):
        """长消息按句处理，已切换归于故障工具。"""
        self.replay("已完成。" * 100 + "order-cli 认证失败，已改用 backup。")
        self.assertIn("authentication\tfallback reported", self.cli("sessions"))
        self.assertEqual(self.cli("sessions").count("reported"), 1)

    def test_release_privacy(self):
        """发布二进制不应嵌入构建者主目录。"""
        self.assertFalse(bytes(Path.home()) in BIN.read_bytes())

    def test_local_feedback(self):
        """私有表达仅对指定工具生效，原文与表达式不进入数据库。"""
        self.cli("import")
        root = self.home / ".agent-scope"
        rules = [["order-cli", "DEMO_LIMIT_[0-9]+", "batch limit?"]]
        (root / "feedback.json").write_text(json.dumps(rules))
        self.replay("backup DEMO_LIMIT_12。order-cli DEMO_LIMIT_13。")
        rows = self.cli("sessions")
        self.assertIn("authentication\tbatch limit?", rows)
        self.assertEqual(rows.count("batch limit?"), 1)
        self.assertNotIn(b"DEMO_LIMIT", (root / "events.db").read_bytes())

    def test_bad_rules(self):
        """错误正则与任意标签被拒绝，异常不回显私人内容。"""
        self.cli("import")
        root = self.home / ".agent-scope"
        for filename in ("feedback.json", "rules.json"):
            for pat, tag in [("DEMO_PRIVATE(", "authentication"), ("ok", "DEMO_PRIVATE")]:
                p = root / filename
                p.write_text(json.dumps([["orders", pat, tag]]))
                proc = subprocess.run([BIN, "import"], env={"HOME": str(self.home)}, capture_output=True)
                self.assertNotEqual(proc.returncode, 0)
                self.assertNotIn(b"DEMO_PRIVATE", proc.stderr)
                p.unlink()

    def test_external(self):
        """过滤发生在分页前，区分实际调用、脚本与仅阅读说明。"""
        self.cli("import")
        (self.home / ".agent-scope/tools.json").write_text('["demo-cli"]')
        p = self.home / ".claude/projects/demo/s.jsonl"
        p.parent.mkdir(parents=True)
        items = [
            ("Skill", {"skill": "demo:lookup", "args": "SECRET"}),
            ("Read", {}),
            ("Bash", {"command": "cat /skills/demo/SKILL.md"}),
            ("Bash", {"command": "uv-python /skills/demo/scripts/query.py SECRET"}),
            ("Bash", {"command": "demo-cli get"}),
            ("mcp__demo__find", {}),
            ("mcp__codex_app__update_running_summary", {}),
        ]
        calls = [dict(type="tool_use", name=n, id=str(i), input=v) for i, (n, v) in enumerate(items)]
        p.write_text(json.dumps(dict(type="assistant", message=dict(content=calls))) + "\n")
        self.cli("import")
        result = self.cli("tools", "--external")
        for name in ("skill:demo:lookup", "script:demo/query.py", "demo-cli", "mcp__demo__find"):
            self.assertIn(name, result)
        self.assertEqual(len(result.splitlines()), 5)
        self.assertNotIn("SECRET", result)
        self.assertIn("Read", self.cli("tools", "--all"))

    def test_private(self):
        """工具私有规则可以识别通用规则未覆盖的业务响应。"""
        p = self.home / ".agent-scope"
        p.mkdir()
        (p / "rules.json").write_text('[["orders","DENIED","authentication"]]')
        log = self.home / ".gemini/antigravity-cli/brain/demo/.system_generated/logs"
        log.mkdir(parents=True)
        items = [
            {"type": "USER_INPUT"},
            {
                "type": "PLANNER_RESPONSE",
                "step_index": 1,
                "tool_calls": [{"name": "run_command", "args": {"CommandLine": "orders get"}}],
            },
            {"type": "GENERIC", "step_index": 2, "status": "DONE", "exit_code": 0, "content": "DENIED"},
        ]
        (log / "transcript.jsonl").write_text("".join(json.dumps(a) + "\n" for a in items))
        self.cli("import")
        self.assertIn("authentication", self.cli("issues"))


if __name__ == "__main__":
    unittest.main()
