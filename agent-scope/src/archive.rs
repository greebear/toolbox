//! 每个会话独立压缩，增量写入时只解冻对应会话。读端索引驻留内存。
use crate::*;
use rusqlite::{Connection, OptionalExtension};

pub const SCHEMA: &str = "CREATE TABLE IF NOT EXISTS archive(s TEXT PRIMARY KEY,n INTEGER,expires INTEGER,data BLOB) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS revision(id INTEGER PRIMARY KEY CHECK(id=1),generation INTEGER);
INSERT OR IGNORE INTO revision VALUES(1,0);";
const PACK:&str="SELECT s,count(*),min(e.t),json_group_array(json_array(c.id,c.t,turn,name,l1,l2,l3,ms,e.t,code,msg,frame,fp))
 FROM (SELECT * FROM calls ORDER BY s,rowid) c LEFT JOIN evidence e USING(s,id) GROUP BY s";
const RESTORE: &str = "INSERT INTO calls SELECT ?1,value->>0,value->>1,value->>2,value->>3,value->>4,value->>5,value->>6,value->>7 FROM json_each(?2)";
const PROOF: &str = "INSERT INTO evidence SELECT ?1,value->>0,value->>8,value->>9,value->>10,value->>11,value->>12 FROM json_each(?2) WHERE value->>8 IS NOT NULL";

/// 还原单个会话，校验记录数后才可替换旧块。
fn restore(db: &Connection, s: &str, n: i64, blob: &[u8]) -> Result<()> {
    let data = String::from_utf8(zstd::decode_all(blob)?)?;
    let inserted = db.prepare_cached(RESTORE)?.execute([s, &data])?;
    anyhow::ensure!(inserted as i64 == n, "archive count");
    db.prepare_cached(PROOF)?.execute([s, &data])?;
    Ok(())
}
/// 写事务中恢复旧调用，以便延续原有合并规则。
pub fn thaw(db: &Connection, s: &str) -> Result<()> {
    let record = db
        .prepare_cached("SELECT n,data FROM archive WHERE s=?")?
        .query_row([s], |r| Ok((r.get::<_, i64>(0)?, r.get::<_, Vec<u8>>(1)?)))
        .optional()?;
    if let Some((n, data)) = record {
        restore(db, s, n, &data)?;
        db.execute("DELETE FROM archive WHERE s=?", [s])?;
    }
    Ok(())
}
/// 到期证据不能长期留在冷块中。
pub fn expire(db: &Connection) -> Result<()> {
    let cut = now() - evidence::AGE;
    let tx = db.unchecked_transaction()?;
    let old = tx
        .prepare("SELECT s FROM archive WHERE expires<?")?
        .query_map([cut], |r| r.get::<_, String>(0))?
        .collect::<rusqlite::Result<Vec<_>>>()?;
    for s in old {
        thaw(&tx, &s)?;
    }
    tx.execute("DELETE FROM evidence WHERE t<?", [cut])?;
    tx.commit()?;
    Ok(())
}
/// 分会话无损归档，持久化前比对解压的字节。
pub fn pack(db: &Connection) -> Result<()> {
    let mut stmt = db.prepare(PACK)?;
    let mut rows = stmt.query([])?;
    let mut insert = db.prepare("INSERT INTO archive VALUES(?,?,?,?)")?;
    while let Some(r) = rows.next()? {
        let raw = r.get_ref(3)?.as_str()?;
        let blob = zstd::encode_all(raw.as_bytes(), 5)?;
        anyhow::ensure!(zstd::decode_all(blob.as_slice())? == raw.as_bytes());
        insert.execute(rusqlite::params![
            r.get::<_, String>(0)?,
            r.get::<_, i64>(1)?,
            r.get::<_, Option<i64>>(2)?,
            blob
        ])?;
    }
    Ok(())
}
/// 显式压缩或大批量导入后执行，事务失败保留旧数据。
pub fn compact(db: &Connection, force: bool) -> Result<()> {
    if !force && db.query_row("SELECT count(*) FROM calls", [], |r| r.get::<_, i64>(0))? < 5000 {
        return Ok(());
    }
    let tx = rusqlite::Transaction::new_unchecked(db, rusqlite::TransactionBehavior::Immediate)?;
    pack(&tx)?;
    tx.execute_batch("DELETE FROM evidence;DELETE FROM calls;UPDATE revision SET generation=generation+1;")?;
    tx.commit()?;
    if force {
        db.execute_batch("PRAGMA journal_mode=DELETE;PRAGMA page_size=512;VACUUM;PRAGMA journal_mode=WAL;")?;
        return Ok(());
    }
    db.execute_batch("VACUUM;PRAGMA wal_checkpoint(TRUNCATE);")?;
    Ok(())
}
/// 将同一版本冷块和热表物化到只读请求连接，索引不占磁盘。
pub fn snapshot(db: &Connection) -> Result<()> {
    db.execute_batch("PRAGMA temp_store=MEMORY;")?;
    let tx = db.unchecked_transaction()?;
    tx.execute_batch(
        "DROP VIEW IF EXISTS temp.issues;DROP TABLE IF EXISTS temp.calls;DROP TABLE IF EXISTS temp.evidence;
 CREATE TEMP TABLE calls AS SELECT * FROM main.calls;
 CREATE TEMP TABLE evidence AS SELECT * FROM main.evidence;",
    )?;
    {
        let mut q = tx.prepare("SELECT s,n,data FROM archive")?;
        let mut rows = q.query([])?;
        while let Some(r) = rows.next()? {
            restore(&tx, r.get_ref(0)?.as_str()?, r.get(1)?, r.get_ref(2)?.as_blob()?)?;
        }
    }
    tx.execute_batch("CREATE UNIQUE INDEX temp.call_key ON calls(s,id);CREATE UNIQUE INDEX temp.ev_key ON evidence(s,id);
 CREATE INDEX temp.ev_age ON evidence(t); CREATE INDEX temp.by_turn ON calls(s,turn,t,id);CREATE INDEX temp.by_latency ON calls(name,ms);CREATE INDEX temp.by_time ON calls(t DESC);CREATE INDEX temp.by_name ON calls(name,t);")?;
    let (_, view) = db::SCHEMA.split_once("CREATE VIEW").context("issues")?;
    tx.execute_batch(&format!("CREATE TEMP VIEW{view}"))?;
    tx.commit()?;
    Ok(())
}

/// 热表是已归档会话的完整后继版本，只更新发生变化的行。
pub fn update(db: &Connection) -> Result<()> {
    let tx = db.unchecked_transaction()?;
    tx.execute_batch("INSERT OR REPLACE INTO temp.calls SELECT * FROM main.calls EXCEPT SELECT * FROM temp.calls WHERE s IN (SELECT DISTINCT s FROM main.calls);
 INSERT OR REPLACE INTO temp.evidence SELECT * FROM main.evidence EXCEPT SELECT * FROM temp.evidence WHERE s IN (SELECT DISTINCT s FROM main.evidence);")?;
    tx.commit()?;
    Ok(())
}
