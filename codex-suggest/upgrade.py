"""Apple Silicon 独立启动器。仅信任固定仓库发布的清单，不运行下载的安装脚本。"""

import fcntl
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent / ".build"
RELEASES = "https://github.com/greebear/toolbox/releases/download"
CHANNEL = RELEASES + "/suggest-channel/arm64-macos.json"
FILES = ("codex", "codex-code-mode-host", "codex-exec-server")
ERRORS = (OSError, ValueError, subprocess.SubprocessError, EOFError)


def number(value):
    """验证稳定版号，返回用于排序的整数元组。"""
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,6}(\.[0-9]{1,6}){2}", value):
        raise ValueError("无效的 Suggest 版本")
    return tuple(map(int, value.split(".")))


def digest(path):
    """分块读取指定文件，返回十六进制 SHA-256。"""
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def fetch(url, target, timeout):
    """限时下载 HTTPS 文件到临时路径，拒绝降级重定向。"""
    subprocess.run(
        ["curl", "-q", "-fsL", "--proto", "=https", "--max-time", str(timeout), "-o", target, url],
        check=True,
    )


def version(path):
    """读取指定程序版本并检查输出格式。"""
    output = subprocess.check_output([path, "--version"], timeout=12, text=True).strip()
    value = output.removeprefix("codex-cli ")
    number(value)
    return value


def state():
    """读取当前选择，首次启动沿用原有本地构建。"""
    path = BASE / "updates/state.json"
    data = json.loads(path.read_text()) if path.exists() else {}
    if not isinstance(data, dict):
        raise ValueError("更新状态损坏")
    for key in ("current", "previous", "skip"):
        if data.get(key) is not None:
            number(data[key])
    return data


def save(data):
    """在同一文件系统原子替换选择记录，调用方持锁。"""
    path = BASE / "updates/state.json"
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as stream:
        json.dump(data, stream)
    os.replace(stream.name, path)


def program(selected):
    """解析已校验的发布版号，空值指向原有本地程序。"""
    return BASE / "updates" / selected / "codex" if selected else BASE / "bin/codex"


def binary():
    """返回当前启动程序，状态损坏时保留本地入口。"""
    try:
        path = program(state().get("current"))
        if os.access(path, os.X_OK):
            return path
    except (OSError, ValueError):
        pass
    return program(None)


def latest(folder, manual):
    """读取固定渠道清单，交互启动最多等待三秒。"""
    path = folder / "manifest.json"
    fetch(CHANNEL, path, 20 if manual else 3)
    data = json.loads(path.read_text())
    if not isinstance(data, dict) or not isinstance(data.get("files"), dict):
        raise ValueError("发布清单无效")
    number(data.get("version"))
    if set(data["files"]) != set(FILES) or not all(
        isinstance(h, str) and re.fullmatch("[a-f0-9]{64}", h) for h in data["files"].values()
    ):
        raise ValueError("发布文件或摘要无效")
    path.unlink()
    return data


def install(folder, release):
    """校验全套候选文件和版本，成功后保留独立目录。"""
    target = release["version"]
    dest = folder.parent / target
    for name in FILES:
        path = folder / name
        print(f"下载 Suggest {target} · {name}", flush=True)
        fetch(f"{RELEASES}/suggest-v{target}/{name}", path, 600)
        if digest(path) != release["files"][name]:
            raise ValueError(f"{name} 校验失败")
        path.chmod(0o755)
    if version(folder / "codex") != target:
        raise ValueError("程序版本与清单不一致")
    if dest.exists():
        if any(digest(dest / name) != release["files"][name] for name in FILES):
            raise ValueError("已有同版本文件与清单不一致")
    else:
        folder.rename(dest)


def rollback(data):
    """恢复上一次选择，暂时跳过被撤回的发布版。"""
    if "previous" not in data:
        raise ValueError("没有可回滚版本")
    previous = data.pop("previous")
    path = program(previous)
    if not all(os.access(path.parent / name, os.X_OK) for name in FILES):
        raise ValueError("上一版本文件不完整")
    restored = version(path)
    data.update(skip=data.get("current"), current=previous)
    save(data)
    print(f"已回滚到 Suggest {restored}")


def confirm(data, old, target):
    """提示用户决定是否升级，跳过只对当前目标生效。"""
    if data.get("skip") == target:
        return False
    print(f"Codex Suggest {old} → {target}\n1. 立即更新（默认）  2. 暂不更新  3. 跳过此版本")
    choice = input("按 Enter 确认，或输入选项编号 ").strip()
    if choice == "3":
        save(dict(data, skip=target))
    return choice in ("", "1")


def update(data, folder, manual):
    """仅安装比当前程序更新的稳定版，手动更新可覆盖跳过选择。"""
    release = latest(folder, manual)
    target = release["version"]
    old = version(binary()) if binary().exists() else "0.0.0"
    if number(target) <= number(old):
        if manual:
            print(f"没有更新的 Suggest 发布包（当前 {old}）")
        return
    if not manual and not confirm(data, old, target):
        return
    install(folder, release)
    selected = dict(current=target)
    if binary().exists():
        selected["previous"] = data.get("current")
    save(selected)
    print(f"已安装 Suggest {target}")


def manage(action):
    """串行化更新与回滚，并在退出时清理下载暂存区。"""
    root = BASE / "updates"
    root.mkdir(parents=True, exist_ok=True)
    with (root / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        data = state()
        if action == "rollback":
            return rollback(data)
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            update(data, Path(tmp), action == "update")


def startup():
    """限频检查发布清单，更新失败或离线时继续使用原程序。"""
    stamp = BASE / "updates/checked"
    if stamp.exists():
        interval = 15 * 60 if stamp.stat().st_size else 2 * 60 * 60
        if 0 <= time.time() - stamp.stat().st_mtime < interval:
            return
    stamp.parent.mkdir(parents=True, exist_ok=True)
    # 旧版空文件代表正常检查。先标记短暂退避，避免离线或中断后等待两小时。
    stamp.write_bytes(b"retry")
    try:
        manage("start")
        stamp.write_bytes(b"")
    except subprocess.CalledProcessError as exc:
        if CHANNEL not in exc.cmd:
            raise


def should_check(command):
    """只在普通交互启动、恢复或分叉时检查，脚本与版本查询不联网。"""
    return (
        (not command or command[0] in ("resume", "fork"))
        and sys.stdin.isatty()
        and sys.stdout.isatty()
        and os.getenv("CODEX_SUGGEST_UPDATE") != "0"
    )


def main(args):
    """解析快捷命令前缀，维护操作不转发参数，正常启动保留原参数。"""
    command = args[1:] if args[:1] == ["--dangerously-bypass-approvals-and-sandbox"] else args
    manual = command in (["update"], ["rollback"])
    try:
        if manual:
            manage(command[0])
            return 0
        if should_check(command):
            startup()
    except ERRORS as exc:
        print(f"Suggest 更新未完成，保留当前版本。{exc}", file=sys.stderr)
        if manual:
            return 1
    path = str(binary())
    if not os.access(path, os.X_OK):
        print("未安装 Suggest，请运行 codex-suggest update 或 ./build.sh", file=sys.stderr)
        return 1
    os.execv(path, [path, "--no-daemon", *args])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
