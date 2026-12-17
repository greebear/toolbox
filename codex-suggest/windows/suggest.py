import ctypes as c
import re
import time
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes as wt
from pathlib import Path

from predict import last_event, predict, resolve

BASE = Path(__file__).resolve().parent

U, K, G = c.windll.user32, c.windll.kernel32, c.windll.gdi32
U.SetProcessDpiAwarenessContext(c.c_void_p(-4))
import uiautomation as ui  # noqa: E402 (set DPI awareness first)

K.OpenProcess.restype = c.c_void_p


def desktop(pid):
    h = K.OpenProcess(4096, False, pid)
    if not h:
        return False
    try:
        b = c.create_unicode_buffer(2048)
        return K.QueryFullProcessImageNameW(
            c.c_void_p(h), 0, b, c.byref(wt.DWORD(len(b)))
        ) and re.search(
            r"\\OpenAI\.Codex_[^\\]+\\app\\(?:ChatGPT|Codex)\.exe$", b.value, re.I
        )
    finally:
        K.CloseHandle(c.c_void_p(h))


def focus():
    w = U.GetForegroundWindow()
    pid = wt.DWORD()
    U.GetWindowThreadProcessId(w, c.byref(pid))
    if not desktop(pid.value):
        return
    f = ui.GetFocusedControl()
    if (
        not f
        or f.ProcessId != pid.value
        or f.ControlTypeName != "EditControl"
        or not f.ClassName.startswith("ProseMirror")
        or not f.HasKeyboardFocus
    ):
        return
    if f.GetValuePattern().Value.strip():
        return
    editor = f
    rect = f.BoundingRectangle
    if rect.width() < 240:
        return
    for _ in range(42):
        f = f.GetParentControl()
        if not f:
            return
        if f.ControlTypeName == "DocumentControl":
            if f.Name and w == U.GetForegroundWindow():
                return w, f.Name, rect, editor, f
            return


def log(state):
    path = BASE / "status.txt"
    previous = (
        path.read_text(encoding="utf8").splitlines()[-19:] if path.exists() else []
    )
    line = time.strftime("%F %T ") + state
    if not previous or previous[-1][20:] != state:
        path.write_text("\n".join(previous + [line]) + "\n", encoding="utf8")


def reading_rect(ctx):
    # Keep the preview anchored while the user selects text in this document.
    if len(ctx) < 5:
        return
    w, name, _, editor, document = ctx
    if U.GetForegroundWindow() != w or document.Name != name or editor.IsOffscreen:
        return
    rect = editor.BoundingRectangle
    if rect.width() >= 240 and not editor.GetValuePattern().Value.strip():
        return rect


# A non-activating native window leaves the composer focused.
def popup(rect, s, prefix="  Tab / →  ·  Esc 取消    "):
    width = min(1050, rect.width())
    lines = 1 + (sum(2 if ord(x) > 127 else 1 for x in s) + 28) * 12 // (width - 18)
    height = lines * 32 + 16
    hwnd = U.CreateWindowExW(
        0x08000088,
        "STATIC",
        prefix + s,
        0x80800281,
        rect.left,
        rect.top - height - 6,
        width,
        height,
        0,
        0,
        0,
        None,
    )
    if not hwnd:
        raise OSError()
    font = G.CreateFontW(
        -20, 0, 0, 0, 400, 0, 0, 0, 1, 0, 0, 5, 0, "Microsoft YaHei UI"
    )
    U.SendMessageW(hwnd, 0x30, font, 1)
    U.ShowWindow(hwnd, 4)
    return hwnd, font


def insert(s):
    # One Unicode input batch. No clipboard or Enter key.
    class Input(c.Structure):
        _fields_ = [
            ("type", c.c_size_t),
            ("vk", wt.WORD),
            ("scan", wt.WORD),
            ("flags", wt.DWORD),
            ("time", wt.DWORD),
            ("extra", c.c_size_t),
            ("pad", c.c_byte * 8),
        ]

    data = s.encode("utf-16-le")
    events = (Input * len(data))()
    for i in range(0, len(data), 2):
        for j in (0, 1):
            events[i + j] = Input(
                1, 0, int.from_bytes(data[i : i + 2], "little"), 4 + 2 * j
            )
    if U.SendInput(len(events), events, c.sizeof(Input)) != len(events):
        raise OSError()


U.SetWindowsHookExW.restype = c.c_void_p


