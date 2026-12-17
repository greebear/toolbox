"""用最小源码片段回归定位、线程隔离和跨版本行为。"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import adapter as a


class AdapterTest(unittest.TestCase):
    def test_neighbors(self):
        """相邻方法变化不应影响独立访问器，重复注入必须拒绝。"""
        for name in ("thread_view_id", "set_picker_usage_home"):
            src = "impl BottomPane {\n    fn " + name + "() {}\n}\n"
            out = a.accessor(src, "BottomPane")
            self.assertIn(src, out)
            self.assertEqual(out.count("fn suggestion_composer"), 1)
            with self.assertRaises(ValueError):
                a.accessor(out, "BottomPane")

    def test_partial(self):
        """部分注入不能继续覆盖，失败要指出具体文件。"""
        files = dict.fromkeys(a.FILES, "")
        files[a.COMPOSER] = "mod suggestion;"
        with self.assertRaisesRegex(ValueError, "chat_composer"):
            a.generate(files)

    def test_modules(self):
        """旧输入框不能引用持续任务字段，新版保留运行与休眠检查。"""
        for current in (True, False):
            output = a.modules(current)
            code = output[a.MODULE + ".rs"]
            self.assertIn("self.is_task_running", code)
            self.assertEqual("self.persistent_turn" in code, current)
            self.assertEqual("composer.persistent_turn" in output[a.MODULE + "/tests.rs"], current)

    def test_sampling_guards(self):
        """验证采样前检查持续任务，事件入口同时限定本地、后端和前台主线程。"""
        code = a.modules(True)[a.MODULE + ".rs"]
        finish = code.split("fn finish_suggestion_turn(", 1)[1].split("self.spawn_suggestion(", 1)[0]
        self.assertIn("return;", finish.split("if self.persistent_turn", 1)[1])
        for kind in ("current", "legacy"):
            guards = a.event_hook(kind).split("match &notification", 1)[0]
            self.assertIn("app_server_client.uses_embedded_app_server()", guards)
            self.assertIn("self.chat_widget.thread_id() == Some(id)", guards)
            self.assertIn("self.root_thread_id()" if kind == "current" else "self.primary_thread_id", guards)
            if kind == "current":
                self.assertIn(
                    "self.thread_views.current_key() == Some(app_server_client.backend_id().thread(id))",
                    guards,
                )

    def test_scope(self):
        """定位点缺失、重复或移入其他方法时拒绝修改。"""
        for body in ("", "        key\n" * 2, "    }\n    fn other() {\n        key\n"):
            with self.assertRaises(ValueError):
                a.scoped("    fn target() {\n" + body + "    }\n", "target", "        key", "new")

    def test_boundaries(self):
        """空方法、分号声明、重复方法不能误改下一方法。"""
        for header in (
            "fn target() {}",
            "fn target();",
            "fn target() {",
            "fn target() {}\n    fn target() {",
        ):
            src = f"    {header}\n    fn other() {{\n        key\n    }}\n"
            with self.subTest(header=header), self.assertRaises(ValueError):
                a.scoped(src, "target", "        key", "new")

    def test_duplicate_struct(self):
        """两个同名条件结构体即使字段不同也拒绝注入。"""
        first = "pub(crate) struct ChatComposer {\n    before: bool,\n    attachments: AttachmentState,\n}\n"
        second = "pub(crate) struct ChatComposer {\n    dummy: bool,\n}\n"
        with self.assertRaisesRegex(ValueError, "ChatComposer"):
            a.fields_and_init("mod extra;\nmod draft_state;\n" + first + second)

    def test_profile(self):
        """不把未知或混合接口当成旧版，线程身份不能降级。"""
        old = "    primary_thread_id: Option<ThreadId>,\n"
        modern = "self.root_thread_id()\nself.thread_views.current_key()"
        self.assertFalse(a.profile(old, ""))
        self.assertTrue(a.profile("", modern))
        for app, events in [("", ""), (old, modern), ("", "self.root_thread_id()")]:
            with self.assertRaises(ValueError):
                a.profile(app, events)


if __name__ == "__main__":
    unittest.main()
