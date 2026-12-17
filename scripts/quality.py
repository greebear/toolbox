"""显式安装仓库内的质量工具，供开发者和 CI 复用。"""

import hashlib
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

BIN = Path(".build/quality/bin").resolve()
VERSIONS = {"ruff": "0.9.5", "shellcheck": "0.10.0", "shfmt": "3.10.0", "gitleaks": "8.28.0"}
RUST = "1.99.1"
# 按平台固定官方发行文件的 SHA-256，顺序为 shfmt、Gitleaks。
HASHES = {
    "darwin_arm64": (
        "86030533a823c0a7cd92dee0f74094e5b901c3277b43def6337d5e19e56fe553",
        "d942f3ad147250c9edbaab3fed9e482f98d3b59ba10ae97b8d75647e3ade492c",
    ),
    "darwin_amd64": (
        "ef8d970b3f695a7e8e7d40730eedd2d935ab9599f78a365f319c515bc59d4c83",
        "edf5a507008b0d2ef4959575772772770586409c1f6f74dabf19cbe7ec341ced",
    ),
    "linux_arm64": (
        "9d23013d56640e228732fd2a04a9ede0ab46bc2d764bf22a4a35fb1b14d707a8",
        "eff65261156100e5d94a6b3dec313d532fddfe19ae1590bf7a2b4f2699128356",
    ),
    "linux_amd64": (
        "1f57a384d59542f8fac5f503da1f3ea44242f46dff969569e80b524d64b71dbc",
        "a65b5253807a68ac0cafa4414031fd740aeb55f54fb7e55f386acb52e6a840eb",
    ),
}


def download(url, digest, name):
    """下载并校验指定工具，校验成功后才替换仓库内的可执行文件。"""
    with tempfile.TemporaryDirectory(dir=BIN.parent) as folder:
        target = Path(folder) / name
        archive = Path(folder) / "download" if url.endswith(".gz") else target
        subprocess.run(["curl", "-fsSL", "--retry", "3", url, "-o", archive], check=True)
        if hashlib.sha256(archive.read_bytes()).hexdigest() != digest:
            raise SystemExit(f"{name}: SHA-256 mismatch")
        if archive != target:
            subprocess.run(["tar", "-xzf", archive, "-C", folder, name], check=True)
        target.chmod(0o755)
        target.replace(BIN / name)


def setup():
    """在 .build 创建虚拟环境并下载固定版本，缺少 Rust 时通过 rustup 补装。"""
    arch = {"x86_64": "amd64", "aarch64": "arm64"}.get(platform.machine(), platform.machine())
    key = f"{platform.system().lower()}_{arch}"
    if key not in HASHES:
        raise SystemExit(f"Unsupported platform: {key}")
    subprocess.run([sys.executable, "-m", "venv", BIN.parent], check=True)
    deps = [f"ruff=={VERSIONS['ruff']}", f"shellcheck-py=={VERSIONS['shellcheck']}.1"]
    subprocess.run([BIN / "python", "-m", "pip", "install", "--only-binary=:all:", *deps], check=True)
    fmt, leak = VERSIONS["shfmt"], VERSIONS["gitleaks"]
    gh = "https://github.com/"
    download(f"{gh}mvdan/sh/releases/download/v{fmt}/shfmt_v{fmt}_{key}", HASHES[key][0], "shfmt")
    asset = f"gitleaks_{leak}_{key.replace('amd64', 'x64')}.tar.gz"
    download(f"{gh}gitleaks/gitleaks/releases/download/v{leak}/{asset}", HASHES[key][1], "gitleaks")
    if any(
        subprocess.run(["rustup", "run", RUST, tool, "--version"], stderr=subprocess.DEVNULL).returncode
        for tool in ("rustfmt", "cargo-clippy")
    ):
        subprocess.run(
            ["rustup", "toolchain", "install", RUST, "--profile", "minimal", "--component", "rustfmt,clippy"],
            check=True,
        )
