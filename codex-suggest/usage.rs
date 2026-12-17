//! 只写预测事件与计数，不记录输入、回复、原始线程 ID 或模型凭证。
use codex_app_server_protocol::ThreadSampleResponse;
use serde_json::{Value, json};
use sha2::{Digest, Sha256};
use std::fs::OpenOptions;
use std::io::{self, Write};
use std::os::unix::fs::OpenOptionsExt;
use uuid::Uuid;

/// 为本次 RPC 生成随机标识，记录起点，进程中断时仍能识别未完成请求。
pub(super) fn start(thread: &str) -> Uuid {
    let id = Uuid::new_v4();
    let fingerprint = format!("{:x}", Sha256::digest(thread.as_bytes()));
    record(id, "start", json!({"session": &fingerprint[..16]}));
    id
}

/// 写入原始响应的三个可选计数，保留缺失值，不能把缓存重复相加。
pub(super) fn result(id: Uuid, response: &ThreadSampleResponse) {
    record(
        id,
        "result",
        json!({
            "input": response.input_tokens, "cached": response.cached_input_tokens,
            "output": response.output_tokens,
        }),
    );
}

/// 记录一次状态改变，聚合端按同一预测标识关联。
pub(super) fn event(id: Uuid, name: &str) {
    record(id, name, json!({}));
}

/// 补充请求标识、事件名和时间；写入异常仅报告错误类型，避免泄露路径。
fn record(id: Uuid, name: &str, mut row: Value) {
    if id.is_nil() {
        return;
    } // 单元测试构造的草稿不对应实际 RPC。
    row["id"] = json!(id.to_string());
    row["event"] = json!(name);
    row["ts"] = json!(chrono::Utc::now().timestamp());
    if let Err(error) = append(&row) {
        tracing::warn!(kind = ?error.kind(), "codex-suggest: usage record not saved");
    }
}

/// 将一条小记录一次追加到私有文件，避免并发会话交叉写入或跟随软链接。
fn append(row: &Value) -> io::Result<()> {
    let home = codex_utils_home_dir::find_codex_home()?;
    let path = home.as_path().join("suggest-usage.jsonl");
    let mut file = OpenOptions::new()
        .append(true)
        .create(true)
        .mode(0o600)
        .custom_flags(libc::O_NOFOLLOW | libc::O_NONBLOCK)
        .open(path)?;
    let line = format!("{row}\n");
    if file.write(line.as_bytes())? != line.len() {
        return Err(io::ErrorKind::WriteZero.into());
    }
    Ok(())
}
