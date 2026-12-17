"""本地只读汇总建议用量及匹配的主会话 token 快照。"""

import argparse
from collections import Counter, defaultdict
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import sys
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
    return dict(
        input=inputs if rows else None,
        output=outputs if rows else None,
        total=inputs + outputs if rows else None,
        cached=cached,
        uncached=inputs - cached if known else None,
        cache_rate=ratio(cached, inputs),
    )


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
    return dict(
        last_attempt=max((g["start"]["ts"] for g in groups), default=None),
        attempts=len(groups),
        measured=len(rows),
        complete=complete,
        unknown=dict(unknown),
        shown=counts["shown"],
        accepted=counts["accept"],
        dismissed=counts["dismiss"],
        acceptance_rate=ratio(counts["accept"], counts["shown"]),
        tokens_per_accept=ratio(totals["total"], counts["accept"]) if complete else None,
        **totals,
    )


def fmt(value, spec=","):
    """以指定格式显示计数或比率，未知值统一显示短横线。"""
    return format(value, spec) if value is not None else "—"


def session_files(home, wanted):
    """只按文件名匹配发起过预测的会话，不解析其他会话的内容。"""
    paths = defaultdict(list)
    if wanted:
        for name in ("sessions", "archived_sessions"):
            folder = home / name
            if folder.is_symlink():
                continue
            for path in folder.rglob("rollout-*.jsonl"):
                key = hashlib.sha256(path.stem[-36:].encode()).hexdigest()[:16]
                if key in wanted and not path.is_symlink() and path.is_file():
                    paths[key].append(path)
    return paths


def usage_events(path):
    """从会话文件依次返回时间和用量或回合事件，不输出聊天内容。"""
    kinds = ("token_count", "task_started", "task_complete")
    with path.open("rb") as stream:
        for line in stream:
            if b'"event_msg"' not in line or not any(
                k in line for k in (b'"token_count"', b'"task_started"', b'"task_complete"')
            ):
                continue
            event = json.loads(line)
            if event["type"] == "event_msg" and event["payload"]["type"] in kinds:
                stamp = datetime.fromisoformat(event["timestamp"].replace("Z", "+00:00"))
                yield stamp.timestamp(), event["payload"]


def boundaries(path, since, first):
    """以首次请求对应回合前的累计值或更晚的查询窗口为基线，返回起止快照。"""
    current = window = (0, 0, 0)
    starts, matches = {}, []
    for ts, row in usage_events(path):
        if row["type"] == "token_count" and row.get("info") is not None:
            current = checked_snapshot(row["info"]["total_token_usage"], current)
            if ts < since:
                window = current
        elif row["type"] == "task_started" and row.get("turn_id"):
            starts[row["turn_id"]] = current
        elif row["type"] == "task_complete" and first - 1 <= ts < first + 1:
            # 旧版请求时间仅精确到秒，允许完成事件与请求跨秒，歧义时拒绝推算。
            matches.append(starts.get(row.get("turn_id")))
    if first < since:
        return window, current
    if len(matches) != 1 or matches[0] is None:
        raise ValueError
    return matches[0], current


def checked_snapshot(usage, previous):
    """校验累计输入和输出；缓存明细不可信时保留总量，但不推算未缓存比例。"""
    inputs, outputs = usage["input_tokens"], usage["output_tokens"]
    if type(inputs) is not int or type(outputs) is not int or inputs < previous[0] or outputs < previous[1]:
        raise ValueError
    cached = usage.get("cached_input_tokens")
    if (
        type(cached) is not int
        or previous[2] is None
        or not 0 <= cached - previous[2] <= inputs - previous[0]
    ):
        cached = None
    return inputs, outputs, cached


def main_usage(paths, since, first):
    """按请求起点和查询窗口计算主会话增量，无法确定基线时返回空值。"""
    if len(paths) != 1:
        return None
    try:
        baseline, previous = boundaries(paths[0], since, first)
    except (OSError, KeyError, ValueError, TypeError, AttributeError):
        return None
    inputs, outputs = previous[0] - baseline[0], previous[1] - baseline[1]
    if inputs + outputs:
        cached = previous[2] - baseline[2] if None not in (previous[2], baseline[2]) else None
        return dict(input=inputs, output=outputs, cached=cached)


