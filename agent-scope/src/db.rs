use crate::*;
use rusqlite::{Connection, params};
pub const SCHEMA:&str="
PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS calls(s TEXT,id TEXT,t INTEGER,turn TEXT,name TEXT,l1 TEXT,l2 TEXT,l3 TEXT,ms INTEGER,PRIMARY KEY(s,id));
CREATE INDEX IF NOT EXISTS by_latency ON calls(name,ms);
CREATE INDEX IF NOT EXISTS by_time ON calls(t DESC);
CREATE INDEX IF NOT EXISTS by_turn ON calls(s,turn);
CREATE TABLE IF NOT EXISTS evidence(s TEXT,id TEXT,t INTEGER,code TEXT,msg TEXT,frame TEXT,fp TEXT,PRIMARY KEY(s,id));
CREATE INDEX IF NOT EXISTS evidence_age ON evidence(t);
CREATE TABLE IF NOT EXISTS starts(s TEXT,id TEXT,t INTEGER,PRIMARY KEY(s,id));
CREATE TABLE IF NOT EXISTS offsets(file TEXT PRIMARY KEY,pos INTEGER,turn TEXT,s TEXT,days INTEGER);
CREATE TABLE IF NOT EXISTS marks(name TEXT,kind TEXT,state TEXT,changed INTEGER,PRIMARY KEY(name,kind));
CREATE VIEW IF NOT EXISTS issues AS SELECT *,case
 WHEN l2 NOT IN ('unknown','verified') THEN l2
 WHEN l1 IN ('failed','timeout','interrupted') OR (l1 LIKE 'exit %' AND l1!='exit 0') THEN l1
 WHEN l3!='' THEN l3 WHEN ms>=30000 THEN 'slow' END kind FROM calls;";
/// 打开本机数据库，首次创建索引。
pub fn open() -> Result<Connection> {
    let db = Connection::open(root().join("events.db"))?;
    db.busy_timeout(std::time::Duration::from_secs(2))?;
    db.execute_batch("PRAGMA page_size=512;")?;
    db.execute_batch(SCHEMA)?;
    db.execute_batch(archive::SCHEMA)?;
    archive::expire(&db)?;
    Ok(db)
}
pub struct Row<'a> {
    pub db: &'a Connection,
    pub rules: &'a Rules,
    pub s: &'a str,
    pub turn: &'a str,
    pub time: i64,
}
impl Row<'_> {
    /// 用同一会话的调用 ID 合并开始及完成事件，保留明确的耗时和业务错误。
    pub fn put(
        &self,
        id: &str,
        name: &str,
        state: &str,
        code: Option<i64>,
        out: &str,
        ms: Option<i64>,
    ) -> Result<()> {
        if id.is_empty() {
            return Ok(());
        }
        let l1 = if state == "running" { "pending".to_string() } else { execution(code, state, out, name) };
        let l2 = business(self.rules, name, out);
        let elapsed = ms.filter(|n| *n >= 0);
        let mut stmt = self.db.prepare_cached(UPSERT)?;
        stmt.execute(params![self.s, id, self.time, self.turn, name, l1, l2, elapsed])?;
        evidence::save(self, id, name, &l1, &l2, out)
    }
    /// 提取本轮公开反馈并关联调用。
    pub fn note(&self, s: &str) -> Result<()> {
        feedback::notes(self, s)
    }
}
/// 按页面读取本地聚合数据；时间戳和耗时均为毫秒。
pub fn list(db: &Connection, page: &str, filter: &str, scope: &str) -> Result<V> {
    paged(db, page, filter, scope, 0)
}
/// 分页使用稳定排序，先匹配再截取。
pub fn paged(db: &Connection, page: &str, filter: &str, scope: &str, offset: u32) -> Result<V> {
    let sql = if page == "timeline" {
        format!("{} OFFSET {offset}", statement(page))
    } else {
        statement(page).to_string()
    };
    let selected = external::selection(db, scope)?;
    let sql = indexed(sql, selected.is_some());
    let mut q = db.prepare(&sql)?;
    let cols = q.column_count();
    let mut data = vec![];
    let mut rows = q.query(params![filter, selected])?;
    while let Some(r) = rows.next()? {
        let row = (0..cols).map(|i| value(r, i)).collect::<Vec<_>>();
        data.push(row)
    }
    Ok(json!(data))
}
/// 将查询列转换为可为空的 JSON 值。
fn value(r: &rusqlite::Row, i: usize) -> V {
    r.get::<_, String>(i).map(V::String).unwrap_or_else(|_| json!(r.get::<_, i64>(i).ok()))
}

