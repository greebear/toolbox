"""使用临时目录和真实本地套接字验证 Hook 投递，绝不向已有服务注入。"""

import json
import statistics
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

from test_scope import BIN


def exercise(home):
    """发送连续事件并测量投递和客户端可见耗时。"""
    api = build_opener(ProxyHandler({}))
    times = []
    full = []
    for i in range(40):
        call = f"call{i}"
        payload = dict(
            hook_event_name="PostToolUse",
            session_id="test",
            tool_use_id=call,
            tool_name="Bash",
            tool_input={"command": "orders"},
            tool_response={"exit_code": 0, "stdout": "HTTP 401"},
        )
        start = time.perf_counter()
        msg = subprocess.check_output(
            [BIN, "hook", "codex"], env={"HOME": str(home)}, input=json.dumps(payload).encode()
        )
        assert json.loads(msg) == {}
        times.append((time.perf_counter() - start) * 1000)
        verify(api, call)
        full.append((time.perf_counter() - start) * 1000)
    for name, ds in [("hook + process", times), ("visible", full)]:
        print(name, "P95 ms", statistics.quantiles(ds, n=20)[18])


def verify(api, call, feedback=None):
    """在一秒内确认事件已落入本机查询接口。"""
    for _ in range(40):
        with api.open("http://127.0.0.1:17865/api?page=sessions", timeout=2) as res:
            if any(a[-1] == call and (feedback is None or a[5] == feedback) for a in json.load(res)):
                return
        time.sleep(0.02)
    raise RuntimeError("missing " + call)


def append_event(home):
    """真实写入一行，验证无需发出 Stop 也能看到新调用。"""
    log = home / ".codex/sessions/rollout-demo.jsonl"
    item = {"type": "CommandExecution", "id": "fresh", "command": ["orders"], "exit_code": 0}
    start = time.monotonic()
    with log.open("a") as f:
        item["aggregated_output"] = "DEMO_CODE"
        note = dict(type="AgentMessage", content=[dict(type="Text", text="DEMO_ALIAS DEMO_NOTE")])
        print(json.dumps({"payload": {"type": "task_started", "turn_id": "sample"}}), file=f)
        for event in (item, note):
            print(json.dumps({"payload": {"type": "item_completed", "item": event}}), file=f)
    verify(build_opener(ProxyHandler({})), "fresh", "auth reported")
    print("watch ms", (time.monotonic() - start) * 1000)


def private_fixture(home):
    """在临时目录配置虚构规则并检查三个客户端的提示词均未注入私有内容。"""
    root = home / ".agent-scope"
    root.mkdir()
    (root / "aliases.json").write_text('{"orders":["DEMO_ALIAS"]}')
    (root / "rules.json").write_text('[["orders","DEMO_CODE","authentication"]]')
    (root / "feedback.json").write_text('[["orders","DEMO_NOTE","auth reported"]]')
    subprocess.run([BIN, "install"], env={"HOME": str(home)}, check=True, capture_output=True)
    for client in (".codex", ".claude", ".gemini"):
        for f in (home / client).rglob("*"):
            if f.is_file():
                assert b"DEMO_" not in f.read_bytes()


def check_privacy(home):
    """确认三种本地规则生效，四个页面、数据库及其附属文件均未出现原文。"""
    api = build_opener(ProxyHandler({}))
    for page in ("settings", "sessions", "issues", "tools"):
        with api.open("http://127.0.0.1:17865/api?page=" + page, timeout=2) as res:
            data = res.read()
            assert b"DEMO_" not in data
            if page == "sessions":
                assert any(r[4:6] == ["authentication", "auth reported"] for r in json.loads(data))
    for f in (home / ".agent-scope").glob("events.db*"):
        assert b"DEMO_" not in f.read_bytes()


def run(home):
    """仅访问测试进程，退出时回收服务。"""
    (home / ".codex/sessions").mkdir(parents=True)
    private_fixture(home)
    with subprocess.Popen([BIN, "serve"], env={"HOME": str(home), "AGENT_SCOPE_PORT": "17865"}) as server:
        try:
            for _ in range(100):
                if (home / ".agent-scope/run.sock").exists():
                    break
                time.sleep(0.05)
            assert server.poll() is None and (home / ".agent-scope/run.sock").exists()
            exercise(home)
            append_event(home)
            check_privacy(home)
        finally:
            server.terminate()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(tmp))
