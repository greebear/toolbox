//! 大批量首导按会话分片，临时数据仅驻内存，回放或有增量时沿用合并路径。
use crate::*;
use rusqlite::Connection;
use std::{collections::BTreeMap, thread};
type File = (&'static str, PathBuf);
/// 按会话收集符合时间窗口的本机文件，不跟随目录链接。
fn collect(a: &'static str, d: &Path, cut: i64, groups: &mut BTreeMap<String, Vec<File>>) -> Result<u64> {
    if !d.exists() {
        return Ok(0);
    }
    let mut size = 0;
    for e in fs::read_dir(d)? {
        let e = e?;
        let path = e.path();
        if e.file_type()?.is_dir() {
            size += collect(a, &path, cut, groups)?
        } else if e.file_type()?.is_file() && input::matches(&path, a) {
            use std::os::unix::fs::MetadataExt;
            let m = e.metadata()?;
            if m.mtime() >= cut {
                size += m.len();
                groups.entry(input::session(&path, a)).or_default().push((a, path));
            }
        }
    }
    Ok(size)
}
/// 在独立内存库保留原有上下文关联与去重规则。
fn shard(files: Vec<File>, rules: &Rules, days: i64) -> Result<Connection> {
    let db = Connection::open_in_memory()?;
    db.execute_batch(db::SCHEMA)?;
    db.execute_batch(archive::SCHEMA)?;
    db.execute_batch("DROP INDEX by_latency;DROP INDEX by_time;DROP INDEX evidence_age;")?;
    for (agent, path) in files {
        input::scan(&db, rules, &path, agent, days)?
    }
    archive::pack(&db)?;
    Ok(db)
}
/// 仅拷贝已压缩的会话和导入游标，不复制明文工具响应。
fn merge(db: &Connection, part: Connection) -> Result<()> {
    for (table, args) in [("archive", "?,?,?,?"), ("offsets", "?,?,?,?,?")] {
        let mut insert = db.prepare(&format!("INSERT INTO {table} VALUES({args})"))?;
        let mut query = part.prepare(&format!("SELECT * FROM {table}"))?;
        let n = query.column_count();
        let mut rows = query.query([])?;
        while let Some(r) = rows.next()? {
            for i in 0..n {
                insert.raw_bind_parameter(i + 1, r.get::<_, rusqlite::types::Value>(i)?)?
            }
            insert.raw_execute()?;
        }
    }
    Ok(())
}
/// 首导全部分片成功后再提交，期间若已有写入则拒绝覆盖。
pub fn fresh(db: &Connection, rules: &Rules, days: i64) -> Result<bool> {
    let tx = db.unchecked_transaction()?;
    if tx.query_row("SELECT EXISTS(SELECT 1 FROM calls) OR EXISTS(SELECT 1 FROM archive) OR EXISTS(SELECT 1 FROM offsets)",[],|r|r.get::<_,bool>(0))?{return Ok(false)}
    let mut groups = BTreeMap::new();
    let mut size = 0;
    for (a, d) in input::sources() {
        size += collect(a, &d, now() / 1000 - days * 86400 - 1, &mut groups)?;
    }
    if size < 64 << 20 {
        return Ok(false);
    }
    let mut jobs = vec![vec![]; groups.len().clamp(1, 8)];
    let n = jobs.len();
    for (i, files) in groups.into_values().enumerate() {
        jobs[i % n].extend(files)
    }
    thread::scope(|scope| -> Result<()> {
        let tasks =
            jobs.into_iter().map(|files| scope.spawn(move || shard(files, rules, days))).collect::<Vec<_>>();
        for t in tasks {
            merge(&tx, t.join().map_err(|_| anyhow::anyhow!("import worker"))??)?
        }
        Ok(())
    })?;
    tx.execute("UPDATE revision SET generation=generation+1", [])?;
    tx.commit()?;
    Ok(true)
}
