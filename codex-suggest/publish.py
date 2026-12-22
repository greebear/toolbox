"""在 CI 的独立检出目录准备上游锁定值与发布清单。"""

import json
import re
import subprocess
import sys
import tarfile
from pathlib import Path

from upgrade import FILES, digest, fetch, number


def asset_hash(assets, name):
    """从官方发布元数据提取唯一的 Apple Silicon 组件摘要。"""
    matches = [a.get("digest") for a in assets if a["name"] == name + "-aarch64-apple-darwin.tar.gz"]
    if len(matches) != 1 or not re.fullmatch("sha256:[a-f0-9]{64}", matches[0] or ""):
        raise ValueError(f"{name} 缺少可信校验值")
    return matches[0].split(":")[1]


def revision(path, version):
    """读取源码归档内的 Cargo 配置，只接受已知 V8 仓库及完整提交。"""
    with tarfile.open(path) as archive:
        cargo = archive.extractfile(f"codex-rust-v{version}/codex-rs/Cargo.toml").read().decode()
    pattern = (
        r'^v8 = \{ git = "https://github\.com/openai-oss-forks/rusty_v8\.git", rev = "([a-f0-9]{40})" \}$'
    )
    (rev,) = re.findall(pattern, cargo, re.M)
    return rev


def prepare(version):
    """下载稳定版源码，生成构建专用锁定文件，覆盖当前检出目录的固定值。"""
    number(version)
    tag = "rust-v" + version
    raw = subprocess.check_output(["gh", "api", "repos/openai/codex/releases/tags/" + tag])
    release = json.loads(raw)
    if release["draft"] or release["prerelease"] or release["tag_name"] != tag:
        raise ValueError("仅允许官方稳定版")
    path = Path(".build", version, "source.tar.gz")
    path.parent.mkdir(parents=True, exist_ok=True)
    fetch("https://codeload.github.com/openai/codex/tar.gz/refs/tags/" + tag, path, 300)
    pins = dict(version=version, archive=digest(path), rev=revision(path, version))
    pins["mode_sha"] = asset_hash(release["assets"], "codex-code-mode-host")
    pins["exec_sha"] = asset_hash(release["assets"], "codex-exec-server")
    Path("upstream.conf").write_text("".join(f"{key}={value}\n" for key, value in pins.items()))


def manifest(folder, version):
    """生成指定发布目录的完整校验清单。"""
    number(version)
    return dict(version=version, files={name: digest(folder / name) for name in FILES})


if __name__ == "__main__":
    action, target = sys.argv[1:]
    if action == "prepare":
        prepare(target)
    elif action == "manifest":
        Path("arm64-macos.json").write_text(json.dumps(manifest(Path(".build/bin"), target)))
    else:
        raise ValueError(action)
