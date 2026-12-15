"""检查分支和 PR 标题，不限制开发过程中的临时提交。"""

import argparse
import json
import os
import re
from pathlib import Path

TYPES = "feat|fix|docs|refactor|perf|test|build|ci|chore|style|revert"
SLUG = r"[a-z0-9]+(?:-[a-z0-9]+)*"
BRANCH = re.compile(rf"(?:{TYPES})/{SLUG}")
TITLE = re.compile(rf"(?:{TYPES})(?:\({SLUG}\))?!?: \S[^\r\n]*")


def errors(branch, title, author="", same_repo=False):
    """根据分支、标题和 PR 来源返回违规说明，仅允许本仓机器人使用专用分支。"""
    automated = same_repo and (
        (author == "github-actions[bot]" and branch == "release-please--branches--main")
        or (author == "dependabot[bot]" and branch.startswith("dependabot/npm_and_yarn/terminal-demo/"))
    )
    issues = []
    if not automated and not BRANCH.fullmatch(branch):
        issues.append("分支名应为 type/short-name，例如 feat/windows-desktop-suggest")
    if title is not None and not TITLE.fullmatch(title):
        issues.append("PR 标题应为 type(scope): description，例如 fix(git-identity): 保留已有邮箱")
    return issues


def from_event(path):
    """读取 Actions 事件文件并校验 PR 元数据，不将外部输入拼入命令。"""
    pr = json.loads(Path(path).read_text(encoding="utf-8"))["pull_request"]
    same_repo = (pr["head"]["repo"] or {}).get("id") == pr["base"]["repo"]["id"]
    return errors(pr["head"]["ref"], pr["title"], pr["user"]["login"], same_repo)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("branch", nargs="?")
    parser.add_argument("title", nargs="?")
    args = parser.parse_args()
    if args.branch and args.title:
        issues = errors(args.branch, args.title)
    elif args.branch is None and "GITHUB_EVENT_PATH" in os.environ:
        issues = from_event(os.environ["GITHUB_EVENT_PATH"])
    else:
        parser.error("provide both branch and title")
    if issues:
        raise SystemExit("\n".join(issues) + "\nTypes: " + TYPES)
