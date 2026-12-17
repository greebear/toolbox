use crate::*;
use regex::Regex;
use rusqlite::params;
use std::sync::LazyLock;

pub const AGE: i64 = 30 * 86_400_000;
const LIMIT: usize = 1024;
static STATUS: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r#"(?i)\b(?:HTTP(?:/[0-9.]+)?|status(?:[ _]code)?|response code)["' :=]+([45][0-9]{2})\b"#)
        .unwrap()
});
static FRAME: LazyLock<Regex> = LazyLock::new(|| {
    Regex::new(r#"(?im)(?:file "[^"\n]+\.(py)", line |(?:at |\()[^\n()]*?\.(js|ts|rs|go|java|rb|mjs|cjs):)([1-9][0-9]{0,6})\b"#).unwrap()
});

// 只输出预定义的诊断文案，不复制异常参数、请求正文、标识符或堆栈源码。
const REASONS: &[(&str, &str)] = &[
    ("(?s)denied.{0,120}classifier|classifier.{0,120}denied", "Action denied by permission classifier"),
    ("unexpected keyword argument", "Unexpected keyword argument"),
    ("keyerror:", "KeyError"),
    ("typeerror:", "TypeError"),
    ("valueerror:", "ValueError"),
    ("syntaxerror:", "SyntaxError"),
    ("takes at most [0-9]+ argument|too many arguments", "Too many arguments"),
    ("matched [0-9]+ elements|strict mode violation", "Multiple elements matched"),
    ("no (matching )?elements?|element (was )?not found", "Element not found"),
    ("unknown skill|skill not found", "Skill not found"),
    ("stale (snapshot|element|ref)|snapshot is stale", "Stale element reference"),
    ("invalid credentials|credentials expired|credentials not found", "Invalid or missing credentials"),
    ("user (has )?rejected|rejected by (the )?user|user denied", "Rejected by user"),
    ("interrupted by user|user interrupted", "Interrupted by user"),
    ("eacces|eperm", "Permission denied"),
    ("etimedout", "Timeout"),
    ("eaddrinuse|address already in use", "Address already in use"),
    ("broken pipe|epipe", "Broken pipe"),
    ("too many open files|emfile", "Too many open files"),
    ("invalid selector|invalid locator", "Invalid selector"),
    ("does not support|not implemented", "Unsupported operation"),
    ("expired session|session (has )?expired|登录过期", "Session expired"),
    ("failed to fetch|network error", "Network request failed"),
    ("not logged in|login required|未登录", "Login required"),
    ("token (?:has )?expired|expired token|令牌已过期", "Token expired"),
    ("invalid token|token is invalid|无效令牌", "Invalid token"),
    ("unauthorized|authentication failed|认证失败|鉴权失败", "Authentication failed"),
    ("permission denied|access denied|forbidden|权限不足|无权访问", "Permission denied"),
    ("too many requests|rate limit|限流", "Rate limit exceeded"),
    ("connection refused|econnrefused|拒绝连接", "Connection refused"),
    ("connection reset|econnreset", "Connection reset"),
    ("not connected|disconnected|连接断开|连接已断开", "Disconnected"),
    ("failed to connect|could not connect|unable to connect|无法连接", "Connection failed"),
    ("not running|未运行", "Service not running"),
    ("no tab|tab not found|找不到标签页", "Tab not found"),
    ("not visible|不可见", "Element not visible"),
    ("timed out|timeout|deadline exceeded|超时", "Timeout"),
    ("could not resolve|name or service not known|enotfound", "DNS resolution failed"),
    ("certificate verify failed|certificate has expired", "Certificate verification failed"),
    ("no space left", "No space left"),
    ("command not found|executable file not found|找不到命令", "Command not found"),
    ("no module named|modulenotfounderror|cannot find module", "Module not found"),
    ("no such file|filenotfounderror|enoent|文件不存在", "No such file or directory"),
    ("does not exist|不存在", "Resource does not exist"),
    ("not installed|未安装", "Not installed"),
    ("not found|找不到", "Not found"),
    (
        "unknown option|unrecognized arguments|unexpected argument|unknown flag|unknown command",
        "Unrecognized command or option",
    ),
    ("required arguments?|missing required|缺少必填", "Missing required argument"),
    ("invalid argument|invalid parameter|参数错误", "Invalid argument"),
    ("invalid (?:json|response)|jsondecodeerror|failed to parse json", "Invalid response format"),
    ("not supported|unsupported|不支持", "Unsupported operation"),
    ("not allowed|not permitted", "Operation not permitted"),
    ("not available|unavailable|不可用", "Unavailable"),
    ("bad gateway", "Bad gateway"),
    ("internal server error", "Internal server error"),
    ("syntaxerror|syntax error", "Syntax error"),
    ("typeerror|not a function", "Type error"),
    ("valueerror", "Value error"),
    ("keyerror", "Key error"),
    ("indexerror", "Index error"),
    ("cancelled|canceled|已取消", "Cancelled"),
    ("(?m)^usage:", "Command usage error"),
];
static MATCH: LazyLock<regex::RegexSet> = LazyLock::new(|| {
    regex::RegexSetBuilder::new(REASONS.iter().map(|r| r.0)).case_insensitive(true).build().unwrap()
});

/// 从结构化错误对象取诊断字段，忽略其他业务数据。
fn fields(v: &V, depth: u8, out: &mut String) {
    if depth > 4 || out.len() > 65536 {
        return;
    }
    if let Some(s) = v.as_str() {
        out.push_str(s);
        out.push('\n');
        return;
    }
    for key in [
        "error",
        "message",
        "detail",
        "reason",
        "description",
        "code",
        "type",
        "stderr",
        "stack",
        "traceback",
    ] {
        if let Some(item) = v.get(key) {
            fields(item, depth + 1, out)
        }
    }
}
/// 根据协议状态和错误字段生成受限文本，不向 SQLite 传递输入片段。
fn extract(out: &str) -> (String, String, String) {
    let mut text = String::new();
    let v = serde_json::from_str::<V>(out).unwrap_or_default();
    if v.is_object() {
        fields(&v, 0, &mut text)
    }
    let s = if v.is_object() { text.as_str() } else { out };
    let code = diagnostic_code(&v, s);
    let frame = FRAME
        .captures_iter(s)
        .take(2)
        .map(|c| {
            let ext = c.get(1).or_else(|| c.get(2)).unwrap().as_str().to_ascii_lowercase();
            format!("*.{ext}:{}", &c[3])
        })
        .collect::<Vec<_>>()
        .join(" → ");
    let msg = MATCH.matches(s).iter().next().map(|i| REASONS[i].1).unwrap_or("");
    (code, msg.into(), frame)
}
/// 只提取标准系统错误码和明确标注的退出码。
fn diagnostic_code(v: &V, s: &str) -> String {
    static OS: LazyLock<Regex> = LazyLock::new(|| {
        Regex::new(
            r"\b(EACCES|ENOENT|ETIMEDOUT|EPIPE|ECONNREFUSED|ECONNRESET|EPERM|ENOTFOUND|EMFILE|EADDRINUSE)\b",
        )
        .unwrap()
    });
    static EXIT: LazyLock<Regex> =
        LazyLock::new(|| Regex::new(r"(?im)^\s*exit code[: ]+([0-9]{1,3})\b").unwrap());
    let code = http(v, s);
    if !code.is_empty() {
        return code;
    }
    if let Some(m) = OS.find(s) {
        return m.as_str().into();
    }
    EXIT.captures(s).map(|c| format!("exit {}", &c[1])).unwrap_or_default()
}
/// 仅接受 4xx、5xx 协议错误，避免将任意数值标识符写入日志。
fn http(v: &V, s: &str) -> String {
    for obj in [v, &v["error"]] {
        for key in ["status", "status_code", "http_status", "statusCode"] {
            let n = obj[key].as_u64().or_else(|| txt(&obj[key]).parse().ok());
            if let Some(n @ 400..=599) = n {
                return format!("HTTP {n}");
            }
        }
    }
    STATUS.captures(s).map(|c| format!("HTTP {}", &c[1])).unwrap_or_default()
}
/// 非安全用途的稳定分组键，不包含原始报错或动态行号。
fn fingerprint(tool: &str, code: &str, msg: &str) -> String {
    let mut hash = 0xcbf29ce484222325u64;
    for b in format!("{tool}\0{code}\0{msg}").bytes() {
        hash = (hash ^ u64::from(b)).wrapping_mul(0x100000001b3);
    }
    format!("{hash:016x}")
}
/// 只对明确失败的调用提取摘要，重放不会用空错误覆盖已有详情。
pub fn save(r: &db::Row, id: &str, name: &str, l1: &str, l2: &str, out: &str) -> Result<()> {
    let failed =
        matches!(l1, "failed" | "timeout" | "interrupted") || l1.starts_with("exit ") && l1 != "exit 0";
    if r.time < now() - AGE || !failed && matches!(l2, "unknown" | "verified") {
        return Ok(());
    }
    let (mut code, msg, frame) = extract(out);
    if msg.is_empty() && code.is_empty() && frame.is_empty() {
        return Ok(());
    }
    if code.is_empty() && failed {
        code = l1.into()
    }
    if code.len() + msg.len() + frame.len() > LIMIT {
        return Ok(());
    }
    let fp = fingerprint(name, &code, &msg);
    let mut q=r.db.prepare_cached("INSERT INTO evidence VALUES(?1,?2,?3,?4,?5,?6,?7)
        ON CONFLICT(s,id) DO UPDATE SET code=excluded.code,msg=excluded.msg,frame=excluded.frame,fp=excluded.fp
        WHERE (excluded.msg!='')+(excluded.code LIKE 'HTTP %')+(excluded.frame!='') >= (msg!='')+(code LIKE 'HTTP %')+(frame!='')")?;
    q.execute(params![r.s, id, r.time, code, msg, frame, fp])?;
    Ok(())
}

/// 仅拼接匹配到的固定错误短语、协议码及脱敏栈位置，不复制任意参数。
pub fn snippet(out: &str) -> String {
    let (code, msg, frame) = extract(out);
    let mut parts = vec![code, msg, frame];
    let mut text = String::new();
    if let Ok(v @ V::Object(_)) = serde_json::from_str::<V>(out) {
        for field in ["ok", "success", "isError"] {
            if let Some(b) = v[field].as_bool()
                && b == (field == "isError")
            {
                parts.push(format!("{field}={b}"))
            }
        }
        fields(&v, 0, &mut text)
    } else {
        text.push_str(out)
    }
    for line in text.lines().filter(|s| s.len() < 2048).take(128) {
        for index in MATCH.matches(line).iter().take(3) {
            let reason = REASONS[index].1;
            if !parts.iter().any(|v| v == reason) {
                parts.push(reason.into())
            }
        }
        if parts.len() >= 6 {
            break;
        }
    }
    parts.retain(|p| !p.is_empty());
    if parts.is_empty() { "未识别到可安全展示的错误信息".into() } else { parts.join(" · ") }
}
#[cfg(test)]
mod tests {
    use super::*;
    /// 区分权限拦截、参数错误和仅有输出中的错误码。
    #[test]
    fn safe_signals() {
        assert_eq!(
            extract("Permission denied by classifier: DEMO_PRIVATE").1,
            "Action denied by permission classifier"
        );
        assert_eq!(extract("step 1: click takes at most 1 argument, got 4").1, "Too many arguments");
        assert_eq!(extract(r#"{"error":{"code":"ECONNREFUSED","detail":"DEMO_PRIVATE"}}"#).0, "ECONNREFUSED");
        assert_eq!(extract("Exit code 2\nDEMO_PRIVATE").0, "exit 2");
    }
}
