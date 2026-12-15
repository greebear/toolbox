"""同一运行器对比基线与升级后的 GIF，检查画面、时序和资源开销。"""

import shutil
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path


def check(base, head):
    """对帧签名、耗时秒数、常驻内存 MiB 应用回归门槛。"""
    if base[0] != head[0]:
        raise ValueError("Frame pixels, dimensions or timing changed")
    if head[1] > base[1] * 1.5 + 0.5:
        raise ValueError("Render time regression")
    if head[2] > base[2] * 1.3 + 25:
        raise ValueError("Peak RSS regression")


def measure(folder, source, target):
    """用系统 time 运行一次离线渲染，返回秒数和峰值常驻内存。"""
    timer = ["/usr/bin/time", "-l"] if sys.platform == "darwin" else ["/usr/bin/time", "-f", "%e %M"]
    cmd = timer + ["node", "bin/terminal-demo", "render", source, "-o", str(target)]
    result = subprocess.run(cmd, cwd=folder, capture_output=True, text=True, timeout=30)
    if result.returncode:
        raise RuntimeError(result.stderr)
    if sys.platform == "darwin":
        rows = result.stderr.splitlines()
        return float(rows[0].split()[0]), int(rows[1].split()[0]) / 1048576
    seconds, kib = result.stderr.splitlines()[-1].split()
    return float(seconds), int(kib) / 1024


def sample(folder, source, temp):
    """取三次渲染耗时及内存中位数，返回还原后的逐帧像素签名和时长。"""
    outputs = [temp / f"{i}.gif" for i in range(3)]
    times, sizes = zip(*(measure(folder, source, dest) for dest in outputs))
    cmd = [
        shutil.which("magick") or "convert",
        str(outputs[0]),
        "-coalesce",
        "-format",
        "%w %h %T %#\\n",
        "info:",
    ]
    signature = subprocess.check_output(cmd, timeout=30)
    print(folder, source, "seconds", times, "MiB", sizes)
    return signature, statistics.median(times), statistics.median(sizes)


def main():
    """在独立临时目录中分别运行两份工具，失败时阻止升级。"""
    for source in ("examples/demo.yaml", "examples/preview.yaml"):
        with tempfile.TemporaryDirectory() as left, tempfile.TemporaryDirectory() as right:
            check(sample(sys.argv[1], source, Path(left)), sample(sys.argv[2], source, Path(right)))


if __name__ == "__main__":
    main()
