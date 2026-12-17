use crate::*;
use axum::{Json, Router, response::Html, routing::get};
use db::Row;
use notify::{RecursiveMode, Watcher};
use std::collections::HashMap;
use std::{
    io::Write,
    os::unix::net::{UnixListener, UnixStream},
    sync::mpsc,
    thread,
    time::Duration,
};

/// Hook 快速路径只转发 JSON，离线或拥堵时由日志补偿。
pub fn send(agent: &str) -> Result<()> {
    let mut socket = UnixStream::connect(root().join("run.sock"))?;
    socket.set_write_timeout(Some(Duration::from_millis(10)))?;
    writeln!(socket, "{agent} {}", now())?;
    if agent == "stop" {
        return Ok(());
    }
    std::io::copy(&mut std::io::stdin().take(16 << 20), &mut socket)?;
    Ok(())
}
/// 按事件类型统一三种 Hook 参数，不信任载荷里的任意文件路径。
fn hook(db: &rusqlite::Connection, rules: &Rules, bytes: &[u8]) -> Result<()> {
    let n = bytes.iter().position(|c| *c == b'\n').context("header")?;
    let (agent, ts) = std::str::from_utf8(&bytes[..n])?.split_once(' ').context("time")?;
    let a: V = serde_json::from_slice(&bytes[n + 1..])?;
    let agy = agent == "agy";
    let get = |key: &str, other: &str| txt(&a[if agy { other } else { key }]);
    let ev = get("hook_event_name", "hookEventName");
    let s = format!("{}:{}", agent, get("session_id", "conversationId"));
    let r = Row { db, rules, s: &s, turn: txt(&a["turn_id"]), time: ts.parse()? };
    if ev == "Stop" {
        scan_file(db, rules, agent, Path::new(get("transcript_path", "transcriptPath")))?;
    }
    let tx = rusqlite::Transaction::new_unchecked(db, rusqlite::TransactionBehavior::Immediate)?;
    archive::thaw(&tx, &s)?;
    if ev == "Stop" {
        r.note(txt(&a["last_assistant_message"]))?;
    } else {
        tool_event(&r, &a, ev, agy)?;
    }
    tx.commit()?;
    Ok(())
}

