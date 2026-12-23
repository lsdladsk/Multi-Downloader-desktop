"""01 采集视频的 pywebview 桥。

只做一条链路：链接文本 -> 识别平台 -> 调用旧 DownloadTask 子类 -> 队列事件 -> 前端表格。
不改旧业务代码；旧代码需要的 app_root / app_class / 进度条 / 弹窗都在适配对象里顶上。

注意：pywebview 会遍历 js_api 对象的公开属性。旧 File 的 internal_dir 属性
在没有走完整初始化时会抛异常，所以桥对象上不挂旧对象，全部收进 _LegacyAdapter。
"""

import base64
import configparser
import glob
import json
import os
import queue
import random
import re
import subprocess
import tempfile
import threading
import time
import traceback
import urllib.request
import webbrowser

from . import ai_chat, app_dirs, cover_store, history_db, ui_state
from . import DownloadTaskClass as TaskModule
from .FileClass import File


# 窗口名称
WINDOW_TITLE = "Multi Downloader v1.4.1"

# 程序目录 = exe / MultiDownloader.py 所在目录；目录口径统一收在 app_dirs，这里只取别名
BASE_DIR = app_dirs.program_dir()


def _tool_path(filename):
    """工具文件（ffmpeg、version_info 等）的路径。

    源码/PyCharm 环境放在 TogetherPackage 子目录；打包时若用 --include-raw-dir
    把工具文件摊平到程序根目录，就退回根目录找。两种情况共用一套逻辑。
    """
    nested = os.path.join(BASE_DIR, "TogetherPackage", filename)
    if os.path.isfile(nested):
        return nested
    return os.path.join(BASE_DIR, filename)


# 语录缓存：文件只读一次，之后每分钟随机取一条，不再读盘
_QUOTE_CACHE = {"lines": None}

# 左下角轮播语录的文件名（放在 TogetherPackage 下，打包摊平后放根目录）。
# 一行一条；改名或换文件只改这一行，文件不存在时为空白，不报错。
QUOTE_FILE = "bottom.txt"


def _load_quotes():
    """读 TogetherPackage/bottom.txt，一行一条语录。

    读不到文件就返回空列表，前端保持空白，不影响其它功能。
    """
    if _QUOTE_CACHE["lines"] is not None:
        return _QUOTE_CACHE["lines"]

    path = _tool_path(QUOTE_FILE)
    try:
        with open(path, encoding="utf-8", errors="ignore") as handle:
            lines = [line.strip() for line in handle if line.strip()]
    except Exception:
        lines = []

    _QUOTE_CACHE["lines"] = lines
    return lines


def _folder_stamp(folder, suffixes):
    """把目录里各类文件的 mtime 拼成指纹，用来判断界面/后端代码有没有改过。"""
    parts = []
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return ""
    for name in names:
        if not name.endswith(suffixes):
            continue
        try:
            st = os.stat(os.path.join(folder, name))
        except OSError:
            continue
        parts.append("%s:%d" % (name, st.st_mtime_ns))
    return "|".join(parts)


def _files_stamp(folder, names):
    """只认这几个固定文件，临时文件/截图不会把界面刷掉。"""
    parts = []
    for name in names:
        try:
            st = os.stat(os.path.join(folder, name))
        except OSError:
            continue
        parts.append("%s:%d" % (name, st.st_mtime_ns))
    return "|".join(parts)


WEB_FILES = ("index.html", "app.js", "style.css")


PLATFORM_META = {
    "DY": {"name": "抖音", "css": "dy"},
    "XHS": {"name": "小红书", "css": "xhs"},
    "BILIBILI": {"name": "哔哩哔哩", "css": "bili"},
    "XINPIANCHANG": {"name": "新片场", "css": "xpc"},
    "KS": {"name": "快手", "css": "ks"},
    "AGW": {"name": "爱给网", "css": "agw"},
}

COOKIES = {
    "DY": ("抖音cookies", "dy_cookies"),
    "XHS": ("小红书cookies", "xhs_cookies"),
    "BILIBILI": ("哔哩哔哩cookies", "bilibili_cookies"),
    "XINPIANCHANG": ("新片场cookies", "xinpianchang_cookies"),
    "KS": ("快手cookies", "ks_cookies"),
    "AGW": ("爱给网cookies", "agw_cookies"),
}

# 启动浏览器 / 获取 cookies 的六个平台，网址与节名照抄
# MultiThreadingClass 里 task['launch_browser'] 和 task['get_cookies'] 两张表
BROWSER_TARGETS = {
    "dy": {
        "name": "抖音",
        "url": "https://www.douyin.com/?recommend=1",
        "section": "抖音cookies",
        "key": "dy_cookies",
        "css": "dy",
    },
    "xhs": {
        "name": "小红书",
        "url": "https://www.xiaohongshu.com/explore",
        "section": "小红书cookies",
        "key": "xhs_cookies",
        "css": "xhs",
    },
    "bilibili": {
        "name": "哔哩哔哩",
        "url": "https://www.bilibili.com/",
        "section": "哔哩哔哩cookies",
        "key": "bilibili_cookies",
        "css": "bili",
    },
    "xinpianchang": {
        "name": "新片场",
        "url": "https://www.xinpianchang.com/",
        "section": "新片场cookies",
        "key": "xinpianchang_cookies",
        "css": "xpc",
    },
    "ks": {
        "name": "快手",
        "url": "https://www.kuaishou.com/new-reco",
        "section": "快手cookies",
        "key": "ks_cookies",
        "css": "ks",
    },
    "agw": {
        "name": "爱给网",
        "url": "https://www.aigei.com/",
        "section": "爱给网cookies",
        "key": "agw_cookies",
        "css": "agw",
    },
}


# ---------- 浏览器调试端口探测 / 清理（给「启动浏览器」用） ----------

def _browser_port_status(port):
    """探测本机调试端口上是否已有浏览器，以及它是不是无头模式。

    返回 (alive, is_headless)。Chrome 的无头模式 UA 里带 HeadlessChrome，
    据此区分；连不上就当没有浏览器。
    """
    url = "http://127.0.0.1:%s/json/version" % port
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(url, timeout=1.5) as resp:
            info = json.loads(resp.read().decode("utf-8", "ignore"))
        ua = str(info.get("User-Agent", ""))
        return True, ("headless" in ua.lower())
    except Exception:
        return False, False


def _close_browser_on_port(port, timeout=6):
    """结束占着调试端口的浏览器进程（只用于清掉旧无头实例），等端口释放。"""
    try:
        import psutil
    except Exception:
        return False
    pids = set()
    try:
        for conn in psutil.net_connections(kind="tcp"):
            laddr = getattr(conn, "laddr", None)
            if conn.status == psutil.CONN_LISTEN and laddr and laddr.port == int(port) and conn.pid:
                pids.add(conn.pid)
    except Exception:
        return False
    for pid in pids:
        try:
            proc = psutil.Process(pid)
            for child in proc.children(recursive=True):
                try:
                    child.kill()
                except Exception:
                    pass
            proc.kill()
        except Exception:
            pass
    deadline = time.time() + timeout
    while time.time() < deadline:
        alive, _ = _browser_port_status(port)
        if not alive:
            return True
        time.sleep(0.25)
    return not _browser_port_status(port)[0]


def _clear_driver_cache():
    """清掉 DrissionPage 进程内的浏览器对象缓存，避免继续复用已结束的实例。"""
    try:
        from DrissionPage._base.chromium import Chromium
        from DrissionPage._pages.chromium_page import ChromiumPage

        Chromium._BROWSERS.clear()
        ChromiumPage._PAGES.clear()
    except Exception:
        pass


# 采集类型名称，取自 AppClass.py:350 dropdown_list；只用于提示文案
TYPE_NAMES = {
    "01": "采集视频",
    "02": "采集图片",
    "03": "采集主页信息",
    "04": "采集视频评论区",
    "05": "采集图片评论区",
    "06": "采集视频弹幕",
    "07": "采集直播间弹幕",
    "08": "采集批量视频",
    "09": "采集番剧视频",
    "10": "采集选集视频",
    "11": "采集合集视频",
    "12": "采集音频文件",
}

LINK_CLEAN_RE = re.compile(r"https?://[A-Za-z0-9\-._~:/?#\[\]@!$&'()*+,;=%]+")

# 旧规则只认抖音短链、B 站带尾斜杠。这里补常见地址栏形式，旧规则匹配不到时才用。
EXTRA_RULES = {
    "01": {
        "DY": [re.compile(r"https://www\.douyin\.com/video/\d+")],
        "XHS": [re.compile(r"https://www\.xiaohongshu\.com/explore/[a-zA-Z0-9]+")] ,
        "BILIBILI": [re.compile(r"https://www\.bilibili\.com/video/BV[0-9A-Za-z]+")],
    },
    "02": {
        "DY": [
            re.compile(r"https://www\.douyin\.com/video/\d+"),
            re.compile(r"https://www\.douyin\.com/note/\d+"),
        ],
        "XHS": [
            re.compile(r"https://www\.xiaohongshu\.com/explore/[a-zA-Z0-9]+"),
            re.compile(r"https://www\.xiaohongshu\.com/discovery/item/[a-zA-Z0-9]+"),
        ],
        "BILIBILI": [re.compile(r"https://www\.bilibili\.com/opus/\d+")],
    },
    "03": {
        "DY": [re.compile(r"https://www\.douyin\.com/user/MS4wLjABAAAA[\w-]+")],
        "XHS": [re.compile(r"https://www\.xiaohongshu\.com/user/profile/[a-zA-Z0-9]+")],
        "BILIBILI": [re.compile(r"https://space\.bilibili\.com/\d+(?:/upload/video)?")],
    },
    "04": {
        "DY": [re.compile(r"https://www\.douyin\.com/video/\d+")],
        "XHS": [re.compile(r"https://www\.xiaohongshu\.com/explore/[a-zA-Z0-9]+")],
        "BILIBILI": [re.compile(r"https://www\.bilibili\.com/video/BV[0-9A-Za-z]+")],
    },
    "05": {
        "DY": [
            re.compile(r"https://www\.douyin\.com/video/\d+"),
            re.compile(r"https://www\.douyin\.com/note/\d+"),
        ],
        "XHS": [re.compile(r"https://www\.xiaohongshu\.com/discovery/item/[a-zA-Z0-9]+")],
        "BILIBILI": [re.compile(r"https://www\.bilibili\.com/opus/\d+")],
    },
    "06": {
        "DY": [re.compile(r"https://www\.douyin\.com/video/\d+")],
    },
    "07": {
        "DY": [re.compile(r"https://live\.douyin\.com/\d+|https://www\.douyin\.com/follow/live/\d+")],
    },
    "08": {
        "BILIBILI": [re.compile(r"https://space\.bilibili\.com/\d+(?:/upload/video)?")],
    },
    "09": {
        "BILIBILI": [re.compile(r"https://www\.bilibili\.com/bangumi/play/[\w]+/?")],
    },
    "10": {
        "BILIBILI": [re.compile(r"https://www\.bilibili\.com/video/BV[0-9A-Za-z]+")],
    },
    "11": {
        "BILIBILI": [re.compile(r"https://www\.bilibili\.com/video/BV[0-9A-Za-z]+")],
    },
    "12": {
        "AGW": [re.compile(r"https://www\.aigei\.com/item/[\w]+(?:\.html)?")],
    },
}

