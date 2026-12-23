"""封面落盘：把平台 CDN 给的封面图存成本地文件。

为什么要存：CDN 地址带签名（`p9-pc-sign.douyinpic.com/...?lk3s=...`），
签名过期或作品被删就永久 404，那时数据库里这一列就是错的，而且本地
连个原图都没留。存成本地文件才算真的记住了。

放在 %LOCALAPPDATA%\\MultiDownloader\\covers\\，不塞进用户的下载目录：
每个视频文件夹里凭空多一张 jpg 会显得脏，而且用户删了下载目录，
封面还能继续显示。
"""

import ast
import base64
import hashlib
import os
import shutil

import requests

from . import app_dirs

# 只认这几种图片头，避免把 CDN 返回的错误页/防盗链页面存成 .jpg
JPEG_MAGIC = b"\xff\xd8\xff"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


def cover_key(folder, title, url=""):
    """封面文件名的输入：保存目录 + 标题 + 链接，三条都在历史表里，不用另存。

    标题可能提取失败（例如小红书未登录时标题全是「小红书 」），只靠
    目录+标题会让不同视频撞到同一个封面文件；带上链接就能区分开。
    """
    return "%s|%s|%s" % (folder or "", title or "", url or "")


def _digest(key):
    return hashlib.md5(str(key or "").encode("utf-8")).hexdigest()[:16]


def find_cover(folder, title, url=""):
    """按目录+标题+链接推导封面路径；ffmpeg 抽帧优先，其次平台封面/图片副本。"""
    digest = _digest(cover_key(folder, title, url))
    root = app_dirs.covers_dir()
    for name in ("frame_" + digest + ".jpg", digest + ".jpg", digest + ".png"):
        path = os.path.join(root, name)
        if os.path.isfile(path) and os.path.getsize(path) > 0:
            return path
    return ""


def save_image(src, key):
    """把图片采集任务的首图复制进 covers 目录，按同一规则命名。"""
    try:
        if not src or not os.path.isfile(src):
            return ""
        ext = os.path.splitext(src)[1].lower()
        if ext not in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"):
            ext = ".jpg"
        path = os.path.join(app_dirs.covers_dir(), _digest(key) + ext)
        if os.path.isfile(path) and os.path.getsize(path) > 0:
            return path
        shutil.copy2(src, path)
        return path
    except Exception:
        return ""


def to_data_uri(path):
    """把本地图片读成 data URI；不是有效文件就返回空串。

    前端不直接写 file://：页面本身是 file:// 打开的，WebView2 会拦掉
    指向其它目录的 file:// 子资源，图片永远加载不出来。
    """
    text = str(path or "").strip()
    if not text or text.lower().startswith("http"):
        return ""
    try:
        if not os.path.isfile(text):
            return ""
        with open(text, "rb") as handle:
            raw = handle.read()
        if not raw:
            return ""
        mime = "image/png" if text.lower().endswith(".png") else "image/jpeg"
        return "data:%s;base64,%s" % (mime, base64.b64encode(raw).decode("ascii"))
    except Exception:
        return ""


def normalize_url(url):
    """把各种形状的封面值收敛成一个 http 地址。

    上游不一定老老实实给字符串：B 站的封面曾经是 list，进数据库前被
    str() 过就变成 "['https://...']"，这种既不是地址也不是路径，
    不拆开就会一路存成垃圾（历史页只能显示占位框）。
    """
    if isinstance(url, (list, tuple)):
        url = url[0] if url else ""
    text = str(url or "").strip()
    if text.startswith("[") and text.endswith("]"):
        try:
            inner = ast.literal_eval(text)
            if isinstance(inner, (list, tuple)):
                text = str(inner[0] if inner else "")
        except Exception:
            text = text.strip("[]")
    return text.strip().strip("'\"").strip()


def save_frame(raw, key):
    """把 ffmpeg 抽出来的那帧写进 covers 目录，返回绝对路径。

    文件名带 `frame_` 前缀，和平台封面（`localize` 存的 16 位 md5）分开，
    避免两种来源互相覆盖；同一个视频重下命中同一个文件。
    """
    try:
        data = bytes(raw or b"")
        if not data.startswith(JPEG_MAGIC):
            return ""
        folder = app_dirs.covers_dir()
        digest = hashlib.md5(str(key or "").encode("utf-8")).hexdigest()[:16]
        path = os.path.join(folder, "frame_" + digest + ".jpg")
        if os.path.isfile(path) and os.path.getsize(path) > 0:
            return path
        tmp = path + ".tmp"
        with open(tmp, "wb") as handle:
            handle.write(data)
        os.replace(tmp, path)
        return path
    except Exception:
        return ""


def localize(url, key, timeout=8):
    """下载封面并返回本地绝对路径；不是 http 地址或失败时返回空串。

    url: 平台给的封面地址
    key: 生成文件名用的稳定字符串（用 保存目录+标题），同一个视频重下会
         命中同一个文件，不会越存越多
    """
    text = normalize_url(url)
    if not text.lower().startswith("http"):
        return ""

    try:
        folder = app_dirs.covers_dir()
        digest = hashlib.md5(str(key or text).encode("utf-8")).hexdigest()[:16]
        base = os.path.join(folder, digest)

        # 已经存过就直接用，不重复下载（两种后缀都认）
        for suffix in (".jpg", ".png"):
            if os.path.isfile(base + suffix) and os.path.getsize(base + suffix) > 0:
                return base + suffix

        resp = requests.get(text, timeout=timeout, headers={"User-Agent": "Mozilla/5.0"})
        if resp.status_code != 200 or not resp.content:
            return ""
        head = resp.content[:8]
        if head.startswith(JPEG_MAGIC):
            path = base + ".jpg"
        elif head.startswith(PNG_MAGIC):
            path = base + ".png"
        else:
            return ""

        # 先写临时文件再替换，避免写一半断电留下半张图
        tmp = path + ".tmp"
        with open(tmp, "wb") as handle:
            handle.write(resp.content)
        os.replace(tmp, path)
        return path
    except Exception:
        return ""
