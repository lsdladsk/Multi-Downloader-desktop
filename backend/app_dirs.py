"""程序目录与用户数据目录。

只回答「东西放哪个目录」，不记具体文件名：

    program_dir()   程序自带的：exe、网页、TogetherPackage、dependency_libraries
                    —— 打包发出去的东西，程序原则上不该往里写
    data_dir()      用着用着才产生的：ini、error.log、数据库、封面、浏览器配置
                    —— 换版本、重装、整个替换 main.dist 都不会丢
    covers_dir()    data_dir 下的封面目录，顺手把 makedirs 也做了

默认位置（Windows 标准）：
    %LOCALAPPDATA%\\MultiDownloader\\
实际就是：
    C:\\Users\\<你的用户名>\\AppData\\Local\\MultiDownloader\\

便携模式：程序目录里放一个空的 portable.flag 文件，data_dir() 直接退回程序目录，
所有数据都留在 exe 旁边，整个文件夹塞进 U 盘就能带走。
"""

import os

APP_NAME = "MultiDownloader"

# 程序目录：backend 的上一级，也就是 MultiDownloader.py / exe 所在目录
PROGRAM_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def program_dir():
    """程序目录（只读那一侧）。"""
    return PROGRAM_DIR


def data_dir():
    """用户数据目录（可写那一侧），不存在就创建。"""
    # 便携模式：程序目录里有 portable.flag 就留在原地
    if os.path.exists(os.path.join(PROGRAM_DIR, "portable.flag")):
        return PROGRAM_DIR

    base = os.environ.get("LOCALAPPDATA") or os.path.join(
        os.path.expanduser("~"), "AppData", "Local"
    )
    target = os.path.join(base, APP_NAME)
    os.makedirs(target, exist_ok=True)
    return target


def covers_dir():
    """视频封面目录，不存在就创建。"""
    target = os.path.join(data_dir(), "covers")
    os.makedirs(target, exist_ok=True)
    return target
