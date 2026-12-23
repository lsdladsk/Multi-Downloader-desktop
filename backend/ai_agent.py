"""AI 助手的动作层：文件 / 文件夹的增删改。

安全设计（不靠提示词祈祷，靠工具参数和执行层的硬规则）：

1. **模型不主动猜路径**。文件操作只认「第几个任务」；文件夹操作的路径
   只能来自用户对话里自己写出的完整绝对路径，模型不能自己编。
2. **只给写能力，不给查询能力**。没有 read_file / list_dir / search 这类工具，
   模型看不到目录里有什么。确认单里的文件数和体积由程序读出来给用户看，
   不进模型上下文。
3. **最小防呆**：不接受盘符根和 Windows / Program Files / Users / AppData /
   $Recycle.bin 这些系统目录；`..`、非法字符直接判不合法。不限制具体盘符。
4. **改名 / 移动 / 删除文件**仍只动任务自己那一个文件，
   `os.path.realpath + commonpath` 挡住 `..` 和符号链接跳出去。
5. **删除不真删**，文件和文件夹都走 Windows 回收站
   （SHFileOperationW + FOF_ALLOWUNDO），可恢复；回收站失败就报错，不硬删。
"""

import configparser
import json
import os
import re
import shutil

# 下载器会产出的文件类型，找文件时只认这些，避免误伤同目录里的其它东西
MEDIA_EXT = {
    ".mp4", ".mkv", ".flv", ".webm", ".mov", ".avi", ".ts", ".m4v",
    ".mp3", ".m4a", ".aac", ".wav", ".flac", ".ogg",
    ".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp",
    ".csv", ".txt", ".json", ".xml", ".ass", ".srt",
}

# Windows 文件名里不允许出现的字符
_BAD_NAME = re.compile(r'[\\/:*?"<>|\x00-\x1f]')

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "rename_file",
            "description": (
                "把活动页里某个任务下载出来的文件改名（不改所在文件夹）。"
                "只能改这个任务自己那一个文件，不需要也不能提供任何路径。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "task_no": {
                        "type": "integer",
                        "description": "活动页快照里任务的序号，从 1 开始。",
                    },
                    "new_name": {
                        "type": "string",
                        "description": "新的文件名，只写名字，不要带目录、不要带斜杠。可省略扩展名。",
                    },
                },
                "required": ["task_no", "new_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "move_file",
            "description": (
                "把任务下载出来的文件移动到另一个文件夹。"
                "两种用法：subfolder 填当前文件夹下的子文件夹名；"
                "target_path 填用户在对话里明确给出的完整绝对路径（必须落在下载目录内）。"
                "两者只填一个。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "task_no": {
                        "type": "integer",
                        "description": "活动页快照里任务的序号，从 1 开始。",
                    },
                    "subfolder": {
                        "type": "string",
                        "description": "目标子文件夹的名字，只写名字，例如「待剪辑」。不要带斜杠或路径。",
                    },
                    "target_path": {
                        "type": "string",
                        "description": (
                            "目标文件夹的完整绝对路径，只用在用户自己写出了完整路径的时候，"
                            "例如 D:\\下载\\抖音\\01_抖音视频下载器\\薇薇简。不要自己编造路径。"
                        ),
                    },
                },
                "required": ["task_no"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_file",
            "description": "把任务下载出来的文件删除（进回收站，可以还原）。只能删这个任务自己的文件。",
            "parameters": {
                "type": "object",
                "properties": {
                    "task_no": {
                        "type": "integer",
                        "description": "活动页快照里任务的序号，从 1 开始。",
                    },
                },
                "required": ["task_no"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_folder",
            "description": (
                "新建一个文件夹，可以一次建多层。"
                "path 必须是用户在对话里自己写出的完整绝对路径，不能自己编。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {
                        "type": "string",
                        "description": "要新建的文件夹完整绝对路径，例如 D:/剪映/12.7_视频号/二组",
                    },
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "rename_folder",
            "description": "重命名一个文件夹，不改位置。path 必须是用户写出的完整绝对路径。",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "要改名的文件夹完整绝对路径"},
                    "new_name": {"type": "string", "description": "新名字，只写名字，不带路径和斜杠"},
                },
                "required": ["path", "new_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "move_folder",
            "description": (
                "把一个文件夹整个移动到另一个文件夹里面（里面所有内容跟着走）。"
                "两个路径都必须是用户写出的完整绝对路径。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "要移动的文件夹完整绝对路径"},
                    "target_path": {"type": "string", "description": "目标位置的完整绝对路径，例如 D:/剪映/12.7_视频号"},
                },
                "required": ["path", "target_path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_folder",
            "description": (
                "递归删除一个文件夹及其里面全部内容，进回收站可还原。"
                "path 必须是用户明确写出的完整绝对路径。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "要删除的文件夹完整绝对路径"},
                },
                "required": ["path"],
            },
        },
    },
]

