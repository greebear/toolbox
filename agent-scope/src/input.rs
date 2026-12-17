use crate::*;
use db::Row;
use rusqlite::{Connection, OptionalExtension, params};
use std::io::{BufRead, BufReader, Seek, SeekFrom};
use std::os::unix::fs::MetadataExt;

/// 取文本字段，缺失时返回空串。
pub fn txt(x: &V) -> &str {
    x.as_str().unwrap_or("")
}
/// 取时间戳，缺失时以文件修改时间为准。
fn stamp(a: &V, default: i64) -> i64 {
    ["timestamp", "created_at"]
        .iter()
        .find_map(|k| chrono::DateTime::parse_from_rfc3339(txt(&a[k])).ok())
        .map_or(default, |t| t.timestamp_millis())
}
/// 提取实际执行的命令名，过滤代码执行器的重复外层响应。
fn cmd(rules: &Rules, i: &V) -> String {
    let c = &i["command"];
    let s = c.as_array().and_then(|v| v.last()).unwrap_or(c);
    if i["type"] == "McpToolCall" {
        external::mcp(txt(&i["server"]), txt(&i["tool"]))
    } else {
        external::identify(rules, "shell", i, txt(s))
    }
}
/// 处理 Codex 已完成事件，优先使用客户端测量的原始时长。
fn codex(r: &Row, a: &V) -> Result<()> {
    let p = &a["payload"];
    if p["type"] != "item_completed" {
        return Ok(());
    }
    let i = &p["item"];
    match txt(&i["type"]) {
        "CommandExecution" | "McpToolCall" => {
            let ms = duration(&i["duration"]);
            let out = if i["type"] == "McpToolCall" {
                body(&i["result"])
            } else {
                let output = txt(&i["aggregated_output"]);
                let stdout = if output.is_empty() { txt(&i["stdout"]) } else { output };
                combine(stdout, txt(&i["stderr"]))
            };
            r.put(txt(&i["id"]), &cmd(r.rules, i), txt(&i["status"]), i["exit_code"].as_i64(), &out, ms)
        }
        "AgentMessage" => messages(r, &i["content"], true),
        _ => Ok(()),
    }
}
/// 保留标准输出的 JSON 结构，在内存中合并独立错误流。
fn combine(stdout: &str, stderr: &str) -> String {
    if stderr.is_empty() || stdout.contains(stderr) {
        return stdout.into();
    }
    if stdout.trim_start().starts_with('{')
        && let Ok(V::Object(mut obj)) = serde_json::from_str(stdout)
    {
        obj.insert("stderr".into(), json!(stderr));
        return V::Object(obj).to_string();
    }
    format!("{stderr}\n{stdout}")
}
/// 仅从工具响应提取文本，不拼入命令参数。
pub fn body(x: &V) -> String {
    if let Some(v) = x.as_str() {
        return v.into();
    }
    if !txt(&x["stderr"]).is_empty() {
        return combine(txt(&x["stdout"]), txt(&x["stderr"]));
    }
    for key in ["stdout", "output", "content", "Ok", "Err"] {
        if !x[key].is_null() {
            return body(&x[key]);
        }
    }
    if let Some(arr) = x.as_array() {
        return arr.iter().map(|i| txt(&i["text"])).collect::<Vec<_>>().join("\n");
    }
    x.to_string()
}
/// 查找开始事件以补全 Claude 的工具名。
fn finish(r: &Row, b: &V) -> Result<()> {
    let id = txt(&b["tool_use_id"]);
    let name: Option<String> =
        r.db.query_row("SELECT name FROM calls WHERE s=?1 AND id=?2", [r.s, id], |q| q.get(0)).optional()?;
    let state = if b["is_error"] == true { "failed" } else { "completed" };
    r.put(id, name.as_deref().unwrap_or("unknown"), state, None, &body(&b["content"]), None)
}
/// 只读取公开的工具和回复块，跳过内部推理内容。
fn messages(r: &Row, v: &V, assistant: bool) -> Result<()> {
    for b in v.as_array().into_iter().flatten() {
        match txt(&b["type"]) {
            "tool_use" => r.put(
                txt(&b["id"]),
                &external::identify(r.rules, txt(&b["name"]), &b["input"], txt(&b["input"]["command"])),
                "running",
                None,
                "",
                None,
            )?,
            "tool_result" => finish(r, b)?,
            "Text" | "text" | "output_text" if assistant => r.note(txt(&b["text"]))?,
            _ => (),
        }
    }
    Ok(())
}
/// AGY 旧日志无调用 ID 时只按步骤记录，不把相邻返回推定为同一调用。
fn agy(r: &Row, a: &V) -> Result<()> {
    if a["type"] == "GENERIC" {
        return agy_result(r, a);
    }
    if a["type"] == "PLANNER_RESPONSE" {
        r.note(txt(&a["content"]))?;
        for (n, b) in a["tool_calls"].as_array().into_iter().flatten().enumerate() {
            let id = format!("step-{}", a["step_index"].as_u64().unwrap_or_default() + 1 + n as u64);
            r.put(
                &id,
                &external::identify(r.rules, txt(&b["name"]), &b["args"], txt(&b["args"]["CommandLine"])),
                "unknown",
                None,
                "",
                None,
            )?;
        }
    }
    Ok(())
}
/// 按用户请求划分轮次，恢复断点时沿用上次上下文。
fn event(r: &Row, a: &V, turn: &mut String, offset: u64) -> Result<()> {
    if a["payload"]["type"] == "task_started" {
        *turn = txt(&a["payload"]["turn_id"]).into()
    }
    if a["type"] == "USER_INPUT" || a["type"] == "user" && a["message"]["content"][0]["type"] != "tool_result"
    {
        *turn = format!("{offset}")
    }
    let row = Row { turn, time: stamp(a, r.time), ..*r };
    match r.s.split(':').next() {
        Some("codex") => codex(&row, a),
        Some("agy") => agy(&row, a),
        _ if a["type"] == "assistant"
            || a["type"] == "user" && a["message"]["content"][0]["type"] == "tool_result" =>
        {
            messages(&row, &a["message"]["content"], a["type"] == "assistant")
        }
        _ => Ok(()),
    }
}
/// 生成会话键，Codex 优先读取文件头的真实 ID。
pub fn session(p: &Path, agent: &str) -> String {
    let name = p.file_stem().unwrap_or_default().to_string_lossy();
    let id = if agent == "agy" {
        p.ancestors().nth(3).and_then(Path::file_name).and_then(|s| s.to_str()).unwrap_or(&name)
    } else if agent == "codex" && name.starts_with("rollout-") && name.len() > 36 {
        name.get(name.len() - 36..).unwrap_or(&name)
    } else {
        &name
    };
    format!("{agent}:{id}")
}
/// 对完整行直接借用缓冲区，非工具事件不构造 JSON 树。
fn parse_line(line: &[u8], r: &Row, turn: &mut String, pos: u64, cut: i64) -> Result<()> {
    if r.s.starts_with("codex:")
        && memchr::memmem::find(line, b"item_completed").is_none()
        && memchr::memmem::find(line, b"task_started").is_none()
        && memchr::memchr(92, line).is_none()
    {
        return Ok(());
    }
    if let Ok(a) = serde_json::from_slice::<V>(line)
        && stamp(&a, r.time) >= cut
    {
        event(r, &a, turn, pos)?;
    }
    Ok(())
}
/// 限制单行内存，末尾未写完的行留待下一次读取。
fn chunk(f: &mut BufReader<fs::File>, r: &Row, pos: &mut u64, turn: &mut String, cut: i64) -> Result<bool> {
    let mut line = Vec::new();
    let start = *pos;
    while *pos - start < 4_194_304 {
        let buf = f.fill_buf()?;
        if let Some(i) = memchr::memchr(b'\n', buf) {
            let bytes = &buf[..=i];
            *pos += (i + 1) as u64;
            parse_line(bytes, r, turn, *pos, cut)?;
            f.consume(i + 1);
            continue;
        }
        line.clear();
        let n = std::io::Read::by_ref(f).take(16 << 20).read_until(b'\n', &mut line)?;
        if !line.ends_with(b"\n") {
            if n < 16 << 20 {
                return Ok(false);
            }
            *pos += (n + f.skip_until(b'\n')?) as u64;
            continue;
        }
        *pos += n as u64;
        parse_line(&line, r, turn, *pos, cut)?;
    }
    Ok(true)
}
/// 在同一事务提交增量与断点，轮转、截短或扩大历史范围时重新读取。
pub fn scan(db: &Connection, rules: &Rules, p: &Path, agent: &str, days: i64) -> Result<()> {
    let meta = p.symlink_metadata()?;
    let modified = meta.mtime() * 1000 + meta.mtime_nsec() / 1_000_000;
    let cut = now() - days * 86400000;
    if !meta.is_file() || modified < cut {
        return Ok(());
    }
    let key = format!("{}:{}:{}", agent, meta.dev(), meta.ino());
    let s = session(p, agent);
    let (mut pos, mut turn, prev) = cursor(db, &key, &s, meta.len(), days)?;
    if pos == meta.len() {
        return Ok(());
    }
    let mut f = BufReader::with_capacity(256 * 1024, fs::File::open(p)?);
    f.seek(SeekFrom::Start(pos))?;
    let r = Row { db, rules, s: &s, turn: "", time: modified };
    consume(&r, &mut f, &key, &mut pos, &mut turn, cut, days.max(prev))
}
/// 每批数据与游标同时写入，减少写锁占用时间。
fn consume(
    r: &Row,
    f: &mut BufReader<fs::File>,
    key: &str,
    pos: &mut u64,
    turn: &mut String,
    cut: i64,
    days: i64,
) -> Result<()> {
    loop {
        let tx = rusqlite::Transaction::new_unchecked(r.db, rusqlite::TransactionBehavior::Immediate)?;
        archive::thaw(&tx, r.s)?;
        let more = chunk(f, &Row { db: &tx, ..*r }, pos, turn, cut)?;
        tx.execute(
            "REPLACE INTO offsets VALUES(?1,?2,?3,?4,?5)",
            params![key, *pos as i64, *turn, r.s, days],
        )?;
        tx.commit()?;
        if !more {
            return Ok(());
        }
    }
}
/// 列出三个客户端日志根目录。
pub fn sources() -> [(&'static str, PathBuf); 4] {
    [
        ("codex", codex_dir().join("sessions")),
        ("codex", codex_dir().join("archived_sessions")),
        ("claude", home().join(".claude/projects")),
        ("agy", home().join(".gemini/antigravity-cli/brain")),
    ]
}
/// 只处理约定的会话日志。
pub fn matches(p: &Path, agent: &str) -> bool {
    let n = p.file_name().unwrap_or_default().to_string_lossy();
    n.ends_with(".jsonl")
        && match agent {
            "codex" => n.starts_with("rollout-"),
            "agy" => n == "transcript.jsonl",
            _ => true,
        }
}
/// 递归回填，跳过链接，不因单个损坏文件中断整个目录。
pub fn walk(db: &Connection, rules: &Rules, dir: &Path, agent: &str, days: i64) -> Result<()> {
    if !dir.exists() {
        return Ok(());
    }
    for entry in fs::read_dir(dir)? {
        let e = entry?;
        if e.file_type()?.is_dir() {
            walk(db, rules, &e.path(), agent, days)?
        } else if matches(&e.path(), agent) {
            scan(db, rules, &e.path(), agent, days)?
        }
    }
    Ok(())
}
/// 兼容仅记录纳秒的短调用，缺失时不计入耗时分布。
fn duration(d: &V) -> Option<i64> {
    d["secs"]
        .as_i64()
        .or_else(|| d["nanos"].as_i64().map(|_| 0))
        .map(|s| s.saturating_mul(1000).saturating_add(d["nanos"].as_i64().unwrap_or(0) / 1000000))
}

/// 按步骤号补充结果，缺少规划记录时只记录可确认的进程退出。
fn agy_result(r: &Row, a: &V) -> Result<()> {
    let id = format!("step-{}", a["step_index"]);
    let name: Option<String> =
        r.db.query_row("SELECT name FROM calls WHERE s=? AND id=?", [r.s, &id], |q| q.get(0)).optional()?;
    if name.is_some() || a["exit_code"].is_number() {
        r.put(
            &id,
            name.as_deref().unwrap_or("shell"),
            txt(&a["status"]),
            a["exit_code"].as_i64(),
            &agy_output(a),
            None,
        )?;
    }
    Ok(())
}
/// 从文件身份和扫描窗口恢复游标。
fn cursor(db: &Connection, key: &str, s: &str, size: u64, days: i64) -> Result<(u64, String, i64)> {
    let old: Option<(u64, String, i64)> = db
        .query_row("SELECT pos,turn,days FROM offsets WHERE file=?1 AND s=?2", params![key, s], |q| {
            Ok((q.get::<_, i64>(0)? as u64, q.get(1)?, q.get(2)?))
        })
        .optional()?;
    Ok(old.filter(|(n, _, d)| *n <= size && *d >= days).unwrap_or_default())
}

/// AGY 可能只在独立错误字段返回失败原因。
fn agy_output(a: &V) -> String {
    if a["status"] == "ERROR" && !a["error"].is_null() {
        return format!("{}\n{}", body(&a["error"]), txt(&a["content"]));
    }
    txt(&a["content"]).into()
}

/// 从允许的三类公开工具响应中提取严格匹配的调用，禁止读取用户消息。
fn result_text(agent: &str, v: &V, id: &str) -> Option<String> {
    let item = &v["payload"]["item"];
    match agent {
        "codex" if v["payload"]["type"] == "item_completed" && item["id"] == id => match txt(&item["type"]) {
            "CommandExecution" => Some(combine(
                if txt(&item["aggregated_output"]).is_empty() {
                    txt(&item["stdout"])
                } else {
                    txt(&item["aggregated_output"])
                },
                txt(&item["stderr"]),
            )),
            "McpToolCall" => Some(body(&item["result"])),
            _ => None,
        },
        "claude" if v["type"] == "user" => v["message"]["content"]
            .as_array()?
            .iter()
            .find(|b| b["type"] == "tool_result" && b["tool_use_id"] == id)
            .map(|b| body(&b["content"])),
        "agy"
            if v["type"] == "GENERIC"
                && v["step_index"].is_number()
                && format!("step-{}", v["step_index"]) == id =>
        {
            Some(agy_output(v))
        }
        _ => None,
    }
}
/// 只遍历本机指定日志目录，跳过软链接及不匹配的会话。
fn locate(dir: &Path, agent: &str, s: &str, files: &mut Vec<PathBuf>) {
    let Ok(entries) = fs::read_dir(dir) else { return };
    for e in entries.flatten() {
        let Ok(t) = e.file_type() else { continue };
        let path = e.path();
        if t.is_dir() {
            locate(&path, agent, s, files)
        } else if t.is_file() && matches(&path, agent) && session(&path, agent) == s {
            files.push(path)
        }
    }
}
/// 支持隔离预览只读访问本机来源，不在预览中开启真实日志监听。
fn candidates(agent: &str, s: &str) -> Vec<PathBuf> {
    let mut files = vec![];
    for (a, base) in sources() {
        if a != agent {
            continue;
        }
        let dir = std::env::var_os("AGENT_SCOPE_EVIDENCE_HOME")
            .and_then(|p| base.strip_prefix(home()).ok().map(|rel| PathBuf::from(p).join(rel)))
            .unwrap_or(base);
        let dir = if agent == "agy" {
            let Some(session) = s.strip_prefix("agy:") else { continue };
            if !session.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-' || b == b'_')
                || session.is_empty()
            {
                continue;
            }
            dir.join(session)
        } else {
            dir
        };
        if dir.symlink_metadata().is_ok_and(|m| m.is_dir()) {
            locate(&dir, agent, s, &mut files)
        }
    }
    files
}
/// 按行读取目标会话，避免解析无关事件和过大行。
fn find_output(path: &Path, agent: &str, id: &str) -> Option<String> {
    let mut f = BufReader::with_capacity(256 * 1024, fs::File::open(path).ok()?);
    let needle = if agent == "agy" { id.strip_prefix("step-")? } else { id };
    let mut line = Vec::new();
    loop {
        line.clear();
        if std::io::Read::by_ref(&mut f).take(16 << 20).read_until(b'\n', &mut line).ok()? == 0 {
            return None;
        }
        if !line.ends_with(b"\n") {
            f.skip_until(b'\n').ok()?;
            continue;
        }
        if memchr::memmem::find(&line, needle.as_bytes()).is_none() {
            continue;
        }
        if let Ok(v) = serde_json::from_slice::<V>(&line)
            && let Some(out) = result_text(agent, &v, id)
        {
            return Some(out);
        }
    }
}
/// 仅沿用白名单诊断信息，不返回原始输出或会话内容。
pub fn diagnostic(row: &V) -> String {
    let exec = txt(&row[3]);
    let failed =
        matches!(exec, "failed" | "timeout" | "interrupted") || exec.starts_with("exit ") && exec != "exit 0";
    if !failed && matches!(txt(&row[4]), "unknown" | "verified") {
        if !txt(&row[5]).is_empty() {
            return "仅有 Agent 反馈，未记录工具报错".into();
        }
        if row[6].as_i64().unwrap_or_default() >= 30000 {
            return "调用耗时超过或等于 30 秒，未记录工具报错".into();
        }
        return "未记录执行或业务报错".into();
    }
    if row[1].as_i64().unwrap_or(0) < now() - evidence::AGE {
        return "超出 30 天证据保留期".into();
    }
    let Some((agent, _)) = txt(&row[0]).split_once(':') else { return "无会话来源".into() };
    let paths = candidates(agent, txt(&row[0]));
    if paths.len() != 1 {
        return "本机日志缺失或无法唯一定位会话".into();
    }
    let Some(out) = find_output(&paths[0], agent, txt(&row[7])) else {
        return "日志中未匹配到该次调用".into();
    };
    evidence::snippet(&out)
}
