"""从仓库根目录执行格式检查，或向 Actions 输出需要运行的工具。"""

import argparse
import subprocess
from pathlib import Path

TOOLS = ("git-identity", "codex-suggest", "terminal-demo", "agent-scope")


def selected(paths):
    """按改动路径选择工具，公共代码或缺少基线时返回全部工具。"""
    if not paths:
        return set(TOOLS)
    tools = set()
    for path in paths:
        if path.endswith(".md") or path.startswith("assets/"):
            continue
        root = path.partition("/")[0]
        if root not in TOOLS:
            return set(TOOLS)
        tools.add(root)
    return tools


def language(path, first):
    """按文件名和首行识别脚本语言，兼容无后缀入口。"""
    if path.endswith(".sh") or first.startswith((b"#!/bin/bash", b"#!/usr/bin/env bash")):
        return "bash"
    if first.startswith(b"#!/usr/bin/env node"):
        return "js"
    return Path(path).suffix[1:]


def git_files(*args):
    """读取 Git 的零字节分隔路径，保留空格与换行，命令失败时终止检查。"""
    raw = subprocess.check_output(["git", *args])
    return raw.decode().rstrip("\0").split("\0") if raw else []


def plan(base):
    """比较合并结果与目标分支，输出每个工具是否应执行测试。"""
    paths = git_files("diff", "--no-renames", "--name-only", "-z", base, "HEAD", "--") if base else []
    targets = selected(paths)
    for tool in TOOLS:
        print(f"{tool.replace('-', '_')}={str(tool in targets).lower()}")


def files():
    """按语言分组跟踪文件和新增文件，不读取符号链接指向的外部文件。"""
    groups = {key: [] for key in ("py", "bash", "rs", "js")}
    for name in git_files("ls-files", "-z", "--cached", "--others", "--exclude-standard"):
        path = Path(name)
        if path.is_symlink() or not path.is_file():
            continue
        with path.open("rb") as stream:
            kind = language(name, stream.readline(128))
        if kind in groups:
            groups[kind].append("./" + name)
    return groups


def check(fix):
    """运行格式和静态检查，只有显式要求修复时才写入文件。"""
    group = files()
    commands = [
        ["ruff", "format", *([] if fix else ["--check"]), *group["py"]],
        ["ruff", "check", *group["py"]],
        [
            "rustfmt",
            "--config",
            "skip_children=true",
            "--edition",
            "2024",
            *([] if fix else ["--check"]),
            *group["rs"],
        ],
        ["shfmt", "-i", "4", "-ci", "-w" if fix else "-d", *group["bash"]],
        ["shellcheck", *group["bash"]],
    ]
    for command in commands:
        subprocess.run(command, check=True)
    for name in group["js"]:
        subprocess.run(["node", "--check", name], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--plan", metavar="BASE")
    modes.add_argument("--fix", action="store_true")
    args = parser.parse_args()
    if args.plan is None:
        check(args.fix)
    else:
        plan(args.plan)
