use crate::*;
use regex::Regex;
use std::sync::LazyLock;

type Patterns = Vec<(String, Regex, String)>;
const BUSINESS: &[&str] = &[
    "authentication",
    "permission",
    "rate_limit",
    "upstream",
    "request_error",
    "business_error",
    "partial",
    "verified",
];
const FEEDBACK: &[&str] = &[
    "fallback reported",
    "batch limit?",
    "docs?",
    "incomplete?",
    "auth reported",
    "permission reported",
    "timeout reported",
    "failure reported",
];

#[derive(Default)]
pub struct Rules {
    pub business: Patterns,
    pub aliases: std::collections::HashMap<String, Vec<String>>,
    pub feedback: Patterns,
}
/// 仅读取用户数据目录的可选文件，拒绝链接并隐藏解析错误中的私有文本。
pub fn private_file(file: &str) -> Result<Option<Vec<u8>>> {
    let p = root().join(file);
    if !p.try_exists()? {
        return Ok(None);
    }
    anyhow::ensure!(p.symlink_metadata()?.is_file(), "{file} 必须是普通文件");
    Ok(Some(fs::read(p)?))
}
/// 预编译工具专用规则，仅允许公开的分类名进入数据库。
fn patterns(file: &str, allowed: &[&str]) -> Result<Patterns> {
    let Some(data) = private_file(file)? else { return Ok(vec![]) };
    let list: Vec<[String; 3]> =
        serde_json::from_slice(&data).map_err(|_| anyhow::anyhow!("{file} 格式错误"))?;
    let mut out = vec![];
    for (i, [tool, pat, kind]) in list.into_iter().enumerate() {
        let n = i + 1;
        anyhow::ensure!(allowed.contains(&kind.as_str()), "{file} 第 {n} 条分类无效");
        let re = Regex::new(&pat).map_err(|_| anyhow::anyhow!("{file} 第 {n} 条正则无效"))?;
        out.push((tool, re, kind));
    }
    Ok(out)
}
impl Rules {
    /// 解析复合命令中显式配置的单个工具名，避免匹配搜索材料。
    pub fn resolve(&self, raw: &str, cmd: &str) -> String {
        let simple = tool(raw, cmd);
        if simple != "shell" || !cmd.contains(';') {
            return simple;
        }
        let mut hit = None;
        for (name, _, _) in &self.business {
            if !cmd.split(|c: char| !c.is_ascii_alphanumeric() && !"-_.".contains(c)).any(|s| s == name) {
                continue;
            }
            if hit.is_some_and(|old| old != name) {
                return simple;
            }
            hit = Some(name);
        }
        hit.cloned().unwrap_or(simple)
    }
    /// 从本地数组加载工具名、正则和错误类别；无效配置阻止启动。
    pub fn load() -> Result<Self> {
        let aliases = match private_file("aliases.json")? {
            Some(data) => {
                serde_json::from_slice(&data).map_err(|_| anyhow::anyhow!("aliases.json 格式错误"))?
            }
            None => Default::default(),
        };
        Ok(Self {
            business: patterns("rules.json", BUSINESS)?,
            aliases,
            feedback: patterns("feedback.json", FEEDBACK)?,
        })
    }
}
/// 返回不含命令参数的工具名，读取文件和搜索结果不作为业务证据。
pub fn tool(raw: &str, cmd: &str) -> String {
    if cmd.split_whitespace().next().is_some_and(|x| x.contains('=')) {
        return "shell".into();
    }
    let mut parts = cmd.split_whitespace();
    let mut name = parts.next().unwrap_or(raw);
    if matches!(name, "python" | "python3" | "bash" | "sh" | "node" | "env") {
        name = parts.next().unwrap_or(name)
    }
    let id = name.rsplit('/').next().unwrap_or(raw).trim_matches(['"', '\'']);
    if id.len() > 64
        || !id.chars().all(|x| x.is_ascii_alphanumeric() || "-_.".contains(x))
        || id.starts_with('-')
    {
        return "shell".into();
    }
    id.to_owned()
}
static ERR: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r"(?im)^\s*(?:error[: ]+)?(?:HTTP(?:/[\d.]+)?\s+|status code[: ]+)(401|403|429|5\d\d)\b")
        .unwrap()
});
static TIME: LazyLock<Regex> =
    LazyLock::new(|| Regex::new(r"(?i)timed out|deadline exceeded|timeouterror|超时").unwrap());