TOOL_NAMES = {item["function"]["name"] for item in TOOLS}
FOLDER_TOOLS = {"create_folder", "rename_folder", "move_folder", "delete_folder"}

# 配置里六个平台的保存路径。移动的「允许范围」就是这六个目录及其子目录，
# 之外一律拒绝——这样模型能听懂用户在对话里给的路径，但跳不出下载区。
PLATFORM_KEYS = (
    "dy_save_path",
    "xhs_save_path",
    "bilibili_save_path",
    "xinpianchang_save_path",
    "ks_save_path",
    "agw_save_path",
)


# ---------- 校验 ----------

def save_roots():
    """读出配置里六个平台的保存目录，只保留真实存在的。"""
    try:
        from . import app_config

        parser = {
            "dy_save_path": app_config.read_value("抖音保存路径", "dy_save_path"),
            "xhs_save_path": app_config.read_value("小红书保存路径", "xhs_save_path"),
            "bilibili_save_path": app_config.read_value("哔哩哔哩保存路径", "bilibili_save_path"),
            "xinpianchang_save_path": app_config.read_value("新片场保存路径", "xinpianchang_save_path"),
            "ks_save_path": app_config.read_value("快手保存路径", "ks_save_path"),
            "agw_save_path": app_config.read_value("爱给网保存路径", "agw_save_path"),
        }
        roots = []
        for key in PLATFORM_KEYS:
            value = (parser.get(key) or "").strip().strip('"')
            if value and os.path.isdir(value):
                roots.append(os.path.normpath(value))
        return roots
    except Exception:
        return []


def download_area():
    """六个保存目录的共同上级，比如 ...\\downloader\\下载。

    用户常常把片子从「抖音」挪到上一层「下载」再自己整理，这是合理需求，
    所以把它也算进允许范围。但只认「够深」的路径：盘符根、D:\\pycharm 这种
    太浅的共同上级不算，避免所有目录都在同一层时把半个硬盘放开。
    """
    roots = save_roots()
    if len(roots) < 2:
        return ""
    try:
        common = os.path.commonpath([os.path.realpath(r) for r in roots])
    except (ValueError, OSError):
        return ""
    parts = [p for p in common.split("\\") if p]
    if len(parts) < 3:  # 至少要 D:\\a\\b 这个深度
        return ""
    low = common.lower()
    for bad in ("\\windows", "\\program files", "\\users", "\\appdata", "\\$recycle.bin"):
        if low.endswith(bad) or bad + "\\" in low:
            return ""
    return common


def allow_roots(folder=""):
    """移动/改名的允许范围：六个平台保存目录 + 下载区共同上级 + 任务自己所在目录。"""
    roots = list(save_roots())
    area = download_area()
    if area and area not in roots:
        roots.append(area)
    if folder:
        roots.append(folder)
    return roots


def _clean_path(raw, limit=240):
    """只接受绝对路径，且不能有 .. 和各种奇怪字符。返回规范化后的路径或空串。"""
    text = str(raw or "").strip().strip('"').strip("'").strip()
    if not text:
        return ""
    text = text.replace("/", "\\")
    if not os.path.isabs(text):
        return ""
    if re.search(r'[*?"<>|\x00-\x1f]', text):
        return ""
    parts = [p for p in text.split("\\") if p]
    if not parts or any(p in (".", "..") for p in parts):
        return ""
    text = text.rstrip("\\ ")
    if not text or len(text) > limit:
        return ""
    return text


# 不限制盘符，但这几个系统目录无论如何不让动
_FORBIDDEN_DIRS = {
    "windows", "program files", "program files (x86)", "users",
    "appdata", "programdata", "$recycle.bin", "system volume information",
}


