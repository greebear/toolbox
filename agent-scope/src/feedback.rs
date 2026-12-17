use crate::*;
use db::Row;
use rusqlite::params;

/// 仅解析公开正文，跳过引用、代码和描述假设的句子。
pub fn notes(r: &Row, text: &str) -> Result<()> {
    if r.turn.is_empty() {
        return Ok(());
    }
    let mut fence = None;
    for line in text.lines().map(str::trim) {
        if let Some(mark) = ["~~~", "\x60\x60\x60"].into_iter().find(|m| line.starts_with(m)) {
            if fence.is_none() {
                fence = Some(mark)
            } else if fence == Some(mark) {
                fence = None
            }
            continue;
        }
        if fence.is_some() || line.starts_with(['>', '|']) {
            continue;
        }
        for sentence in line.split(". ").flat_map(|piece| piece.split(['。', '；', '！', ';', '!'])) {
            if sentence.len() <= 1200 && !hypothetical(sentence) {
                clauses(r, sentence)?;
            }
        }
    }
    Ok(())
}
const SWITCH: &[&str] = &["已改用", "已切换", "被迫改用", "switched to", "fell back to"];
/// 同一句中的备用工具不能继承前一个工具的错误。
fn clauses(r: &Row, s: &str) -> Result<()> {
    let mut previous = "";
    let mut parts = s.split(['，', ',']).map(str::trim).peekable();
    while let Some(part) = parts.next() {
        let lower = part.to_ascii_lowercase();
        let subject = previous;
        previous = part;
        if ignore_feedback(&lower) {
            previous = "";
            continue;
        }
        let Some((id, mut label)) = classify(r, part, &lower)? else {
            if !subject.is_empty()
                && ["它", "该工具", "it ", "which "].iter().any(|k| lower.starts_with(k))
                && !feedback(&lower).is_empty()
            {
                let joint = format!("{subject} {part}");
                if let Some((id, label)) = classify(r, &joint, &joint.to_ascii_lowercase())? {
                    save_label(r, &id, label)?;
                }
            }
            continue;
        };
        if parts.peek().is_some_and(|p| SWITCH.iter().any(|m| p.to_ascii_lowercase().starts_with(m))) {
            label = "fallback reported";
            parts.next();
        }
        save_label(r, &id, label)?;
    }
    Ok(())
}
/// 仅写固定标签，保留明确的降级反馈。
fn save_label(r: &Row, id: &str, label: &str) -> Result<()> {
    r.db.execute(
        "UPDATE calls SET l3=?3 WHERE s=?1 AND id=?2 AND l3!='fallback reported'",
        params![r.s, id, label],
    )?;
    Ok(())
}
/// 先按文本预筛，再检查同轮工具归属，私有正则匹配原始大小写。
fn classify<'a>(r: &'a Row, part: &str, lower: &str) -> Result<Option<(String, &'a str)>> {
    let generic = feedback(lower);
    let mut matched = r.rules.feedback.iter().filter(|(_, re, _)| re.is_match(part)).peekable();
    if generic.is_empty() && matched.peek().is_none() {
        return Ok(None);
    }
    let end = SWITCH.iter().filter_map(|m| lower.find(m)).min().unwrap_or(lower.len());
    let Some((name, id)) = target(r, &lower[..end])? else { return Ok(None) };
    let label = matched.find(|(tool, _, _)| tool == &name).map_or(generic, |(_, _, kind)| kind.as_str());
    Ok((!label.is_empty()).then_some((id, label)))
}
/// 只接受完整工具名或私有别名，防止短命令匹配较长名称。
fn mentions(s: &str, name: &str) -> bool {
    let word = |c: char| c.is_ascii_alphanumeric() || "-_".contains(c);
    !name.is_empty()
        && s.match_indices(&name.to_ascii_lowercase())
            .any(|(i, _)| !s[..i].ends_with(word) && !s[i + name.len()..].starts_with(word))
}
/// 同轮仅接受一个工具；重复调用优先最近有异常证据的记录。
fn target(r: &Row, s: &str) -> Result<Option<(String, String)>> {
    let mut stmt=r.db.prepare_cached("SELECT name,id FROM calls WHERE s=?1 AND turn=?2 AND t<=?3 AND l1!='pending'
        ORDER BY (l2 NOT IN ('unknown','verified') OR l1 IN ('failed','timeout','interrupted') OR (l1 LIKE 'exit %' AND l1!='exit 0')) DESC,t DESC,rowid DESC")?;
    let mut rows = stmt.query(params![r.s, r.turn, r.time])?;
    let mut hit = None;
    while let Some(row) = rows.next()? {
        let name: String = row.get(0)?;
        if mentions(s, &name) || r.rules.aliases.get(&name).is_some_and(|a| a.iter().any(|n| mentions(s, n)))
        {
            if let Some((prev, _)) = &hit {
                if prev != &name {
                    return Ok(None);
                }
            } else {
                hit = Some((name, row.get(1)?))
            }
        }
    }
    Ok(hit)
}
