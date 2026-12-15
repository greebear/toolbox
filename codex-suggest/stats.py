"""只读汇总当前 CODEX_HOME 下的建议用量，不载入会话或凭证。"""
import argparse
from collections import Counter, defaultdict
import json
import os
from pathlib import Path
import re
import time

END = {"error", "timeout", "cancel", "result"}
EVENTS = END | {"start", "shown", "accept", "dismiss"}


def add(groups, row):
    """按采样 ID 合并事件，拒绝同一请求的冲突结果，避免重复统计。"""
    if not isinstance(row, dict) or row.get("event") not in EVENTS:
        raise ValueError
    key, event = row["id"], row["event"]
    if not isinstance(key, str) or not key or type(row["ts"]) is not int:
        raise ValueError
    if event == "start" and not re.fullmatch("[0-9a-f]{16}", row["session"]):
        raise ValueError
    group = groups[key]
    if event in group and group[event] != row:
        raise ValueError
    group[event] = row
    if len(END.intersection(group)) > 1 or {"accept", "dismiss"} <= group.keys():
        raise ValueError


def load(path, since):
    """从私有日志读取事件，按发起时间筛选；遇到损坏数据不回显原文。"""
    groups = defaultdict(dict)
    if path.is_symlink():
        raise SystemExit("Refusing a symlink / 不读取软链接")
    try:
        with path.open("rb") as stream:
            for number, line in enumerate(stream, 1):
                add(groups, json.loads(line))
    except FileNotFoundError:
        return []
    except (KeyError, ValueError, TypeError):
        raise SystemExit(f"Invalid usage record / 统计记录异常 (line {number})") from None
    if any("start" not in g for g in groups.values()):
        raise SystemExit("Missing start record / 存在缺少起点的记录")
    return [g for g in groups.values() if g["start"]["ts"] >= since]


def reason(group):
    """按请求终态识别用量缺口，完整输入和输出才计入实测小计。"""
    if "result" not in group:
        return next(iter(END.intersection(group)), "unfinished")
    row = group["result"]
    if not all(type(row.get(k)) is int and row[k] >= 0 for k in ("input", "output")):
        return "missing"
    return None


def ratio(n, d):
    """有有效分母才返回比例；无数据保留空值。"""
    return n / d if d and n is not None else None


def tokens(rows):
    """对有明确输入和输出的响应求和，缓存未知时不推断未缓存量。"""
    inputs = sum(r["input"] for r in rows)
    outputs = sum(r["output"] for r in rows)
    known = rows and all(type(r.get("cached")) is int and 0 <= r["cached"] <= r["input"] for r in rows)
    cached = sum(r["cached"] for r in rows) if known else None
    return dict(input=inputs if rows else None, output=outputs if rows else None,
                total=inputs + outputs if rows else None, cached=cached,
                uncached=inputs - cached if known else None, cache_rate=ratio(cached, inputs))


def summary(groups):
    """统计采样覆盖率、已知 token 和实际按键；用量不全时隐藏每次采纳的均值。"""
    unknown = Counter()
    rows = []
    for group in groups:
        gap = reason(group)
        if gap:
            unknown[gap] += 1
        else:
            rows.append(group["result"])
    counts = Counter(k for g in groups for k in g)
    totals = tokens(rows)
    complete = bool(groups) and not unknown
    return dict(last_attempt=max((g["start"]["ts"] for g in groups), default=None),
                attempts=len(groups), measured=len(rows), complete=complete, unknown=dict(unknown),
                shown=counts["shown"], accepted=counts["accept"], dismissed=counts["dismiss"],
                acceptance_rate=ratio(counts["accept"], counts["shown"]),
                tokens_per_accept=ratio(totals["total"], counts["accept"]) if complete else None, **totals)


def fmt(value, spec=","):
    """以指定格式显示计数或比率，未知值统一显示短横线。"""
    return format(value, spec) if value is not None else "—"


def report(s, en):
    """在终端突出显示已知小计和未计量的请求数量。"""
    title = ("Total" if en else "合计") if s["complete"] else ("Known subtotal" if en else "已知小计")
    print(f"Codex Suggest   {title}  {fmt(s['total'])} tokens")
    print("Measured / attempts" if en else "已计量 / 发起", f"{s['measured']} / {s['attempts']}")
    if s["unknown"]:
        print("Incomplete" if en else "统计不完整", "  ".join(f"{k}={v}" for k, v in sorted(s["unknown"].items())))
    print("Input / output" if en else "输入 / 输出", fmt(s["input"]), "/", fmt(s["output"]))
    print("Cached / uncached" if en else "缓存输入 / 未缓存输入", fmt(s["cached"]), "/", fmt(s["uncached"]),
          f"({fmt(s['cache_rate'], '.2%')})")
    print("Shown / accepted / Esc" if en else "展示 / 接受 / Esc", s["shown"], "/", s["accepted"], "/",
          s["dismissed"], f"({fmt(s['acceptance_rate'], '.2%')})")
    print("Tokens per acceptance" if en else "每次接受平均 token", fmt(s["tokens_per_accept"], ",.1f"))
    for session, row in s.get("sessions", {}).items():
        date = time.strftime("%Y-%m-%d %H:%M", time.localtime(row["last_attempt"]))
        print(f"  {date}  {session}  {row['measured']}/{row['attempts']}  {fmt(row['total'])} tokens")


def options():
    """解析本地统计视图和时间范围，拒绝非正的天数。"""
    parser = argparse.ArgumentParser(prog="codex-suggest stats")
    parser.add_argument("--days", type=int, help="最近 N × 24 小时 / rolling days")
    parser.add_argument("--by-session", action="store_true", help="按会话分组 / group by session")
    parser.add_argument("--json", action="store_true", help="输出 JSON / print JSON")
    parser.add_argument("--en", action="store_true", help="English labels")
    args = parser.parse_args()
    if args.days is not None and args.days < 1:
        parser.error("--days must be positive")
    return args


def main():
    """读取当前用户的预测记录，输出全局统计和可选的匿名会话明细。"""
    args = options()
    home = Path(os.getenv("CODEX_HOME") or Path.home() / ".codex")
    groups = load(home / "suggest-usage.jsonl", time.time() - args.days * 86400 if args.days else 0)
    data = summary(groups)
    if args.by_session:
        sessions = defaultdict(list)
        for group in groups:
            sessions[group["start"]["session"]].append(group)
        data["sessions"] = {k: summary(v) for k, v in sessions.items()}
    if args.json:
        print(json.dumps(data, indent=2))
    else:
        report(data, args.en)


if __name__ == "__main__":
    main()
