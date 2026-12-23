"""统一配置存储：%LOCALAPPDATA%\\MultiDownloader\\settings.json

旧程序把设置拆在 6 个文件里：app_settings.ini、browser_settings.ini、ai_config.ini、
cookies.ini、xvhg.ini、desktop_prefs.json。桌面版收口成一份 settings.json：

    {
      "version": 1,
      "sections": {
        "抖音保存路径": {"dy_save_path": "..."},
        "AI": {"api_base": "...", "api_key": "...", "model": "...", "timeout": "30"},
        "桌面设置": {"animOn": "True", ...}
      }
    }

旧代码仍按 (节, 键) 读写，由这里和 FileClass 做转换，业务逻辑不用改。
首次启动时若 settings.json 不存在，会把旧文件里的内容迁进来，
旧文件移到 old_config_backup/ 留底，不再读写。
"""

import configparser
import copy
import json
import os
import shutil
import threading

from . import app_dirs

SETTINGS_NAME = "settings.json"
VERSION = 1
LOCK_NAME = "old_config_backup"

# 归口管理的旧文件名（FileClass.read_config_file / write_config_file 按文件名识别）
MANAGED_FILES = frozenset(
    {
        "app_settings.ini",
        "browser_settings.ini",
        "ai_config.ini",
        "cookies.ini",
        "xvhg.ini",
        "desktop_prefs.json",
    }
)

# 旧 ini -> 收录的节；desktop_prefs.json 单独映射到「桌面设置」
LEGACY_INI_FILES = (
    "app_settings.ini",
    "browser_settings.ini",
    "ai_config.ini",
    "cookies.ini",
    "xvhg.ini",
)
PREFS_SECTION = "桌面设置"

_LOCK = threading.RLock()


def settings_path():
    return os.path.join(app_dirs.data_dir(), SETTINGS_NAME)


def is_managed(file_path):
    return os.path.basename(str(file_path or "")) in MANAGED_FILES


def _encode(value):
    """存储统一用字符串：布尔按旧 ini 的 True/False，其余 str()。"""
    if isinstance(value, bool):
        return "True" if value else "False"
    if value is None:
        return ""
    return str(value)


def _decode_text(value):
    if isinstance(value, str):
        return value
    return _encode(value)


def _read_ini_file(path):
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read(path, encoding="utf-8-sig")
    except Exception:
        return {}
    result = {}
    for section in parser.sections():
        result[section] = {key: _decode_text(value) for key, value in parser.items(section)}
    return result


def _migrate_legacy():
    """把旧配置水合进 settings.json。返回水合出的节字典（没有旧文件则空）。"""
    data_dir = app_dirs.data_dir()
    sections = {}

    for name in LEGACY_INI_FILES:
        path = os.path.join(data_dir, name)
        if os.path.isfile(path):
            for section, values in _read_ini_file(path).items():
                sections.setdefault(section, {}).update(values)

    prefs_path = os.path.join(data_dir, "desktop_prefs.json")
    if os.path.isfile(prefs_path):
        try:
            with open(prefs_path, "r", encoding="utf-8") as fh:
                prefs = json.load(fh)
        except Exception:
            prefs = {}
        if isinstance(prefs, dict):
            target = sections.setdefault(PREFS_SECTION, {})
            for key, value in prefs.items():
                target[key] = _encode(value)

    return sections


def _backup_legacy_files():
    """迁移成功后把旧文件挪到 old_config_backup/，保留一份但不碍眼。"""
    data_dir = app_dirs.data_dir()
    backup_dir = os.path.join(data_dir, LOCK_NAME)
    names = list(LEGACY_INI_FILES) + ["desktop_prefs.json"]
    existing = [n for n in names if os.path.isfile(os.path.join(data_dir, n))]
    if not existing:
        return
    try:
        os.makedirs(backup_dir, exist_ok=True)
    except OSError:
        return
    for name in existing:
        src = os.path.join(data_dir, name)
        dst = os.path.join(backup_dir, name)
        try:
            if os.path.exists(dst):
                os.remove(dst)
            shutil.move(src, dst)
        except OSError:
            pass


def _load_unsafe():
    path = settings_path()
    if not os.path.exists(path):
        sections = _migrate_legacy()
        data = {"version": VERSION, "sections": sections}
        # 第一次使用（没有任何旧配置）也先落一份 settings.json，后续直接在其上补默认值
        if _save_unsafe(data) and sections:
            _backup_legacy_files()
        return data
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        data = {}
    if not isinstance(data, dict):
        data = {}
    if not isinstance(data.get("sections"), dict):
        data["sections"] = {}
    data.setdefault("version", VERSION)
    return data


def _save_unsafe(data):
    path = settings_path()
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
        return True
    except Exception:
        try:
            if os.path.exists(tmp):
                os.remove(tmp)
        except OSError:
            pass
        return False


def _sections():
    with _LOCK:
        return _load_unsafe().setdefault("sections", {})


def get_section(section):
    with _LOCK:
        return dict(_sections().get(section) or {})


def replace_section(section, values):
    with _LOCK:
        data = _load_unsafe()
        sections = data.setdefault("sections", {})
        sections[section] = {str(k): _encode(v) for k, v in (values or {}).items()}
        return _save_unsafe(data)


def ensure_defaults(defaults):
    """只补缺失的节/键，不覆盖已有值。defaults: {节: {键: 默认值}}。"""
    with _LOCK:
        data = _load_unsafe()
        sections = data.setdefault("sections", {})
        changed = False
        for section, options in (defaults or {}).items():
            target = sections.get(section)
            if not isinstance(target, dict):
                target = {}
                sections[section] = target
                changed = True
            for key, value in (options or {}).items():
                if key not in target:
                    target[key] = _encode(value)
                    changed = True
        if changed:
            return _save_unsafe(data)
        return True


def read_pairs(pairs):
    """按 [(节, 键), ...] 读取，返回与之一一对应的字符串列表；缺项返回空串。"""
    with _LOCK:
        sections = _sections()
        result = []
        for section, key in pairs or []:
            value = (sections.get(section) or {}).get(key, "")
            result.append(_decode_text(value))
        return result


def read_value(section, key, default=""):
    with _LOCK:
        value = (_sections().get(section) or {}).get(key, default)
        return _decode_text(value) if value is not None else default


def write_pairs(entries):
    """写入/更新 [(节, 键, 值), ...]。"""
    with _LOCK:
        data = _load_unsafe()
        sections = data.setdefault("sections", {})
        changed = False
        for section, key, value in entries or []:
            target = sections.get(section)
            if not isinstance(target, dict):
                target = {}
                sections[section] = target
            encoded = _encode(value)
            if target.get(key) != encoded:
                target[key] = encoded
                changed = True
        if not changed:
            return True
        return _save_unsafe(data)


def snapshot():
    """调试用：整份配置的深拷贝（含密钥，不要发给界面）。"""
    with _LOCK:
        return copy.deepcopy(_load_unsafe())