/// 处理开始、成功和失败事件，区分进程退出与工具包装层状态。
fn tool_event(r: &Row, a: &V, ev: &str, agy: bool) -> Result<()> {
    let (id, name, cmd, out) = fields(a, agy);
    let has_error = !txt(&a["error"]).is_empty() || a["error"].is_object();
    let failed = ev == "PostToolUseFailure" || has_error || out["isError"] == true;
    let state = if ev == "PreToolUse" {
        "running"
    } else if failed {
        "failed"
    } else {
        "completed"
    };
    let body = if has_error { input::body(&a["error"]) } else { input::body(out) };
    let args = if agy { &a["toolCall"]["args"] } else { &a["tool_input"] };
    let name = external::identify(r.rules, txt(name), args, txt(cmd));
    let key = if agy {
        let Some(k) = agy_key(r, ev, id, a, &name)? else { return Ok(()) };
        k
    } else {
        txt(id).to_owned()
    };
    r.put(&key, &name, state, out["exit_code"].as_i64(), &body, None)
}
/// 事件队列仅传路径及小型连接句柄，定时扫描补漏。
enum Work {
    File(PathBuf),
    Client(UnixStream),
    Sweep,
}
/// 接收本机连接，不在监听线程解析日志。
fn listen(server: UnixListener, tx: mpsc::SyncSender<Work>) {
    for sock in server.incoming().flatten() {
        let _ = tx.try_send(Work::Client(sock));
    }
}
/// 定期核对文件，后台执行历史回填，避免堵塞实时队列。
fn recover(tx: mpsc::SyncSender<Work>) {
    loop {
        if let (Ok(conn), Ok(rules)) = (db::open(), Rules::load()) {
            for (a, d) in input::sources() {
                if input::walk(&conn, &rules, &d, a, 7).is_err() {
                    eprintln!("scan failed: {a}")
                }
            }
            let _ = archive::compact(&conn, false);
        }
        if tx.send(Work::Sweep).is_err() {
            break;
        }
        thread::sleep(Duration::from_secs(60));
    }
}
/// 监听日志目录，合并一次通知内的文件变化。
fn watch(tx: mpsc::SyncSender<Work>) -> Result<notify::RecommendedWatcher> {
    let mut w = notify::recommended_watcher(move |e: notify::Result<notify::Event>| {
        if let Ok(e) = e
            && !e.kind.is_access()
        {
            for p in e.paths {
                if p.extension().is_some_and(|v| v == "jsonl") {
                    let _ = tx.try_send(Work::File(p));
                }
            }
        }
    })?;
    for (_, d) in input::sources() {
        if d.exists() {
            w.watch(&d.canonicalize()?, RecursiveMode::Recursive)?
        }
    }
    Ok(w)
}
/// 处理单条事件；异常只影响当前样本。
fn process(conn: &rusqlite::Connection, rules: &Rules, w: Work) -> Result<()> {
    match w {
        Work::File(p) => {
            for (a, d) in input::sources() {
                if input::matches(&p, a)
                    && p.is_file()
                    && d.canonicalize().is_ok_and(|dir| p.starts_with(dir))
                {
                    input::scan(conn, rules, &p, a, 7)?
                }
            }
        }
        Work::Client(sock) => {
            let bytes = read_message(sock)?;
            if bytes.is_empty() {
                return Ok(());
            }
            hook(conn, rules, &bytes)?;
        }
        Work::Sweep => (),
    }
    Ok(())
}
/// 启动实时监听、历史扫描与事件循环。
fn worker(server: UnixListener, conn: rusqlite::Connection, rules: Rules) {
    let (tx, rx) = mpsc::sync_channel(256);
    let _watch = watch(tx.clone()).ok();
    let incoming = tx.clone();
    thread::spawn(move || listen(server, incoming));
    thread::spawn(move || recover(tx));
    for w in rx {
        if let Err(e) = process(&conn, &rules, w) {
            eprintln!(
                "采集事件未处理 {:?}",
                e.root_cause().downcast_ref::<std::io::Error>().map(|x| x.kind())
            )
        }
    }
}
/// 固定本地 API 只返回脱敏后的列表。
pub fn settings() -> Json<V> {
    Json(
        json!({"日志来源":"Codex · Claude Code · AGY","慢调用":"≥ 30 s","默认回填":"7 天","私有规则":Rules::load().map(|x|x.business.len()+x.feedback.len()).ok(),"反馈":"本地规则 · 无模型复盘","Hook 配置":config::status()}),
    )
}

/// 将固定白名单内的请求转换为参数化查询。
pub fn query_data(db: &rusqlite::Connection, q: &HashMap<String, String>) -> Result<V> {
    let get = |key: &str| q.get(key).map_or("", String::as_str);
    let page = q.get("page").map_or("issues", String::as_str);
    let offset = get("offset").parse::<u32>().unwrap_or(0);
    if page == "overview" {
        return db::overview(
            db,
            get("scope"),
            get("from").parse().unwrap_or(0),
            get("to").parse().unwrap_or(i64::MAX),
            get("filter"),
            get("kind"),
            (get("agent"), get("fp"), offset),
        );
    }
    if !matches!(page, "issues" | "tools" | "sessions" | "timeline") {
        return Ok(json!([]));
    }
    let scope = q.get("scope").map_or("all", String::as_str);
    db::paged(db, page, get("filter"), scope, offset)
}
/// 允许隔离测试使用独立端口，始终只绑定本机。
fn address() -> String {
    std::env::var("AGENT_SCOPE_PORT")
        .ok()
        .and_then(|v| v.parse::<u16>().ok())
        .map_or_else(|| ADDR.into(), |p| format!("127.0.0.1:{p}"))
}
/// 限制为本地回环地址，复用单个 worker 运行时。
pub fn serve() -> Result<()> {
    let conn = db::open()?;
    let rules = Rules::load()?;
    let addr = std::net::TcpListener::bind(address())?;
    addr.set_nonblocking(true)?;
    let path = root().join("run.sock");
    if path.exists() {
        fs::remove_file(&path)?
    }
    let sock = UnixListener::bind(path)?;
    thread::spawn(panel::warm);
    thread::spawn(move || worker(sock, conn, rules));
    tokio::runtime::Builder::new_multi_thread()
        .worker_threads(2)
        .enable_all()
        .build()?
        .block_on(async { axum::serve(tokio::net::TcpListener::from_std(addr)?, routes()).await })?;
    Ok(())
}
/// 拒绝跨站请求及 DNS 重绑定，不公开本机数据。
async fn check_host(req: axum::extract::Request, next: axum::middleware::Next) -> axum::response::Response {
    use axum::response::IntoResponse;
    let h = req.headers();
    if !h.get("host").is_some_and(|s| s == address().as_str())
        || h.get("origin").is_some_and(|s| s != format!("http://{}", address()).as_str())
    {
        return axum::http::StatusCode::FORBIDDEN.into_response();
    }
    next.run(req).await
}
/// 标记问题状态，新调用在时间晚于标记时自动重开。
async fn mark(Json([name, kind, state]): Json<[String; 3]>) -> Json<bool> {
    if !matches!(state.as_str(), "resolved" | "ignored" | "open") {
        return Json(false);
    }
    let saved = db::open()
        .and_then(|c| {
            Ok(c.execute("REPLACE INTO marks VALUES(?,?,?,?)", rusqlite::params![name, kind, state, now()])?)
        })
        .is_ok();
    if saved {
        panel::invalidate()
    }
    Json(saved)
}

