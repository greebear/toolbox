import json
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import suggest as s
from predict import clean, last_event, predict, resolve

assert clean(" 测试 ") == "测试"
for x in ("none", "/run", "!cmd", "a\nb", "a\u202eb", "a" * 121, ""):
    assert not clean(x)
with tempfile.TemporaryDirectory() as tmp, patch.object(s, "BASE", Path(tmp)):
    path = Path(tmp) / "test.jsonl"

    def add(t, **kw):
        with path.open("a", encoding="utf8") as f:
            f.write(
                json.dumps(
                    dict(type="event_msg", payload=dict(type=t, turn_id="1", **kw)),
                    separators=(",", ":"),
                )
                + "\n"
            )

    add("task_started")
    add(
        "item_completed",
        item=dict(type="UserMessage", content=[dict(type="text", text="问题")]),
    )
    add("task_complete", completed_at=1, last_agent_message="回答")
    assert last_event(path) == ("task_complete", "1", 1, "问题", "回答")
    ctx = (123, "mock", s.ui.Rect(-3000, 500, -2100, 600))
    real = s.U

    class Mock:
        def __getattr__(self, k):
            return getattr(real, k)

        def GetForegroundWindow(self):
            return 123

        def GetAsyncKeyState(self, k):
            return 0

        def SetWindowsHookExW(self, n, cb, h, t):
            assert cb(0, 256, s.c.pointer(s.wt.DWORD(vk))) == 1
            return 1

        def UnhookWindowsHookEx(self, *a):
            pass

    for vk in [9, 39, 27]:
        with (
            patch.object(s, "popup", return_value=(0, 0)),
            patch.object(s, "focus", return_value=ctx),
            patch.object(s, "insert") as put,
            patch.object(s, "U", Mock()),
            patch.object(s, "log"),
        ):
            s.show(ctx, path, path.stat().st_size, "中文草稿")
            assert put.call_count == int(vk != 27)
    with patch.object(s.U, "SendInput", side_effect=lambda n, data, size: n) as send:
        s.insert("中文草稿")
        n, arr, size = send.call_args.args
        assert n == 8 and size == 40 and all(not e.vk and e.scan != 13 for e in arr)

    # Simulate ten minutes of reading and a Page Down before accepting.
    class Reading(Mock):
        def SetWindowsHookExW(self, n, cb, h, t):
            self.cb = cb
            return 1

        def CallNextHookEx(self, *args):
            return 0

    reader = Reading()
    elapsed = [1]

    def advance(_):
        elapsed[0] += 300
        assert elapsed[0] <= 601
        key = 34 if elapsed[0] == 301 else 9
        reader.cb(0, 256, s.c.pointer(s.wt.DWORD(key)))

    with (
        patch.object(s, "popup", return_value=(0, 0)),
        patch.object(s, "focus", return_value=ctx),
        patch.object(s, "insert") as put,
        patch.object(s, "U", reader),
        patch.object(s, "log"),
        patch.object(s.time, "monotonic", side_effect=lambda: elapsed[0]),
        patch.object(s.time, "sleep", side_effect=advance),
    ):
        s.show(ctx, path, path.stat().st_size, "still here")
        put.assert_called_once_with("still here")
        assert elapsed[0] == 601
    # Reading a reply can blur or move the composer. Copy is not dismissal.
    from types import SimpleNamespace

    moved = s.ui.Rect(-3000, 520, -2100, 620)
    editor = SimpleNamespace(
        IsOffscreen=False,
        BoundingRectangle=moved,
        HasKeyboardFocus=True,
        GetValuePattern=lambda: SimpleNamespace(Value=""),
    )
    anchored = (*ctx, editor, SimpleNamespace(Name="mock"))
    for status in (True, False):
        elapsed[0] = 1

        def read_reply(_):
            elapsed[0] += 100
            assert elapsed[0] <= 301
            key = {101: 67, 201: 34, 301: 27}[elapsed[0]]
            reader.cb(0, 256, s.c.pointer(s.wt.DWORD(key)))

        with (
            patch.object(s, "popup", return_value=(0, 0)) as draw,
            patch.object(s, "focus", side_effect=[None, None, ctx, ctx]),
            patch.object(s, "insert") as put,
            patch.object(s, "U", reader),
            patch.object(s, "log"),
            patch.object(s.time, "monotonic", side_effect=lambda: elapsed[0]),
            patch.object(s.time, "sleep", side_effect=read_reply),
        ):
            assert s.show(anchored, path, path.stat().st_size, "preview", status=status)
            assert elapsed[0] == 301 and draw.call_count == 3
            put.assert_not_called()
    # A focus change between the key event and insertion invalidates the draft.
    vk = 9
    with (
        patch.object(s, "popup", return_value=(0, 0)),
        patch.object(s, "focus", return_value=(123, "other chat", ctx[2])),
        patch.object(s, "insert") as put,
        patch.object(s, "U", Mock()),
    ):
        s.show(ctx, path, path.stat().st_size, "stale")
        put.assert_not_called()
    add("task_started")
    assert last_event(path)[0] == "task_started"
    # Use real files so the runner's 8.3 temp directory and its long
    # spelling can be compared by file identity, including extended paths.
    home = Path(tmp)
    sessions = home / "sessions"
    sessions.mkdir()
    f = sessions / "rollout-a.jsonl"
    f.touch()
    outside = home / f.name
    outside.touch()
    wrong_id = sessions / "rollout-other.jsonl"
    wrong_id.touch()
    with (
        patch("predict.HOME", home),
        closing(sqlite3.connect(home / "state_5.sqlite")) as db,
    ):
        db.execute("create table threads(id,rollout_path,archived,source,name)")
        db.execute("insert into threads values('a',?,0,'vscode','example')", (str(f),))
        db.commit()
        assert resolve("example").samefile(f)
        extended = "\\\\?\\" + str(f.resolve())
        for spelling, valid in [
            (extended, True),
            (str(outside), False),
            ("\\\\?\\" + str(outside.resolve()), False),
            (str(wrong_id), False),
            (str(f), True),
        ]:
            db.execute("update threads set rollout_path=?", (spelling,))
            db.commit()
            result = resolve("example")
            if valid:
                assert result is not None and result.samefile(f), (
                    "valid session rejected"
                )
            else:
                assert result is None, "invalid session accepted"
        db.execute("insert into threads values('b',?,0,'vscode','example')", (str(f),))
        db.commit()
        assert resolve("example") is None
    with patch("predict.subprocess.Popen") as proc:
        assert not predict("token=example", "answer")
        proc.assert_not_called()
    with (
        patch("predict.engine", return_value="codex.exe"),
        patch("predict.subprocess.Popen") as proc,
    ):
        child = proc.return_value.__enter__.return_value
        child.communicate.return_value = (b"Add a test", None)
        child.returncode = 0
        assert predict("example question", "example answer") == "Add a test"
        cmd = proc.call_args.args[0]
        assert "--ephemeral" in cmd and cmd[cmd.index("--sandbox") + 1] == "read-only"
        assert "example question" not in " ".join(cmd)
        assert b"example question" in child.communicate.call_args.args[0]
print("passed")