const UPSERT:&str="INSERT INTO calls VALUES(?1,?2,?3,?4,?5,?6,?7,'',?8)
        ON CONFLICT(s,id) DO UPDATE SET
        ms=coalesce(?8,ms,case when l1='pending' and ?6!='pending' and ?3>=t then ?3-t end),
        t=min(t,?3),name=case when name IN ('unknown','shell','Skill','call_mcp_tool') OR ?5 GLOB 'skill:*' OR ?5 GLOB 'script:*' OR ?5 GLOB 'mcp_*' then ?5 else name end,turn=coalesce(nullif(?4,''),turn),
        l1=case when ?6 IN ('unknown','pending') AND l1!='pending' OR ?6='completed' AND l1 LIKE 'exit %' THEN l1 ELSE ?6 END,
        l2=case when ?7='unknown' then l2 else ?7 end";
/// 返回每页的只读 SQL 模板，所有筛选值通过占位符绑定。
fn statement(page: &str) -> &'static str {
    match page {
        "timeline" => {
            "SELECT s,c.t,name,l1,l2,l3,ms,id,code,msg,frame FROM calls c LEFT JOIN evidence USING(s,id)
             WHERE (?2 IS NULL OR name IN (SELECT value FROM json_each(?2))) AND (?1='' OR s=?1 OR name=?1)
             ORDER BY c.t DESC,s,id LIMIT 500"
        }
        "errors" => {
            "SELECT name,code,msg,count(*),count(distinct s),max(c.t),fp FROM calls c JOIN evidence USING(s,id)
             WHERE (?2 IS NULL OR name IN (SELECT value FROM json_each(?2))) AND (?1='' OR name=?1)
             GROUP BY name,fp,code,msg ORDER BY count(*) DESC,max(c.t) DESC"
        }
        "issues" => {
            "SELECT name,kind,count(*),count(distinct s),max(t),case when max(t)>coalesce(changed,0) then 'open' else state end FROM issues LEFT JOIN marks USING(name,kind) WHERE (?2 IS NULL OR name IN (SELECT value FROM json_each(?2))) AND kind IS NOT NULL GROUP BY name,kind ORDER BY max(t) DESC LIMIT 300"
        }
        "tools" => {
            "SELECT name,count(*),sum(l1 in ('failed','timeout','interrupted') OR (l1 like 'exit %' AND l1!='exit 0')),
            sum(l2 NOT IN ('verified','unknown')),sum(l2='verified'),json_extract(json_group_array(ms ORDER BY ms) FILTER(WHERE ms IS NOT NULL),'$['||max(0,(count(ms)*95-1)/100)||']'),sum(coalesce(ms,0)>=30000)
            FROM calls WHERE (?2 IS NULL OR name IN (SELECT value FROM json_each(?2))) GROUP BY name ORDER BY 2 DESC LIMIT 300"
        }
        _ => {
            "SELECT s,t,name,l1,l2,l3,ms,id FROM calls WHERE (?2 IS NULL OR name IN (SELECT value FROM json_each(?2))) AND (?1='' OR s=?1 OR name=?1) ORDER BY t DESC LIMIT 500"
        }
    }
}