/// 在已知会话根目录内补齐结束时可能漏掉的日志。
fn scan_file(db: &rusqlite::Connection, rules: &Rules, agent: &str, file: &Path) -> Result<()> {
    if file.is_file()
        && input::matches(file, agent)
        && input::sources().iter().any(|(k, d)| agent == *k && file.starts_with(d))
    {
        input::scan(db, rules, file, agent, 7)?;
    }
    Ok(())
}
/// 按客户端取出 ID、名称、命令和响应字段。
fn fields(a: &V, agy: bool) -> (&V, &V, &V, &V) {
    let c = &a["toolCall"];
    if agy {
        (&c["id"], &c["name"], &c["args"]["CommandLine"], &a["result"])
    } else {
        (&a["tool_use_id"], &a["tool_name"], &a["tool_input"]["command"], &a["tool_response"])
    }
}
/// 将 AGY 开始 ID 和完成步骤号对齐，防止额外计算一次调用。
fn agy_key(r: &Row, ev: &str, id: &V, a: &V, name: &str) -> Result<Option<String>> {
    if ev == "PreToolUse" {
        r.db.execute("INSERT OR IGNORE INTO starts VALUES(?,?,?)", rusqlite::params![r.s, txt(id), r.time])?;
        return Ok(None);
    }
    let step = format!("step-{}", a["stepIdx"]);
    let key = if a["stepIdx"].is_number() { &step } else { txt(id) };
    {
        r.db.execute("INSERT OR IGNORE INTO calls SELECT s,?3,t,?4,?5,'pending','unknown','',NULL FROM starts WHERE s=?1 AND id=?2",
            rusqlite::params![r.s,txt(id),key,r.turn,name])?;
        r.db.execute("DELETE FROM starts WHERE s=? AND id=?", [r.s, txt(id)])?;
    }
    Ok(Some(key.into()))
}
/// 读取一条有大小限制的消息；stop 只在私有套接字受理。
fn read_message(sock: UnixStream) -> Result<Vec<u8>> {
    // macOS 上客户端已退出时设置超时可能返回 EINVAL，此时继续读取已缓存数据。
    if let Err(e) = sock.set_read_timeout(Some(Duration::from_millis(100)))
        && e.kind() != std::io::ErrorKind::InvalidInput
    {
        return Err(e.into());
    }
    let mut bytes = vec![];
    sock.take((16 << 20) + 128).read_to_end(&mut bytes)?;
    if bytes.is_empty() {
        return Ok(bytes);
    }
    if bytes.starts_with(b"stop ") {
        std::process::exit(0)
    }
    Ok(bytes)
}
/// 绑定静态资源和本机 API。
fn routes() -> Router {
    Router::new()
        .route("/", get(async || Html(include_str!("../ui/index.html"))))
        .route("/tools", get(async || Html(include_str!("../ui/index.html"))))
        .route("/sessions", get(async || Html(include_str!("../ui/index.html"))))
        .route("/settings", get(async || Html(include_str!("../ui/index.html"))))
        .route("/issues/{key}", get(async || Html(include_str!("../ui/index.html"))))
        .route("/sessions/{key}", get(async || Html(include_str!("../ui/index.html"))))
        .route("/calls/{key}", get(async || Html(include_str!("../ui/index.html"))))
        .route("/api/calls/{key}", get(panel::call))
        .route("/app.js", get(async || ([("Content-Type", "text/javascript")], include_str!("../ui/app.js"))))
        .route("/api", get(panel::query).post(mark))
        .layer(axum::middleware::from_fn(check_host))
}

