"""使用本地模拟 Responses 服务和伪终端验证定制 Codex，不读取真实账户。"""

import fcntl
import json
import os
import pty
import re
import select
import struct
import subprocess
import tempfile
import termios
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DRAFT = "CHECK_REPORT"
REQUESTS = []
SUBMITTED = threading.Event()
KEYS = {"Tab": b"\t", "Right": b"\x1b[C", "Esc": b"\x1b"}


def events(text, index):
    """为指定回复与请求序号构造模拟模型事件流。"""
    response = {"id": f"resp_{index}", "status": "completed"}
    item = {
        "type": "message",
        "role": "assistant",
        "id": f"msg_{index}",
        "content": [{"type": "output_text", "text": text}],
    }
    yield {"type": "response.created", "response": {"id": response["id"]}}
    yield {"type": "response.output_item.done", "item": item, "output_index": 0}
    yield {"type": "response.completed", "response": response}


class Handler(BaseHTTPRequestHandler):
    """根据请求内容区分普通回复与预测。"""

    def do_POST(self):
        """读取模拟请求，记录种类并返回本地测试文本。"""
        data = self.rfile.read(int(self.headers["content-length"]))
        if EXPECTED in data:
            SUBMITTED.set()
        sample = b"Predict the next short message" in data
        REQUESTS.append("sample" if sample else "turn")
        text = ("NONE" if SCENARIO == "filtered" else DRAFT) if sample else "The tests are ready."
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for event in events(text, len(REQUESTS)):
            if event["type"] == "response.completed" and not (sample and SCENARIO == "missing"):
                a, b, c = (100, 80, 5) if sample else (200, 128, 7)
                event["response"]["usage"] = dict(
                    input_tokens=a,
                    output_tokens=c,
                    total_tokens=a + c,
                    input_tokens_details=dict(cached_tokens=b),
                )
            self.wfile.write(f"data: {json.dumps(event)}\n\n".encode())


def setup(home, port):
    """在临时目录中配置回环地址和测试项目，返回隔离的进程环境。"""
    config = f"""
model = "gpt-5.4"
model_provider = "mock"
check_for_update_on_startup = false
[model_providers.mock]
name = "Local test"
base_url = "http://127.0.0.1:{port}/v1"
wire_api = "responses"
[projects."{home}"]
trust_level = "trusted"
"""
    Path(home, "config.toml").write_text(config)
    return dict(
        HOME=home,
        CODEX_SUGGEST_UPDATE="0",
        CODEX_HOME=home,
        PATH=os.environ["PATH"],
        TERM="xterm-256color",
        LANG="en_US.UTF-8",
        RUST_LOG="warn,codex_tui=debug",
    )


def wait_for(fd, needle, seconds=12):
    """等待指定终端文字并响应光标位置查询，超时显示模拟会话末尾。"""
    end = time.monotonic() + seconds
    output = b""
    plain = b""
    while time.monotonic() < end:
        if not select.select([fd], [], [], 0.2)[0]:
            continue
        data = os.read(fd, 65536)
        if not data:
            break
        if b"\x1b[6n" in data:
            os.write(fd, b"\x1b[1;1R")
        output += data
        plain = re.sub(rb"\x1b\[[0-9;?]*[a-zA-Z]", b"", output)
        if needle.encode() in plain:
            return output
    raise AssertionError((needle, REQUESTS, plain.decode(errors="replace").replace("─", "")[-1200:]))


def report(home):
    """调用同一候选版本的统计入口，仅读取临时日志，返回机器可读汇总。"""
    binary = os.environ.get("SUGGEST_TEST_BIN", ROOT / "bin/codex-suggest")
    env = dict(HOME=home, CODEX_HOME=home, PATH=os.environ["PATH"])
    return json.loads(subprocess.check_output([binary, "stats", "--json"], env=env, timeout=5))


def check_special(fd, home, key):
    """验证被过滤的建议、无用量响应和关闭建议时的统计边界。"""
    wait_for(fd, "ready.")
    for _ in range(30):
        time.sleep(0.1)
        if key == "off":
            continue
        stats = report(home)
        if stats["measured"] or stats["unknown"].get("missing"):
            break
    stats = report(home)
    if key == "off":
        assert "sample" not in REQUESTS and not stats["attempts"]
    elif key == "filtered":
        assert stats["total"] == 105 and stats["shown"] == 0 and stats["complete"]
    else:
        assert stats["total"] is None and stats["unknown"] == {"missing": 1}
    print(f"PASS: {key}, verified token coverage")


def check_usage(home, key):
    """验证模拟主回复被排除，采样的缓存、输出和接受动作各统计一次。"""
    path = Path(home, "suggest-usage.jsonl")
    records = [json.loads(line) for line in path.read_text().splitlines()]
    stats = report(home)
    assert stats["total"] == 105 and stats["uncached"] == 20 and stats["complete"]
    assert stats["accepted"] == int(key != "Esc")
    assert stats["suggest_share"] == 105 / 312 and stats["overhead"] == 105 / 207
    assert stats["uncached_input_share"] == 20 / 92
    assert stats["main_total"] == 207
    assert path.stat().st_mode & 0o777 == 0o600
    assert DRAFT not in path.read_text() and home not in path.read_text()
    assert [r["event"] for r in records] == [
        "start",
        "result",
        "shown",
        "dismiss" if key == "Esc" else "accept",
    ]
    assert len({r["id"] for r in records}) == 1
    assert [records[1][k] for k in ("input", "cached", "output")] == [100, 80, 5]


def exercise(fd, key, home):
    """发送测试任务，等待预测并确认接受、编辑均不会自动提交。"""
    if key not in KEYS:
        return check_special(fd, home, key)
    wait_for(fd, DRAFT)
    before = REQUESTS.copy()
    assert before.count("sample") == 1, before
    os.write(fd, KEYS[key])
    time.sleep(0.4)
    os.write(fd, b"please" if key == "Esc" else b" please")
    # 终端可能分多帧绘制单词，直接用模拟服务收到的完整请求验证编辑结果。
    time.sleep(0.9)
    assert REQUESTS == before, REQUESTS
    check_usage(home, key)
    os.write(fd, b"\r")
    assert SUBMITTED.wait(6), "The accepted draft was not submitted intact"
    print(f"PASS: {key}, no auto-send, expected edited text received after Enter")


def run(home, port, key):
    """启动伪终端并在测试结束时关闭子进程与文件描述符。"""
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 40, 120, 0, 0))
    proc = subprocess.Popen(
        [os.environ.get("SUGGEST_TEST_BIN", ROOT / "bin/codex-suggest"), "--no-alt-screen", "Run tests"],
        stdin=slave,
        stdout=slave,
        stderr=slave,
        cwd=home,
        env=dict(setup(home, port), CODEX_SUGGEST="0" if key == "off" else "1"),
        start_new_session=True,
    )
    try:
        exercise(master, key, home)
    except Exception:
        for log in Path(home, "log").glob("*.log"):
            print(log.read_text()[-1200:])
        raise
    finally:
        proc.kill()
        os.close(slave)
        os.close(master)
        proc.wait(timeout=15)


if __name__ == "__main__":
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        for key in [*KEYS, "filtered", "missing", "off"]:
            SCENARIO = key
            EXPECTED = b'"please"' if key == "Esc" else b"CHECK_REPORT please"
            REQUESTS.clear()
            SUBMITTED.clear()
            with tempfile.TemporaryDirectory() as tmp:
                run(str(Path(tmp).resolve()), server.server_port, key)
