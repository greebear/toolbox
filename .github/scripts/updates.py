"""仅在可信的默认分支工作流中运行。只通过 GitHub API 读取候选数据，绝不执行 PR 代码。"""

import base64
import json
import os
import re
import subprocess
from pathlib import Path

BOT = "dependabot[bot]"
ROOT = "terminal-demo/"
FILES = (ROOT + "package.json", ROOT + "package-lock.json")


def patch(old, new):
    """判断两个版本号是否只提高了稳定版补丁号。"""
    if not all(isinstance(v, str) and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", v) for v in (old, new)):
        return False
    a, b = old.split("."), new.split(".")
    return a[:2] == b[:2] and int(a[2]) < int(b[2])


def allowed_entry(name, old, new, dep, before, after):
    """仅放行目标包及 Canvas 同版本平台包的更新，限制下载来源和元数据变化。"""
    package = name.removeprefix("node_modules/")
    native = dep == "@napi-rs/canvas" and package.startswith(dep + "-")
    if package != dep and not native:
        return False
    if old["version"] != before or new["version"] != after:
        return False
    url = f"https://registry.npmjs.org/{package}/-/{package.split('/')[-1]}-{after}.tgz"
    expected = dict(old, version=after, resolved=url, integrity=new["integrity"])
    if package == dep == "@napi-rs/canvas":
        expected["optionalDependencies"] = dict.fromkeys(old["optionalDependencies"], after)
    return expected == new and new["integrity"].startswith("sha512-")


def lock_ok(old, new, dep, before, after):
    """校验锁文件只有对应的直接依赖与已有平台包发生变化。"""
    a, b = old["packages"], new["packages"]
    if dict(old, packages=b) != new or a.keys() != b.keys() or old["lockfileVersion"] != 3:
        return False
    deps = {**a[""]["dependencies"], dep: after}
    if dict(a[""], dependencies=deps) != b[""] or a[""]["dependencies"][dep] != before:
        return False
    changed = [k for k in a if k and a[k] != b[k]]
    return "node_modules/" + dep in changed and all(
        allowed_entry(k, a[k], b[k], dep, before, after) for k in changed
    )


def eligible(base, head):
    """从两套清单和锁文件判断能否自动合并，未知结构交给人工。"""
    old, new = base[0], head[0]
    a, b = old["dependencies"], new["dependencies"]
    if a.keys() != b.keys() or dict(old, dependencies=b) != new:
        return False
    changed = [k for k in a if a[k] != b[k]]
    if len(changed) != 1 or changed[0] not in {"yaml", "gifenc", "@napi-rs/canvas"}:
        return False
    dep = changed[0]
    return patch(a[dep], b[dep]) and lock_ok(base[1], head[1], dep, a[dep], b[dep])


def trusted(pr, repo, base, sha):
    """核对作者、同仓来源、目标分支、提交和变更规模。"""
    return (
        pr["user"]["login"] == BOT
        and not pr["draft"]
        and pr["state"] == "open"
        and pr["head"]["repo"]["full_name"] == repo
        and pr["head"]["sha"] == sha
        and pr["base"]["ref"] == "main"
        and pr["base"]["sha"] == base
        and pr["changed_files"] == 2
        and pr["commits"] == 1
    )


def passed(runs, repo, branch, sha):
    """只认同仓同一分支和提交最近一次机器人 PR 检查的成功结果。"""
    return (
        bool(runs)
        and runs[0]["conclusion"] == "success"
        and runs[0]["event"] == "pull_request"
        and (
            runs[0]["head_repository"]["full_name"] == repo
            and runs[0]["head_sha"] == sha
            and runs[0]["head_branch"] == branch
            and runs[0]["actor"]["login"] == BOT
        )
    )


def api(path, *args):
    """用工作流令牌请求当前仓库的 GitHub API，失败时终止。"""
    return json.loads(subprocess.check_output(["gh", "api", "repos/{owner}/{repo}/" + path, *args]))


def manifests(sha):
    """只按不可变提交读取两个 JSON 文件，不下载或运行外部脚本。"""
    return [json.loads(base64.b64decode(api(f"contents/{f}?ref={sha}")["content"])) for f in FILES]


def candidate(repo, branch, sha, base):
    """查询唯一的候选 PR 并核对其父提交与文件白名单。"""
    prs = api(f"pulls?base=main&state=open&head={repo.split('/')[0]}:{branch}")
    if len(prs) != 1:
        return None
    number = prs[0]["number"]
    pr = api(f"pulls/{number}")
    if not trusted(pr, repo, base, sha) or pr["mergeable_state"] != "clean":
        return None
    commit = api("commits/" + sha)
    if [p["sha"] for p in commit["parents"]] != [base] or commit["author"]["login"] != BOT:
        return None
    if sorted(f["filename"] for f in commit["files"] if f["status"] == "modified") != sorted(FILES):
        return None
    return number if eligible(manifests(base), manifests(sha)) else None


def ready(repo, branch, sha):
    """检查两个工作流的最新结果，并拒绝跳过渲染回归或兼容性测试的提交。"""
    for workflow in ("checks.yml", "terminal-demo.yml"):
        path = f"actions/workflows/{workflow}/runs?event=pull_request&head_sha={sha}&per_page=1"
        runs = api(path)["workflow_runs"]
        if not passed(runs, repo, branch, sha):
            return False
    jobs = api(f"actions/runs/{runs[0]['id']}/jobs")["jobs"]
    required = {"test (22)", "test (24)", "test (26)", "compare"}
    return required <= {j["name"] for j in jobs if j["conclusion"] == "success"}


def main():
    """等待两个检查都通过后按已验证的 SHA 合并，其他情况保留 PR。"""
    repo = os.environ["GITHUB_REPOSITORY"]
    run = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())["workflow_run"]
    sha, branch = run["head_sha"], run["head_branch"]
    if not re.fullmatch(r"dependabot/npm_and_yarn/terminal-demo/[A-Za-z0-9._/-]+", branch):
        return print("Manual review: unexpected branch")
    if not ready(repo, branch, sha):
        return print("Waiting for successful checks")
    base = api("commits/main")["sha"]
    number = candidate(repo, branch, sha, base)
    if not number or api("commits/main")["sha"] != base:
        return print("Manual review or rebase required")
    result = api(f"pulls/{number}/merge", "--method", "PUT", "-f", "sha=" + sha, "-f", "merge_method=squash")
    if not result["merged"]:
        raise SystemExit("Merge rejected")
    print("Merged verified patch PR", number)


if __name__ == "__main__":
    main()