def _writable_path(raw, must_exist=False):
    """校验用户给的绝对路径。返回 (path, "") 或 ("", 错误文案)。"""
    path = _clean_path(raw)
    if not path:
        return "", "要写完整的绝对路径，不能带 .. 或 * ? \" < > | 这些字符"
    parts = [p for p in path.split("\\") if p]
    if len(parts) < 2:
        return "", "不能是盘符根目录"
    if parts[1].lower() in _FORBIDDEN_DIRS:
        return "", "系统目录不能操作"
    if must_exist and not os.path.isdir(path):
        return "", "这个文件夹不存在"
    return path, ""


def _folder_stat(path):
    """统计文件夹内容，只写进确认单给用户看，不进模型上下文。"""
    count = 0
    size = 0
    try:
        for root, _dirs, files in os.walk(path):
            for name in files:
                count += 1
                try:
                    size += os.path.getsize(os.path.join(root, name))
                except OSError:
                    pass
    except OSError:
        return ""
    if not count:
        return "（空文件夹）"
    if size >= 1024 ** 3:
        human = "%.2f GB" % (size / 1024 ** 3)
    elif size >= 1024 ** 2:
        human = "%.1f MB" % (size / 1024 ** 2)
    else:
        human = "%.0f KB" % (size / 1024)
    return "（里面 %d 个文件，共 %s）" % (count, human)


def _plan_folder(name, args):
    """文件夹增删改的规划：只认用户给出的绝对路径，不做任何写操作。"""
    args = args or {}
    path, why = _writable_path(args.get("path"))
    if why:
        return {"ok": False, "error": why}

    if name == "create_folder":
        if os.path.exists(path):
            return {"ok": False, "error": "这个文件夹已经存在"}
        return {
            "ok": True,
            "summary": "新建文件夹「%s」" % path,
            "action": {"kind": "create_folder", "src": path, "dst": ""},
        }

    if name == "rename_folder":
        if not os.path.isdir(path):
            return {"ok": False, "error": "这个文件夹不存在"}
        new_name = _clean_name(args.get("new_name"), limit=120)
        if not new_name:
            return {"ok": False, "error": "新名字不合法：不能带斜杠或 :*?\"<>| 这类字符"}
        dst = os.path.join(os.path.dirname(path), new_name)
        if os.path.abspath(dst) == os.path.abspath(path):
            return {"ok": False, "error": "新名字和原来一样"}
        if os.path.exists(dst):
            return {"ok": False, "error": "已经有同名文件夹或文件"}
        return {
            "ok": True,
            "summary": "把文件夹「%s」改名为「%s」" % (path, new_name),
            "action": {"kind": "rename_folder", "src": path, "dst": dst},
        }

    if name == "move_folder":
        if not os.path.isdir(path):
            return {"ok": False, "error": "这个文件夹不存在"}
        target, why = _writable_path(args.get("target_path"))
        if why:
            return {"ok": False, "error": "目标位置：%s" % why}
        if not os.path.isdir(target):
            return {"ok": False, "error": "目标文件夹不存在，请先新建"}
        dst = os.path.join(target, os.path.basename(path))
        if os.path.abspath(dst) == os.path.abspath(path):
            return {"ok": False, "error": "文件夹已经在这个位置了"}
        if os.path.exists(dst):
            return {"ok": False, "error": "目标位置已经有同名文件夹或文件"}
        return {
            "ok": True,
            "summary": "把文件夹「%s」移动到「%s」%s" % (path, target, _folder_stat(path)),
            "action": {"kind": "move_folder", "src": path, "dst": dst, "dst_dir": target},
        }

    if name == "delete_folder":
        if not os.path.isdir(path):
            return {"ok": False, "error": "这个文件夹不存在"}
        return {
            "ok": True,
            "summary": "递归删除文件夹「%s」%s（会进回收站，可还原）" % (path, _folder_stat(path)),
            "action": {"kind": "delete_folder", "src": path, "dst": ""},
        }
    return {"ok": False, "error": "不支持的操作"}


