"""临时 HOME 下的 Release 基准，默认生成 500 MB 合成日志，不访问实际会话。"""

import json
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.request import ProxyHandler, build_opener

from test_scope import BIN


def fixture(home):
    """生成约一万条调用和大量非调用事件，返回日志路径。"""
    path = home / ".codex/sessions/rollout-demo.jsonl"
    path.parent.mkdir(parents=True)
    with path.open("wb") as stream:
        for i in range(10000):
            item = dict(type="CommandExecution", id=str(i), command=["order-cli"], exit_code=0)
            item["aggregated_output"] = "HTTP 401" if i % 8 == 0 else '{"success":true}'
            stream.write(json.dumps({"payload": {"type": "item_completed", "item": item}}).encode() + b"\n")
            stream.write(b'{"type":"other","padding":"' + b"x" * 50000 + b'"}\n')
    return path


def query(opener):
    """读取隔离面板工具页并核对样本，返回含 JSON 解码的毫秒数。"""
    start = time.monotonic()
    with opener.open("http://127.0.0.1:17870/api?page=tools&scope=all", timeout=5) as res:
        assert json.load(res)[0][1] == 10000
    return (time.monotonic() - start) * 1000


def measure(server, home, start):
    """等待本次服务就绪，分别记录启动至首次结果和后续 100 次的 P95。"""
    opener = build_opener(ProxyHandler({}))
    while not (home / ".agent-scope/run.sock").is_socket():
        if server.poll() is not None or time.monotonic() - start > 5:
            raise RuntimeError("测试服务未启动，请确认 17870 端口空闲")
        time.sleep(0.005)
    query(opener)
    print("startup + first result ms", (time.monotonic() - start) * 1000)
    print("warm query p95 ms", sorted(query(opener) for _ in range(100))[94])


def run(home):
    """测量回填、查询和空闲进程资源，最终关闭自己的隔离服务。"""
    env = {"HOME": str(home), "AGENT_SCOPE_PORT": "17870"}
    path = fixture(home)
    start = time.monotonic()
    subprocess.run([BIN, "import"], check=True, env=env)
    print("MB", path.stat().st_size / 1e6, "import s", time.monotonic() - start)
    start = time.monotonic()
    with subprocess.Popen([BIN, "serve"], env=env) as server:
        try:
            measure(server, home, start)
            time.sleep(5)
            subprocess.run(["ps", "-o", "rss,%cpu", "-p", str(server.pid)], check=True)
        finally:
            server.terminate()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(tmp))
