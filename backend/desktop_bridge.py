"""Electron 桌面版后端桥：在旧 VideoBridge 之上适配新界面的接口与事件格式。

旧后端是给 pywebview 表格界面的（任务字段 status/display_text、窗口能力等），
新界面的任务卡片使用 stage/meta、设置项也多了一批。这里只做适配：
- 新增 get_app_settings / set_setting，读写 settings.json 的「桌面设置」节，并把 3 个行为开关同步给旧逻辑
- 把旧事件翻译成新界面认的 stage 字段
- 保留音频开关交给 VideoBridge.keep_audio（在 video_bridge._worker 中调用 ffmpeg 提取）
旧业务逻辑（下载、解析、历史库、AI、浏览器）全部沿用 VideoBridge。
"""

import os
import re
import time

from . import app_prefs, ui_state, video_bridge
from .video_bridge import VideoBridge

BEHAVIOR_OPTION_KEYS = {
    "open_folder": "open_folder_option",
    "auto_paste": "enable_autopaste_option",
    "topmost": "enable_topmost_option",
}

# 采集类任务（03-07）的卡片状态文案与下载类区分开
COLLECT_TYPES = ("03", "04", "05", "06", "07")


class DesktopBridge(VideoBridge):
    def __init__(self):
        self._task_types = {}
        super().__init__()
        self._apply_prefs(app_prefs.load())

    # ---------- 新界面设置 ----------
    def _apply_prefs(self, prefs):
        self.keep_audio = bool(prefs.get("keepAudio"))
        self._set_behavior_pref("auto_paste", bool(prefs.get("autoPaste")))
        self._set_behavior_pref("topmost", bool(prefs.get("topmost")))
        self._set_behavior_pref("open_folder", prefs.get("completeAction") == "open_folder")
        self._set_transcode_pref(bool(prefs.get("transcode")))

    def _set_transcode_pref(self, enabled):
        """转码开关同步给旧抖音下载逻辑（只走适配层，不写旧 ini）。"""
        try:
            adapter = getattr(self, "_adapter", None)
            if adapter is not None:
                var = adapter.all_settings_option_dict.get("enable_transcode_option")
                if var is not None:
                    var.set(bool(enabled))
        except Exception:
            pass

    def _set_behavior_pref(self, name, enabled):
        """把设置同步到旧 ini 和适配层，旧下载逻辑每次任务开始读到的就是新值。"""
        try:
            if getattr(self, "_file", None) is not None and not self.init_error:
                ui_state.set_behavior(self._file, name, enabled)
        except Exception:
            pass
        try:
            adapter = getattr(self, "_adapter", None)
            option_key = BEHAVIOR_OPTION_KEYS.get(name)
            if adapter is not None and option_key:
                var = adapter.all_settings_option_dict.get(option_key)
                if var is not None:
                    var.set(enabled)
        except Exception:
            pass

    def get_app_settings(self):
        return {"ok": True, "settings": app_prefs.load()}

    def set_setting(self, key, value):
        result = app_prefs.set_value(key, value)
        if not result.get("ok"):
            return result
        key = result["key"]
        value = result["value"]
        if key == "autoPaste":
            self._set_behavior_pref("auto_paste", bool(value))
        elif key == "topmost":
            self._set_behavior_pref("topmost", bool(value))
        elif key == "completeAction":
            self._set_behavior_pref("open_folder", value == "open_folder")
        elif key == "keepAudio":
            self.keep_audio = bool(value)
        elif key == "transcode":
            self._set_transcode_pref(bool(value))
        return {"ok": True, "key": key, "value": value}

    def reset_settings(self):
        result = {}
        try:
            result = super().reset_settings()
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
        app_prefs.reset()
        self._apply_prefs(app_prefs.load())
        if not isinstance(result, dict):
            result = {"ok": True}
        result = dict(result)
        if result.get("ok", True):
            result["ok"] = True
        result["settings"] = app_prefs.load()
        return result

    # ---------- 基础状态 ----------
    def get_backend_status(self):
        base = super().get_backend_status()
        ok = bool(base.get("ok"))
        return {
            "ok": ok,
            "status": "ready" if ok else "error",
            "running": bool(base.get("running")),
            "error": base.get("error"),
        }

    def quit_app(self):
        # 桌面版退出由 Electron 主进程负责（关闭子进程），这里只回执
        return {"ok": True}

    def pick_folder(self, current=""):
        return {"ok": False, "error": "请在桌面窗口中操作"}

    def pick_file(self, current="", kind="exe"):
        return {"ok": False, "error": "请在桌面窗口中操作"}

    # ---------- 开始下载：补上新界面字段 ----------
    def start_video_download(self, text, task_type="01", download_number=0):
        result = super().start_video_download(text, task_type, download_number)
        if not isinstance(result, dict) or not result.get("ok"):
            return result
        type_no = str(task_type)
        for task in result.get("tasks") or []:
            task["typeNo"] = task.get("type") or type_no
            task["type"] = task["typeNo"]
            task["stage"] = "queued"
            task["meta"] = "等待前面的任务完成"
            task["sizeText"] = ""
            task["text"] = task.get("text") or "排队中"
            self._task_types[task["id"]] = task["typeNo"]
            self._audio_extracted.pop(task["id"], None)
        return result

    # ---------- 事件翻译 ----------
    def _emit(self, kind, payload):
        data = dict(payload or {})
        if kind == "task":
            self._put("task", self._translate_task(data))
            return
        if kind == "batch_done":
            self._task_types.clear()
        self._put(kind, data)

    def _put(self, kind, data):
        data = dict(data or {})
        data["type"] = kind
        self._events.put(data)

    def _translate_task(self, data):
        task_id = data.get("id")
        status = data.get("status")

        if status == "success":
            out = {
                "id": task_id,
                "stage": "success",
                "progress": 100,
                "text": "已完成",
                "meta": self._success_meta(task_id, data),
            }
            for field in ("title", "folder", "thumb", "file", "sizeText"):
                if data.get(field) is not None:
                    out[field] = data.get(field)
            return out

        if status == "cancelled":
            out = {
                "id": task_id,
                "stage": "cancelled",
                "text": "已终止",
                "meta": "已手动终止",
            }
            for field in ("title", "folder"):
                if data.get(field):
                    out[field] = data.get(field)
            return out

        if status == "failed":
            message = str(data.get("error") or data.get("text") or "下载失败")
            out = {
                "id": task_id,
                "stage": "failed",
                "text": "下载失败",
                "meta": "下载中断",
                "error": message,
            }
            for field in ("title", "folder"):
                if data.get(field):
                    out[field] = data.get(field)
            return out

        # 进行中：旧界面把步骤文案放在 text 里，新界面用 label 当状态名、text 拼成副标题
        label = data.get("label")
        if not label:
            type_no = self._task_types.get(task_id, "01")
            label = "采集中" if type_no in COLLECT_TYPES else "下载中"
        out = {
            "id": task_id,
            "stage": "downloading",
            "text": label,
            "meta": str(data.get("text") or "正在处理…"),
        }

        progress = data.get("progress")
        if isinstance(progress, (int, float)) and not isinstance(progress, bool):
            out["progress"] = max(0, min(100, int(progress)))
        else:
            out["progress"] = None
        meta_text = str(data.get("text") or "正在处理…")
        if out["progress"] is not None:
            # 旧文案末尾带「正在下载视频 79%」，和新卡片的整体百分比会打架，去掉这一段
            meta_text = re.sub(r"\s*\d+(?:\.\d+)?%\s*$", "", meta_text).strip() or meta_text
        out["meta"] = meta_text
        for field in ("title", "folder", "thumb"):
            if data.get(field):
                out[field] = data.get(field)
        return out

    def _success_meta(self, task_id, data):
        parts = []
        size_text = data.get("sizeText") or ""
        if not size_text:
            file_path = data.get("file") or ""
            try:
                if file_path and os.path.isfile(file_path):
                    size_text = self._fmt_size_text(os.path.getsize(file_path))
            except Exception:
                size_text = ""
        if size_text:
            parts.append(size_text)
        parts.append(time.strftime("%H:%M"))
        audios = self._audio_extracted.pop(task_id, None)
        if audios:
            parts.append("已提取音频")
        return " · ".join(parts)
