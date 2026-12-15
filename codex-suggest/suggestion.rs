//! 每轮使用独立的接收端，换轮或关闭输入框时立即废弃旧结果。
use super::ChatComposer;
use codex_app_server_client::AppServerRequestHandle;
use codex_app_server_protocol::{
    ClientRequest, RequestId, ThreadSampleCancelParams, ThreadSampleCancelResponse,
    ThreadSampleParams, ThreadSampleResponse,
};
use codex_protocol::openai_models::ReasoningEffort;
use crossterm::event::{KeyCode, KeyEvent, KeyEventKind};
use tokio::sync::watch;

mod filter;
#[cfg(test)]
mod tests;

const PROMPT: &str = "Predict the next short message the USER would naturally type in this conversation, in their language and style. Output just that one editable message, no quotes, formatting, commands or explanation. Max 80 characters. Never invent permission, approval, sensitive data, or a new task. If the next step is unclear or the task is complete, output NONE. Do not use tools.";

/// 为源线程、轮次和请求号生成只读采样请求，沿用当前模型。
fn sample(thread_id: String, turn: String, id: RequestId) -> ClientRequest {
    ClientRequest::ThreadSample {
        request_id: id,
        params: ThreadSampleParams {
            thread_id,
            expected_turn_id: turn,
            prompt: PROMPT.into(),
            effort: Some(ReasoningEffort::Low),
            disable_mcp: true,
            interrupt_on_cancel: Some(true),
            ..Default::default()
        },
    }
}

/// 等待指定轮次的采样，接收端失效或超时则通知服务端取消。
async fn predict(
    handle: AppServerRequestHandle,
    thread: String,
    turn: String,
    tx: &watch::Sender<Option<String>>,
) -> Option<String> {
    let id = RequestId::String(uuid::Uuid::new_v4().to_string());
    let request = sample(thread, turn.clone(), id.clone());
    tokio::select! {
        _ = tx.closed() => (),
        _ = tokio::time::sleep(std::time::Duration::from_secs(30)) => (),
        result = handle.request_typed::<ThreadSampleResponse>(request) => {
            let response = result.map_err(|_| tracing::debug!("codex-suggest: sample failed")).ok()?;
            if response.source_turn_id != turn { return None; }
            return filter::clean(response.text.as_deref()?).map(str::to_owned);
        }
    }
    cancel_sample(handle, id).await;
    None
}

/// 通知服务端取消指定采样请求，不中断主会话。
async fn cancel_sample(handle: AppServerRequestHandle, id: RequestId) {
    let cancel = ClientRequest::ThreadSampleCancel {
        request_id: RequestId::String(uuid::Uuid::new_v4().to_string()),
        params: ThreadSampleCancelParams { request_id: id },
    };
    let _ = handle
        .request_typed::<ThreadSampleCancelResponse>(cancel)
        .await;
}

impl ChatComposer {
    /// 记录当前实时轮次并取消上一条建议。
    pub(crate) fn start_suggestion_turn(&mut self, id: &str) {
        self.suggestion = None;
        self.suggestion_turn = Some(id.to_owned());
    }

    /// 只对已观察到开始的成功轮次发起一次后台预测，返回时请求重绘。
    pub(crate) fn finish_suggestion_turn(
        &mut self,
        handle: AppServerRequestHandle,
        thread: String,
        turn: &str,
    ) {
        if self.suggestion_turn.as_deref() != Some(turn) {
            return;
        }
        self.suggestion_turn = None;
        if !self.is_empty() || self.popup_active() || self.draft.textarea.is_vim_enabled() {
            return;
        }
        self.spawn_suggestion(handle, thread, turn.to_owned());
    }

    /// 绑定本轮预测的接收端并在后台刷新输入框。
    fn spawn_suggestion(&mut self, handle: AppServerRequestHandle, thread: String, turn: String) {
        let (tx, rx) = watch::channel(None);
        self.suggestion = Some(rx);
        let frame = self.frame_requester.clone();
        tokio::spawn(async move {
            if let Some(text) = predict(handle, thread, turn, &tx).await
                && tx.send(Some(text)).is_ok()
                && let Some(frame) = frame
            {
                frame.schedule_frame();
            }
        });
    }

    /// 仅向空闲的普通输入框显示草稿，避免覆盖用户已有内容。
    pub(super) fn visible_suggestion(&self) -> Option<String> {
        if !self.is_empty()
            || !self.draft.input_enabled
            || self.blocks_direct_input
            || self.is_task_running
            || self.popup_active()
            || self.is_in_paste_burst()
            || self.draft.textarea.is_vim_enabled()
            || !self.has_focus
        {
            return None;
        }
        self.suggestion.as_ref()?.borrow().clone()
    }

    /// 处理普通接受键和取消键，返回按键是否已消费，永不发送。
    pub(crate) fn suggestion_key(&mut self, key: KeyEvent) -> bool {
        if key.kind != KeyEventKind::Press
            || !key.modifiers.is_empty()
            || !matches!(key.code, KeyCode::Tab | KeyCode::Right | KeyCode::Esc)
        {
            return false;
        }
        let Some(text) = self.visible_suggestion() else {
            return false;
        };
        self.suggestion = None;
        if key.code != KeyCode::Esc {
            self.insert_str(&text);
        }
        true
    }
}