const READERS: &[&str] = &[
    "cat",
    "rg",
    "grep",
    "sed",
    "head",
    "tail",
    "echo",
    "printf",
    "less",
    "read_file",
    "Read",
    "Grep",
    "shell",
];
/// 根据结构化响应或定向匹配判定业务状态，缺证据不推定成功。
pub fn business(rules: &Rules, name: &str, out: &str) -> String {
    if READERS.contains(&name) {
        return "unknown".into();
    }
    for (t, re, k) in &rules.business {
        if t == name && re.is_match(out) {
            return k.clone();
        }
    }
    response(out)
}
/// 解析通用协议的显式成功与失败信号。
fn response(out: &str) -> String {
    let obj = serde_json::from_str::<V>(out).unwrap_or_default();
    for node in [&obj, &obj["error"], &obj["response"], &obj["response"]["error"]] {
        if let Some(kind) = protocol(node) {
            return kind.into();
        }
    }
    if let Some(code) = ERR.captures(out).and_then(|c| c[1].parse().ok()).and_then(http_kind) {
        return code.into();
    }
    outcome(&obj).into()
}
/// 只解释协议状态字段，普通业务 code 不按 HTTP 猜测。
fn protocol(v: &V) -> Option<&'static str> {
    for k in ["status", "status_code", "statusCode", "http_status"] {
        if let Some(kind) = v[k].as_u64().or_else(|| txt(&v[k]).parse().ok()).and_then(http_kind) {
            return Some(kind);
        }
    }
    match txt(&v["error"]["code"]) {
        "UNAUTHENTICATED" | "UNAUTHORIZED" => Some("authentication"),
        "FORBIDDEN" | "PERMISSION_DENIED" => Some("permission"),
        "RATE_LIMITED" | "TOO_MANY_REQUESTS" => Some("rate_limit"),
        _ => None,
    }
}
/// 按 HTTP 失败类型归类，2xx 无法证明业务成功。
fn http_kind(code: u64) -> Option<&'static str> {
    Some(match code {
        401 => "authentication",
        403 => "permission",
        429 => "rate_limit",
        500..=599 => "upstream",
        400..=499 => "request_error",
        _ => return None,
    })
}
/// 仅使用明示结果，部分失败优先于成功标志。
fn outcome(v: &V) -> &'static str {
    let ok = v["success"] == true || v["ok"] == true;
    let failed = v["failed_count"].as_u64().unwrap_or(0) > 0;
    let state = txt(&v["status"]).to_ascii_lowercase();
    if state == "partial_success" || (failed && (ok || v["success_count"].as_u64().unwrap_or(0) > 0)) {
        return "partial";
    }
    let err = &v["error"];
    if v["success"] == false
        || v["ok"] == false
        || v["isError"] == true
        || matches!(state.as_str(), "rejected" | "denied" | "failed")
        || err == true
        || !txt(err).trim().is_empty()
        || err["message"].is_string() && !txt(&err["message"]).is_empty()
        || err["code"].as_i64().is_some_and(|n| n != 0)
    {
        return "business_error";
    }
    if ok && !failed { "verified" } else { "unknown" }
}
/// 把执行证据归类，非零退出与业务失败独立。
pub fn execution(code: Option<i64>, state: &str, out: &str, name: &str) -> String {
    match (code, state) {
        (_, "interrupted" | "killed" | "terminated") => "interrupted".into(),
        (_, "cancelled" | "canceled" | "declined") => "cancelled".into(),
        (Some(124), _) | (_, "timeout") => "timeout".into(),
        (Some(1), _) if matches!(name, "rg" | "grep") => "no match".into(),
        (Some(0), _) => "exit 0".into(),
        (_, "failed" | "ERROR") if TIME.is_match(out) => "timeout".into(),
        (Some(n), _) => format!("exit {n}"),
        (_, "failed" | "ERROR") => "failed".into(),
        (_, "completed" | "DONE") => "completed".into(),
        _ => "unknown".into(),
    }
}
/// 跳过条件句、假设、示例和疑问。
pub fn hypothetical(s: &str) -> bool {
    ["如果", "假如", "假设", "例如", "示例", "比如", "？", "?", "若出现", "可能会", "以防", "if "]
        .iter()
        .any(|m| s.contains(m))
}
/// 排除否定、计划与假设，对内置和自定义规则均生效。
pub fn ignore_feedback(s: &str) -> bool {
    let has = |a: &[&str]| a.iter().any(|w| s.contains(w));
    hypothetical(s)
        || has(&[
            "并未",
            "并非",
            "没有",
            "未出现",
            "不是",
            "计划",
            "准备",
            "将改用",
            "会改用",
            "未改用",
            "无异常",
            "未超时",
            "不会",
            "可能",
            "did not ",
            "does not fail",
            "no error",
            "not a failure",
            "not denied",
            "would switch",
            "for example",
            "模拟",
            "测试用例",
        ])
}
/// 只生成固定标签，不将模型原文写进数据库。
pub fn feedback(s: &str) -> &'static str {
    let has = |a: &[&str]| a.iter().any(|w| s.contains(w));
    if ignore_feedback(s) {
        return "";
    }
    if has(&["已切换", "已改用", "被迫改用", "switched to", "fell back to"]) {
        "fallback reported"
    } else if has(&["不支持批量", "无法批量", "只能逐条", "no batch support", "does not support batch"])
    {
        "batch limit?"
    } else if has(&["文档过期", "示例已过期", "outdated documentation"]) {
        "docs?"
    } else if has(&["结果不完整", "数据不全", "incomplete results"]) {
        "incomplete?"
    } else if has(&[
        "认证失败",
        "认证错误",
        "鉴权失败",
        "认证未通过",
        "登录已过期",
        "authentication failed",
        "authentication error",
        "unauthorized",
        "认证已失效",
    ]) {
        "auth reported"
    } else if has(&["权限不足", "无权访问", "permission denied"]) {
        "permission reported"
    } else if has(&["请求超时", "调用超时", "连接超时", "执行超时", "timed out"]) {
        "timeout reported"
    } else if has(&[
        "调用失败",
        "tool failed",
        "request failed",
        "无法使用",
        "连接被拒绝",
        "执行失败",
        "连接失败",
        "请求失败",
        "无法连接",
        "暂不可用",
        "不可用",
        "未安装",
        "command not found",
    ]) {
        "failure reported"
    } else {
        ""
    }
}

#[cfg(test)]
mod checks {
    use super::*;
    /// 混合结果和嵌套失败不应误报成功，也不猜测任意业务码。
    #[test]
    fn nested() {
        for (body, want) in [
            (r#"{"error":{"statusCode":"403"}}"#, "permission"),
            (r#"{"success":true,"data":{"error":"example"}}"#, "verified"),
            (r#"{"success":true,"failed_count":2}"#, "partial"),
            (r#"{"code":401,"message":"object"}"#, "unknown"),
            (r#"{"error":{"code":"UNAUTHENTICATED"}}"#, "authentication"),
            (r#"{"ok":false}"#, "business_error"),
            (r#"{"error":null}"#, "unknown"),
        ] {
            assert_eq!(response(body), want, "{body}");
        }
    }
    /// 区分中断和主动取消，过滤英文假设与否定。
    #[test]
    fn interrupted() {
        assert_eq!(execution(None, "interrupted", "", "demo"), "interrupted");
        assert_eq!(execution(None, "cancelled", "", "demo"), "cancelled");
        assert_eq!(feedback("demo did not time out or fail: permission denied"), "");
        assert_eq!(feedback("demo returned incomplete results"), "incomplete?");
    }
}