# 新界面已经接通的采集类型
SUPPORTED_TYPES = tuple(TYPE_NAMES.keys())

# 各类型识别不到链接时的提示
TYPE_LINK_HINT = {
    "01": "抖音 / 小红书 / 哔哩哔哩 / 新片场 / 快手",
    "02": "抖音 / 小红书 / 哔哩哔哩图文或动态",
    "03": "抖音 / 小红书 / 哔哩哔哩个人主页",
    "04": "抖音 / 小红书 / 哔哩哔哩视频",
    "05": "抖音 / 小红书 / 哔哩哔哩图文",
    "06": "抖音视频",
    "07": "抖音直播间",
    "08": "哔哩哔哩个人主页",
    "09": "哔哩哔哩番剧",
    "10": "哔哩哔哩视频",
    "11": "哔哩哔哩视频",
    "12": "爱给网音频",
}



class SimpleVar:
    """替代 tk.StringVar / tk.BooleanVar，只需要 get/set。"""

    def __init__(self, value):
        self.value = value

    def get(self):
        return self.value

    def set(self, value):
        self.value = value


class FakeRoot:
    """旧代码用 app_root.after(0, callback) 把进度抛回主线程；这里直接同步执行。"""

    def after(self, delay, func, *args):
        func(*args)
        return None


class NoPopup:
    """把旧代码的 Tk 弹窗改成前端轻提示，避免在 pywebview 之外弹 Tk 窗口。"""

    def __init__(self, bridge):
        self._bridge = bridge

    def _notice(self, title, message):
        self._bridge._emit("notice", {"title": str(title), "message": str(message)})

    def popup_showwarning(self, title, message, parent_frame=None):
        self._notice(title, message)
        return "ok"

    def popup_showinfo(self, title, message, parent_frame=None):
        self._notice(title, message)
        return "ok"

    def popup_showerror(self, title, message, parent_frame=None):
        # 旧程序弹完错误框会由 handle_thread_result 落 error.log；
        # 这里有些错误不会走那条路径（如合并失败），主动补记一条。
        try:
            if getattr(self._bridge, "_file", None):
                self._bridge._file.write_error_message_to_file(
                    "%s: %s" % (title, message)
                )
        except Exception:
            pass
        self._notice(title, message)
        return "ok"

    def popup_askokcancel(self, title, message, parent_frame=None):
        self._notice(title, message)
        return True


class _TaskTimeProxy:
    """替旧下载代码里的 time.sleep 加取消检查：点了终止后不用等随机休眠结束。"""

    def __init__(self, real_time, cancel_event, cancel_exc):
        self._real = real_time
        self._event = cancel_event
        self._exc = cancel_exc

    def __getattr__(self, name):
        return getattr(self._real, name)

    def sleep(self, seconds):
        try:
            wait_for = max(0.0, float(seconds or 0))
        except (TypeError, ValueError):
            wait_for = 0.0
        if self._event.is_set():
            raise self._exc("已手动终止下载")
        if wait_for <= 0:
            return
        if self._event.wait(wait_for):
            raise self._exc("已手动终止下载")


class _LegacyAdapter:
    """旧 DownloadTask 期望的 app_class 形状。"""

    def __init__(self, file, emit, cancel_event=None):
        self._emit_callback = emit
        self.file_class = file
        self._cancel_event = cancel_event
        self.app_root = FakeRoot()
        self.app_class = self
        self.download_number = 0
        self.current_task_id = None
        self.current_platform = None
        self.current_type = "01"
        self._bili_phase = 0
        self._last_raw_progress = -1
        self._image_total = 0

        # 与 App.__init__ 的 14 个选项保持一致
        self.all_settings_option_dict = {
            "dy_save_option": SimpleVar("default"),
            "xhs_save_option": SimpleVar("default"),
            "bilibili_save_option": SimpleVar("default"),
            "xinpianchang_save_option": SimpleVar("default"),
            "launch_browser_option": SimpleVar("default"),
            "user_folder_option": SimpleVar("default"),
            "browser_launch_port_option": SimpleVar("default"),
            "head_mode_option": SimpleVar(True),
            "close_browser_option": SimpleVar(True),
            "open_folder_option": SimpleVar(True),
            "enable_autopaste_option": SimpleVar(True),
            "enable_topmost_option": SimpleVar(True),
            "download_path_option": SimpleVar(True),
            "browser_mute_option": SimpleVar(True),
            "enable_transcode_option": SimpleVar(False),
        }

        # 旧程序每次循环都会用 judgment_current_option 从 ini 刷新这些开关；
        # 适配层也要读一遍，否则「完成后打开」永远按默认的 True 走。
        try:
            file.judgment_current_option(self.all_settings_option_dict)
        except Exception:
            pass

        # 直播间弹幕缓冲：websocket 回调一秒能来几十上百条，
        # 逐条推给前端会把页面刷爆，这里按时间窗口合并成一批
        self._barrage_buf = []
        self._barrage_lock = threading.Lock()
        self._barrage_last_flush = 0.0
        # 直播弹幕的 websocket 连接，界面点「断开」时靠它关闭
        self._live_ws = None

    def check_cancelled(self):
        ev = self._cancel_event
        if ev is not None and ev.is_set():
            raise TaskModule.DownloadCancelled("已手动终止下载")

    def _flush_barrage(self):
        """把缓冲区里剩下的弹幕一次性推给前端。"""
        with self._barrage_lock:
            if not self._barrage_buf:
                return
            lines = self._barrage_buf[:]
            self._barrage_buf.clear()
            self._barrage_last_flush = time.time()
        self._emit_callback("barrage", {"lines": lines, "id": self.current_task_id})

    def update_progress_bar(self, update_value=0, display_text="提示文本", mode="indeterminate"):
        if not self.current_task_id:
            return

        payload = {
            "id": self.current_task_id,
            "status": "downloading",
            "text": str(display_text or ""),
        }

        # 02 采集图片：旧代码只给文字不给数值，这里按「第几张/共几张」补一条进度
        if self.current_type == "02":
            text = payload["text"]
            got = re.search(r"正在提取图片链接(\d+)", text)
            if got:
                n = int(got.group(1))
                self._image_total = max(self._image_total, n)
                payload["progress"] = min(45, int(45 * n / (n + 8)))
            saved = re.search(r"正在保存图片(\d+)", text)
            if saved:
                n = int(saved.group(1))
                total = max(self._image_total, n, 1)
                payload["progress"] = min(98, 45 + int(53 * n / total))

        # B 站是「视频 + 音频」两段下载，旧代码两段都报 0-100。
        # 这里合成一条 0-100 的总进度，避免进度条从 100 掉回 8。
        if mode == "determinate":
            raw = max(0, min(100, int(update_value or 0)))
            if self.current_platform == "BILIBILI":
                if self._bili_phase == 0 and self._last_raw_progress >= 90 and raw < 50:
                    self._bili_phase = 1
                overall = raw * 0.5 if self._bili_phase == 0 else 50 + raw * 0.5
                payload["progress"] = int(overall)
                self._last_raw_progress = raw
            else:
                payload["progress"] = raw

        self._emit_callback("task", payload)

    def handle_thread_result(self, info_title="提示信息", message="", error_title="报错信息", error="", save_state="保存失败"):
        """旧代码的线程收尾：只保留错误日志和次数统计，不弹 Tk 窗。"""
        # 任务结束时把最后没攒满一批的弹幕也推出去，不然界面上会少几条
        try:
            self._flush_barrage()
        except Exception:
            pass
        if error:
            try:
                self.file_class.write_error_message_to_file(str(error))
            except Exception:
                pass
        if save_state == "保存成功":
            try:
                self.file_class.update_usage_count()
            except Exception:
                pass

    def display_barrage_window(self, text="", *args, **kwargs):
        """收集直播间弹幕，按 0.25 秒一批推给前端面板。"""
        if not text:
            return
        now = time.time()
        with self._barrage_lock:
            self._barrage_buf.append(str(text))
            # 直播间人爆满时先攒着，超过 3000 条丢最旧的，防止内存一直涨
            if len(self._barrage_buf) > 3000:
                del self._barrage_buf[:-3000]
            # 没到时间窗、也没攒够一批，就先存着
            if now - self._barrage_last_flush < 0.25 and len(self._barrage_buf) < 200:
                return
            lines = self._barrage_buf[:]
            self._barrage_buf.clear()
            self._barrage_last_flush = now
        self._emit_callback("barrage", {"lines": lines, "id": self.current_task_id})

    def set_barrage_socket(self, ws):
        """记下当前直播弹幕的 websocket，方便界面主动断开。"""
        self._live_ws = ws

    def stop_barrage(self):
        """断开直播弹幕连接；run_forever() 会因此返回，任务按正常流程收尾。"""
        ws = self._live_ws
        if ws is None:
            return False
        self._live_ws = None
        try:
            ws.close()
            return True
        except Exception:
            return False

    def popup_showinfo(self, title, message, parent_frame=None):
        """旧代码的 Tk 提示框，web 版改成前端轻提示。"""
        self._emit_callback("notice", {"title": str(title), "message": str(message)})
        return "ok"


