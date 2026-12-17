"""用官方标签的 TUI 源文件验证适配和 Rust 语法，不执行下载的源码。"""

import argparse
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import adapter

VERSIONS = "0.174.0 0.175.0 0.176.1 0.177.0 0.177.1 0.177.3 0.177.4 0.178.0".split()


def download(version, name):
    """读取官方指定版本的单个 TUI 源文件，失败时保留下载错误。"""
    url = f"https://raw.githubusercontent.com/openai/codex/rust-v{version}/codex-rs/tui/src/{name}"
    return subprocess.check_output(["curl", "-fsSL", "--retry", "2", "--max-time", "45", url]).decode()


def check(version):
    """在临时目录验证指定版本所有生成文件，返回适配类型。"""
    with ThreadPoolExecutor(5) as pool:
        jobs = {name: pool.submit(download, version, name) for name in adapter.FILES}
        files = {name: job.result() for name, job in jobs.items()}
    output, kind = adapter.generate(files)
    with tempfile.TemporaryDirectory() as folder:
        paths = []
        for name, content in output.items():
            path = Path(folder, name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
            paths.append(path)
        parse(paths)
    return kind


def parse(paths):
    """逐个解析生成的 Rust 文件，不改写文件或读取外部子模块。"""
    args = ["rustfmt", "+1.99.1", "--edition", "2024", "--config", "skip_children=true", "--emit", "stdout"]
    subprocess.run([*args, *paths], stdout=subprocess.DEVNULL, check=True)


def main():
    """按参数或默认矩阵运行源码回测，任一失败返回非零状态。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("versions", nargs="*", default=VERSIONS)
    failed = False
    for version in parser.parse_args().versions:
        if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", version):
            parser.error("需要 x.y.z 版本号")
        try:
            print(version, check(version), "syntax OK", flush=True)
        except (ValueError, OSError, subprocess.CalledProcessError) as exc:
            print(version, "FAILED", exc, flush=True)
            failed = True
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
