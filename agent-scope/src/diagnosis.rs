//! 详情和排查线索独立查询，行为信号不会改变主问题分类。
use crate::*;
use rusqlite::{Connection, params};

/// 按工具和类别选择本机建议模板，不执行外部命令。
pub fn advice(row: &V) -> String {
    let built = match txt(&row[4]) {
        "authentication" => "检查登录状态、凭证有效期和目标环境，再用只读请求验证。",
        "permission" => "核对当前身份与目标资源授权，确认所需权限。",
        "rate_limit" => "检查请求频率，按服务端建议的间隔退避。",
        "upstream" => "核对上游服务状态与失败时段，确认请求是否已生效。",
        "partial" => "核对成功数与失败数，确认幂等性后仅补偿失败项。",
        "business_error" | "request_error" => "核对业务错误码、参数格式和必填字段。",
        _ => execution_hint(row),
    };
    custom_hint(row, built)
}
/// 自定义建议仅供本机查看，不进入复制内容。
fn custom_hint(row: &V, built: &str) -> String {
    let custom = private_file("advice.json")
        .ok()
        .flatten()
        .and_then(|v| serde_json::from_slice::<Vec<[String; 3]>>(&v).ok());
    custom
        .unwrap_or_default()
        .into_iter()
        .find(|[tool, kind, _]| tool == txt(&row[2]) && [3, 4, 5].iter().any(|&i: &usize| row[i] == *kind))
        .map_or_else(|| built.into(), |[_, _, msg]| msg.chars().take(240).collect())
}
/// 只根据已有证据提供排查步骤。
fn execution_hint(r: &V) -> &'static str {
    match txt(&r[3]) {
        "timeout" => "检查网络、上游响应时间和工具超时设置。",
        "interrupted" => "核对进程信号与客户端中断记录。",
        "pending" => "检查进程是否还在运行，结束事件可能缺失。",
        "cancelled" => "调用已取消，无需按故障重试。",
        _ if r[9] == "Connection refused" => "核对目标服务是否正在监听及连接配置。",
        _ if r[9] == "Command not found" => "核对工具安装位置和运行环境的 PATH。",
        v if v == "failed" || v.starts_with("exit ") && v != "exit 0" => "检查退出码、标准错误和工具参数。",
        _ if !txt(&r[5]).is_empty() => "核对同轮反馈与工具能力，反馈无法单独证明根因。",
        _ if r[6].as_i64().unwrap_or(0) >= 30000 => "对比工具 P95 耗时及请求规模，检查异常增长。",
        _ => "暂无明确故障证据。",
    }
}
/// 取中心调用及前后三条，缺轮次仅允许 AGY 按步骤排序。
pub fn context(db: &Connection, row: &V) -> Result<V> {
    let (s, id) = (txt(&row[0]), txt(&row[7]));
    let turn: String = db.query_row("SELECT turn FROM calls WHERE s=? AND id=?", [s, id], |r| r.get(0))?;
    let steps = turn.is_empty() && s.starts_with("agy:") && id.starts_with("step-");
    if turn.is_empty() && !steps {
        return Ok(json!({"context":[],"basis":"unknown"}));
    }
    let order = if steps { "cast(substr(id,6) as integer),id" } else { "t,id" };
    let sql=format!("WITH seq AS (SELECT *,row_number() OVER(ORDER BY {order}) i FROM calls WHERE s=?1 AND (?2!='' AND turn=?2 OR ?2='' AND id LIKE 'step-%')),
 pos AS (SELECT i AS pivot FROM seq WHERE id=?3)
 SELECT id,t,name,l1,l2,l3,ms FROM seq,pos WHERE abs(i-pivot)<=3 ORDER BY i");
    let mut q = db.prepare(&sql)?;
    let mut rows = q.query([s, &turn, id])?;
    let mut items = vec![];
    while let Some(r) = rows.next()? {
        let rid = r.get_ref(0)?.as_str()?;
        items.push(json!({"key":panel::key(s,rid),"current":rid==id,"time":r.get::<_,i64>(1)?,"name":r.get_ref(2)?.as_str()?,"l1":r.get_ref(3)?.as_str()?,"l2":r.get_ref(4)?.as_str()?,"l3":r.get_ref(5)?.as_str()?,"ms":r.get::<_,Option<i64>>(6)?}));
    }
    Ok(json!({"context":items,"basis":if steps{"steps"}else{"turn"}}))
}
/// 记录首次出现和最近一次解决时间，保留按客户端筛选的时间范围。
fn groups(db: &Connection, scope: &Option<String>, agent: &str) -> Result<Vec<V>> {
    let sql="SELECT name,kind,min(t),max(case when state='resolved' then changed end) FROM issues LEFT JOIN marks USING(name,kind)
 WHERE kind IS NOT NULL AND (?1 IS NULL OR name IN (SELECT value FROM json_each(?1))) AND (?2='' OR substr(s,1,instr(s,':')-1)=?2)
 GROUP BY name,kind";
    let sql = if scope.is_some() { sql.replace("?1 IS NULL OR ", "") } else { sql.into() };
    let mut q = db.prepare(&sql)?;
    let rows = q.query_map(params![scope, agent], |r| {
        Ok(json!([
            r.get::<_, String>(0)?,
            r.get::<_, String>(1)?,
            r.get::<_, i64>(2)?,
            r.get::<_, Option<i64>>(3)?
        ]))
    })?;
    Ok(rows.collect::<rusqlite::Result<_>>()?)
}
/// 仅同轮、前一调用已知结束、间隔在一分钟内才显示行为线索。
const HINTS: &str = "SELECT i.s,i.id,i.t,i.name,
 CASE WHEN i.l1='pending' THEN 'pending' WHEN n.name=i.name THEN 'repeat' ELSE 'switch' END,n.name
 FROM issues i LEFT JOIN calls n ON n.rowid=(
 SELECT x.rowid FROM calls x WHERE x.s=i.s AND x.turn=i.turn AND x.t>i.t ORDER BY x.t,x.id LIMIT 1)
 WHERE i.t>=?1 AND i.t<?2 AND (?3='' OR substr(i.s,1,instr(i.s,':')-1)=?3)
 AND (?4 IS NULL OR i.name IN (SELECT value FROM json_each(?4)))
 AND ((i.l1='pending' AND i.t<=?5) OR (i.kind IS NOT NULL AND i.kind IN (i.l1,i.l2)
 AND i.turn!='' AND i.ms IS NOT NULL AND n.t<?2 AND n.t-i.t BETWEEN i.ms AND i.ms+60000
 AND (?4 IS NULL OR n.name IN (SELECT value FROM json_each(?4)))
 AND NOT EXISTS(SELECT 1 FROM calls x WHERE x.s=i.s AND x.turn=i.turn AND x.t=i.t AND x.id!=i.id)
 AND NOT EXISTS(SELECT 1 FROM calls x WHERE x.s=i.s AND x.turn=i.turn AND x.t=n.t AND x.id!=n.id)))
 ORDER BY i.t DESC,i.s,i.id LIMIT 501 OFFSET ?6";
/// 单独返回线索，最多一页，禁止混入确认异常总数。
pub fn signals(db: &Connection, q: &std::collections::HashMap<String, String>) -> Result<V> {
    let get = |k: &str| q.get(k).map_or("", String::as_str);
    let scope = external::selection(db, get("scope"))?;
    let start = get("from").parse::<i64>().unwrap_or(0);
    let end = get("to").parse::<i64>().unwrap_or(i64::MAX);
    let sql = if scope.is_some() { HINTS.replace("?4 IS NULL OR ", "") } else { HINTS.into() };
    let mut stmt = db.prepare(&sql)?;
    let mut rows = stmt.query(params![
        start,
        end,
        get("agent"),
        scope,
        now() - 300000,
        get("offset").parse::<u32>().unwrap_or(0)
    ])?;
    let mut hints = vec![];
    while let Some(r) = rows.next()? {
        let k = panel::key(r.get_ref(0)?.as_str()?, r.get_ref(1)?.as_str()?);
        hints.push(json!({"key":k,"time":r.get::<_,i64>(2)?,"tool":r.get_ref(3)?.as_str()?,"type":r.get_ref(4)?.as_str()?,"next":r.get::<_,Option<String>>(5)?}));
    }
    let more = hints.len() > 500;
    hints.truncate(500);
    Ok(json!({"groups":groups(db,&scope,get("agent"))?,"hints":hints,"more":more}))
}
/// 展示标记解决前后七天的样本量与同类异常次数。
pub fn comparison(db: &Connection, row: &V) -> Result<V> {
    let mut q=db.prepare("SELECT m.changed, count(*) FILTER(WHERE i.t<=m.changed), sum(CASE WHEN i.t<=m.changed AND i.kind=m.kind THEN 1 ELSE 0 END),
 count(*) FILTER(WHERE i.t>m.changed),sum(CASE WHEN i.t>m.changed AND i.kind=m.kind THEN 1 ELSE 0 END)
 FROM issues anchor JOIN marks m ON m.name=anchor.name AND m.kind=anchor.kind AND state='resolved'
 JOIN issues i ON i.name=m.name AND i.t BETWEEN m.changed-604800000 AND m.changed+604800000
 WHERE anchor.s=? AND anchor.id=? GROUP BY m.changed")?;
    let mut rows = q.query([txt(&row[0]), txt(&row[7])])?;
    let Some(r) = rows.next()? else { return Ok(V::Null) };
    Ok(json!((0..5).map(|i| r.get::<_, i64>(i)).collect::<rusqlite::Result<Vec<_>>>()?))
}

#[cfg(test)]
mod tests {
    use super::*;
    /// 相邻同轮才可提示，重叠、时间相同、跨轮和用户取消均不得推断。
    #[test]
    fn hints() -> Result<()> {
        let db = Connection::open_in_memory()?;
        db.execute_batch(db::SCHEMA)?;
        for (s, t, turn, kind) in [
            ("ok", 150, "1", "failed"),
            ("overlap", 90, "1", "failed"),
            ("same", 0, "1", "failed"),
            ("cross", 150, "2", "failed"),
            ("cancel", 150, "1", "cancelled"),
        ] {
            db.execute("INSERT INTO calls VALUES(?1,'a',0,'1','demo',?2,'unknown','',100),(?1,'b',?3,?4,'demo','exit 0','verified','',10)",params![s,kind,t,turn])?;
        }
        let data = signals(&db, &std::collections::HashMap::from([("scope".into(), "all".into())]))?;
        assert_eq!(data["hints"].as_array().unwrap().len(), 1);
        assert_eq!(data["hints"][0]["key"], panel::key("ok", "a"));
        db.execute("INSERT INTO marks VALUES('demo','failed','resolved',105)", [])?;
        let impact = comparison(&db, &json!(["ok", 0, "demo", "failed", "unknown", "", 100, "a"]))?;
        assert_eq!(impact, json!([105, 7, 4, 3, 0]));
        Ok(())
    }
}
