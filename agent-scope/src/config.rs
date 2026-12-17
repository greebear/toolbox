use crate::*;
use std::io::Write;
use std::os::unix::fs::OpenOptionsExt;

const START: &str = "<!-- agent-scope begin -->";
const END: &str = "<!-- agent-scope end -->";
const OLD_TIP: &str = "工具异常或能力不足时，在已有进度说明中简述工具名、问题及影响。";
const TIP: &str =
    "工具异常或能力不足时，在已有进度中简述实际工具名、问题及影响或已采取的措施。同类问题每轮一次。";
/// 只操作三个客户端的用户级配置，不改项目设置。
fn paths() -> [(&'static str, PathBuf, PathBuf); 3] {
    [
        ("codex", codex_dir().join("hooks.json"), codex_dir().join("AGENTS.md")),
        ("claude", home().join(".claude/settings.json"), home().join(".claude/CLAUDE.md")),
        ("agy", home().join(".gemini/config/hooks.json"), home().join(".gemini/config/rules/agent-scope.md")),
    ]
}
/// 只替换成对的托管标记。用户编辑过的提示需要手工合并。
fn prompt(s: &str, remove: bool) -> Result<String> {
    let block = format!("\n{START}\n{TIP}\n{END}\n");
    let mut next = s.replace(&block, "").replace(&format!("\n{START}\n{OLD_TIP}\n{END}\n"), "");
    anyhow::ensure!(!next.contains(START) && !next.contains(END), "反馈指令被编辑，请手动合并");
    if !remove {
        next.push_str(&block)
    }
    Ok(next)
}
/// 卸载时只移除自有命令，保留同组后加的其他处理器。
fn keep(row: &mut V, suffix: &str) -> bool {
    if txt(&row["command"]).ends_with(suffix) {
        return false;
    }
    if let Some(list) = row.get_mut("hooks").and_then(V::as_array_mut) {
        let old = list.len();
        list.retain(|h| !txt(&h["command"]).ends_with(suffix));
        return old == 0 || !list.is_empty();
    }
    true
}
/// 替换单个事件的托管条目，按客户端协议包装回调。
fn update(map: &mut serde_json::Map<String, V>, a: &str, ev: &str, exe: &str, enable: bool) -> Result<()> {
    if !enable && !map.contains_key(ev) {
        return Ok(());
    }
    let rows = map.entry(ev).or_insert(json!([])).as_array_mut().context("invalid matcher")?;
    let suffix = format!(" hook {a} # agent-scope");
    rows.retain_mut(|g| keep(g, &suffix));
    if enable {
        let handler = json!({"type":"command","command":format!("'{exe}'{suffix}")});
        rows.push(if a == "agy" && ev == "Stop" { handler } else { json!({"hooks":[handler]}) });
    }
    if rows.is_empty() {
        map.remove(ev);
    }
    Ok(())
}
/// 保留原有匹配器，仅处理本工具拥有的条目。
fn merge(a: &str, s: &str, remove: bool, enhanced: bool) -> Result<String> {
    let mut v = if s.is_empty() { json!({}) } else { serde_json::from_str::<V>(s)? };
    let obj = v.as_object_mut().context("invalid config")?;
    let group = if a == "agy" { "agent-scope" } else { "hooks" };
    let map = obj.entry(group).or_insert(json!({})).as_object_mut().context("invalid hooks")?;
    let exe = std::env::current_exe()?.to_string_lossy().replace('\'', "'\"'\"'");
    for ev in ["PreToolUse", "PostToolUse", "PostToolUseFailure", "Stop"] {
        if ev != "PostToolUseFailure" || a == "claude" {
            update(map, a, ev, &exe, !remove && (ev == "Stop" || enhanced))?;
        }
    }
    if map.is_empty() {
        obj.remove(group);
    }
    Ok(serde_json::to_string_pretty(&v)? + "\n")
}
/// 同目录写入并替换，限制文件权限。
fn write(p: &Path, s: &str) -> Result<()> {
    fs::create_dir_all(p.parent().unwrap())?;
    let tmp = p.with_extension(format!("scope-{}", std::process::id()));
    let mut f = fs::OpenOptions::new().create_new(true).write(true).mode(0o600).open(&tmp)?;
    f.write_all(s.as_bytes())?;
    f.sync_all()?;
    fs::rename(tmp, p)?;
    Ok(())
}
/// 预检单个文件，只返回需要应用的修改。
fn plan(a: &str, p: &Path, md: bool, remove: bool, enhanced: bool) -> Result<Option<(String, String)>> {
    anyhow::ensure!(!p.is_symlink(), "链接配置请手动合并");
    let old = if p.exists() { fs::read_to_string(p)? } else { String::new() };
    if remove && !old.contains(if md { START } else { "# agent-scope" }) {
        return Ok(None);
    }
    let new = if md { prompt(&old, remove)? } else { merge(a, &old, remove, enhanced)? };
    Ok((new != old).then_some((old, new)))
}
/// 备份所有待改文件，按客户端和文件类型区分；失败时恢复已修改内容。
fn apply(changes: Vec<(String, PathBuf, String, String)>) -> Result<()> {
    let backup = root().join(format!("backup-{}", now()));
    for (key, p, old, _) in &changes {
        if p.exists() {
            write(&backup.join(key), old)?
        }
    }
    for (i, (_, p, _, new)) in changes.iter().enumerate() {
        if let Err(e) = write(p, new) {
            for (key, file, old, _) in &changes[..i] {
                if backup.join(key).exists() { write(file, old)? } else { fs::remove_file(file)? }
            }
            return Err(e);
        }
    }
    Ok(())
}
/// 先验证所有输入，卸载不覆盖后续用户修改。
pub fn setup(remove: bool, dry: bool, enhanced: bool) -> Result<()> {
    let mut changes = vec![];
    for (a, config, md) in paths() {
        for (n, p) in [config, md].into_iter().enumerate() {
            if let Some((old, new)) = plan(a, &p, n == 1, remove, enhanced)? {
                let key = format!("{a}-{}", if n == 0 { "hooks" } else { "feedback" });
                println!("{key}");
                changes.push((key, p, old, new));
            }
        }
    }
    if !dry {
        apply(changes)?
    }
    Ok(())
}
/// 汇总本工具管理的配置状态，不返回用户设置内容。
pub fn status() -> String {
    paths()
        .iter()
        .map(|(a, p, _)| {
            let body = fs::read_to_string(p).unwrap_or_default();
            let count = body.matches(&format!(" hook {a} # agent-scope")).count();
            format!(
                "{a} {}",
                match count {
                    0 => "未配置",
                    1 => "标准",
                    _ => "增强",
                }
            )
        })
        .collect::<Vec<_>>()
        .join(" · ")
}