class VideoBridge:
    def __init__(self):
        self._events = queue.Queue()
        self._tasks = {}
        self._running = False
        self._cancel_event = threading.Event()
        self.init_error = None
        # 新界面「保留音频」开关：下载完视频后用 ffmpeg 另存一份 mp3（默认关）
        self.keep_audio = False
        self._audio_extracted = {}

        self._file = None
        self._task_module = None
        self._download_classes = {}
        self._adapter = None
        self._modal_open = False
        self._browser = None
        self._browser_busy = False
        self._browser_error = ""
        self._stamp_time = 0.0
        self._stamp_value = None
        # 进程启动那一刻的代码指纹。之后磁盘变了就说明跑的是旧代码，
        # 界面刷新过也骗不过它（前端基线会被刷新重置，这个不会）
        self._boot_stamp = None

        try:
            self._init_legacy()
        except Exception as exc:
            self.init_error = "%s: %s" % (type(exc).__name__, exc)
            traceback.print_exc()
            # 界面上的 toast 只有一行，控制台又容易被关掉；
            # 完整 traceback 落到 error.log，界面「报错信息」里能直接看到
            try:
                log_path = os.path.join(app_dirs.data_dir(), "error.log")
                with open(log_path, "a", encoding="utf-8") as fh:
                    fh.write("[%s] 下载后端初始化失败：%s\n"
                             % (time.strftime("%Y-%m-%d %H:%M:%S"), self.init_error))
                    fh.write(traceback.format_exc()[:2000] + "\n\n")
            except Exception:
                pass

        self._boot_stamp = self._stamps()["backend"]

        if self.init_error is None:
            # 旧程序是装饰器里每 500ms 轮询剪贴板，这里用独立线程模拟。
            threading.Thread(target=self._clipboard_loop, daemon=True).start()

    # ---------- 初始化 ----------
    def _init_legacy(self):
        # 业务类都在 backend/ 内，直接相对导入即可（不再需要旧的 ExtraPackClass 假包）
        # from . import DownloadTaskClass as task_module
        # from .FileClass import File

        self._task_module = TaskModule
        self._download_classes = {
            "DY": TaskModule.DouYinDownload,
            "XHS": TaskModule.XHSDownload,
            "BILIBILI": TaskModule.BiliBiliDownload,
            "XINPIANCHANG": TaskModule.XINPIANCHANGDownload,
            "KS": TaskModule.KSDownload,
            "AGW": TaskModule.AigeiwangDownload,
        }

        # 旧代码里 B 站合并失败会直接调 PopupWindow；换成前端提示
        TaskModule.PopupWindow = NoPopup(self)

        # 旧代码里的随机休眠换成可中断版本，终止下载时不必干等几秒
        TaskModule.time = _TaskTimeProxy(time, self._cancel_event, TaskModule.DownloadCancelled)

        # File 内部自己从 app_dirs 取数据目录，这里只给程序目录
        self._file = File()

        # ffmpeg 可能在 TogetherPackage 子目录（源码），或已摊平到程序根目录（打包）
        ffmpeg = _tool_path("ffmpeg.exe")
        if os.path.exists(ffmpeg) and not os.path.exists(self._file.ffmpeg_file_path):
            self._file.ffmpeg_file_path = ffmpeg

        self._adapter = _LegacyAdapter(self._file, self._emit, self._cancel_event)

        try:
            # DrissionPage 缺失时不该拖垮下载，单独记下来给前端提示
            from .BrowserSettingsClass import BrowserSettings
            self._browser = BrowserSettings
        except Exception as exc:
            self._browser_error = "%s: %s" % (type(exc).__name__, exc)

    # ---------- 事件 ----------
    def _emit(self, kind, payload):
        data = dict(payload or {})
        data["type"] = kind
        self._events.put(data)

    def poll_events(self):
        items = []
        while True:
            try:
                items.append(self._events.get_nowait())
            except queue.Empty:
                break
        stamps = self._stamps()
        # 前端拿这两个指纹判断「界面/后端代码改过了」，改完不用关窗口
        return {
            "events": items,
            "web": stamps["web"],
            "backend": stamps["backend"],
            # 磁盘上的后端代码 和 正在跑的进程 不一回事：这个才是「要不要重启」
            "stale": bool(self._boot_stamp) and stamps["backend"] != self._boot_stamp,
            "running": bool(self._running),
        }

    def _stamps(self):
        now = time.time()
        if self._stamp_value is not None and now - self._stamp_time < 0.3:
            return self._stamp_value
        self._stamp_time = now
        self._stamp_value = {
            "web": _files_stamp(BASE_DIR, WEB_FILES),
            "backend": _folder_stamp(BASE_DIR, (".py",))
            + "#"
            + _folder_stamp(os.path.join(BASE_DIR, "backend"), (".py",)),
        }
        return self._stamp_value

    def _clipboard_loop(self):
        """自动粘贴 + 粘贴后置顶，对应旧程序 DecoratorClass.control_monitor_clipboard。"""
        last = ui_state.clipboard_text() or ""
        while True:
            time.sleep(0.3)
            try:
                # 弹窗（输入密钥等）打开时连剪贴板都不读。
                # 卡死的真正原因是 pyperclip 的 OpenClipboard 和 WebView2 的
                # 复制操作互抢剪贴板，不是抢焦点；只要不轮询就不会卡。
                # last 置空：关闭弹窗后第一行只读不粘，避免把密钥塞进主输入框。
                if self._modal_open:
                    last = None
                    continue
                options = self._adapter.all_settings_option_dict
                current = ui_state.clipboard_text()
                if current is None:
                    continue
                if last is None:
                    # 弹窗刚关，把当前内容当基线，不触发粘贴
                    last = current
                    continue
                if (options["enable_autopaste_option"].get()
                        and current != last):
                    if options["enable_topmost_option"].get():
                        ui_state.topmost_temporarily(WINDOW_TITLE)
                    else:
                        ui_state.focus_window(WINDOW_TITLE)
                    self._emit("autopaste", {"text": current})
                # 开关关着时也要跟住剪贴板，避免重新打开后把旧内容粘进来
                last = current
            except Exception:
                continue

    def get_backend_status(self):
        return {
            "ok": self.init_error is None,
            "error": self.init_error,
            "running": self._running,
        }

    def quit_app(self):
        """真正退出：停托盘 + 销毁窗口。点 X 走的是隐藏，不走这里。"""
        # 打标记：destroy() 也会触发 closing 事件，入口处的拦截要放行这次
        self._quitting = True
        try:
            tray = getattr(self, "_tray_icon", None)
            if tray is not None:
                tray.stop()
        except Exception:
            pass
        try:
            window = getattr(self, "_window", None)
            if window is not None:
                window.destroy()
        except Exception:
            pass
        return {"ok": True}

    def get_quote(self):
        """左下角状态栏的轮播语录：随机返回一条。"""
        quotes = _load_quotes()
        if not quotes:
            return {"ok": False, "quote": ""}
        return {"ok": True, "quote": random.choice(quotes), "total": len(quotes)}

    def get_config(self):
        """读取旧程序配置里的真实保存路径与授权状态。"""
        if self.init_error:
            return {"ok": False, "error": self.init_error}

        try:
            keys = [
                ("抖音保存路径", "dy_save_path"),
                ("小红书保存路径", "xhs_save_path"),
                ("哔哩哔哩保存路径", "bilibili_save_path"),
                ("新片场保存路径", "xinpianchang_save_path"),
                ("快手保存路径", "ks_save_path"),
                ("爱给网保存路径", "agw_save_path"),
            ]
            values = self._file.read_config_file(
                self._file.app_settings_config, self._file.app_settings_path, keys
            )
            paths = dict(zip(["dy", "xhs", "bilibili", "xinpianchang", "ks", "agw"], values))

            activated, used_times = self._file.read_key_and_used_count_file()
            return {
                "ok": True,
                "paths": paths,
                "license": {"activated": bool(activated), "used_times": int(used_times)},
            }
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    # ---------- 界面行为开关 ----------
    def get_behavior(self):
        if self.init_error:
            return {"ok": False, "error": self.init_error}
        try:
            data = ui_state.read_behavior(self._file)
            return {"ok": True, **data}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def set_behavior(self, name, value):
        if self.init_error:
            return {"ok": False, "error": self.init_error}
        option_map = {
            "open_folder": "open_folder_option",
            "auto_paste": "enable_autopaste_option",
            "topmost": "enable_topmost_option",
        }
        if name not in option_map:
            return {"ok": False, "error": "未知的开关: %s" % name}
        try:
            enabled = bool(value)
            ui_state.set_behavior(self._file, name, enabled)
            self._adapter.all_settings_option_dict[option_map[name]].set(enabled)
            return {"ok": True, "name": name, "value": enabled}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    # ---------- 设置抽屉：保存路径 / 浏览器 ----------
    # 与 app_settings.ini 的【节/键】一一对应
    SAVE_PATH_ITEMS = (
        ("dy", "抖音保存路径", "dy_save_path", "抖音"),
        ("xhs", "小红书保存路径", "xhs_save_path", "小红书"),
        ("bilibili", "哔哩哔哩保存路径", "bilibili_save_path", "哔哩哔哩"),
        ("xinpianchang", "新片场保存路径", "xinpianchang_save_path", "新片场"),
        ("ks", "快手保存路径", "ks_save_path", "快手"),
        ("agw", "爱给网保存路径", "agw_save_path", "爱给网"),
    )
    # 浏览器设置：前端键 -> (节, 键)
    BROWSER_ITEMS = (
        ("launch_path", "浏览器启动路径", "browser_launch_path"),
        ("user_folder", "用户文件夹路径", "storage_user_folder_path"),
        ("port", "浏览器启动端口", "browser_launch_port"),
        ("head", "有头模式", "whether_head"),
        ("close_browser", "关闭浏览器", "whether_close_browser"),
        ("mute", "是否静音", "whether_mute"),
    )
    MEDIA_EXTS = (".mp4", ".flv", ".webm", ".mkv", ".mov", ".ts", ".m4a", ".mp3", ".jpg", ".png")

    @staticmethod
    def _truthy(value):
        return str(value or "").strip().lower() == "true"

    @staticmethod
    def _read_ini(path, pairs):
        """按 (名称, 节, 键) 读配置：统一配置里缺节/键时返回空串，不抛异常。"""
        from . import app_config

        values = app_config.read_pairs([(section, option) for _name, section, option in pairs])
        return {name: value for (name, _section, _option), value in zip(pairs, values)}

    def get_settings(self):
        """设置抽屉要显示的全部真实值（保存路径 6 条 + 浏览器 6 项）。"""
        if self.init_error:
            return {"ok": False, "error": self.init_error}
        try:
            save = self._read_ini(
                self._file.app_settings_path,
                [(key, section, option) for key, section, option, _n in self.SAVE_PATH_ITEMS],
            )
            browser = self._read_ini(
                self._file.browser_settings_path,
                [(name, section, option) for name, section, option in self.BROWSER_ITEMS],
            )
            return {
                "ok": True,
                "save": [
                    {"key": key, "name": name, "path": save.get(key, "")}
                    for key, _section, _option, name in self.SAVE_PATH_ITEMS
                ],
                "browser": {
                    "launch_path": browser.get("launch_path", ""),
                    "user_folder": browser.get("user_folder", ""),
                    "port": browser.get("port", ""),
                    "head": self._truthy(browser.get("head")),
                    "close_browser": self._truthy(browser.get("close_browser")),
                    "mute": self._truthy(browser.get("mute")),
                },
            }
        except Exception as exc:
            return {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}

    def _dialog_window(self):
        """取主窗口。pywebview 把 js_api 调用放在独立线程里跑（util.py 里
        Thread(target=_call)），而 winforms 的文件夹对话框走 IFileDialog.Show(hwnd)，
        是纯 COM 调用、不依赖主线程消息泵，所以跨线程弹是安全的。"""
        try:
            import webview
        except Exception as exc:
            raise RuntimeError("当前环境没有 pywebview，无法打开系统对话框: %s" % exc)
        windows = getattr(webview, "windows", None) or []
        if not windows:
            raise RuntimeError("窗口还没准备好，请稍后再试")
        return webview, windows[0]

    def _start_dir(self, current):
        """对话框的起始目录必须是存在的绝对路径，否则 pywebview 会退化成
        读 HOMEPATH（那是个相对路径），对话框会开在很怪的位置。
        路径不存在时逐级向上找最近一个存在的祖先，比直接丢到用户主目录更贴近意图。"""
        probe = (current or "").strip().strip('"')
        for _ in range(8):
            if probe and os.path.isdir(probe):
                return probe
            parent = os.path.dirname(probe)
            if parent == probe:
                break
            probe = parent
        return os.path.expanduser("~")

    def pick_folder(self, current=""):
        """弹系统「选择文件夹」对话框，返回选中的路径；取消时 cancelled=True。"""
        try:
            webview, window = self._dialog_window()
            picked = window.create_file_dialog(
                webview.FOLDER_DIALOG, directory=self._start_dir(current)
            )
        except Exception as exc:
            return {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}
        if not picked:
            return {"ok": False, "cancelled": True}
        return {"ok": True, "path": picked[0]}

    def pick_file(self, current="", kind="exe"):
        """弹系统「选择文件」对话框。kind=exe 时只显示 *.exe。"""
        try:
            webview, window = self._dialog_window()
            picked = window.create_file_dialog(
                webview.OPEN_DIALOG,
                directory=self._start_dir(current),
                file_types=("可执行文件 (*.exe)",) if kind == "exe" else tuple(),
            )
        except Exception as exc:
            return {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}
        if not picked:
            return {"ok": False, "cancelled": True}
        return {"ok": True, "path": picked[0]}

    def set_save_path(self, key, path):
        """改某个平台的保存路径，写回 app_settings.ini 并顺手建目录。"""
        if self.init_error:
            return {"ok": False, "error": self.init_error}
        path = (path or "").strip().strip('"')
        if not path:
            return {"ok": False, "error": "路径不能为空"}
        item = next((it for it in self.SAVE_PATH_ITEMS if it[0] == key), None)
        if not item:
            return {"ok": False, "error": "未知的保存路径: %s" % key}
        if not os.path.isabs(path):
            return {"ok": False, "error": "请填完整路径，例如 D:\\下载\\抖音"}
        try:
            os.makedirs(path, exist_ok=True)
            self._file.write_config_file(
                self._file.app_settings_config,
                self._file.app_settings_path,
                [(item[1], item[2], path)],
            )
            return {"ok": True, "key": key, "path": path}
        except Exception as exc:
            return {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}

    def set_browser_option(self, name, value):
        """改浏览器的启动路径 / 用户文件夹 / 端口。"""
        if self.init_error:
            return {"ok": False, "error": self.init_error}
        value = str(value or "").strip().strip('"')
        mapping = {
            "launch_path": ("浏览器启动路径", "browser_launch_path"),
            "user_folder": ("用户文件夹路径", "storage_user_folder_path"),
            "port": ("浏览器启动端口", "browser_launch_port"),
        }
        if name not in mapping:
            return {"ok": False, "error": "未知的浏览器设置: %s" % name}
        if not value:
            return {"ok": False, "error": "内容不能为空"}

        if name == "launch_path":
            if not os.path.isfile(value):
                return {"ok": False, "error": "这个文件不存在，请选浏览器 exe"}
        elif name == "user_folder":
            if not os.path.isabs(value):
                return {"ok": False, "error": "请填完整路径"}
            try:
                os.makedirs(value, exist_ok=True)
            except Exception as exc:
                return {"ok": False, "error": "建目录失败: %s" % exc}
        else:  # port
            try:
                port = int(value)
            except ValueError:
                return {"ok": False, "error": "端口必须是数字"}
            if not (1 <= port <= 65535):
                return {"ok": False, "error": "端口范围 1-65535"}
            value = str(port)

        section, option = mapping[name]
        try:
            self._file.write_config_file(
                self._file.browser_settings_config,
                self._file.browser_settings_path,
                [(section, option, value)],
            )
            return {"ok": True, "name": name, "value": value}
        except Exception as exc:
            return {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}

    def set_browser_flag(self, name, value):
        """有头模式 / 完成后关闭 / 静音 三个开关。"""
        if self.init_error:
            return {"ok": False, "error": self.init_error}
        mapping = {
            "head": ("有头模式", "whether_head"),
            "close_browser": ("关闭浏览器", "whether_close_browser"),
            "mute": ("是否静音", "whether_mute"),
        }
        if name not in mapping:
            return {"ok": False, "error": "未知的开关: %s" % name}
        section, option = mapping[name]
        try:
            self._file.write_config_file(
                self._file.browser_settings_config,
                self._file.browser_settings_path,
                [(section, option, "True" if value else "False")],
            )
            return {"ok": True, "name": name, "value": bool(value)}
        except Exception as exc:
            return {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}

    def reset_settings(self):
        """恢复默认：保存路径与浏览器设置都写回 File 里定义的那份默认字典。"""
        if self.init_error:
            return {"ok": False, "error": self.init_error}
        try:
            writes = []
            for section, options in self._file.app_setting_dict_contents.items():
                for option, value in options.items():
                    writes.append((section, option, value))
            self._file.write_config_file(
                self._file.app_settings_config, self._file.app_settings_path, writes
            )

            browser_writes = []
            for section, options in self._file.browser_settings_dict_contents.items():
                for option, value in options.items():
                    browser_writes.append((section, option, str(value)))
            self._file.write_config_file(
                self._file.browser_settings_config, self._file.browser_settings_path, browser_writes
            )
            # 默认目录可能还不存在，建一下，免得第一次下载失败
            fresh = self._read_ini(
                self._file.app_settings_path,
                [(key, section, option) for key, section, option, _n in self.SAVE_PATH_ITEMS],
            )
            for path in fresh.values():
                if path:
                    try:
                        os.makedirs(path, exist_ok=True)
                    except Exception:
                        pass
            return self.get_settings()
        except Exception as exc:
            return {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}

    def scan_save_files(self):
        """清空前先报数：各平台目录里有多少可清理的文件。"""
        result = []
        total = 0
        for key, _section, _option, name in self.SAVE_PATH_ITEMS:
            folder = ""
            try:
                folder = self._read_ini(
                    self._file.app_settings_path, [(key, _section, _option)]
                ).get(key, "")
            except Exception:
                folder = ""
            count = 0
            if folder and os.path.isdir(folder):
                for root, _dirs, files in os.walk(folder):
                    count += sum(1 for f in files if f.lower().endswith(self.MEDIA_EXTS))
            total += count
            result.append({"key": key, "name": name, "path": folder, "count": count})
        return {"ok": True, "items": result, "total": total}

    def _recycle(self, paths, folders=False):
        """丢进回收站而不是直接删：删错了还能恢复。"""
        if not paths:
            return {"ok": True, "count": 0}
        list_file = ""
        try:
            fd, list_file = tempfile.mkstemp(suffix=".json")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(list(paths), f, ensure_ascii=False)

            method = "DeleteDirectory" if folders else "DeleteFile"
            script = (
                "Add-Type -AssemblyName Microsoft.VisualBasic;"
                "$items = Get-Content -LiteralPath $env:VDL_LIST -Encoding UTF8 | ConvertFrom-Json;"
                "$n = 0;"
                "foreach ($p in $items) {"
                "  try { [Microsoft.VisualBasic.FileIO.FileSystem]::%s("
                "  $p,'OnlyErrorDialogs','SendToRecycleBin'); $n++ } catch { }"
                "};"
                "Write-Output $n" % method
            )
            env = dict(os.environ, VDL_LIST=list_file)
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                capture_output=True, text=True, timeout=120, env=env,
                creationflags=0x08000000 if os.name == "nt" else 0,
            )
            if proc.returncode != 0:
                return {"ok": False, "error": (proc.stderr or "回收站操作失败").strip()[:300]}
            try:
                count = int((proc.stdout or "0").strip().splitlines()[-1])
            except Exception:
                count = 0
            return {"ok": True, "count": count}
        except Exception as exc:
            return {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}
        finally:
            if list_file and os.path.exists(list_file):
                try:
                    os.remove(list_file)
                except OSError:
                    pass

    def clear_save_folders(self):
        """把 6 个平台目录里的媒体文件丢回收站（目录本身保留）。"""
        if self.init_error:
            return {"ok": False, "error": self.init_error}
        if self._running:
            return {"ok": False, "error": "还有任务在下载，等结束后再清空"}
        scan = self.scan_save_files()
        if not scan.get("ok"):
            return scan
        files = []
        for item in scan["items"]:
            folder = item["path"]
            if not folder or not os.path.isdir(folder):
                continue
            for root, _dirs, names in os.walk(folder):
                for name in names:
                    if name.lower().endswith(self.MEDIA_EXTS):
                        files.append(os.path.join(root, name))
        if not files:
            return {"ok": True, "count": 0, "message": "这些目录里没有可清理的文件"}
        result = self._recycle(files)
        if result.get("ok"):
            result["message"] = "已把 %d 个文件移到回收站" % result.get("count", 0)
        return result

    def clear_user_folder(self):
        """清空浏览器用户文件夹（登录态会一起没，需要重新扫码/登录）。"""
        if self.init_error:
            return {"ok": False, "error": self.init_error}
        if self._running:
            return {"ok": False, "error": "还有任务在下载，等结束后再清空"}
        folder = self._read_ini(
            self._file.browser_settings_path,
            [("user_folder", "用户文件夹路径", "storage_user_folder_path")],
        ).get("user_folder", "")
        if not folder or not os.path.isdir(folder):
            return {"ok": False, "error": "用户文件夹不存在：%s" % (folder or "(空)")}
        result = self._recycle([folder], folders=True)
        if result.get("ok"):
            result["message"] = "已把用户文件夹移到回收站"
        return result

    # ---------- 启动浏览器 / 获取 cookies ----------
    def get_cookies_status(self):
        """六个平台各自有没有 cookies，供选择弹窗显示。"""
        if self.init_error:
            return {"ok": False, "error": self.init_error}

        items = []
        for code, meta in BROWSER_TARGETS.items():
            count = 0
            try:
                raw = self._file.read_config_file(
                    self._file.cookies_config,
                    self._file.cookies_file_path,
                    [(meta["section"], meta["key"])],
                )[0]
                if raw and raw.strip():
                    parsed = json.loads(raw)
                    count = len(parsed) if isinstance(parsed, list) else 0
            except Exception:
                count = 0
            items.append(
                {
                    "code": code,
                    "name": meta["name"],
                    "css": meta["css"],
                    "count": count,
                    "ready": count > 0,
                }
            )

        return {"ok": True, "items": items, "busy": self._browser_busy}

    def _browser_guard(self):
        """两个操作都要占同一个 Chrome 端口，串行执行，避免端口冲突。"""
        if self.init_error:
            return self.init_error
        if self._browser_error:
            return "浏览器模块不可用：%s" % self._browser_error
        if self._browser is None:
            return "浏览器模块未加载"
        if self._browser_busy:
            return "浏览器正在运行，请等这次结束"
        return ""

    def launch_browser(self, platform):
        """打开有头浏览器让用户自己登录，行为和旧程序「启动浏览器」一致。"""
        code = str(platform)
        meta = BROWSER_TARGETS.get(code)
        if not meta:
            return {"ok": False, "error": "未知平台: %s" % platform}
        problem = self._browser_guard()
        if problem:
            return {"ok": False, "error": problem}

        self._browser_busy = True
        threading.Thread(
            target=self._browser_worker, args=("launch", code, meta), daemon=True
        ).start()
        return {"ok": True, "name": meta["name"]}

    def fetch_cookies(self, platform):
        """无头打开平台首页，抓 cookies 写回 cookies.ini，对应旧程序「获取cookies」。"""
        code = str(platform)
        meta = BROWSER_TARGETS.get(code)
        if not meta:
            return {"ok": False, "error": "未知平台: %s" % platform}
        problem = self._browser_guard()
        if problem:
            return {"ok": False, "error": problem}

        self._browser_busy = True
        threading.Thread(
            target=self._browser_worker, args=("cookies", code, meta), daemon=True
        ).start()
        return {"ok": True, "name": meta["name"]}

    @staticmethod
    def _browser_error_text(exc, code):
        """把浏览器底层异常转成能看懂的提示。"""
        text = str(exc) or type(exc).__name__
        low = text.lower()
        if "404" in text or "handshake" in low:
            return "端口 %s 上已经开着一个浏览器，先把它关掉再试" % (
                BROWSER_TARGETS.get(code, {}).get("port", "9222")
            )
        if "端口" in text or "port" in low or "connect" in low:
            return "浏览器端口被占用，请先关掉现有的浏览器窗口再试（%s）" % text
        return text

    def _fetch_cookies_sync(self, code, meta):
        """同步无头抓取单个平台的 cookies + user-agent 并写回 cookies.ini。

        返回 (是否成功, 提示文本)。手动「获取cookies」和下载前自动补抓共用这一套。
        """
        name = meta.get("name", code)
        try:
            co, _ = self._browser.add_browser_configuration(
                self._file, self._adapter.all_settings_option_dict
            )
            from DrissionPage import ChromiumPage

            co.headless()
            driver = ChromiumPage(addr_or_opts=co)
            try:
                driver.get(meta["url"])
                cookies = driver.cookies()
                user_agent = driver.user_agent
            finally:
                try:
                    driver.quit()
                except Exception:
                    pass

            self._file.write_config_file(
                self._file.cookies_config,
                self._file.cookies_file_path,
                [
                    (meta["section"], meta["key"], json.dumps(cookies, ensure_ascii=False)),
                    ("User", "user-agent", user_agent or ""),
                ],
            )
            message = "%s cookies 已写入（%d 项）" % (name, len(cookies or []))
            self._emit(
                "browser",
                {
                    "action": "cookies",
                    "code": code,
                    "name": name,
                    "state": "ok",
                    "count": len(cookies or []),
                    "message": message,
                },
            )
            return True, message
        except Exception as exc:
            text = self._browser_error_text(exc, code)
            self._emit(
                "browser",
                {
                    "action": "cookies",
                    "code": code,
                    "name": name,
                    "state": "error",
                    "message": text,
                },
            )
            return False, text

    def _browser_worker(self, action, code, meta):
        """真正的浏览器动作放在后台线程，不卡界面。

        code 由调用方单独传：BROWSER_TARGETS 的 value 里没有 code 字段，
        之前在这里取 meta["code"] 会让线程直接崩掉，前端连报错都收不到。
        """
        name = meta.get("name", code)
        try:
            if action != "launch":
                self._fetch_cookies_sync(code, meta)
                return

            co, _ = self._browser.add_browser_configuration(
                self._file, self._adapter.all_settings_option_dict
            )
            # 「启动浏览器」是给人登录 / 扫码用的，必须始终有窗口：
            # 不受「有头模式」开关影响（那个开关只决定下载任务用什么模式）。
            co.headless(False)
            port = str(co.address or "").rsplit(":", 1)[-1]
            if port.isdigit():
                alive, is_headless = _browser_port_status(port)
                if alive and is_headless:
                    # 无头模式下遗留的浏览器占着端口和用户目录，DrissionPage
                    # 会直接连上它，导致提示「已打开」却看不到窗口。
                    _close_browser_on_port(port)
                    _clear_driver_cache()
                    still_alive, still_headless = _browser_port_status(port)
                    if still_alive and still_headless:
                        raise RuntimeError(
                            "端口 %s 上残留着无头模式的浏览器且无法自动关闭，"
                            "请先在任务管理器里结束它再重试" % port
                        )
            self._browser.launch_browser(co, "", meta["url"])
            # 有头浏览器交给用户操作，进程继续留着，这里不 quit
            self._emit(
                "browser",
                {
                    "action": action,
                    "code": code,
                    "name": name,
                    "state": "ok",
                    "message": "%s 浏览器已打开，登录完成后回到主界面即可" % name,
                },
            )
        except Exception as exc:
            self._emit(
                "browser",
                {
                    "action": action,
                    "code": code,
                    "name": name,
                    "state": "error",
                    "message": self._browser_error_text(exc, code),
                },
            )
        finally:
            self._browser_busy = False

    # ---------- 打开目录 / 报错信息 ----------
    def open_download_folder(self):
        if self.init_error:
            return {"ok": False, "error": self.init_error}
        try:
            path = ui_state.read_behavior(self._file)["download_path"]
            if path and os.path.isdir(path):
                os.startfile(path)
                return {"ok": True, "path": path}
            return {"ok": False, "error": "下载目录不存在：%s" % (path or "未设置")}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def get_error_log(self):
        if self.init_error:
            return {"ok": False, "error": self.init_error}
        try:
            return {"ok": True, **ui_state.error_log_info(self._file)}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def open_error_log(self):
        if self.init_error:
            return {"ok": False, "error": self.init_error}
        try:
            info = ui_state.error_log_info(self._file)
            path = info["path"]
            if not path or not os.path.isfile(path):
                return {"ok": False, "error": "还没有报错日志"}
            os.startfile(path)
            return {"ok": True, "path": path}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    # ---------- 弹窗状态（自动粘贴避让） ----------
    def set_modal_open(self, is_open):
        """弹窗打开期间彻底停掉剪贴板轮询（连读都不读）。

        pyperclip 每次 paste 都要 OpenClipboard，弹窗里按 Ctrl+C 时它和
        WebView2 抢同一个剪贴板，互等就卡死。关闭弹窗后重新建立基线，
        不会把弹窗里复制的密钥误粘进主输入框。
        """
        self._modal_open = bool(is_open)
        return {"ok": True}

    # ---------- AI 助手（本地 key，不走 WorkBuddy 云服务） ----------
    def ai_status(self):
        """返回模型、配置文件位置、是否已填 key。"""
        try:
            return ai_chat.status()
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def ai_options(self):
        """设置面板读取 AI 配置（密钥只回显尾号，不返回文件路径）。"""
        return self.ai_status()

    def set_ai_option(self, name, value):
        """设置面板写入 api_base / api_key / model，保存后立即生效。"""
        if self.init_error:
            return {"ok": False, "error": "后端未就绪：%s" % self.init_error}
        try:
            return ai_chat.save_option(name, value)
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def ask_ai(self, question, history=None, context=None, targets=None):
        """把界面里的问题交给本地配置的大模型。

        context：活动页快照，会进 prompt，只含平台/类型/标题/链接/状态/进度。
        targets：任务表（含真实保存目录），**只给后端用，不进 prompt**。
        返回纯文本，或一个待用户确认的动作（need_confirm）。
        """
        if self.init_error:
            return {"ok": False, "error": "后端未就绪：%s" % self.init_error}
        try:
            return ai_chat.chat(question, history, context, targets)
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def ai_confirm(self, approve):
        """用户在聊天里点了「确认」或「取消」。确认才真正动文件。"""
        try:
            return ai_chat.confirm(bool(approve))
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    # ---------- 授权密钥 ----------
    def get_key(self):
        if self.init_error:
            return {"ok": False, "error": self.init_error}
        try:
            return {"ok": True, **ui_state.key_info(self._file)}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def save_key(self, text):
        if self.init_error:
            return {"ok": False, "error": self.init_error}
        try:
            result = ui_state.save_key(self._file, text)
            if result.get("ok"):
                self._emit("notice", {"title": result["title"], "message": result["message"]})
            return result
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    # ---------- 历史记录 ----------
    def get_history(self, limit=300):
        """读 SQLite 历史表。旧表没有平台列，用分享链接反推。

        四列（封面/分辨率/时长/大小）都是下载完成时统一算好写进去的：
        视频类由 ffmpeg 抽帧+探测，图片类取第一张图；不区分采集类型，
        旧类型返回 8 元组也不用改。历史页只读库，不扫盘、不抽帧。
        """
        if self.init_error:
            return {"ok": False, "error": self.init_error}

        rows = history_db.list_records(limit)
        if not rows:
            return {
                "ok": True,
                "items": [],
                "db_available": history_db.available(),
            }

        items = []
        for row in rows:
            code = history_db.platform_of(row.get("share_link"))
            meta = PLATFORM_META.get(code, {})
            items.append(
                {
                    "id": row.get("id"),
                    "title": row.get("title") or "",
                    "author": row.get("author") or "",
                    "link": row.get("share_link") or "",
                    "typeName": row.get("save_type") or "",
                    "state": row.get("save_state") or "",
                    "duration": row.get("collection_duration") or "",
                    "time": row.get("visit_time") or "",
                    "folder": row.get("save_folder") or "",
                    "error": row.get("error_message") or "",
                    "platform": code,
                    "platformName": meta.get("name", ""),
                    "platformClass": meta.get("css", ""),
                    # 四个字段都是下载完成时算好写进库的，历史页只读不扫盘
                    "size": 0,
                    "sizeText": (row.get("video_size") or "").strip(),
                    # 封面路径不入库：按 保存目录+标题+链接 现场推导 covers 目录里的文件
                    "cover": cover_store.find_cover(
                        row.get("save_folder"), row.get("title"), row.get("share_link")
                    ),
                    "resolution": (row.get("video_resolution") or "").strip(),
                    "videoDuration": (row.get("video_duration") or "").strip(),
                }
            )

        return {"ok": True, "items": items, "db_available": True}

    # ---------- 链接识别 ----------
    @staticmethod
    def _clean_link(url):
        match = LINK_CLEAN_RE.match(url)
        return match.group() if match else url

    def _extract_links(self, text, task_type="01"):
        text = text or ""
        task_type = str(task_type)
        rules = self._task_module.DownloadTask.MATCHING_RULES_DICT[task_type]
        matches = []
        for platform, pattern in rules.items():
            for match in pattern.finditer(text):
                matches.append((match.start(), platform, self._clean_link(match.group())))

        # 旧规则没匹配到的平台，再用常见地址栏形式兜底
        found = {platform for _, platform, _ in matches}
        for platform, patterns in EXTRA_RULES.get(task_type, {}).items():
            if platform in found:
                continue
            for pattern in patterns:
                for match in pattern.finditer(text):
                    matches.append((match.start(), platform, self._clean_link(match.group())))

        matches.sort(key=lambda item: item[0])

        result, seen = [], set()
        for _, platform, url in matches:
            if url in seen:
                continue
            seen.add(url)
            result.append((platform, url))
        return result

    # ---------- 对外：只数链接，不建任务、不动下载状态 ----------
    def count_links(self, text, task_type="01"):
        if self.init_error:
            return {"ok": False, "error": "下载后端未就绪：%s" % self.init_error}
        task_type = str(task_type)
        if task_type not in SUPPORTED_TYPES:
            return {"ok": False, "error": "不支持的采集类型：%s" % task_type}
        return {"ok": True, "count": len(self._extract_links(text, task_type))}

    # ---------- 对外：开始下载 ----------
    def start_video_download(self, text, task_type="01", download_number=0):
        if self.init_error:
            return {"ok": False, "error": "下载后端未就绪：%s" % self.init_error}

        task_type = str(task_type)
        if task_type not in SUPPORTED_TYPES:
            return {
                "ok": False,
                "error": "「%s %s」不是支持的采集类型" % (task_type, TYPE_NAMES.get(task_type, "")),
            }

        # 08-11 的采集数量：旧 DownloadTask 构造时会拷走这个值，必须提前设好。0 = 全部
        try:
            self._adapter.download_number = max(0, int(download_number or 0))
        except Exception:
            self._adapter.download_number = 0
        if self._running:
            return {"ok": False, "error": "已有下载任务在运行，请等它结束"}

        links = self._extract_links(text, task_type)
        if not links:
            return {
                "ok": False,
                "error": "没有识别到 %s %s 支持的链接（%s）"
                % (
                    task_type,
                    TYPE_NAMES.get(task_type, ""),
                    TYPE_LINK_HINT.get(task_type, ""),
                ),
            }

        try:
            used_key, used_times = self._file.read_key_and_used_count_file()
            if not used_key and int(used_times) >= 20:
                return {"ok": False, "error": "未激活密钥，今日 20 次额度已用完"}
        except Exception:
            pass

        # 这批链接涉及的平台缺 cookies 时, 自动无头抓取 cookies + user-agent 后直接续下,
        # 不再让用户手动去点「获取cookies」; 只有抓取真的失败才把原因返回给前端。
        missing = []
        for platform, _url in links:
            pair = COOKIES.get(platform)
            if not pair:
                continue
            section, key = pair
            try:
                has_cookies = self._file.check_cookies_hascontent(section, key)
            except Exception:
                has_cookies = False
            if not has_cookies and platform not in [item[0] for item in missing]:
                missing.append((platform, PLATFORM_META[platform]["name"]))

        if missing:
            problem = self._browser_guard()
            if problem:
                return {"ok": False, "error": problem, "show_dialog": True}
            self._browser_busy = True
            try:
                for platform, name in missing:
                    code = platform.lower()
                    meta = BROWSER_TARGETS.get(code)
                    if not meta:
                        return {
                            "ok": False,
                            "error": "未配置 %s 的 cookies 采集目标" % name,
                            "show_dialog": True,
                        }
                    ok, message = self._fetch_cookies_sync(code, meta)
                    if not ok:
                        return {
                            "ok": False,
                            "error": "%s cookies 自动获取失败：%s" % (name, message),
                            "show_dialog": True,
                        }
                    section, key = COOKIES[platform]
                    try:
                        filled = self._file.check_cookies_hascontent(section, key)
                    except Exception:
                        filled = False
                    if not filled:
                        return {
                            "ok": False,
                            "error": "%s cookies 自动获取后仍为空，请检查网络或浏览器设置" % name,
                            "show_dialog": True,
                        }
            finally:
                self._browser_busy = False

        tasks = []
        stamp = int(time.time() * 1000)
        for index, (platform, url) in enumerate(links, start=1):
            meta = PLATFORM_META[platform]
            task = {
                "id": "t%d-%d" % (stamp, index),
                "type": task_type,
                "platform": platform,
                "platformName": meta["name"],
                "platformClass": meta["css"],
                "url": url,
                "status": "queued",
                "progress": 0,
                "text": "排队中",
                "title": "",
                "author": "",
                "folder": "",
                "error": "",
            }
            self._tasks[task["id"]] = task
            tasks.append(task)

        self._cancel_event.clear()
        self._running = True
        threading.Thread(target=self._worker, args=(tasks,), daemon=True).start()
        return {"ok": True, "tasks": tasks}

    # ---------- 下载线程 ----------
    @staticmethod
    def _image_files(folder, since=None):
        images = []
        for ext in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"):
            images.extend(glob.glob(os.path.join(folder, "*" + ext)))
        if since is not None:
            images = [p for p in images if os.path.getmtime(p) >= since - 3]
        # 图片任务按序号命名（1.jpg、2.jpg…），优先拿第一张，比最新那张更能代表内容
        return sorted(images, key=lambda p: (len(os.path.basename(p)), p))

    # ---------- ffmpeg 媒体探测 ----------
    @staticmethod
    def _video_files(folder, since=None):
        videos = []
        for ext in (".mp4", ".flv", ".webm", ".mkv", ".mov"):
            videos.extend(glob.glob(os.path.join(folder, "*" + ext)))
        if since is not None:
            videos = [p for p in videos if os.path.getmtime(p) >= since - 3]
        return videos

    @staticmethod
    def _norm_name(text):
        return re.sub(r"[^\w\u4e00-\u9fff]+", "", text or "")

    def _pick_video(self, folder, title="", since=None):
        """历史记录的保存目录常是作者目录，优先按标题找对应文件。"""
        videos = self._video_files(folder, since)
        if not videos:
            return ""
        wanted = self._norm_name(title)[:30]
        if wanted:
            for path in videos:
                name = self._norm_name(os.path.splitext(os.path.basename(path))[0])
                if wanted in name or (name and name in wanted):
                    return path
        return max(videos, key=os.path.getmtime)

    def _ffmpeg_path(self):
        """优先用 FileClass 里的 ffmpeg，找不到再按两种目录结构各找一次。"""
        path = getattr(self._file, "ffmpeg_file_path", "") or ""
        if path and os.path.exists(path):
            return path
        local = _tool_path("ffmpeg.exe")
        return local if os.path.exists(local) else ""

    def _thumb_bytes(self, video, still=False):
        """从视频抽一帧，返回 JPEG 原始字节（失败返回 b''）。"""
        if not video or not os.path.isfile(video):
            return b""
        ffmpeg = self._ffmpeg_path()
        if not ffmpeg:
            return b""

        kwargs = {}
        if os.name == "nt":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)

        if still:
            cmd = [ffmpeg, "-i", video, "-frames:v", "1", "-vf", "scale=320:-2",
                   "-f", "image2", "-vcodec", "mjpeg", "-loglevel", "error",
                   "-y", "pipe:1"]
            try:
                done = subprocess.run(cmd, capture_output=True, timeout=25, **kwargs)
            except Exception:
                return b""
            return done.stdout if done.returncode == 0 and done.stdout else b""

        for seek in ("1", "0"):
            cmd = [ffmpeg, "-ss", seek, "-i", video, "-frames:v", "1",
                   "-vf", "scale=320:-2", "-f", "image2", "-vcodec", "mjpeg",
                   "-loglevel", "error", "-y", "pipe:1"]
            try:
                done = subprocess.run(cmd, capture_output=True, timeout=25, **kwargs)
            except Exception:
                return b""
            if done.returncode == 0 and done.stdout:
                return done.stdout
        return b""

    def _extract_thumb(self, video, still=False):
        """抽帧并转成 data URI（任务行用；历史页改读库里的封面路径）。"""
        raw = self._thumb_bytes(video, still=still)
        return "data:image/jpeg;base64," + base64.b64encode(raw).decode("ascii") if raw else ""

    def _thumbnail_data_uri(self, folder, since, task_type="01"):
        """任务行缩略图：图片任务缩首图，视频任务抽一帧。"""
        if not folder or not os.path.isdir(folder):
            return ""
        if task_type == "02":
            images = self._image_files(folder, since) or self._image_files(folder)
            if not images:
                return ""
            return self._extract_thumb(images[0], still=True)
        videos = self._video_files(folder, since)
        if not videos:
            return ""
        return self._extract_thumb(max(videos, key=os.path.getmtime))

    def _probe_video_info(self, video):
        """一次 ffmpeg -i 同时读分辨率和时长，避免起两次进程。"""
        result = {"resolution": "", "duration": ""}
        if not video or not os.path.isfile(video):
            return result
        ffmpeg = self._ffmpeg_path()
        if not ffmpeg:
            return result
        kwargs = {}
        if os.name == "nt":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            done = subprocess.run(
                [ffmpeg, "-hide_banner", "-i", video],
                capture_output=True, timeout=20, **kwargs
            )
        except Exception:
            return result
        text = (done.stderr or b"").decode("utf-8", "replace")

        match = re.search(r"Video:.*?(\d{2,5})x(\d{2,5})", text)
        if match:
            result["resolution"] = "%s×%s" % (match.group(1), match.group(2))

        match = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", text)
        if match:
            hours, minutes, seconds = match.groups()
            total = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
            result["duration"] = "%.2fs" % total
        return result

    @staticmethod
    def _audio_files(folder, since=None):
        files = []
        for ext in (".mp3", ".m4a", ".wav", ".flac", ".ogg", ".aac"):
            files.extend(glob.glob(os.path.join(folder, "*" + ext)))
        if since is not None:
            files = [p for p in files if os.path.getmtime(p) >= since - 3]
        return files

    @staticmethod
    def _total_size(paths):
        total = 0
        for path in paths:
            try:
                total += os.path.getsize(path)
            except Exception:
                pass
        return total

    @staticmethod
    def _fmt_size_text(size):
        """字节数转成历史页显示用的字符串（和抖音自己算的 8.29MB 同口径）。"""
        try:
            value = int(size or 0)
        except (TypeError, ValueError):
            return ""
        if value <= 0:
            return ""
        if value < 1024:
            return "%d B" % value
        if value < 1024 ** 2:
            return "%d KB" % (value // 1024)
        return "%.2fMB" % (value / 1024 ** 2)

    def _collect_media(self, folder, title, since, task_type="01", url=""):
        """下载完成后算一次，返回要写进 SQLite 的四个字段。

        12 种采集类型都走这里，按落盘文件的种类自动分流：
          视频（01/08/09/10/11）: 抽帧 + 分辨率 + 时长 + 总字节数
          图片（02）            : 第一张图当封面 + ffmpeg 读宽高 + 总字节数
          音频（12）            : 时长 + 总字节数，没有封面
          文本（03/04/05/06/07）: 只有总字节数，其余留空
        老记录回填时 since=None，按全部文件算；新下载只认本次时间窗。

        额外返回 file：本次真正落盘的那个主文件。活动页拿到它就存进任务行，
        AI 助手改名/移动/删除时直接用这个路径，不用再去目录里按标题猜
        （目录里堆了 _1 _2 副本时，猜是有风险的）。
        """
        media = {"resolution": "", "duration": "", "size": "", "cover": "", "file": ""}
        if not folder or not os.path.isdir(folder):
            return media

        videos = self._video_files(folder, since)
        if videos:
            video = self._pick_video(folder, title, since=since) or videos[-1]
            media["file"] = video
            media["size"] = self._fmt_size_text(self._total_size(videos))
            info = self._probe_video_info(video)
            media["resolution"] = info["resolution"]
            media["duration"] = info["duration"]
            raw = self._thumb_bytes(video)
            media["cover"] = cover_store.save_frame(
                raw, cover_store.cover_key(folder, title, url)
            )
            return media

        images = self._image_files(folder, since)
        if images:
            media["file"] = images[0]
            media["cover"] = cover_store.save_image(
                images[0], cover_store.cover_key(folder, title, url)
            )
            media["size"] = self._fmt_size_text(self._total_size(images))
            info = self._probe_video_info(images[0])
            media["resolution"] = info["resolution"]
            # ffmpeg 对静态图会报一个 0.04s 的假时长，别写进库
            return media

        audio = self._audio_files(folder, since)
        if audio:
            media["file"] = audio[0]
            media["size"] = self._fmt_size_text(self._total_size(audio))
            info = self._probe_video_info(audio[0])
            media["duration"] = info["duration"]
            return media

        # 评论区/弹幕/主页信息只落 csv、txt；没有封面和时长，大小给实际值
        if since is not None:
            others = []
            try:
                for entry in os.scandir(folder):
                    if entry.is_file() and entry.stat().st_mtime >= since - 3:
                        others.append(entry.path)
            except Exception:
                pass
            if others:
                media["file"] = max(others, key=os.path.getmtime)
                media["size"] = self._fmt_size_text(self._total_size(others))
        return media

    def get_history_media(self, folder, title="", record_id=0):
        """老记录一次性补齐四个字段，算完立刻回写 SQLite。

        改造前入库的行四个字段是空的；前端第一次滚到那行才调这里，
        之后读库就有值了，不会再算第二次。新下载的记录不走这条路径。
        """
        blank = {"ok": True, "thumb": "", "resolution": "",
                 "duration": "", "sizeText": ""}
        if self.init_error or not folder or not os.path.isdir(folder):
            return blank
        try:
            media = self._collect_media(folder, title, since=None)
            if record_id:
                history_db.update_media(
                    record_id,
                    video_resolution=media["resolution"],
                    video_duration=media["duration"],
                    video_size=media["size"],
                )
            return {
                "ok": True,
                "thumb": cover_store.to_data_uri(media["cover"]),
                "resolution": media["resolution"],
                "duration": media["duration"],
                "sizeText": media["size"],
            }
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    def delete_history(self, record_id):
        """删一条历史记录。只动数据库这一行，下载好的文件原样保留。"""
        if self.init_error:
            return {"ok": False, "error": self.init_error}
        try:
            result = history_db.delete_record(record_id)
        except Exception as exc:
            return {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}
        if not result.get("ok"):
            return result
        if not result.get("removed"):
            return {"ok": False, "error": "这条记录已经不在了，刷新一下看看"}
        return {"ok": True, "removed": result["removed"]}

    def clear_history(self):
        """清空历史记录，同样不碰文件。"""
        if self.init_error:
            return {"ok": False, "error": self.init_error}
        try:
            result = history_db.clear_records()
        except Exception as exc:
            return {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}
        if not result.get("ok"):
            return result
        return {"ok": True, "removed": result.get("removed", 0)}

    def get_cover(self, path):
        """把本地封面读成 data URI。

        为什么不直接在 <img> 里写 file:///...：页面本身是 file:// 打开的，
        WebView2 会拦掉指向其它目录的 file:// 子资源，图片永远加载不出来。
        走桥传 base64 就没有这个限制。
        """
        if self.init_error:
            return {"ok": False, "error": self.init_error}

        # path 由 get_history 按 保存目录+标题 推导，只会是 covers 目录里的真实文件
        return {"ok": True, "data": cover_store.to_data_uri(path)}

    def _fail(self, task, error, title="", author="", folder=""):
        message = str(error or "下载失败").strip()
        if len(message) > 600:
            message = message[:600] + "…"
        self._emit(
            "task",
            {
                "id": task["id"],
                "status": "failed",
                "progress": 0,
                "text": message,
                "error": message,
                "title": title or "",
                "author": author or "",
                "folder": folder or "",
            },
        )

    def _remember_folder(self, result):
        """把本次的保存目录写回 ini 的「下载路径」。

        旧程序 MultiThreadingClass 第 246 行每下完一条就写一次，
        FileClass.open_save_folder 读的就是这个值。不写的话，
        工具栏「打开目录」会一直打开上一次留下的旧目录。
        """
        try:
            save_folder = result[5] or ""
            if not save_folder:
                return
            self._file.write_config_file(
                self._file.app_settings_config,
                self._file.app_settings_path,
                [("下载路径", "download_path", save_folder)],
            )
        except Exception:
            pass

    def _save_history(self, task, result, duration, error="", media=None):
        """把结果写进 SQLite 历史表，返回这条记录的封面文件路径（没有就空串）。

        旧类型返回 8 元组；抖音 01 扩展为 12 元组，末 4 位是
        分辨率/时长/大小/封面。两种长度都兼容。

        media 是 _collect_media 在下载完成时算好的四字段（ffmpeg 抽帧 +
        探测 + 实际字节数）。它优先于平台返回的值；抽帧失败才退回平台封面。
        """
        cover = ""
        try:
            values = tuple(result or ())
            if len(values) < 8:
                return ""
            (author, title, share_link, save_type,
             save_state, save_folder, removed, error_message) = values[:8]
            extra = values[8:] + ("", "", "", "")
            media = media or {}

            # 1) 优先用下载完成时 ffmpeg 抽出来的那帧（已落盘成本地 jpg）
            cover = media.get("cover") or ""
            # 2) 抽帧失败才退回平台封面：CDN 带签名会过期，先落盘才算数
            if not cover:
                cover = cover_store.localize(
                    extra[3],
                    cover_store.cover_key(
                        save_folder or "", title or "", share_link or task.get("url") or ""
                    ),
                    timeout=8,
                )
            # 3) 图片采集等类型：拿目录里第一张图片顶上
            if not cover and save_folder:
                images = self._image_files(save_folder)
                if images:
                    cover = images[0]
            # 4) 还是拿不到就退回原地址，先 normalize 掉 "['https://...']" 这种脏值
            if not cover:
                cover = cover_store.normalize_url(extra[3])

            history_db.write_record(
                author=author,
                title=title,
                share_link=share_link or task.get("url"),
                save_type=save_type,
                save_state=save_state,
                duration=duration,
                save_folder=save_folder,
                special=removed,
                error=error or error_message,
                video_resolution=media.get("resolution") or extra[0],
                video_duration=media.get("duration") or extra[1],
                video_size=media.get("size") or extra[2],
            )
            return cover
        except Exception:
            return cover

    # 视频类采集类型才会产生可提取的音轨；音频类（12）本身已是音频，不再重复转
    AUDIO_EXTRACT_TYPES = ("01", "08", "09", "10", "11")

    def _extract_audio_copy(self, task, folder, since, task_type="01"):
        """保留音频：下载完成后用 ffmpeg 把本次落盘的视频各提取一份 mp3。

        音频统一放到保存目录下的「保留音频」子文件夹里，视频文件原地不动；
        只做附加动作：找不到 ffmpeg、没有音轨或转换失败都不影响已经下载好的视频，
        失败时只发一条提示。
        """
        if task_type not in self.AUDIO_EXTRACT_TYPES:
            return []
        if not folder or not os.path.isdir(folder):
            return []
        videos = self._video_files(folder, since)
        if not videos:
            return []
        ffmpeg = self._ffmpeg_path()
        if not ffmpeg:
            return []

        audio_folder = os.path.join(folder, "保留音频")
        try:
            os.makedirs(audio_folder, exist_ok=True)
        except OSError:
            return []

        task_id = task.get("id")
        self._emit(
            "task",
            {
                "id": task_id,
                "status": "downloading",
                "progress": None,
                "label": "提取音频中",
                "text": "正在从视频提取音频…",
            },
        )

        kwargs = {}
        if os.name == "nt":
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)

        extracted = []
        failed = 0
        for video in videos:
            out_path = os.path.join(
                audio_folder, os.path.splitext(os.path.basename(video))[0] + ".mp3"
            )
            if os.path.isfile(out_path) and os.path.getsize(out_path) > 0:
                extracted.append(out_path)
                continue
            cmd = [
                ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                "-i", video, "-vn", "-map", "0:a:0",
                "-c:a", "libmp3lame", "-q:a", "2", out_path,
            ]
            try:
                done = subprocess.run(cmd, capture_output=True, timeout=1800, **kwargs)
                good = (
                    done.returncode == 0
                    and os.path.isfile(out_path)
                    and os.path.getsize(out_path) > 0
                )
            except Exception:
                good = False
            if good:
                extracted.append(out_path)
            else:
                failed += 1
                try:
                    if os.path.isfile(out_path) and os.path.getsize(out_path) == 0:
                        os.remove(out_path)
                except OSError:
                    pass

        if extracted:
            self._audio_extracted[task_id] = extracted
        elif failed:
            self._emit(
                "notice",
                {"title": "保留音频", "message": "视频里没有可提取的音轨，已跳过音频提取"},
            )
        return extracted

    def _emit_cancelled(self, task, reason="已手动终止"):
        self._emit(
            "task",
            {
                "id": task["id"],
                "status": "cancelled",
                "progress": 0,
                "text": "已终止",
                "error": reason,
            },
        )

    def stop_download(self):
        """界面点「终止下载」：通知下载线程在当前步骤退出。"""
        if self.init_error:
            return {"ok": False, "error": "下载后端未就绪：%s" % self.init_error}
        if not self._running:
            return {"ok": True, "stopped": False}
        self._cancel_event.set()
        return {"ok": True, "stopped": True}

    def _worker(self, tasks):
        success, failed, cancelled = 0, 0, 0
        try:
            for task in tasks:
                if self._cancel_event.is_set():
                    cancelled += 1
                    self._emit_cancelled(task)
                    continue
                task_started = time.time()
                # 旧程序每轮都从 ini 刷新开关；下载前也刷一次，让刚改的开关立即生效
                try:
                    self._file.judgment_current_option(self._adapter.all_settings_option_dict)
                except Exception:
                    pass
                self._adapter.current_task_id = task["id"]
                self._adapter.current_platform = task["platform"]
                self._adapter.current_type = task.get("type", "01")
                self._adapter._bili_phase = 0
                self._adapter._last_raw_progress = -1
                self._adapter._image_total = 0
                section, key = COOKIES[task["platform"]]

                try:
                    has_cookies = self._file.check_cookies_hascontent(section, key)
                except Exception:
                    has_cookies = False

                if not has_cookies:
                    failed += 1
                    # 兜底：正常情况 start_video_download 已经拦掉了，走到这里说明
                    # cookies 是任务开始后失效的。表格里只留短提示，详细说明给前端弹 toast。
                    self._emit(
                        "notice",
                        {
                            "title": "Cookies 为空",
                            "message": "「%s」还没有 cookies，请先获取"
                            % PLATFORM_META[task["platform"]]["name"],
                        },
                    )
                    self._fail(task, "Cookies 为空")
                    continue

                self._emit(
                    "task",
                    {
                        "id": task["id"],
                        "status": "downloading",
                        "progress": 0,
                        "text": "准备中",
                    },
                )

                try:
                    downloader = self._download_classes[task["platform"]](self._adapter)
                    task_type = task.get("type", "01")
                    result = downloader.download_tasks_dict[task_type](task["url"])
                    # 抖音 01 返回 12 值（含分辨率/时长/大小/封面），其余类型仍为 8 值
                    values = tuple(result or ())
                    if len(values) < 8:
                        raise ValueError("下载结果字段不足: %d" % len(values))
                    author, title, _, _, save_state, save_folder, _, error = values[:8]
                except TaskModule.DownloadCancelled:
                    cancelled += 1
                    self._emit_cancelled(task)
                    continue
                except Exception as exc:
                    if self._cancel_event.is_set():
                        cancelled += 1
                        self._emit_cancelled(task)
                        continue
                    failed += 1
                    self._fail(task, "%s: %s" % (type(exc).__name__, exc))
                    continue

                if self._cancel_event.is_set() and save_state != "保存成功":
                    cancelled += 1
                    self._emit_cancelled(task)
                    continue

                self._remember_folder(result)
                # 下载完成时算一次：ffmpeg 抽帧 + 分辨率/时长 + 实际文件大小
                media = {}
                if save_state == "保存成功":
                    try:
                        media = self._collect_media(
                            save_folder, title, task_started, task_type, task.get("url", "")
                        )
                    except Exception:
                        media = {}
                if save_state == "保存成功" and getattr(self, "keep_audio", False) and not self._cancel_event.is_set():
                    try:
                        self._extract_audio_copy(task, save_folder, task_started, task_type)
                    except Exception:
                        pass
                cover_path = self._save_history(
                    task, result, time.time() - task_started, media=media
                )

                if save_state == "保存成功":
                    success += 1

                    # 任务行缩略图直接复用刚存下的抽帧图，不再起第二次 ffmpeg
                    thumb = "" if task_type == "02" else cover_store.to_data_uri(cover_path)
                    if not thumb:
                        try:
                            thumb = self._thumbnail_data_uri(save_folder, task_started, task_type)
                        except Exception:
                            thumb = ""

                    self._emit(
                        "task",
                        {
                            "id": task["id"],
                            "status": "success",
                            "progress": 100,
                            "text": "保存成功",
                            "title": title or "",
                            "author": author or "",
                            "folder": save_folder or "",
                            "file": media.get("file") or "",
                            "sizeText": media.get("size") or "",
                            "thumb": thumb,
                        },
                    )
                    if save_folder:
                        try:
                            self._file.write_config_file(
                                self._file.app_settings_config,
                                self._file.app_settings_path,
                                [("下载路径", "download_path", save_folder)],
                            )
                        except Exception:
                            pass
                else:
                    failed += 1
                    self._fail(
                        task,
                        error or "下载失败",
                        title=title or "",
                        author=author or "",
                        folder=save_folder or "",
                    )
        finally:
            self._running = False
            self._adapter.current_task_id = None
            self._adapter.current_platform = None
            self._adapter.current_type = "01"
            self._emit("batch_done", {"success": success, "failed": failed, "cancelled": cancelled, "total": len(tasks)})

    # ---------- 直播弹幕：主动断开 ----------
    def stop_barrage(self):
        """界面点「断开」：关掉直播间 websocket，run_forever 返回后任务正常收尾。"""
        if self.init_error:
            return {"ok": False, "error": "后端未就绪：%s" % self.init_error}
        try:
            ok = self._adapter.stop_barrage()
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
        return {"ok": bool(ok)}

    # ---------- 可选：打开目录 ----------
    def open_folder(self, path):
        try:
            if path and os.path.isdir(path):
                os.startfile(path)
                return {"ok": True}
            return {"ok": False, "error": "目录不存在"}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}

    # ---------- 检查更新 ----------
    GITHUB_REPO = "lsdladsk/Multi-Downloader-desktop"
    RELEASES_API_URL = "https://api.github.com/repos/lsdladsk/Multi-Downloader-desktop/releases"
    RELEASES_PAGE_URL = "https://github.com/lsdladsk/Multi-Downloader-desktop/releases"

    @staticmethod
    def _version_tuple(text):
        """1.2.10 要大于 1.2.2，字符串比较会错，拆成整数元组比。"""
        return tuple(int(x) for x in re.findall(r"\d+", str(text or "")))

    @classmethod
    def _local_version(cls):
        """读 version_info.txt 的第一条版本（两种目录结构都支持），读不到退回窗口标题。"""
        path = _tool_path("version_info.txt")
        try:
            with open(path, encoding="utf-8", errors="ignore") as fh:
                match = re.search(r"版本v?([\d.]+)", fh.read())
            if match:
                return match.group(1)
        except Exception:
            pass
        match = re.search(r"v?([\d.]+)", WINDOW_TITLE)
        return match.group(1) if match else ""

    @classmethod
    def _pick_release_asset(cls, assets):
        """优先挑安装包（exe/msi/zip），没有就退回第一个附件。"""
        if not isinstance(assets, list):
            return ""
        wanted = (".exe", ".msi", ".zip", ".7z")
        first = ""
        for asset in assets:
            if not isinstance(asset, dict):
                continue
            url = str(asset.get("browser_download_url") or "").strip()
            name = str(asset.get("name") or "").lower()
            if not url:
                continue
            if not first:
                first = url
            if name.endswith(wanted):
                return url
        return first

    def check_update(self):
        """拉取 GitHub Releases，和本地版本比较。还没发布安装包时返回 no_release。"""
        local = self._local_version()
        request = urllib.request.Request(
            self.RELEASES_API_URL + "?per_page=10",
            headers={
                "User-Agent": "MultiDownloader/%s" % local,
                "Accept": "application/vnd.github+json",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=8) as response:
                releases = json.loads(response.read().decode("utf-8"))
        except Exception as exc:
            code = getattr(exc, "code", None)
            if code == 404:
                return {
                    "ok": True, "has_update": False, "no_release": True,
                    "local": local, "version": local, "page_url": self.RELEASES_PAGE_URL,
                }
            if code == 403:
                return {"ok": False, "error": "GitHub 接口访问受限或请求过于频繁，请稍后再试"}
            return {"ok": False, "error": "检查更新失败：%s" % exc}

        if not isinstance(releases, list):
            releases = []
        published = [
            item for item in releases
            if isinstance(item, dict) and not item.get("draft") and item.get("tag_name")
        ]
        if not published:
            return {
                "ok": True, "has_update": False, "no_release": True,
                "local": local, "version": local, "page_url": self.RELEASES_PAGE_URL,
            }

        latest = published[0]
        remote = str(latest.get("tag_name") or "").strip().lstrip("vV")
        if not remote:
            return {
                "ok": True, "has_update": False, "no_release": True,
                "local": local, "version": local, "page_url": self.RELEASES_PAGE_URL,
            }
        page_url = str(latest.get("html_url") or self.RELEASES_PAGE_URL).strip()
        download_url = self._pick_release_asset(latest.get("assets"))
        date = str(latest.get("published_at") or "")[:10]
        return {
            "ok": True,
            "has_update": self._version_tuple(remote) > self._version_tuple(local),
            "local": local,
            "version": remote,
            "date": date,
            "url": download_url or page_url,
            "page_url": page_url,
            "note": str(latest.get("body") or "").strip(),
        }

    def open_update_url(self, url):
        """用系统默认浏览器打开下载地址。"""
        try:
            if not url or not str(url).startswith(("http://", "https://")):
                return {"ok": False, "error": "下载地址无效"}
            webbrowser.open(url)
            return {"ok": True}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
