"""在受信任的 main 上验证 PR，所有外部数据均经 GitHub API 读取。"""

import json
import os
import re
import subprocess
import time
from pathlib import Path

import updates

RELEASE_BRANCH = "release-please--branches--main"
RELEASE_BOT = "github-actions[bot]"
CONTEXT = "Maintainer review"
SENSITIVE = {
    ".github",
    "scripts",
    "tests",
    "agents.md",
    "release-please-config.json",
    ".release-please-manifest.json",
    "version.txt",
    "ruff.toml",
    ".gitattributes",
    ".gitignore",
}


def roster(text):
    """读取受限 YAML 用户名列表，拒绝多余字段和重复项，允许只有 Owner 的空列表。"""
    lines = [
        line.rstrip() for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")
    ]
    if lines == ["maintainers: []"]:
        return set()
    if len(lines) < 2 or lines[0] != "maintainers:":
        raise ValueError("Expected maintainers list")
    people = set()
    for line in lines[1:]:
        match = re.fullmatch(r"  - ([a-zA-Z0-9]+(?:-[a-zA-Z0-9]+)*)", line)
        if not match or len(match[1]) > 39 or match[1].lower() in people:
            raise ValueError("Invalid or duplicate GitHub login")
        people.add(match[1].lower())
    return people


def names(files):
    """保留新增、删除及重命名前后的所有路径用于判定保护范围。"""
    return {f[key] for f in files for key in ("filename", "previous_filename") if key in f}


def decisions(reviews, sha, trusted, author):
    """从按时间排列的评审中取每人最后一次有效决定，仅承认当前提交的批准。"""
    latest = {}
    for review in reviews:
        user = (review["user"] or {}).get("login", "").lower()
        if user not in trusted or user == author or review["state"] in {"COMMENTED", "PENDING"}:
            continue
        latest[user] = (review["state"], review["commit_id"])
    veto = any(state == "CHANGES_REQUESTED" for state, _ in latest.values())
    approved = {user for user, pair in latest.items() if pair == ("APPROVED", sha)}
    return approved, veto


def allowed(pr, owner, people, paths, reviews):
    """按可信名单和路径判断授权。本人免审仅适用于本人仓库的分支。"""
    author = pr["user"]["login"].lower()
    source = pr["head"]["repo"]["owner"]["login"].lower()
    trusted = people | {owner}
    sensitive = any(p.lower().partition("/")[0] in SENSITIVE for p in paths)
    required = {owner} if sensitive else trusted
    approvals, veto = decisions(reviews, pr["head"]["sha"], trusted, author)
    own = author in required and source == author
    return not veto and (own or bool(approvals & required))


def api(path, *args):
    """访问当前仓库接口，兼容无内容的工作流调度响应。"""
    cmd = ["gh", "api", "repos/{owner}/{repo}/" + path, *args]
    return json.loads(subprocess.check_output(cmd) or b"{}")


def pages(path):
    """取回所有页，避免大 PR 或长评审记录遗漏后面的敏感变更。"""
    return [row for page in api(path, "--paginate", "--slurp") for row in page]


def merge(number, base, sha):
    """确认基线未变化后按 SHA 合并，显式调度主分支检查以继续发布流程。"""
    if api("commits/main")["sha"] != base:
        return False
    result = api(f"pulls/{number}/merge", "-X", "PUT", "-f", "sha=" + sha, "-f", "merge_method=squash")
    if not result["merged"]:
        raise SystemExit("Merge rejected")
    api("actions/workflows/checks.yml/dispatches", "-X", "POST", "-f", "ref=main")
    return True


def automated_patch(pr, repo, base):
    """自动依赖更新只接受原有的严格来源、补丁及渲染测试条件。"""
    branch, sha = pr["head"]["ref"], pr["head"]["sha"]
    if not updates.trusted(pr, repo, base, sha):
        return False
    if not re.fullmatch(r"dependabot/npm_and_yarn/terminal-demo/[A-Za-z0-9._/-]+", branch):
        return False
    return updates.ready(repo, branch, sha) and updates.candidate(repo, branch, sha, base) == pr["number"]


def release(pr, repo, base, paths):
    """核验发布分支、版本标题、签名提交及其唯一父提交，不执行候选代码。"""
    if (
        pr["user"]["login"] != RELEASE_BOT
        or pr["head"]["repo"]["full_name"] != repo
        or pr["head"]["ref"] != RELEASE_BRANCH
        or pr["commits"] != 1
        or paths != {".release-please-manifest.json", "version.txt", "CHANGELOG.md"}
        or not re.fullmatch(r"chore\(main\): release [0-9]+\.[0-9]+\.[0-9]+", pr["title"])
    ):
        return False
    commit = api("commits/" + pr["head"]["sha"])
    return (
        [parent["sha"] for parent in commit["parents"]] == [base]
        and (commit["author"] or {}).get("login") == RELEASE_BOT
        and commit["commit"]["verification"]["verified"] is True
    )


