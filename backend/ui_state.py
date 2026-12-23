"""界面行为相关的原生能力：开关落盘、剪贴板、窗口置顶、错误日志、密钥。

这里只调用旧 File 对象已有的方法，不修改旧业务代码。
"""

import ctypes
import datetime
import os
import threading
import time

from .key_digests import digest_key

try:
    import pyperclip
except ImportError:  # 命令行验证环境可能没有剪贴板
    pyperclip = None


# 与 FileClass.py:954 judgment_current_option 读取的键一致
BEHAVIOR_KEYS = {
    "open_folder": ("打开文件夹", "whether_open_folder"),
    "auto_paste": ("启用自动粘贴", "whether_autopaste"),
    "topmost": ("复制后置顶", "whether_topmost"),
}

# 与 FileClass.py:864 update_key_file 写入的节/键一致
KEY_SECTION = "--.- . -.-"
KEY_OPTION = "--.- . -.-"

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
HWND_NOTOPMOST = -2
HWND_TOPMOST = -1


def read_behavior(file):
    """读三个行为开关与下载路径，返回 True/False。"""
    pairs = [pair for pair in BEHAVIOR_KEYS.values()]
    pairs.append(("下载路径", "download_path"))
    values = file.read_config_file(file.app_settings_config, file.app_settings_path, pairs)

    result = {}
    for name, value in zip(BEHAVIOR_KEYS, values[:3]):
        result[name] = str(value).strip().lower() == "true"
    result["download_path"] = values[3] or ""
    return result


def set_behavior(file, name, value):
    """把开关写回旧程序读取的 ini 节/键，重启旧程序也认。"""
    if name not in BEHAVIOR_KEYS:
        raise ValueError("未知的开关: %s" % name)
    section, key = BEHAVIOR_KEYS[name]
    file.write_config_file(
        file.app_settings_config,
        file.app_settings_path,
        [(section, key, "True" if value else "False")],
    )


def error_log_info(file):
    """错误日志文件位置与条数，用于工具栏按钮的提示。"""
    path = file.error_file_path
    if not path or not os.path.isfile(path):
        return {"count": 0, "last": "", "path": path or ""}
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        lines = [line.rstrip("\r\n") for line in f if line.strip()]
    return {"count": len(lines), "last": lines[-1] if lines else "", "path": path}


def key_info(file):
    """当前保存的密钥（哈希串）、激活状态、今日使用次数。"""
    key = file.read_config_file(
        file.store_key_and_used_times_config,
        file.store_key_and_used_times_file_path,
        [(KEY_SECTION, KEY_OPTION)],
    )[0]
    activated, used_times = file.read_key_and_used_count_file()
    return {
        "key": key or "",
        "activated": bool(activated),
        "used_times": int(used_times),
    }


def save_key(file, text):
    """复刻 AppClass.modify_input_key + FileClass.update_key_file 的判定。

    只把输入密钥的 SHA-256 摘要写进 xvhg.ini, 不落盘明文。
    """
    hash_key = (text or "").strip()
    if not hash_key:
        return {"ok": False, "error": "请输入密钥"}

    digest = digest_key(hash_key)
    file.write_config_file(
        file.store_key_and_used_times_config,
        file.store_key_and_used_times_file_path,
        [(KEY_SECTION, KEY_OPTION, digest)],
    )

    month = datetime.datetime.now().strftime("%m")
    activated = digest == file.key_digest_dict.get(month)
    if activated:
        return {
            "ok": True,
            "activated": True,
            "title": "哇塞~ 你真厉害",
            "message": "快去使用程序吧！！",
        }
    return {
        "ok": True,
        "activated": False,
        "title": "不对哟~",
        "message": "我的密钥可是很复杂的",
    }


def clipboard_text():
    if pyperclip is None:
        return None
    try:
        return pyperclip.paste()
    except Exception:
        return None


def _find_window(title):
    """找窗口句柄：先问 pywebview 自己，再按标题找。

    标题为空时绝不能调 FindWindowW——它会匹配到任意一个无标题窗口
    （任务栏、桌面之类），把无关的窗口置顶。
    """
    try:
        import webview

        if webview.windows:
            native = webview.windows[0].native
            handle = getattr(native, "Handle", None)
            if handle is not None:
                return int(handle.ToInt32())
    except Exception:
        pass
    if not title:
        return 0
    try:
        return ctypes.windll.user32.FindWindowW(None, title) or 0
    except Exception:
        return 0


def _win32_topmost(hwnd, on):
    """直接调 SetWindowPos。参数类型要显式声明，否则 64 位下句柄会被截断。"""
    try:
        user32 = ctypes.windll.user32
        user32.SetWindowPos.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p,
            ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
            ctypes.c_uint,
        ]
        user32.SetWindowPos.restype = ctypes.c_bool
        insert_after = HWND_TOPMOST if on else HWND_NOTOPMOST
        return bool(
            user32.SetWindowPos(
                ctypes.c_void_p(hwnd),
                ctypes.c_void_p(insert_after),
                0, 0, 0, 0,
                SWP_NOSIZE | SWP_NOMOVE,
            )
        )
    except Exception:
        return False


def _set_on_top(on, title=""):
    """用 pywebview 的 on_top（Windows 上就是窗体的 TopMost）。

    比 SetWindowPos 可靠：不用按标题猜句柄，改了标题也不会失效。
    """
    try:
        import webview

        if webview.windows:
            webview.windows[0].on_top = bool(on)
            return True
    except Exception:
        pass

    # 兜底：pywebview 不可用时直接调 Win32
    hwnd = _find_window(title)
    if not hwnd:
        return False
    return _win32_topmost(hwnd, on)


def focus_window(title):
    """把窗口提到最前。

    不再用 AttachThreadInput：它会把后台剪贴板线程和前台线程的输入队列绑在一起，
    WebView2 正在处理复制/弹窗时两边互相等待，界面就整个卡死。这里只用
    ShowWindow + SetForegroundWindow，最多被 Windows 前台锁挡成闪一下任务栏；
    自动粘贴的主要效果由 topmost_temporarily 的 TopMost 保证，不依赖抢焦点。
    """
    hwnd = _find_window(title)
    if not hwnd:
        return False
    try:
        user32 = ctypes.windll.user32
        user32.ShowWindow(ctypes.c_void_p(hwnd), 9)  # SW_RESTORE
        user32.SetForegroundWindow(ctypes.c_void_p(hwnd))
        return True
    except Exception:
        return False


def topmost_temporarily(title, seconds=1.5):
    """复刻旧程序的「粘贴后置顶」。

    旧 DecoratorClass 是 300 毫秒，人眼几乎看不出变化，容易误判成没生效，
    这里放宽到 1.5 秒；按钮状态仍是 ini 里的 whether_topmost 控制的。
    """
    ok = _set_on_top(True, title)
    focus_window(title)
    if not ok:
        return False

    def restore():
        time.sleep(seconds)
        _set_on_top(False, title)

    threading.Thread(target=restore, daemon=True).start()
    return True