#[cfg(test)]
mod tests {
    use super::*;
    /// 业务响应与标准错误流必须同时保留，避免遗漏任一渠道。
    #[test]
    fn dual_stream() {
        let s = input::body(&json!({"stdout":"{\"status\":401}","stderr":"Token expired"}));
        assert_eq!(business(&Rules::default(), "demo", &s), "authentication");
        assert!(s.contains("Token expired"));
    }
    /// 仅 stderr 提供错误时依然能提取摘要，原始凭证不出现在明细和分组中。
    #[test]
    fn stderr_details() -> Result<()> {
        let db = rusqlite::Connection::open_in_memory()?;
        db.execute_batch(db::SCHEMA)?;
        db.execute_batch(archive::SCHEMA)?;
        for id in ["a", "b"] {
            let a = json!({"session_id":"demo","tool_use_id":id,"tool_name":"Bash","hook_event_name":"PostToolUse",
                "tool_input":{"command":"demo-cli"},"tool_response":{"exit_code":1,"stdout":"","stderr":"Permission denied, password=DEMO_PRIVATE"}});
            hook(&db, &Rules::default(), format!("claude {}\n{a}", now()).as_bytes())?;
        }
        let v = db::overview(&db, "all", 0, i64::MAX, "demo-cli", "exit 1", ("", "", 0))?;
        assert_eq!(v["rows"][0][9], "Permission denied");
        assert_eq!(v["errors"][0][4], 2);
        assert_eq!(v["errors"][0][5], 1);
        assert!(!v.to_string().contains("DEMO_PRIVATE"));
        Ok(())
    }
    /// 在内存中回放三种事件，验证退出码、业务错误、幂等与计时。
    #[test]
    fn adapters() -> Result<()> {
        let c = rusqlite::Connection::open_in_memory()?;
        c.execute_batch(db::SCHEMA)?;
        c.execute_batch(archive::SCHEMA)?;
        let rules = Rules::default();
        for agent in ["codex", "claude", "agy"] {
            for (i, event) in ["PreToolUse", "PostToolUse", "PostToolUse"].iter().enumerate() {
                let mut payload = json!({"session_id":"s","tool_use_id":"c","hook_event_name":event,"tool_input":{"command":"orders"},"tool_response":{"stdout":"HTTP 401","exit_code":0}});
                if agent == "agy" {
                    payload = json!({"conversationId":"s","toolCall":{"id":"c","name":"run_command","args":{"CommandLine":"orders"}},"hookEventName":event,"result":"HTTP 401"});
                    if i > 0 {
                        payload["stepIdx"] = json!(2)
                    }
                }
                hook(&c, &rules, format!("{agent} {}\n{payload}", 100 + i).as_bytes())?;
            }
        }
        let rows = db::list(&c, "sessions", "", "all")?;
        assert_eq!(rows.as_array().unwrap().len(), 3);
        assert!(rows.as_array().unwrap().iter().all(|r| r[6] == 1 && r[4] == "authentication"));
        Ok(())
    }
    /// 区分空结果、材料引用、取消与超时。
    #[test]
    fn signals() {
        assert_eq!(business(&Rules::default(), "cat", "HTTP 401"), "unknown");
        assert_eq!(execution(Some(1), "", "", "rg"), "no match");
        assert_eq!(execution(None, "failed", "timed out", "browser"), "timeout");
        assert_eq!(execution(None, "cancelled", "", "wait"), "cancelled");
        assert_eq!(feedback("如果认证失败"), "");
        assert_eq!(feedback("orders 不支持批量"), "batch limit?");
    }
}
