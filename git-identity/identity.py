#!/usr/bin/env python3
"""按远程地址选择 Git 身份。默认预览，显式申请才写入用户目录。"""
import argparse
import os
import re
import subprocess
import tempfile
from pathlib import Path

HOME = Path.home()
GLOBAL = HOME / ".gitconfig"
STATE = HOME / ".git-identity"
GITHUB = "github.com"


def git(*args):
    """执行 Git 参数并返回文本，失败时停止操作。"""
    return subprocess.check_output(["git", *args], text=True, stderr=subprocess.PIPE).strip()


def check_layout():
    """检查 Git 版本与配置位置，拒绝自动覆盖其他来源或符号链接。"""
    version = re.search(r"(\d+)\.(\d+)", git("--version"))
    if not version or tuple(map(int, version.groups())) < (2, 36):
        raise ValueError("需要 Git 2.36 或更高版本")
    xdg = Path(os.environ.get("XDG_CONFIG_HOME") or HOME / ".config") / "git/config"
    if GLOBAL.is_symlink() or STATE.is_symlink() or xdg.exists() or "GIT_CONFIG_GLOBAL" in os.environ:
        raise ValueError("检测到其他配置路径或软链接，请使用 README 手动方案")
    if STATE.exists():
        raise ValueError("已有 ~/.git-identity，请检查现有配置或先执行 --undo")
    if GLOBAL.exists():
        keys = git("config", "--file", GLOBAL, "--name-only", "--list").lower().splitlines()
        if any(k.startswith(("include.", "includeif.", "author.", "committer.")) for k in keys):
            raise ValueError("已有外部配置或身份覆盖，请按 README 手动合并")


def ask(label):
    """读取一个字段，拒绝空值和不可见控制字符。"""
    value = input(label + " > ").strip()
    if not value or not value.isprintable():
        raise ValueError("字段不能为空或包含控制字符")
    return value


def read_identity(label):
    """读取一组提交姓名和邮箱，返回经基础检查的二元组。"""
    name, mail = ask(label + "提交名"), ask(label + "邮箱")
    if any(c in name for c in "<>") or not re.fullmatch(r"[^@\s<>]+@[^@\s<>]+", mail):
        raise ValueError("请检查提交名和邮箱格式")
    return name, mail


def read_profiles():
    """读取工作域名和两组身份，返回按域名分组的配置。"""
    host = ask("工作 Git 域名（不含协议、端口、路径）").lower()
    if host == GITHUB or not all(re.fullmatch(r"[a-z0-9][a-z0-9-]*", part) for part in host.split(".")):
        raise ValueError("请使用独立的工作域名，不能与 github.com 相同")
    work, personal = read_identity("工作"), read_identity("GitHub 个人")
    if work[1].lower() == personal[1].lower():
        raise ValueError("两组邮箱相同，请检查")
    return {host: work, GITHUB: personal}


def add_profile(folder, host, profile):
    """在临时目录写入独立身份文件，并向候选全局配置追加 URL 规则。"""
    file = "personal" if host == GITHUB else "work"
    for field, value in zip(("name", "email"), profile):
        git("config", "--file", folder / file, "user." + field, value)
    patterns = (f"https://{host}/**", f"*@{host}:*/**",
                f"ssh://*@{host}/**", f"ssh://*@{host}:*/**")
    with (folder / "after").open("a") as config:
        for pattern in patterns:
            config.write(f'\n[includeIf "hasconfig:remote.*.url:{pattern}"]\n')
            config.write(f'    path = ~/.git-identity/{file}\n')


def original():
    """返回当前全局配置的原始字节，缺失时返回空值标记。"""
    return GLOBAL.read_bytes() if GLOBAL.exists() else None


def prepare(folder, profiles, before):
    """只在临时目录生成候选配置，保留无关设置与原文件快照。"""
    candidate = folder / "after"
    if before is not None:
        (folder / "before").write_bytes(before)
    candidate.write_bytes(before or b"")
    keys = git("config", "--file", candidate, "--name-only", "--list").lower().splitlines()
    for key in ("user.name", "user.email"):
        if key in keys:
            git("config", "--file", candidate, "--unset-all", key)
    git("config", "--file", candidate, "--replace-all", "user.useConfigOnly", "true")
    for host, profile in profiles.items():
        add_profile(folder, host, profile)
    git("config", "--file", candidate, "--list")


def install(profiles):
    """保存身份与快照并原子替换全局配置，避免覆盖并发变更。"""
    before = original()
    with tempfile.TemporaryDirectory(dir=HOME) as tmp:
        folder = Path(tmp)
        prepare(folder, profiles, before)
        pending = folder / "pending"
        pending.write_bytes((folder / "after").read_bytes())
        if original() != before or STATE.exists():
            raise ValueError("配置已改变，取消安装")
        folder.rename(STATE)
        (STATE / "pending").replace(GLOBAL)
    print("已启用。快照位于 ~/.git-identity，撤销请使用 --undo。")


def undo():
    """仅当安装后全局配置未变化时恢复原文，保留快照供核查。"""
    if STATE.is_symlink() or GLOBAL.is_symlink() or not (STATE / "after").is_file():
        raise ValueError("没有可安全恢复的快照")
    if original() != (STATE / "after").read_bytes():
        raise ValueError("全局配置已有新改动，请手动合并 ~/.git-identity/before 与当前配置")
    backup = STATE / "before"
    if backup.exists():
        pending = STATE / "restore"
        pending.write_bytes(backup.read_bytes())
        pending.replace(GLOBAL)
    else:
        GLOBAL.unlink()
    archived = Path(tempfile.mkdtemp(prefix=".git-identity-backup-", dir=HOME))
    STATE.rename(archived / "snapshot")
    print("已撤销。旧快照保留在 ~/" + archived.name)


def main():
    """解析互斥选项，默认只预览计划，不显示个人资料。"""
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="备份并安装身份规则")
    mode.add_argument("--undo", action="store_true", help="恢复安装前的配置")
    args = parser.parse_args()
    if args.undo:
        return undo()
    check_layout()
    profiles = read_profiles()
    if args.apply:
        return install(profiles)
    print("预览：移除全局默认姓名和邮箱，按工作域名和 github.com 选择身份。")
    print("启用 user.useConfigOnly；未写入文件。加 --apply 确认安装。")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except subprocess.CalledProcessError as exc:
        raise SystemExit(f"Git 执行失败（退出码 {exc.returncode}），请在本地检查配置格式与写入权限") from None
    except (ValueError, OSError, EOFError) as exc:
        raise SystemExit(f"操作停止：{exc}") from None