/// 使用相同的范围与时间边界读取聚合和明细，分页仅应用于明细。
pub fn overview(
    db: &Connection,
    scope: &str,
    start: i64,
    end: i64,
    name: &str,
    kind: &str,
    selection: (&str, &str, u32),
) -> Result<V> {
    let (agent, fp, offset) = selection;
    let tx = db.unchecked_transaction()?;
    let selected = external::selection(&tx, scope)?;
    let base = params![selected, start, end, agent];
    let run = |fields: &str, tail: &str| -> Result<V> {
        let join = if tail.contains("?5") {
            "LEFT JOIN (SELECT s,id,code,msg,frame,fp FROM evidence) USING(s,id)"
        } else {
            ""
        };
        let marks = if fields.contains("changed") { "LEFT JOIN marks USING(name,kind)" } else { "" };
        let sql = format!(
            "SELECT {fields} FROM issues i {marks} {join}
          WHERE (?1 IS NULL OR name IN (SELECT value FROM json_each(?1))) AND t>=?2 AND t<?3 AND (?4='' OR substr(s,1,instr(s,':')-1)=?4) {tail}"
        );
        let mut sql = indexed(sql, selected.is_some());
        if !name.is_empty() {
            sql = sql.replace("(?5='' OR name=?5)", "name=?5")
        }
        let mut q = tx.prepare(&sql)?;
        let n = q.column_count();
        let args = if tail.contains("?7") {
            params![selected, start, end, agent, name, kind, fp]
        } else if tail.contains("?5") {
            params![selected, start, end, agent, name, kind]
        } else {
            base
        };
        let rows = q.query_map(args, |r| Ok((0..n).map(|i| value(r, i)).collect::<Vec<_>>()))?;
        Ok(json!(rows.collect::<rusqlite::Result<Vec<_>>>()?))
    };
    if !name.is_empty() || !kind.is_empty() {
        let filter = "AND (?5='' OR name=?5) AND (kind=?6 OR (?6='*' AND kind IS NOT NULL))";
        let rows = run(
            "s,t,name,l1,l2,l3,ms,id,code,msg,frame,fp",
            &format!("{filter} AND (?7='' OR fp=?7) ORDER BY t DESC,s,id LIMIT 500 OFFSET {offset}"),
        )?;
        let errors = run(
            "name,code,msg,fp,count(*),count(distinct s),max(t)",
            &format!("{filter} AND fp IS NOT NULL GROUP BY name,fp,code,msg ORDER BY 5 DESC,7 DESC"),
        )?;
        return Ok(json!({"rows":rows,"errors":errors}));
    }
    let mut result = summary(run)?;
    result["sources"] =
        if agent.is_empty() { json!([]) } else { source_counts(&tx, selected.as_deref(), start, end)? };
    Ok(result)
}