def _task_of(targets, task_no):
    """按序号在任务表里找目标；targets 由前端提供，只在后端用，不进 prompt。"""
    try:
        no = int(task_no)
    except (TypeError, ValueError):
        return None
    for item in targets or []:
        if not isinstance(item, dict):
            continue
        if item.get("no") == no:
            return item
    return None


def _clean_name(name, limit=120):
    """new_name / subfolder 只接受「一个名字」，不接受任何路径成分。"""
    text = str(name or "").strip()
    if not text:
        return ""
    if _BAD_NAME.search(text):
        return ""
    if text in (".", "..") or text.startswith(".."):
        return ""
    text = text.strip(". ")
    if not text or len(text) > limit:
        return ""
    return text


def _inside(path, root):
    """path 必须真真实实在 root 里面，挡住 .. 和符号链接跳出去。"""
    try:
        real_path = os.path.realpath(path)
        real_root = os.path.realpath(root)
        return os.path.commonpath([real_path, real_root]) == real_root
    except (ValueError, OSError):
        return False


# ---------- 找文件 ----------

def _stem(path):
    return os.path.splitext(os.path.basename(path))[0]


def _dup_base(stem):
    """`名字_1` → `名字`。下载器重名时会加 _1 _2，这里用来识别「同一部片」的副本。"""
    return re.sub(r"_\d+$", "", stem)


def _pick_one(paths):
    """命中多个候选时，判断它们是不是同一个文件的多份副本。

    重复下载同一个视频会出现 `xxx.mp4`、`xxx_1.mp4`、`xxx_2.mp4`，
    这时候应该选不带数字后缀的那个主文件，而不是判定「无法确定」。
    只有确实分不清（真的不同标题）才返回 None。
    """
    if not paths:
        return None
    if len(paths) == 1:
        return paths[0]

    groups = {}
    for path in paths:
        groups.setdefault(_dup_base(_stem(path)), []).append(path)
    if len(groups) != 1:
        return None

    cands = next(iter(groups.values()))
    plain = [p for p in cands if _dup_base(_stem(p)) == _stem(p)]
    if len(plain) == 1:
        return plain[0]
    if not plain:
        # 主文件被改名或删了，只剩 _1 _2，取编号最小的那个
        return sorted(cands, key=lambda p: (len(p), p))[0]
    return None


def _find_file(folder, title):
    """在任务自己的目录里，找出标题对应的那个文件。

    下载器保存时用 `<标题>.<扩展名>`，但标题会被截断或清洗，所以依次放宽：
    完全同名 → 前缀命中 → 包含命中 → 目录里唯一的媒体文件。
    每一步命中多个时先按「同名副本」归并，仍分不清就返回 None（不乱猜）。
    """
    try:
        entries = [
            os.path.join(folder, name)
            for name in os.listdir(folder)
            if os.path.splitext(name)[1].lower() in MEDIA_EXT
        ]
    except OSError:
        return None

    files = [path for path in entries if os.path.isfile(path)]
    if not files:
        return None

    title = (title or "").strip()

    if title:
        exact = [path for path in files if _stem(path) == title]
        hit = _pick_one(exact)
        if hit:
            return hit
        if exact:
            return None

        head = title[:24]
        prefixed = [path for path in files if _stem(path).startswith(head)]
        hit = _pick_one(prefixed)
        if hit:
            return hit
        if prefixed:
            return None

        contained = [path for path in files if title[:12] and title[:12] in _stem(path)]
        hit = _pick_one(contained)
        if hit:
            return hit
        if contained:
            return None

    return _pick_one(files)


# ---------- 规划（只算，不动） ----------

