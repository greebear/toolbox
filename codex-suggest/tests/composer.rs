use super::super::test_support::new_test_composer;
use super::*;
use crossterm::event::KeyEvent;

/// 构造无计量副作用的本地草稿。
fn draft(text: &str) -> Draft {
    Draft {
        text: text.into(),
        id: uuid::Uuid::nil(),
        shown: std::sync::Once::new(),
    }
}

/// 用本地通道模拟预测完成，不调用网络。
fn ready() -> ChatComposer {
    let (mut composer, _) = new_test_composer();
    composer.suggestion = Some(watch::channel(Some(draft("跑一下测试"))).1);
    composer
}

/// 接受键只写入草稿，不能发送；已有文字必须保留。
#[test]
fn accepts_only_into_empty_draft() {
    for key in [KeyCode::Tab, KeyCode::Right] {
        let mut composer = ready();
        let (result, _) = composer.handle_key_event(KeyEvent::from(key));
        assert!(matches!(result, super::super::InputResult::None));
        assert_eq!(composer.current_text(), "跑一下测试");
        assert!(composer.visible_suggestion().is_none());
    }
    let mut composer = ready();
    composer.insert_str("我的草稿");
    assert!(!composer.suggestion_key(KeyEvent::from(KeyCode::Tab)));
    assert_eq!(composer.current_text(), "我的草稿");
}

/// 验证取消、任务执行中和过期结果均不会覆盖输入。
#[test]
fn discards_stale_or_dismissed() {
    let mut composer = ready();
    assert!(composer.suggestion_key(KeyEvent::from(KeyCode::Esc)));
    assert_eq!(composer.current_text(), "");
    assert!(composer.visible_suggestion().is_none());
    let (tx, rx) = watch::channel(None);
    composer.suggestion = Some(rx);
    composer.start_suggestion_turn("next");
    assert!(tx.send(Some(draft("stale"))).is_err());
    assert!(composer.visible_suggestion().is_none());
}

/// 普通任务执行或持续任务休眠时，建议不得拦截官方引导键。
#[test]
fn leaves_tab_to_active_turns() {
    for (running, persistent) in [(true, false), (false, true)] {
        let mut composer = ready();
        composer.is_task_running = running;
        composer.persistent_turn = persistent;
        assert!(composer.visible_suggestion().is_none());
        assert!(!composer.suggestion_key(KeyEvent::from(KeyCode::Tab)));
        assert_eq!(composer.current_text(), "");
    }
}
