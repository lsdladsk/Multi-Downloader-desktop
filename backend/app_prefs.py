"""新界面（Electron）的界面设置项。

之前单独存在 desktop_prefs.json；现在和路径、浏览器、AI、密钥统一存放在
%LOCALAPPDATA%/MultiDownloader/settings.json 的「桌面设置」节里。
与旧 app_settings.ini 重合的 3 项（自动粘贴/置顶/完成后打开文件夹）由 desktop_bridge 同步。
"""

from . import app_config

SECTION = "桌面设置"

# 默认值按交接文档：四项（回车快速执行 / 保留音频 / 启动转码 / 完成提示音）默认关，其余默认开
DEFAULTS = {
    "animOn": True,
    "animSpeed": 1.0,
    "thumbSize": "large",
    "quoteOn": True,
    "enterQuick": False,
    "autoPaste": True,
    "topmost": True,
    "resume": True,
    "keepAudio": False,
    "transcode": False,
    "soundOn": False,
    "completeAction": "open_folder",
}

BOOL_KEYS = frozenset(
    {"animOn", "quoteOn", "enterQuick", "autoPaste", "topmost", "resume",
     "keepAudio", "transcode", "soundOn"}
)
THUMB_VALUES = ("large", "small", "off")
ACTION_VALUES = ("open_folder", "notify", "silent")


def prefs_path():
    return app_config.settings_path()


def normalize(key, value):
    """校验并规整单个设置项，返回 (规整后的值, 错误信息)。"""
    if key not in DEFAULTS:
        return None, "未知设置项：%s" % key
    if key in BOOL_KEYS:
        if isinstance(value, str):
            return value.strip().lower() in ("true", "1", "on", "yes"), ""
        return bool(value), ""
    if key == "animSpeed":
        try:
            num = float(value)
        except (TypeError, ValueError):
            return None, "动画速度必须是数字"
        if num != num:  # NaN
            return None, "动画速度必须是数字"
        num = max(0.5, min(2.0, round(num, 1)))
        return num, ""
    if key == "thumbSize":
        text = str(value)
        if text not in THUMB_VALUES:
            return None, "缩略图选项无效"
        return text, ""
    if key == "completeAction":
        text = str(value)
        if text not in ACTION_VALUES:
            return None, "完成后动作无效"
        return text, ""
    return value, ""


def load():
    """读取全部设置，缺项/坏值回退默认值。"""
    app_config.ensure_defaults({SECTION: DEFAULTS})
    saved = app_config.get_section(SECTION)
    result = dict(DEFAULTS)
    for key in DEFAULTS:
        if key not in saved:
            continue
        value, _err = normalize(key, saved[key])
        if value is not None:
            result[key] = value
    return result


def set_value(key, value):
    value, err = normalize(key, value)
    if err:
        return {"ok": False, "error": err}
    merged = load()
    merged[key] = value
    ok = app_config.replace_section(SECTION, merged)
    if not ok:
        return {"ok": False, "error": "保存设置失败"}
    return {"ok": True, "key": key, "value": value, "settings": merged}


def reset():
    if not app_config.replace_section(SECTION, DEFAULTS):
        return {"ok": False, "error": "保存设置失败"}
    return {"ok": True, "settings": dict(DEFAULTS)}