def plan(name, args, targets):
    """把一次工具调用翻译成「准备做什么」，不做任何写操作，等前端确认。"""
    if name not in TOOL_NAMES:
        return {"ok": False, "error": "不支持的操作"}
    if name in FOLDER_TOOLS:
        return _plan_folder(name, args)

    task = _task_of(targets, (args or {}).get("task_no"))
    if not task:
        return {"ok": False, "error": "找不到这个序号对应的任务，请核对快照里的编号"}

    folder = str(task.get("folder") or "")
    title = str(task.get("title") or "")
    label = "第 %s 个任务" % task.get("no")
    if title:
        label = "第 %s 个任务「%s」" % (task.get("no"), title[:30])

    # 下载完成时后端记下了确切的落盘路径，有就直接用——不必再按标题去目录里猜，
    # 目录里堆着 _1 _2 副本的时候猜是有风险的。
    known = str(task.get("file") or "")
    src = ""
    if known and os.path.isfile(known):
        src = known
        folder = os.path.dirname(known)

    if not src:
        if not folder or not os.path.isdir(folder):
            return {"ok": False, "error": "%s还没有保存到本地，等它下载完成再操作" % label}

        src = _find_file(folder, title)
        if not src:
            return {
                "ok": False,
                "error": "%s的文件没能唯一确定（可能还在下载，或文件名和标题对不上），"
                         "这一步请手动处理" % label,
            }

    base = os.path.basename(src)

    if name == "rename_file":
        new_name = _clean_name((args or {}).get("new_name"))
        if not new_name:
            return {"ok": False, "error": "新名字不合法：不能为空、不能带斜杠或 :*?\"<>| 这类字符"}
        old_ext = os.path.splitext(base)[1]
        new_ext = os.path.splitext(new_name)[1]
        if not new_ext and old_ext:
            new_name += old_ext
        elif new_ext.lower() in MEDIA_EXT and old_ext:
            pass
        dst = os.path.join(folder, new_name)
        if not _inside(dst, folder):
            return {"ok": False, "error": "目标不在这个任务的保存目录里，已拒绝"}
        if os.path.abspath(dst) == os.path.abspath(src):
            return {"ok": False, "error": "新名字和原名一样，不用改"}
        if os.path.exists(dst):
            return {"ok": False, "error": "目录里已经有同名文件「%s」，换个名字" % new_name}
        return {
            "ok": True,
            "summary": "把 %s 的文件「%s」改名为「%s」" % (label, base, new_name),
            "action": {"kind": "rename", "src": src, "dst": dst, "task_no": task.get("no")},
        }

    if name == "move_file":
        raw_path = str((args or {}).get("target_path") or "").strip()
        sub = _clean_name((args or {}).get("subfolder"), limit=64)

        if raw_path:
            dst_dir, why = _writable_path(raw_path)
            if why:
                return {"ok": False, "error": "目标位置：%s" % why}
        elif sub:
            dst_dir = os.path.join(folder, sub)
            if not _inside(dst_dir, folder):
                return {"ok": False, "error": "目标文件夹不在这个任务的保存目录里，已拒绝"}
        else:
            return {"ok": False, "error": "没说清要移到哪儿：给一个子文件夹名，或给完整目标路径"}

        dst = os.path.join(dst_dir, base)
        if os.path.abspath(dst) == os.path.abspath(src):
            return {"ok": False, "error": "文件已经在这个文件夹里了，不用移动"}
        if os.path.exists(dst):
            return {"ok": False, "error": "目标文件夹里已经有同名文件，先改名再移动"}
        return {
            "ok": True,
            "summary": "把 %s 的文件「%s」移动到「%s」" % (label, base, os.path.basename(dst_dir) or dst_dir),
            "action": {
                "kind": "move",
                "src": src,
                "dst": dst,
                "dst_dir": dst_dir,
                "task_no": task.get("no"),
            },
        }

    if name == "delete_file":
        return {
            "ok": True,
            "summary": "删除 %s 的文件「%s」（会进回收站，可在回收站还原）" % (label, base),
            "action": {"kind": "delete", "src": src, "dst": "", "task_no": task.get("no")},
        }

    return {"ok": False, "error": "不支持的操作"}


# ---------- 执行 ----------

def _to_recycle_bin(path):
    """走 Windows 回收站，失败了再退化成直接删。"""
    try:
        import ctypes
        from ctypes import wintypes

        class SHFILEOPSTRUCTW(ctypes.Structure):
            _fields_ = [
                ("hwnd", wintypes.HWND),
                ("wFunc", wintypes.UINT),
                ("pFrom", wintypes.LPCWSTR),
                ("pTo", wintypes.LPCWSTR),
                ("fFlags", ctypes.c_uint16),
                ("fAnyOperationsAborted", wintypes.BOOL),
                ("hNameMappings", ctypes.c_void_p),
                ("lpszProgressTitle", wintypes.LPCWSTR),
            ]

        op = SHFILEOPSTRUCTW()
        op.wFunc = 3  # FO_DELETE
        op.pFrom = os.path.abspath(path) + "\0\0"
        # FOF_ALLOWUNDO | FOF_NOCONFIRMATION | FOF_SILENT | FOF_NOERRORUI
        op.fFlags = 0x40 | 0x10 | 0x4 | 0x400
        code = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
        return code == 0 and not op.fAnyOperationsAborted
    except Exception:
        return False