def show(ctx, path, stamp, s, turn=None, status=False):
    w, name, r = ctx[:3]

    def draw(rect):
        return popup(rect, s, "  Suggest · Esc 关闭    ") if status else popup(rect, s)

    hwnd, font = draw(r)
    active = len(ctx) < 5 or ctx[3].HasKeyboardFocus
    action = []

    @c.WINFUNCTYPE(c.c_ssize_t, c.c_int, c.c_size_t, c.POINTER(wt.DWORD))
    def key(code, msg, info):
        if (
            code == 0
            and msg in (256, 260)
            and not action
            and active
            and U.GetForegroundWindow() == w
        ):
            vk = info[0]
            if (vk == 27 or (not status and vk in (9, 39))) and not any(
                U.GetAsyncKeyState(k) & 32768 for k in (16, 17, 18, 91, 92)
            ):
                action.append(vk)
                return 1
            # Only the actual editor value indicates typing. Copying and
            # navigating the reply must not discard the cached suggestion.
        return U.CallNextHookEx(None, code, msg, info)

    hook = U.SetWindowsHookExW(13, key, None, 0)
    try:
        if not hook:
            raise OSError()
        check = 0
        msg = wt.MSG()
        while not (BASE / "stop.flag").exists():
            while U.PeekMessageW(c.byref(msg), 0, 0, 0, 1):
                U.TranslateMessage(c.byref(msg))
                U.DispatchMessageW(c.byref(msg))
            if U.GetForegroundWindow() != w:
                log("hidden: window changed")
                return
            if action or time.monotonic() > check:
                now = focus()
                if now and now[:2] != ctx[:2]:
                    log("hidden: conversation changed")
                    return
                active = bool(now)
                if action and not active:
                    log("hidden: focus changed before acceptance")
                    return
                rect = now[2] if active else reading_rect(ctx)
                if not rect:
                    log("hidden: editor unavailable or nonempty")
                    return
                if str(rect) != str(r):
                    new_hwnd, new_font = draw(rect)
                    U.DestroyWindow(hwnd)
                    G.DeleteObject(font)
                    hwnd, font, r = new_hwnd, new_font, rect
                if path.stat().st_size != stamp:
                    stamp = path.stat().st_size
                    ev = last_event(path)
                    if not ev or ev[:2] != ("task_complete", turn):
                        log("hidden: turn changed")
                        return
                check = time.monotonic() + 0.25
                if action:
                    break
            time.sleep(0.016)
    finally:
        if hook:
            U.UnhookWindowsHookEx(c.c_void_p(hook))
        U.DestroyWindow(hwnd)
        G.DeleteObject(font)
    if (
        action
        and not status
        and action[0] in (9, 39)
        and U.GetForegroundWindow() == w
        and path.stat().st_size == stamp
    ):
        insert(s)
        log("draft inserted")
        return True
    else:
        log("dismissed: Esc" if action and action[0] == 27 else "stopped or changed")
        return True


def notice(ctx, text, until):
    hwnd, font = popup(ctx[2], text, "  Suggest  ·  ")
    try:
        msg = wt.MSG()
        while not until() and not (BASE / "stop.flag").exists():
            while U.PeekMessageW(c.byref(msg), 0, 0, 0, 1):
                U.TranslateMessage(c.byref(msg))
                U.DispatchMessageW(c.byref(msg))
            now = focus()
            if not now and reading_rect(ctx):
                now = ctx
            if not now or now[:2] != ctx[:2] or str(now[2]) != str(ctx[2]):
                return
            time.sleep(0.18)
    finally:
        U.DestroyWindow(hwnd)
        G.DeleteObject(font)


def run():
    mutex = K.CreateMutexW(None, False, "Local\\CodexSuggestDesktopV1")
    if not mutex or K.GetLastError() == 183:
        return
    stop = BASE / "stop.flag"
    stop.unlink(missing_ok=True)
    born = time.time()
    cache = {}
    last = None
    pool = ThreadPoolExecutor(max_workers=1)
    log("ready")
    while not stop.exists():
        time.sleep(0.55)
        try:
            ctx = focus()
            if not ctx:
                last = None
                continue
            path = resolve(ctx[1])
            if not path:
                log("waiting: no unique readable session")
                continue
            stamp = path.stat().st_size
            if last == (path, stamp):
                continue
            last = (path, stamp)
            event = last_event(path)
            if not event or event[0] != "task_complete":
                log("watching")
                continue
            _, turn, ts, q, a = event
            if (
                not turn
                or (turn not in cache and ts < max(born - 1, time.time() - 900))
                or not q
                or not a
            ):
                continue
            if turn not in cache:
                if len(cache) >= 128:
                    cache.pop(next(iter(cache)))
                log("predicting")
                job = pool.submit(predict, q, a)
                try:
                    notice(ctx, "正在生成建议…", job.done)
                    cache[turn] = (job.result(), "本轮没有合适的建议")
                except Exception as exc:
                    log(type(exc).__name__)
                    cache[turn] = ("", "预测失败，请查看运行状态")
            if cache[turn] is None:
                continue
            s, msg = cache[turn]
            now = focus()
            if not now and reading_rect(ctx):
                now = ctx
            if (
                not now
                or now[:2] != ctx[:2]
                or resolve(now[1]) != path
                or stop.exists()
            ):
                last = None
                continue
            stamp = path.stat().st_size
            current = last_event(path)
            if not current or current[:2] != event[:2]:
                continue
            log("suggestion visible" if s else "status visible: " + msg)
            if show(now, path, stamp, s or msg, turn, status=not s):
                cache[turn] = None
            else:
                last = None
        except Exception as e:
            log(type(e).__name__)
            last = None
    pool.shutdown()
    log("stopped")


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Windows desktop suggestion companion")
    parser.add_argument(
        "--enable-prediction",
        action="store_true",
        required=True,
        help="Send recent chat excerpts to the default Codex model. May incur charges.",
    )
    parser.parse_args()
    run()
