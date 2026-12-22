"""本地与 Actions 共用的检查入口，在仓库根目录执行。"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import quality
from checks import TOOLS, check, git_files, selected
from pr_naming import errors


def run(*args, cwd=None):
    """运行单条检查，保留子进程输出和失败状态。"""
    print("+", *args, flush=True)
    subprocess.run(args, cwd=cwd, check=True)


def python(path):
    """用启动器的解释器运行指定测试，避免写入字节码。"""
    run(sys.executable, "-B", path)


def matches(output, version):
    """判断命令输出是否包含锁定的完整数字版本。"""
    return re.search(r"(?<![\d.])" + re.escape(version) + r"(?![\d.])", output) is not None


def requirements():
    """汇总缺失或不匹配的检查工具，给出一次性安装提示。"""
    os.environ["PATH"] = str(quality.BIN) + os.pathsep + os.environ["PATH"]
    os.environ["RUSTUP_TOOLCHAIN"] = quality.RUST
    missing = []
    for tool, version in {
        **quality.VERSIONS,
        "rustc": quality.RUST,
        "rustfmt": None,
        "cargo-clippy": None,
    }.items():
        flag = "version" if tool == "gitleaks" else "--version"
        if shutil.which(tool):
            result = subprocess.run([tool, flag], capture_output=True, text=True)
            if result.returncode == 0 and (not version or matches(result.stdout, version)):
                continue
        missing.append(f"{tool} {version or quality.RUST}")
    if missing:
        raise SystemExit("需要 / Required: " + ", ".join(missing) + "\nRun ./scripts/check --setup")
    if (
        not shutil.which("node")
        or int(subprocess.check_output(["node", "-p", "process.versions.node.split('.')[0]"])) < 22
    ):
        raise SystemExit("需要 Node.js 22+ / Install Node.js 22+ with npm")


def baseline(explicit):
    """优先使用 CI 指定的基线，否则取当前分支与远程主分支的共同祖先。"""
    if explicit:
        return subprocess.check_output(
            ["git", "rev-parse", "--verify", "--end-of-options", explicit + "^{commit}"], text=True
        ).strip()
    result = subprocess.run(["git", "merge-base", "origin/main", "HEAD"], capture_output=True, text=True)
    if result.returncode:
        print("未找到 origin/main 基线，执行全量检查 / No base, running all suites")
        return None
    return result.stdout.strip()


def changes(base):
    """收集基线到工作区的所有路径，保留重命名前后的路径。"""
    diff = git_files("diff", "--no-renames", "--name-only", "-z", base or "HEAD", "--")
    return diff + git_files("ls-files", "-z", "--others", "--exclude-standard")


def copy_files(paths, destination):
    """仅复制仓库中的普通文件，忽略删除项、符号链接及未纳入检查的目录。"""
    for name in paths:
        source = Path(name)
        if source.is_symlink() or not source.is_file():
            continue
        target = destination / source
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)


def secrets():
    """检查提交历史，并在临时目录中扫描本地尚未提交的文件。"""
    run("gitleaks", "git", "--redact", "--no-banner", ".")
    dirty = changes("HEAD")
    if dirty:
        run("gitleaks", "git", "--staged", "--redact", "--no-banner", ".")
        with tempfile.TemporaryDirectory() as tmp:
            copy_files(dirty, Path(tmp))
            run("gitleaks", "dir", "--redact", "--no-banner", tmp)


def codex():
    """执行 Bash 语法、统计和 Rust 过滤器测试，产物随临时目录清理。"""
    for path in [Path("codex-suggest/build.sh"), *sorted(Path("codex-suggest/bin").glob("*"))]:
        run("bash", "-n", path)
    for name in ("adapter", "hosts", "stats", "shares", "upgrade"):
        python(f"codex-suggest/tests/test_{name}.py")
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp) / "filter-tests"
        run("rustc", "--test", "codex-suggest/tests/suggestion.rs", "-o", binary)
        run(binary)


def demo():
    """在临时副本按锁文件安装依赖、测试并渲染两个示例，保留原 node_modules。"""
    python("tests/test_updates.py")
    paths = git_files("ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "terminal-demo/")
    with tempfile.TemporaryDirectory() as tmp:
        copy_files(paths, Path(tmp))
        folder = Path(tmp) / "terminal-demo"
        run("npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund", cwd=folder)
        run("npm", "test", cwd=folder)
        for name in ("demo", "preview"):
            run("./bin/terminal-demo", "render", f"examples/{name}.yaml", "-o", f"../{name}.gif", cwd=folder)


def scope():
    """用锁定版本构建本地前端，执行 Rust 单测和临时主目录集成测试。"""
    folder = Path("agent-scope")
    with tempfile.TemporaryDirectory() as tmp:
        temp = Path(tmp)
        for name in ("package.json", "package-lock.json", "app.ts"):
            shutil.copyfile(folder / "ui" / name, temp / name)
        run("npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund", cwd=temp)
        run("npm", "run", "build", cwd=temp)
        shutil.copyfile(temp / "app.js", folder / "ui/app.js")
    run("cargo", "clippy", "--locked", "--all-targets", "--", "-D", "warnings", cwd=folder)
    run("cargo", "test", "--locked", "--release", cwd=folder)
    run("cargo", "build", "--locked", "--release", cwd=folder)
    python("agent-scope/tests/test_scope.py")
    python("agent-scope/tests/test_routes.py")
    if os.environ.get("GITHUB_ACTIONS") == "true":
        python("agent-scope/tests/test_live.py")


def suites(targets):
    """根据工具名称集合执行对应隔离测试。"""
    if "agent-scope" in targets:
        scope()
    if "git-identity" in targets:
        python("git-identity/tests/test_identity.py")
    if "codex-suggest" in targets:
        codex()
    if "terminal-demo" in targets:
        demo()


def naming(title):
    """本地检查当前分支和可选标题，GitHub 的独立命名任务读取真实事件。"""
    if os.environ.get("GITHUB_ACTIONS") == "true":
        return
    branch = subprocess.check_output(["git", "branch", "--show-current"], text=True).strip()
    if not branch or branch == "main":
        if title is not None:
            raise SystemExit("--title 需要在开发分支上运行 / Switch to a topic branch")
        return
    issues = errors(branch, title)
    if issues:
        raise SystemExit("\n".join(issues))
    if title is None:
        print("未检查 PR 标题 / Pass --title to check a PR title")


def verify(args):
    """运行公共检查和所选测试，明确指定全量或没有可靠基线时执行全部。"""
    requirements()
    if args.fix:
        return check(True)
    naming(args.title)
    base = baseline(args.base)
    targets = set(TOOLS) if args.all or not base else selected(changes(base))
    print("Tools:", ", ".join(sorted(targets)) or "docs only", flush=True)
    secrets()
    run("git", "diff", "--check", base or "HEAD", "--")
    check(False)
    for name in ("checks", "pr_naming", "maintainers", "runner", "docs"):
        python(f"tests/test_{name}.py")
    suites(targets)


def main():
    """解析模式，安装和排版只在显式请求时执行。"""
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--all", action="store_true", help="运行全部工具测试")
    mode.add_argument("--fix", action="store_true", help="排版并运行静态检查")
    mode.add_argument("--setup", action="store_true", help="安装固定版本的质量工具")
    mode.add_argument("--demo", action="store_true", help="仅运行 Terminal Demo 测试矩阵中的单个环境")
    parser.add_argument("--base", help="Git 比较基线")
    parser.add_argument("--title", help="在本地校验 PR 标题")
    args = parser.parse_args()
    if args.setup:
        return quality.setup()
    if args.demo:
        return demo()
    verify(args)


if __name__ == "__main__":
    try:
        main()
    except FileNotFoundError as exc:
        raise SystemExit(f"找不到 / Missing: {exc.filename}") from None
    except subprocess.CalledProcessError as exc:
        raise SystemExit(f"检查失败 / Failed: {exc.cmd[0]} (exit {exc.returncode})") from None
