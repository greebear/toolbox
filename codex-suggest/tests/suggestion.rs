#[path = "../filter.rs"]
mod filter;
/// 验证普通中英文建议保留原文且去除首尾空白。
#[test]
fn accepts_text() {
    assert_eq!(filter::clean(" 跑一下测试。\n"), Some("跑一下测试。"));
    assert_eq!(filter::clean("Review changes"), Some("Review changes"));
}
/// 验证拒绝多行、命令、终端控制字符与无建议标记。
#[test]
fn rejects_unsafe_drafts() {
    for input in [
        "",
        "NONE",
        "none",
        " /quit",
        "!date",
        "a\nb",
        "a\x1bb",
        "abc\u{202e}x",
        &"a".repeat(121),
    ] {
        assert_eq!(filter::clean(input), None);
    }
}