def authorize(pr, repo, base, people):
    """按实际变更文件和当前评审决定权限，不采信候选分支中的名单。"""
    number = pr["number"]
    records = pages(f"pulls/{number}/files?per_page=100")
    if not records or len(records) != pr["changed_files"]:
        return False
    reviews = pages(f"pulls/{number}/reviews?per_page=100")
    owner = repo.split("/")[0].lower()
    if pr["user"]["login"] == RELEASE_BOT:
        return (
            release(pr, repo, base, names(records))
            and not decisions(reviews, pr["head"]["sha"], people | {owner}, RELEASE_BOT)[1]
        )
    if pr["user"]["login"] == updates.BOT and automated_patch(pr, repo, base):
        return not decisions(reviews, pr["head"]["sha"], people | {owner}, updates.BOT)[1]
    return allowed(pr, owner, people, names(records), reviews)


def current(pr, base, sha):
    """只处理目标为当前主分支、来源仍存在且头提交未变化的非草稿 PR。"""
    return (
        pr["state"] == "open"
        and not pr["draft"]
        and pr["base"]["ref"] == "main"
        and pr["base"]["sha"] == base
        and bool(pr["head"]["repo"])
        and pr["head"]["sha"] == sha
    )


def publish(sha, approved):
    """为当前提交报告独立必需状态，不覆盖 GitHub 的其他检查。"""
    state = "success" if approved else "pending"
    reason = "Authorized for this commit" if approved else "Awaiting authorized approval for this commit"
    api("statuses/" + sha, "-f", "context=" + CONTEXT, "-f", "state=" + state, "-f", "description=" + reason)


def checked(pr):
    """验证最新一次 Checks 成功且与当前 PR 来源一致，不依赖触发者声明。"""
    head = pr["head"]
    event = "workflow_dispatch" if pr["user"]["login"] == RELEASE_BOT else "pull_request"
    path = f"actions/workflows/checks.yml/runs?event={event}&head_sha={head['sha']}&per_page=1"
    runs = api(path)["workflow_runs"]
    return bool(runs) and (
        runs[0]["conclusion"] == "success"
        and runs[0]["head_sha"] == head["sha"]
        and runs[0]["head_branch"] == head["ref"]
        and (runs[0]["head_repository"] or {}).get("id") == head["repo"]["id"]
    )


def release_checks(head):
    """仅在已验证发布提交和独立全量检查通过后，启动同一提交的原生 PR 检查。"""
    path = f"actions/workflows/checks.yml/runs?event=pull_request&head_sha={head['sha']}&per_page=1"
    runs = api(path)["workflow_runs"]
    if not runs:
        return False
    run = runs[0]
    if (
        run["event"] != "pull_request"
        or run["head_sha"] != head["sha"]
        or run["head_branch"] != RELEASE_BRANCH
        or (run["head_repository"] or {}).get("id") != head["repo"]["id"]
        or run["actor"]["login"] != RELEASE_BOT
    ):
        return False
    if run["conclusion"] == "action_required":
        api(f"actions/runs/{run['id']}/approve", "-X", "POST")
        return wait_for_checks(run["id"])
    return run["conclusion"] == "success"


def wait_for_checks(run_id):
    """按原始运行编号等待授权生效，超时或测试失败均不合并。"""
    for _ in range(45):
        time.sleep(8)
        result = api(f"actions/runs/{run_id}")["conclusion"]
        if result not in (None, "action_required"):
            return result == "success"
    return False


def process(item, repo, base, people):
    """重新读取 PR 后写状态，等待保护规则生效，仅合并 GitHub 判定可合并的代码 PR。"""
    sha, number = item["head"]["sha"], item["number"]
    pr = api(f"pulls/{number}")
    if not current(pr, base, sha):
        return False
    approved = authorize(pr, repo, base, people)
    if not current(api(f"pulls/{number}"), base, sha) or api("commits/main")["sha"] != base:
        return False
    publish(sha, approved)
    print(f"PR #{number}: authorized={approved}")
    if not approved or not checked(pr):
        return False
    if pr["user"]["login"] == RELEASE_BOT and not release_checks(pr["head"]):
        return False
    return try_merge(number, repo, base, sha, people)


def try_merge(number, repo, base, sha, people):
    """等待 GitHub 更新保护状态，并在合并前再次验证授权。"""
    for delay in (1, 3, 6):
        time.sleep(delay)
        fresh = api(f"pulls/{number}")
        if not current(fresh, base, sha):
            return False
        if fresh["mergeable_state"] == "clean" and fresh["mergeable"] is True:
            return authorize(fresh, repo, base, people) and merge(number, base, sha)
    return False


def main():
    """仅从已检出的主分支加载配置，CI 完成时重查对应提交，评审事件重查开放 PR。"""
    base, repo = os.environ["GITHUB_SHA"], os.environ["GITHUB_REPOSITORY"]
    if api("commits/main")["sha"] != base:
        return
    people = roster(Path(".github/maintainers.yml").read_text())
    event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
    run = event.get("workflow_run", {})
    target = run.get("head_sha") if run.get("event") == "pull_request" else None
    for item in pages("pulls?state=open&base=main&per_page=100"):
        if target and target != item["head"]["sha"]:
            continue
        if process(item, repo, base, people):
            break


if __name__ == "__main__":
    main()