def compared(groups, mains):
    """先汇总同一批会话的分子和分母，再计算总占比、未缓存输入占比和增幅。"""
    data = summary(groups)
    data["main_missing"] = mains.count(None)
    main = tokens(mains if not data["main_missing"] else [])
    data["main_total"] = main["total"]
    data["main_uncached"] = main["uncached"]
    data.update(combined_total=None, suggest_share=None, overhead=None, uncached_input_share=None)
    if data["complete"] and main["total"] is not None:
        data["combined_total"] = main["total"] + data["total"]
        data["suggest_share"] = ratio(data["total"], data["combined_total"])
        data["overhead"] = ratio(data["total"], main["total"])
        if data["uncached"] is not None and main["uncached"] is not None:
            data["uncached_input_share"] = ratio(data["uncached"], main["uncached"] + data["uncached"])
    return data


def collect(home, since, by_session):
    """汇总时间范围内的建议及对应主会话，每个会话只读取一次。"""
    history = load(home / "suggest-usage.jsonl", 0)
    first = {}
    for g in history:
        key, ts = g["start"]["session"], g["start"]["ts"]
        first[key] = min(first.get(key, ts), ts)
    groups = [g for g in history if g["start"]["ts"] >= since]
    sessions = defaultdict(list)
    for group in groups:
        sessions[group["start"]["session"]].append(group)
    paths = session_files(home, sessions)
    mains = {key: main_usage(paths[key], since, first[key]) for key in sessions}
    data = compared(groups, list(mains.values()))
    if by_session:
        data["sessions"] = {k: compared(v, [mains[k]]) for k, v in sessions.items()}
    return data


def highlight(value):
    """在彩色终端突出百分比；纯文本、重定向或禁用颜色时使用方括号。"""
    text = fmt(value, ".2%")
    if not sys.stdout.isatty() or "NO_COLOR" in os.environ or os.getenv("TERM") == "dumb":
        return f"[{text}]"
    return f"\033[1;96m{text}\033[0m"


def headline(s, en):
    """先展示两种占比与增幅，并列明分母及不可用原因。"""
    labels = (
        ("Suggest share", "Uncached input share", "Over main")
        if en
        else ("Suggest 总占比", "未缓存输入占比", "相对主会话增幅")
    )
    fields = ("suggest_share", "uncached_input_share", "overhead")
    print("  ".join(f"{label} {highlight(s[key])}" for label, key in zip(labels, fields)))
    if s["main_missing"]:
        print("Sessions missing main usage" if en else "缺少主会话用量的会话数", s["main_missing"])
    print("Main / combined" if en else "主会话 / 合计", fmt(s["main_total"]), "/", fmt(s["combined_total"]))


def report(s, en):
    """在终端突出显示已知小计和未计量的请求数量。"""
    headline(s, en)
    title = (
        ("Suggestions" if en else "建议用量") if s["complete"] else ("Known subtotal" if en else "已知小计")
    )
    print(f"Codex Suggest   {title}  {fmt(s['total'])} tokens")
    print("Measured / attempts" if en else "已计量 / 发起", f"{s['measured']} / {s['attempts']}")
    if s["unknown"]:
        print(
            "Incomplete" if en else "统计不完整",
            "  ".join(f"{k}={v}" for k, v in sorted(s["unknown"].items())),
        )
    print("Input / output" if en else "输入 / 输出", fmt(s["input"]), "/", fmt(s["output"]))
    print(
        "Cached / uncached" if en else "缓存输入 / 未缓存输入",
        fmt(s["cached"]),
        "/",
        fmt(s["uncached"]),
        f"({fmt(s['cache_rate'], '.2%')})",
    )
    print(
        "Shown / accepted / Esc" if en else "展示 / 接受 / Esc",
        s["shown"],
        "/",
        s["accepted"],
        "/",
        s["dismissed"],
        f"({fmt(s['acceptance_rate'], '.2%')})",
    )
    print("Tokens per acceptance" if en else "每次接受平均 token", fmt(s["tokens_per_accept"], ",.1f"))
    if s.get("sessions"):
        print(
            "Share · last attempt · session · coverage · Suggest / total"
            if en
            else "占比 · 最近采样 · 会话 · 已计量/发起 · 建议/合计"
        )
    for session, row in s.get("sessions", {}).items():
        date = time.strftime("%Y-%m-%d %H:%M", time.localtime(row["last_attempt"]))
        print(
            f"  {highlight(row['suggest_share'])}  {date}  {session}  {row['measured']}/{row['attempts']}"
            f"  {fmt(row['total'])} / {fmt(row['combined_total'])} tokens"
        )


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
    since = time.time() - args.days * 86400 if args.days else 0
    data = collect(home, since, args.by_session)
    if args.json:
        print(json.dumps(data, indent=2))
    else:
        report(data, args.en)


if __name__ == "__main__":
    main()
