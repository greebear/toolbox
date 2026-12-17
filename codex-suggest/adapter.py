"""从原始 TUI 文件生成建议模块。只接受已验证的结构，拒绝模糊匹配。"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EVENTS, INPUT, WIDGET, PANE, COMPOSER, APP, SESSION = FILES = (
    "app/app_server_events.rs",
    "app/input.rs",
    "chatwidget.rs",
    "bottom_pane/mod.rs",
    "bottom_pane/chat_composer.rs",
    "app.rs",
    "app_server_session.rs",
)
MODULE = "bottom_pane/chat_composer/suggestion"


def template(name):
    """按内部模板名读取 Rust 片段，保留换行。"""
    return (ROOT / "templates" / (name + ".in")).read_text()


def unique(src, old, new):
    """仅替换源码中唯一的目标串，缺失或歧义时报告定位点。"""
    count = src.count(old)
    if count != 1:
        raise ValueError(f"{old.strip()} 匹配 {count} 次")
    return src.replace(old, new)


def scoped(src, name, old, new):
    """只在指定的 rustfmt 缩进方法内替换唯一代码行。"""
    header = rf"^    (?:pub(?:\(\w+\))? )?(?:async )?fn {name}\("
    if len(re.findall(header, src, re.M)) != 1:
        raise ValueError(f"{name} 方法声明不唯一")
    pattern = header + r"[^{};]*?\{\n(?:        [^\n]*\n|\n)*    \}$"
    parts = re.findall(pattern, src, re.M | re.S)
    if len(parts) != 1:
        raise ValueError(f"{name} 匹配 {len(parts)} 次")
    body = parts[0]
    if body.splitlines().count(old) != 1:
        raise ValueError(f"{name} 定位失败 {old.strip()}")
    return unique(src, body, unique(body, "\n" + old + "\n", "\n" + new + "\n"))


def profile(app, events):
    """根据主线程和当前视图接口返回是否使用新版，未知组合停止。"""
    legacy = "    primary_thread_id: Option<ThreadId>,\n" in app
    modern = "self.root_thread_id()" in events
    if legacy == modern or (modern and "self.thread_views.current_key()" not in events):
        raise ValueError("无法确定主线程与后端接口")
    return modern


def accessor(src, name):
    """为指定类型插入独立访问器，不依赖相邻方法的名称。"""
    if "fn suggestion_composer" in src:
        raise ValueError(f"{name} 已有建议访问器")
    anchor = "impl " + name + " {\n"
    return unique(src, anchor, template(name) + "\n" + anchor)


def fields_and_init(src):
    """在输入框结构、初始化、按键和占位文字各接入一次。"""
    src = unique(src, "\nmod draft_state;\n", "\nmod draft_state;\nmod suggestion;\n")
    field = "\n    attachments: AttachmentState,\n"
    fields = "    suggestion: Option<tokio::sync::watch::Receiver<Option<suggestion::Draft>>>,\n    suggestion_turn: Option<String>,\n"
    if len(re.findall(r"^pub\(crate\) struct ChatComposer\b", src, re.M)) != 1:
        raise ValueError("ChatComposer 结构体声明不唯一")
    struct = src.partition("pub(crate) struct ChatComposer {\n")[2].partition("\n}")[0]
    src = unique(src, struct, unique(struct, field, field + fields))
    init = "            attachments: AttachmentState::default(),"
    src = scoped(
        src,
        "new_with_config",
        init,
        init + "\n            suggestion: None,\n            suggestion_turn: None,",
    )
    return src


def composer(src):
    """接入按键和占位文字，返回完整输入框源码。"""
    src = fields_and_init(src)
    key = "        if let Some((result, redraw)) = self.handle_remote_image_selection_key(&key_event) {"
    hook = "        if self.suggestion_key(key_event) {\n            return (InputResult::None, true);\n        }\n"
    src = scoped(src, "handle_key_event_without_popup", key, hook + key)
    return placeholder(src)


def placeholder(src):
    """用可见建议替换空白框占位文字，保留原始回退值。"""
    return scoped(
        src,
        "render_with_options",
        "                self.placeholder_text.as_str().to_string()",
        "                self.visible_suggestion().map(|(text, _)| text).unwrap_or_else(|| self.placeholder_text.clone())",
    )


def modules(modern):
    """返回随输入框一起生成的模块，旧版不编译尚不存在的持续任务字段。"""
    code = (ROOT / "suggestion.rs").read_text()
    tests = (ROOT / "tests/composer.rs").read_text()
    if not modern:
        code = unique(code, "if self.persistent_turn\n            || !self.is_empty()", "if !self.is_empty()")
        code = unique(code, "            || self.persistent_turn\n", "")
        tests = unique(tests, "[(true, false), (false, true)]", "[(true, false)]")
        tests = unique(
            tests, "        composer.persistent_turn = persistent;", "        assert!(!persistent);"
        )
    return {
        MODULE + ".rs": code,
        MODULE + "/tests.rs": tests,
        **{MODULE + "/" + f: (ROOT / f).read_text() for f in ("usage.rs", "filter.rs")},
    }


def detect(files):
    """拒绝已有注入和不支持的组合，返回新版接口是否可用。"""
    for name in (EVENTS, INPUT, WIDGET, PANE, COMPOSER):
        markers = (
            "suggestion_composer(",
            "mod suggestion;",
            "suggestion_turn:",
            "self.suggestion_key(",
            "self.visible_suggestion(",
            "suggestion: Option<tokio::sync::watch::Receiver",
            "suggestion: None,",
        )
        if any(marker in files[name] for marker in markers):
            raise ValueError(f"{name} 已包含建议代码")
    modern = profile(files[APP], files[EVENTS])
    if (
        modern != ("persistent_turn: bool," in files[COMPOSER])
        or "fn uses_embedded_app_server(" not in files[SESSION]
    ):
        raise ValueError("不支持的 Persistent 或 App Server 接口")
    return modern


def event_hook(kind):
    """按接口类型组装本地主会话事件监听代码。"""
    return unique(template("events"), "@identity@\n", template(kind))


def generate(files):
    """返回经结构检测的完整文件集合和选中的接口类型。"""
    modern = detect(files)
    kind = "current" if modern else "legacy"
    hook = event_hook(kind)
    event = "        self.observe_sidebar_agent_event(&notification);"
    esc = "            if self.should_handle_backtrack_esc(key_event) {"
    return {
        EVENTS: scoped(files[EVENTS], "handle_server_notification_event", event, hook + event),
        INPUT: scoped(files[INPUT], "handle_key_event", esc, template("escape") + esc),
        WIDGET: accessor(files[WIDGET], "ChatWidget"),
        PANE: accessor(files[PANE], "BottomPane"),
        COMPOSER: composer(files[COMPOSER]),
        **modules(modern),
    }, kind


def install(source, target):
    """从原始源码目录生成到隔离构建目录，相同文件不更新以保留编译缓存。"""
    output, kind = generate({f: (source / f).read_text() for f in FILES})
    for f, content in output.items():
        p = target / f
        if p.exists() and p.read_text() == content:
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        temp = p.with_suffix(".tmp")
        temp.write_text(content)
        temp.replace(p)
    return kind


if __name__ == "__main__":
    print(install(Path(sys.argv[1]), Path(sys.argv[2])))