/// 仅在客户端筛选时额外查询同范围内的来源总数，供用户横向比较和切换。
fn source_counts(db: &Connection, selected: Option<&str>, start: i64, end: i64) -> Result<V> {
    let sql=indexed("SELECT substr(s,1,instr(s,':')-1),count(*) FROM issues
      WHERE (?1 IS NULL OR name IN (SELECT value FROM json_each(?1))) AND t>=?2 AND t<?3 AND kind IS NOT NULL GROUP BY 1".into(),selected.is_some());
    let mut stmt = db.prepare(&sql)?;
    let rows = stmt.query_map(params![selected, start, end], |row| {
        Ok((row.get::<_, String>(0)?, row.get::<_, i64>(1)?))
    })?;
    Ok(json!(rows.collect::<rusqlite::Result<Vec<_>>>()?))
}

// 按主问题实际来自哪一列归类，避免靠译文或关键词猜测层级。
const LAYER: &str =
    "CASE WHEN kind=l2 THEN 'L2' WHEN kind=l1 THEN 'L1' WHEN kind=l3 THEN 'L3' ELSE 'performance' END";
/// 每次调用按主问题计一次，受影响会话跨工具、跨问题去重。
fn summary(run: impl Fn(&str, &str) -> Result<V>) -> Result<V> {
    let totals = run(
        "count(*),count(distinct name),count(kind),count(distinct case when kind is not null then s end),max(t),min(t)",
        "",
    )?;
    let issues = run(
        &format!(
            "name,kind,count(*),count(distinct s),max(t),case when max(t)>coalesce(changed,0) then 'open' else coalesce(state,'open') end,cast(round(avg(ms)) as integer),max(ms),count(ms),{LAYER}"
        ),
        "AND kind IS NOT NULL GROUP BY name,kind ORDER BY 4 DESC,3 DESC,5 DESC",
    )?;
    let trend = run(
        "date(t/1000,'unixepoch','localtime'),count(*),count(kind),sum(kind='slow'),sum(kind=l3 AND l3!='')",
        "GROUP BY 1 ORDER BY 1",
    )?;
    let tools = run(
        "name,count(*),count(kind),count(distinct case when kind is not null then s end),sum(case when ms>=30000 then 1 else 0 end),max(ms)",
        "GROUP BY name ORDER BY 4 DESC,3 DESC,name",
    )?;
    let breakdown = run(
        &format!(
            "name,kind,substr(s,1,instr(s,':')-1),date(t/1000,'unixepoch','localtime'),count(*),{LAYER}"
        ),
        "AND kind IS NOT NULL GROUP BY 1,2,3,4",
    )?;
    Ok(json!({"totals":totals,"issues":issues,"trend":trend,"tools":tools,"breakdown":breakdown}))
}

/// 明确有工具范围时让 SQLite 使用名称索引，避免可空条件导致全表扫描。
fn indexed(sql: String, selected: bool) -> String {
    if !selected {
        return sql;
    }
    sql.replace("?1 IS NULL OR name IN", "name IN").replace("?2 IS NULL OR name IN", "name IN")
}
#[cfg(test)]
mod overview_test {
    use super::*;
    /// 客户端筛选必须在聚合和明细分页前执行，左侧仍展示全部可选来源。
    #[test]
    fn agent_scope() -> Result<()> {
        let db = Connection::open_in_memory()?;
        db.execute_batch(SCHEMA)?;
        db.execute_batch(
            "INSERT INTO calls VALUES
        ('codex:x','a',10,'','demo','failed','unknown','',1),
        ('codex:x','b',11,'','demo','exit 0','verified','',2),
        ('agy:x','a',12,'','demo','failed','unknown','',3),
        ('claude:x','a',13,'','demo','timeout','unknown','',4);
        INSERT INTO evidence SELECT s,id,t,'failed','Timeout','','key' FROM calls WHERE l1='failed';",
        )?;
        let v = overview(&db, "all", 0, 20, "", "", ("codex", "", 0))?;
        assert_eq!(v["totals"][0], json!([2, 1, 1, 1, 11, 10]));
        assert_eq!(v["sources"].as_array().unwrap().len(), 3);
        assert_eq!(v["issues"][0][2], 1);
        assert_eq!(v["tools"][0][1], 2);
        let d = overview(&db, "all", 0, 20, "demo", "failed", ("codex", "", 0))?;
        assert_eq!(d["rows"].as_array().unwrap().len(), 1);
        assert_eq!(d["rows"][0][0], "codex:x");
        assert_eq!(d["errors"][0][4], 1);
        Ok(())
    }
    /// 用实际证据区分主问题层级，多层命中按业务、执行、反馈、性能的顺序只计一次。
    #[test]
    fn issue_layers() -> Result<()> {
        let db = Connection::open_in_memory()?;
        db.execute_batch(SCHEMA)?;
        db.execute_batch(
            "INSERT INTO calls VALUES
          ('codex:x','a',1,'','demo','failed','authentication','fallback reported',40000),
          ('codex:x','b',2,'','demo','timeout','unknown','failure reported',50000),
          ('codex:x','c',3,'','demo','exit 0','verified','batch limit?',31000),
          ('codex:x','d',4,'','demo','exit 0','verified','',30000);",
        )?;
        let v = overview(&db, "all", 0, 10, "", "", ("", "", 0))?;
        for (i, layer) in ["performance", "L3", "L1", "L2"].iter().enumerate() {
            assert_eq!(v["issues"][i][9], json!(layer));
        }
        assert_eq!(v["totals"][0][2], 4);
        Ok(())
    }
    /// 同会话多种故障只计一次影响，筛选具体问题时排除成功及其他失败。
    #[test]
    fn distinct_impact() -> Result<()> {
        let db = Connection::open_in_memory()?;
        db.execute_batch(SCHEMA)?;
        db.execute_batch(
            "INSERT INTO calls VALUES
        ('a','1',110,'','demo','exit 0','authentication','',40000),
        ('a','2',120,'','demo','timeout','unknown','',31000),
        ('b','3',130,'','demo','exit 0','verified','',100),
        ('c','4',50,'','demo','failed','unknown','',NULL);",
        )?;
        let value = overview(&db, "all", 100, 200, "", "", ("", "", 0))?;
        assert_eq!(value["totals"][0], json!([3, 1, 2, 1, 130, 110]));
        assert_eq!(value["issues"].as_array().unwrap().len(), 2);
        assert_eq!(value["tools"][0], json!(["demo", 3, 2, 1, 2, 40000]));
        assert_eq!(value["issues"][0][6], json!(31000));
        assert_eq!(value["issues"][0][7], json!(31000));
        assert_eq!(value["breakdown"].as_array().unwrap().len(), 2);
        assert_eq!(value["breakdown"][0][4], json!(1));
        let detail = overview(&db, "all", 100, 200, "demo", "authentication", ("", "", 0))?;
        assert_eq!(detail["rows"].as_array().unwrap().len(), 1);
        assert_eq!(detail["rows"][0][7], "1");
        Ok(())
    }
}
