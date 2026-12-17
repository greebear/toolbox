use crate::*;

/// 仅保留工具标识符，不将参数或完整文件路径当作名称。
fn valid(s: &str) -> bool {
    !s.is_empty() && s.len() <= 128 && s.bytes().all(|b| b.is_ascii_alphanumeric() || b"_-.@:".contains(&b))
}

/// 标明 MCP 来源，已有原生命名空间的客户端沿用原名。
pub fn mcp(server: &str, name: &str) -> String {
    if valid(server) && valid(name) { format!("mcp__{server}__{name}") } else { tool(name, "") }
}

/// 从显式调用字段识别技能与协议工具，其他调用按普通命令处理。
pub fn identify(rules: &Rules, raw: &str, input: &V, cmd: &str) -> String {
    let skill = txt(&input["skill"]);
    if matches!(raw, "Skill" | "skill") && valid(skill) {
        return format!("skill:{skill}");
    }
    if raw == "call_mcp_tool" {
        return mcp(txt(&input["ServerName"]), txt(&input["ToolName"]));
    }
    if raw.starts_with("mcp_") && valid(raw) {
        return raw.into();
    }
    script(cmd).unwrap_or_else(|| rules.resolve(raw, cmd))
}

/// 只检查实际执行位置，读文档、搜索脚本或输出路径均不计作技能执行。
fn script(cmd: &str) -> Option<String> {
    let mut words = cmd.split_whitespace();
    let first = words.next()?;
    let program = first.rsplit('/').next()?;
    let file = match program {
        "uv-python" | "python" | "python3" | "node" | "bash" | "sh" | "deno" | "ruby" => words.next()?,
        _ => first,
    };
    let path = file.trim_matches(['"', '\'']);
    let (_, tail) = path.rsplit_once("/skills/")?;
    let (skill, rest) = tail.split_once('/')?;
    let (dir, name) = rest.split_once('/')?;
    if matches!(dir, "scripts" | "bin") && valid(skill) && valid(name) {
        return Some(format!("script:{skill}/{name}"));
    }
    None
}

/// 已配置的 CLI、工具专用规则和别名均可声明外部工具。
fn configured() -> Result<std::collections::HashSet<String>> {
    let mut names: std::collections::HashSet<String> = match model::private_file("tools.json")? {
        None => Default::default(),
        Some(data) => serde_json::from_slice(&data).map_err(|_| anyhow::anyhow!("tools.json 格式错误"))?,
    };
    let rules = Rules::load()?;
    names.extend(rules.aliases.into_keys());
    names.extend(rules.business.into_iter().chain(rules.feedback).map(|r| r.0));
    Ok(names)
}

/// 客户端内部服务也可能使用 MCP 协议，默认排除这类调用。
fn group(name: &str, configured: bool) -> Option<&'static str> {
    let native = [
        "codex_app",
        "codex_apps",
        "cua_repl",
        "node_repl",
        "ccd_session",
        "computer-use",
        "cmux-cua",
        "Claude_Browser",
        "claude-in-chrome",
    ];
    let server = name.strip_prefix("mcp__").and_then(|v| v.split_once("__")).map(|v| v.0);
    if name.starts_with("skill:") {
        Some("skill")
    } else if name.starts_with("script:") {
        Some("script")
    } else if name.starts_with("mcp_") {
        (configured || !server.is_some_and(|s| native.contains(&s))).then_some("mcp")
    } else {
        configured.then_some("cli")
    }
}

/// 从工具索引选择本页允许的名称，避免先截断高频内置调用再过滤。
pub fn selection(db: &rusqlite::Connection, scope: &str) -> Result<Option<String>> {
    if scope == "all" {
        return Ok(None);
    }
    let ready: bool =
        db.query_row("SELECT EXISTS(SELECT 1 FROM sqlite_temp_master WHERE name='tool_groups')", [], |r| {
            r.get(0)
        })?;
    if !ready {
        build_groups(db)?
    }
    Ok(Some(db.query_row(
        "SELECT json_group_array(name) FROM tool_groups WHERE ?1='external' OR kind=?1",
        [scope],
        |r| r.get(0),
    )?))
}
/// 同一数据和规则版本的所有面板共用分类。
fn build_groups(db: &rusqlite::Connection) -> Result<()> {
    let names = configured()?;
    db.execute_batch("CREATE TEMP TABLE tool_groups(name TEXT PRIMARY KEY,kind TEXT)")?;
    let mut insert = db.prepare("INSERT INTO tool_groups VALUES(?,?)")?;
    let mut stmt = db.prepare("SELECT DISTINCT name FROM calls")?;
    for item in stmt.query_map([], |r| r.get::<_, String>(0))? {
        let n = item?;
        if let Some(kind) = group(&n, names.contains(&n)) {
            insert.execute([&n, kind])?;
        }
    }
    Ok(())
}
