"""历史记录读写：SQLite 版，无需 MySQL。

对外函数接口与 MySQL 版完全一致（platform_of / available / write_record /
list_records / delete_record / clear_records / folder_size），
video_bridge 与前端 app.js 都不用改。

数据库文件：%LOCALAPPDATA%\\MultiDownloader\\usage_record_db.db
表名：usage_record_table（与旧 DatabaseClass.py 保持一致）
连不上/写失败一律静默降级，绝不影响下载主流程。
"""

import os
import re
import sqlite3
from datetime import datetime

from . import app_dirs

TABLE = "usage_record_table"

# 历史库放在用户数据目录（%LOCALAPPDATA%\MultiDownloader），不跟程序目录走：
# 重新打包、换版本、整个替换 main.dist 都不会清空。
DB_PATH = os.path.join(app_dirs.data_dir(), "usage_record_db.db")

# 旧表里没有平台列，用分享链接反推
PLATFORM_RULES = [
    ("BILIBILI", re.compile(r"bilibili\.com|b23\.tv")),
    ("DY", re.compile(r"douyin\.com")),
    ("XHS", re.compile(r"xiaohongshu\.com|xhslink\.(?:cn|com)")),
    ("XINPIANCHANG", re.compile(r"xinpianchang\.com")),
    ("KS", re.compile(r"kuaishou\.com")),
    ("AGW", re.compile(r"aigei\.com")),
]

# 与旧 DatabaseClass.py 建表列保持一致；后 4 列是抖音 01 新增字段
COLUMNS = (
    "id", "author", "title", "share_link", "save_type", "save_state",
    "collection_duration", "visit_time", "save_folder", "special_emojis",
    "error_message", "video_resolution", "video_duration", "video_size",
)


def platform_of(url):
    text = str(url or "")
    for code, pattern in PLATFORM_RULES:
        if pattern.search(text):
            return code
    return ""


def _connect():
    """每次新开连接，避免跨线程复用；超时 5 秒。"""
    conn = sqlite3.connect(DB_PATH, timeout=5, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def _ensure_table():
    """建表 + 给旧库补齐新列，兼容已有数据库文件。"""
    conn = _connect()
    try:
        conn.execute(
            f"create table if not exists `{TABLE}` ("
            "id integer primary key autoincrement, "
            "author text, title text, share_link text, save_type text, save_state text, "
            "collection_duration text, visit_time text, save_folder text, "
            "special_emojis text, error_message text, "
            "video_resolution text default '', video_duration text default '', "
            "video_size text default '')"
        )
        existing = {r[1] for r in conn.execute(f"PRAGMA table_info(`{TABLE}`)").fetchall()}
        for column in ("video_resolution", "video_duration", "video_size"):
            if column not in existing:
                conn.execute(
                    f"alter table `{TABLE}` add column `{column}` text default ''"
                )
        # 封面路径列已废弃：封面文件名由 md5(保存目录|标题) 决定，统一放 covers 目录。
        # 老库里这一列直接删掉，避免再出现 "['https://...']" 之类的脏值。
        if "video_cover" in existing:
            conn.execute(f"alter table `{TABLE}` drop column `video_cover`")
        conn.commit()
    finally:
        conn.close()


_ensure_table()


def available():
    try:
        conn = _connect()
        conn.close()
        return True
    except Exception:
        return False


def write_record(author, title, share_link, save_type, save_state, duration,
                 save_folder, special="", error="", video_resolution="",
                 video_duration="", video_size=""):
    """写一条记录。后 4 个字段可选，兼容旧的调用方式。失败只返回 False。"""
    sql = (
        f"insert into `{TABLE}` (author, title, share_link, save_type, save_state, "
        "collection_duration, visit_time, save_folder, special_emojis, error_message, "
        "video_resolution, video_duration, video_size) "
        "values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
    )
    values = (
        str(author or "")[:30],
        str(title or "")[:150],
        str(share_link or "")[:255],
        str(save_type or "")[:12],
        str(save_state or "")[:4],
        ("%.1fs" % float(duration or 0))[:10],
        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        str(save_folder or "")[:255],
        str(special or "")[:30],
        str(error or "")[:50],
        str(video_resolution or ""),
        str(video_duration or ""),
        str(video_size or ""),
    )
    try:
        conn = _connect()
        try:
            conn.execute(sql, values)
            conn.commit()
        finally:
            conn.close()
        return True
    except Exception:
        return False


def update_media(record_id, video_resolution="", video_duration="", video_size=""):
    """回写三个媒体字段（老记录补算时用）。只改这一行，字段为空则原样保留。"""
    try:
        conn = _connect()
        try:
            sets, values = [], []
            for column, value in (
                ("video_resolution", video_resolution),
                ("video_duration", video_duration),
                ("video_size", video_size),
            ):
                text = str(value or "").strip()
                if text:
                    sets.append(f"`{column}` = ?")
                    values.append(text)
            if not sets:
                return False
            values.append(int(record_id))
            conn.execute(
                f"update `{TABLE}` set " + ", ".join(sets) + " where id = ?",
                values,
            )
            conn.commit()
            return True
        finally:
            conn.close()
    except Exception:
        return False


def list_records(limit=300):
    """按 id 倒序取记录，取不到就返回空列表。返回 dict，字段名与 MySQL 版一致。"""
    try:
        conn = _connect()
        try:
            rows = conn.execute(
                f"select id, author, title, share_link, save_type, save_state, "
                f"collection_duration, visit_time, save_folder, error_message, "
                f"video_resolution, video_duration, video_size "
                f"from `{TABLE}` order by id desc limit ?",
                (int(limit),),
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()
    except Exception:
        return []


def delete_record(record_id):
    """只删数据库里的这一行，磁盘上的文件一个不动。"""
    try:
        conn = _connect()
        try:
            cur = conn.execute(f"delete from `{TABLE}` where id = ?", (int(record_id),))
            removed = cur.rowcount
            conn.commit()
            return {"ok": True, "removed": int(removed)}
        finally:
            conn.close()
    except Exception as exc:
        return {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}


def clear_records():
    """清空整张历史表。只删记录，不删文件。"""
    try:
        conn = _connect()
        try:
            cur = conn.execute(f"delete from `{TABLE}`")
            removed = cur.rowcount
            conn.commit()
            return {"ok": True, "removed": int(removed)}
        finally:
            conn.close()
    except Exception as exc:
        return {"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)}


def folder_size(path):
    """目录里文件的总大小。只扫两层，遇到慢盘/网络盘就放弃，不拖累列表。"""
    if not path or not os.path.isdir(path):
        return 0

    total = 0
    count = 0
    try:
        with os.scandir(path) as entries:
            for entry in entries:
                count += 1
                if count > 60:  # 文件太多就别算了，防止大目录卡住
                    break
                try:
                    if entry.is_file():
                        total += entry.stat().st_size
                    elif entry.is_dir():
                        with os.scandir(entry.path) as subs:
                            for sub in subs:
                                if sub.is_file():
                                    total += sub.stat().st_size
                except Exception:
                    continue
    except Exception:
        return 0
    return total
