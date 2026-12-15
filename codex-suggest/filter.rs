/// 检查模型返回的候选草稿，拒绝命令、多行及不可见控制符，返回裁剪后的文本。
pub(super) fn clean(raw: &str) -> Option<&str> {
    let text = raw.trim();
    let unsafe_char =
        |c: char| c.is_control() || matches!(c, '\u{2028}'..='\u{202e}' | '\u{2066}'..='\u{2069}');
    (!text.is_empty()
        && text.chars().count() <= 120
        && !text.eq_ignore_ascii_case("NONE")
        && !text.starts_with(['!', '/'])
        && !text.chars().any(unsafe_char))
    .then_some(text)
}
