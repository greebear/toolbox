//! 面板复用只读连接与响应，按数据库版本、配置及过期时间失效。
use crate::*;
use axum::{
    body::Bytes,
    response::{IntoResponse, Response},
};
use rusqlite::Connection;
use std::{collections::HashMap, sync::Mutex};
type Args = HashMap<String, String>;
static PANEL: Mutex<Option<Panel>> = Mutex::new(None);
struct Panel {
    db: Connection,
    version: i64,
    checked: std::time::Instant,
    generation: i64,
    expires: i64,
    config: Vec<Option<std::time::SystemTime>>,
    cache: HashMap<Vec<(String, String)>, Bytes>,
    keys: HashMap<String, (String, String)>,
}
/// 用复合标识生成不暴露原始调用 ID 的短链接。
pub fn key(name: &str, id: &str) -> String {
    blake3::hash(format!("{name}\0{id}").as_bytes()).to_hex()[..32].into()
}
/// 解析可选的面板参数。
fn arg<'a>(q: &'a Args, k: &str) -> &'a str {
    q.get(k).map_or("", String::as_str)
}
impl Panel {
    /// 初始化连接，索引在首次请求时载入。
    fn new() -> Result<Self> {
        Ok(Self {
            db: db::open()?,
            version: -1,
            checked: std::time::Instant::now(),
            generation: -1,
            expires: 0,
            cache: HashMap::new(),
            keys: HashMap::new(),
            config: vec![],
        })
    }
    /// 仅在数据改变后更新索引和匿名链接。
    fn refresh(&mut self) -> Result<()> {
        let dir = root();
        let config = ["tools.json", "aliases.json", "feedback.json", "rules.json"]
            .map(|s| fs::metadata(dir.join(s)).and_then(|m| m.modified()).ok())
            .to_vec();
        if config != self.config {
            self.db.execute_batch("DROP TABLE IF EXISTS temp.tool_groups;")?;
            self.cache.clear();
            self.config = config
        }
        let version = self.db.prepare_cached("PRAGMA data_version")?.query_row([], |r| r.get(0))?;
        if self.version == version && now() < self.expires {
            return Ok(());
        }
        let generation = self.db.query_row("SELECT generation FROM revision", [], |r| r.get(0))?;
        let full = self.generation != generation;
        if full {
            archive::snapshot(&self.db)?;
        } else {
            archive::update(&self.db)?;
        }
        self.db.execute("DELETE FROM temp.evidence WHERE t<?", [now() - evidence::AGE])?;
        self.expires = self
            .db
            .query_row("SELECT coalesce(min(t),?1) FROM temp.evidence", [now()], |r| r.get::<_, i64>(0))?
            + evidence::AGE;
        self.reindex(full)?;
        self.generation = generation;
        self.db.execute_batch("DROP TABLE IF EXISTS temp.tool_groups;")?;
        self.cache.clear();
        self.version = version;
        Ok(())
    }
    /// 构建会话、工具和单次调用的稳定查找表。
    fn reindex(&mut self, full: bool) -> Result<()> {
        if full {
            self.keys.clear()
        }
        let mut q = self.db.prepare(if full {
            "SELECT s,id,name FROM calls"
        } else {
            "SELECT s,id,name FROM main.calls"
        })?;
        let mut rows = q.query([])?;
        while let Some(r) = rows.next()? {
            let (s, id, name) = (r.get_ref(0)?.as_str()?, r.get_ref(1)?.as_str()?, r.get_ref(2)?.as_str()?);
            self.keys.insert(key(s, id), (s.into(), id.into()));
            self.keys.entry(key("session", s)).or_insert_with(|| (s.into(), String::new()));
            self.keys.entry(key("tool", name)).or_insert_with(|| (name.into(), String::new()));
        }
        Ok(())
    }
    /// 只给前端扩展行增加匿名链接，保持旧接口列顺序。
    fn render(&self, q: &Args) -> Result<V> {
        let mut args = q.clone();
        if let Some(k) = q.get("key") {
            let (name, id) = self.keys.get(k).context("missing")?;
            anyhow::ensure!(id.is_empty());
            args.insert("filter".into(), name.clone());
        }
        if arg(q, "page") == "signals" {
            return diagnosis::signals(&self.db, q);
        }
        let mut v = service::query_data(&self.db, &args)?;
        let page = arg(q, "page");
        if page == "overview" {
            links(&mut v["rows"], "call");
            links(&mut v["issues"], "tool");
            links(&mut v["tools"], "tool");
        } else if page == "timeline" {
            links(&mut v, "call")
        } else if page == "tools" {
            links(&mut v, "tool")
        }
        Ok(v)
    }
    /// 有界响应缓存，不缓存按需读取的报错。
    fn get(&mut self, mut q: Args) -> Result<Bytes> {
        let epoch = std::time::Instant::now();
        self.refresh()?;
        self.checked = epoch;
        normalize(&mut q);
        if arg(&q, "page") == "signals" {
            let minute = (now() / 60000).to_string();
            self.cache.retain(|args, _| !args.iter().any(|(k, v)| k == "minute" && v != &minute));
            q.insert("minute".into(), minute);
        }
        let mut args = q.clone().into_iter().collect::<Vec<_>>();
        args.sort();
        if let Some(body) = self.cache.get(&args) {
            return Ok(body.clone());
        }
        let body = Bytes::from(serde_json::to_vec(&self.render(&q)?)?);
        if self.cache.len() >= 64 {
            self.cache.clear()
        }
        if body.len() < 512 * 1024 {
            self.cache.insert(args, body.clone());
        }
        Ok(body)
    }
}
/// 保留原有列，追加稳定的导航键。
fn links(data: &mut V, kind: &str) {
    if let Some(rows) = data.as_array_mut() {
        for row in rows {
            let Some(r) = row.as_array_mut() else { continue };
            if kind == "call" {
                r.push(json!(key("session", txt(&r[0]))));
                r.push(json!(key(txt(&r[0]), txt(&r[7]))));
            } else {
                r.push(json!(key(kind, txt(&r[0]))))
            }
        }
    }
}
/// 取出一次调用的结构化证据，随后在锁外读取本机日志。
fn single(k: &str) -> Result<V> {
    let mut guard = PANEL.lock().map_err(|_| anyhow::anyhow!("busy"))?;
    if guard.is_none() {
        *guard = Some(Panel::new()?)
    }
    let panel = guard.as_mut().context("panel")?;
    panel.refresh()?;
    let (s, id) = panel.keys.get(k).context("missing")?;
    let raw:String=panel.db.query_row("SELECT json_array(s,c.t,name,l1,l2,l3,ms,id,code,msg,frame,fp) FROM calls c LEFT JOIN evidence USING(s,id) WHERE s=? AND id=?",[s,id],|r|r.get(0))?;
    let mut row: V = serde_json::from_str(&raw)?;
    row.as_array_mut().context("row")?.push(json!(key("session", s)));
    let mut detail = diagnosis::context(&panel.db, &row)?;
    detail["comparison"] = diagnosis::comparison(&panel.db, &row)?;
    let n: i64 = panel.db.query_row(
        "SELECT count(*) FROM calls WHERE s=?1 AND (t>?2 OR (t=?2 AND id<?3))",
        rusqlite::params![s, row[1].as_i64(), id],
        |r| r.get(0),
    )?;
    detail["offset"] = json!(n / 500 * 500);
    detail["row"] = row;
    Ok(detail)
}
/// 详情禁止浏览器缓存，不允许请求传入文件路径。
pub async fn call(axum::extract::Path(k): axum::extract::Path<String>) -> Response {
    let result = tokio::task::spawn_blocking(move || -> Result<V> {
        let mut d = single(&k)?;
        d["message"] = json!(input::diagnostic(&d["row"]));
        d["advice"] = json!(diagnosis::advice(&d["row"]));
        Ok(d)
    })
    .await;
    match result {
        Ok(Ok(v)) => ([("Cache-Control", "no-store")], axum::Json(v)).into_response(),
        _ => axum::http::StatusCode::NOT_FOUND.into_response(),
    }
}
/// 合并相同筛选条件，移除不参与查询的参数。
fn normalize(q: &mut Args) {
    if !matches!(arg(q, "page"), "overview" | "signals") || arg(q, "from") == "0" {
        q.remove("from");
    }
    q.retain(|k, v| !v.is_empty() && !(k == "offset" && v == "0"));
}
/// 同一帧内重复请求直接复用内存响应，不在线程池重复校验磁盘版本。
fn recent(q: &mut Args) -> Option<Bytes> {
    let guard = PANEL.try_lock().ok()?;
    let p = guard.as_ref()?;
    if p.checked.elapsed().as_millis() >= 16 || now() >= p.expires || arg(q, "page") == "signals" {
        return None;
    }
    normalize(q);
    let mut args = q.clone().into_iter().collect::<Vec<_>>();
    args.sort();
    p.cache.get(&args).cloned()
}
/// 写入完成后立即使当前帧过期，下一次请求重新检查数据库版本。
pub fn invalidate() {
    if let Ok(mut guard) = PANEL.lock()
        && let Some(p) = guard.as_mut()
    {
        p.cache.clear()
    }
}
/// 无浏览器缓存的 JSON 响应。
fn reply(body: Bytes) -> Response {
    ([("Content-Type", "application/json"), ("Cache-Control", "no-store")], body).into_response()
}
/// SQLite 读取与解压不占用网络运行时。
pub async fn query(axum::extract::Query(mut q): axum::extract::Query<Args>) -> Response {
    if arg(&q, "page") == "settings" {
        return service::settings().into_response();
    }
    if let Some(body) = recent(&mut q) {
        return reply(body);
    }
    let result = tokio::task::spawn_blocking(move || -> Result<Bytes> {
        let mut guard = PANEL.lock().map_err(|_| anyhow::anyhow!("busy"))?;
        if guard.is_none() {
            *guard = Some(Panel::new()?)
        }
        guard.as_mut().context("panel")?.get(q)
    })
    .await;
    match result {
        Ok(Ok(body)) => reply(body),
        _ => axum::Json(json!({"error":"query failed"})).into_response(),
    }
}

/// 在浏览器首次访问前预热索引和默认概览。
pub fn warm() {
    let Some(midnight) = chrono::Local::now()
        .date_naive()
        .and_hms_opt(0, 0, 0)
        .and_then(|d| (d - chrono::Duration::days(6)).and_local_timezone(chrono::Local).earliest())
    else {
        return;
    };
    let q = Args::from([
        ("scope".into(), "external".into()),
        ("page".into(), "overview".into()),
        ("from".into(), midnight.timestamp_millis().to_string()),
    ]);
    preload(q);
    for page in ["tools", "timeline", "overview"] {
        preload(Args::from([("scope".into(), "external".into()), ("page".into(), page.into())]))
    }
}
/// 每次预热后释放连接，允许新的交互请求插队。
fn preload(q: Args) {
    let Ok(mut panel) = PANEL.lock() else { return };
    if panel.is_none() {
        *panel = Panel::new().ok()
    }
    if let Some(cache) = panel.as_mut() {
        let _ = cache.get(q);
    }
}