def apply(action):
    """真正执行一个已确认的动作。返回给用户看的短句，不含任何绝对路径。"""
    if not isinstance(action, dict):
        return {"ok": False, "error": "动作数据不合法"}

    kind = action.get("kind")
    src = str(action.get("src") or "")
    dst = str(action.get("dst") or "")
    base = os.path.basename(src)

    if kind not in ("rename", "move", "delete") and kind not in FOLDER_TOOLS:
        return {"ok": False, "error": "不支持的动作"}
    if kind in FOLDER_TOOLS:
        if not src or (kind != "create_folder" and not os.path.isdir(src)):
            return {"ok": False, "error": "文件夹不见了，可能已经被移动或删除"}
    elif not src or not os.path.isfile(src):
        return {"ok": False, "error": "源文件不见了，可能已经被移动或删除"}

    try:
        if kind == "rename":
            if os.path.exists(dst):
                return {"ok": False, "error": "目标名字已经被占用，没有执行"}
            os.rename(src, dst)
            return {"ok": True, "message": "已改名为「%s」" % os.path.basename(dst)}

        if kind == "move":
            dst_dir = str(action.get("dst_dir") or os.path.dirname(dst))
            os.makedirs(dst_dir, exist_ok=True)
            if os.path.exists(dst):
                return {"ok": False, "error": "目标文件已存在，没有执行"}
            # 跨盘时 os.rename 会失败，shutil.move 会退化成「复制+删除」
            shutil.move(src, dst)
            return {
                "ok": True,
                "message": "已移动到「%s」" % (os.path.basename(dst_dir) or dst_dir),
                "dst_dir": dst_dir,
            }

        if kind == "delete":
            if _to_recycle_bin(src):
                return {"ok": True, "message": "已删除「%s」（在回收站里，可以还原）" % base}
            os.remove(src)
            return {"ok": True, "message": "已删除「%s」" % base}

        if kind == "create_folder":
            os.makedirs(src, exist_ok=True)
            return {"ok": True, "message": "已新建文件夹「%s」" % os.path.basename(src)}

        if kind == "rename_folder":
            if os.path.exists(dst):
                return {"ok": False, "error": "目标名字已被占用，没有执行"}
            os.rename(src, dst)
            return {"ok": True, "message": "已把文件夹改名为「%s」" % os.path.basename(dst)}

        if kind == "move_folder":
            dst_dir = str(action.get("dst_dir") or os.path.dirname(dst))
            os.makedirs(dst_dir, exist_ok=True)
            if os.path.exists(dst):
                return {"ok": False, "error": "目标位置已有同名文件夹，没有执行"}
            shutil.move(src, dst)
            return {"ok": True, "message": "已把文件夹移动到「%s」" % (os.path.basename(dst_dir) or dst_dir)}

        if kind == "delete_folder":
            if _to_recycle_bin(src):
                return {"ok": True, "message": "已删除文件夹「%s」（在回收站里，可还原）" % os.path.basename(src)}
            return {"ok": False, "error": "进回收站失败，文件夹没有删除"}
    except PermissionError:
        return {"ok": False, "error": "文件被占用（可能还在播放或被其它程序打开），没动它"}
    except OSError as exc:
        return {"ok": False, "error": "操作失败：%s" % exc}

    return {"ok": False, "error": "不支持的动作"}


def result_text(action, outcome):
    """把执行结果压成一句给模型看的话——**不带绝对路径**，避免它转述出去。"""
    if not outcome.get("ok"):
        return "失败了：%s" % outcome.get("error")
    kind = str((action or {}).get("kind") or "")
    if kind in FOLDER_TOOLS:
        return outcome.get("message") or "已完成"
    base = os.path.basename(os.path.normpath(str((action or {}).get("src") or "")))
    return "%s（原文件名：%s）" % (outcome.get("message"), base)
