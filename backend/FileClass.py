import tkinter as tk
from tkinter import filedialog
import configparser
import os
from datetime import datetime
import hashlib
import csv
import shutil
import winreg
from .PopupWindowClass import PopupWindow
# 目录口径统一从 app_dirs 取：
#   app_dirs.program_dir()  程序自带（exe、TogetherPackage、dependency_libraries）
#   app_dirs.data_dir()     用户可写（ini、error.log、User Data）
from . import app_dirs
from . import app_config
from .key_digests import KEY_DIGESTS, KEY_SALT, digest_key
import json


class File:
    def __init__(self, base_dir=app_dirs.program_dir()):
        """
        :param base_dir:   程序主入口所在目录
        """
        # 程序主入口
        self.base_dir = base_dir

        self.together_package_dir = os.path.join(base_dir, 'together')
        # 初始化字体路径
        self.font_path = os.path.join(self.together_package_dir, '方正准圆简体.ttf')
        # 存放icon图标路径
        self.icon_path = os.path.join(self.together_package_dir, '图标.png')
        # 版本信息文件
        self.version_info_path = os.path.join(self.together_package_dir, 'version_info.txt')
        # js文件路径
        self.js_file_path = os.path.join(self.together_package_dir, 'signature.js')
        # ffmpeg的存放路径
        self.ffmpeg_file_path = os.path.join(self.together_package_dir, 'ffmpeg.exe')
        # nvm管理工具路径
        self.nvm_tool_path = os.path.join(self.together_package_dir, 'nvm-setup.exe')

        # 存放错误信息的文件路径
        self.error_file_path = os.path.join(app_dirs.data_dir(), 'error.log')
        # dependency_libraries 文件夹路径
        self.dependency_libraries_path = os.path.join(app_dirs.data_dir(), 'dependency_libraries')
        # crypto_js安装路径
        self.crypto_js_path = os.path.join(app_dirs.data_dir(), 'dependency_libraries', 'node_modules', 'crypto-js')
        # 储存用户文件夹路径
        self.storage_user_folder_path = os.path.join(app_dirs.data_dir(), 'User Data')

        # 设置configparser
        self.app_settings_config = configparser.ConfigParser(interpolation=None)
        # 用字典统一管理文件配置
        self.app_setting_dict_contents = {
            '抖音保存路径': {
                'dy_save_path': os.path.join(base_dir, '下载', '抖音')    # 抖音保存路径
            },
            '小红书保存路径': {
                'xhs_save_path': os.path.join(base_dir, '下载', '小红书')    # 小红书保存路径
            },
            '哔哩哔哩保存路径': {
                'bilibili_save_path': os.path.join(base_dir, '下载', '哔哩哔哩')    # 哔哩哔哩保存路径
            },
            '新片场保存路径': {
                'xinpianchang_save_path': os.path.join(base_dir, '下载',  '新片场')  # 新片场保存路径
            },
            '快手保存路径': {
                'ks_save_path': os.path.join(base_dir, '下载',  '快手')  # 快手保存路径
            },
            '爱给网保存路径': {
                'agw_save_path': os.path.join(base_dir, '下载',  '爱给网')  # 爱给网保存路径
            },
            '打开文件夹': {
                'whether_open_folder': 'True'       # 默认执行完成后, 打开文件夹
            },
            '启用自动粘贴': {
                'whether_autopaste': 'True'         # 默认启用自动粘贴
            },
            '复制后置顶': {
                'whether_topmost': 'True'           # 默认复制后自动置顶
            },
            '下载路径': {
                'download_path': os.path.join(base_dir, '下载')
            }
        }
        # 保存settings路径
        self.app_settings_path = os.path.join(app_dirs.data_dir(), 'app_settings.ini')

        # 浏览器设置configparser
        self.browser_settings_config = configparser.ConfigParser(interpolation=None)
        # 从注册表自动探测浏览器(Chrome -> Edge -> 其他), 不写死任何绝对路径
        self.default_browser_path, self.default_browser_name = File.detect_browser()
        # 用字典统一管理文件配置
        self.browser_settings_dict_contents = {
            '浏览器启动路径': {
                'browser_launch_path': self.default_browser_path   # 默认启动浏览器路径
            },
            '用户文件夹路径': {
                'storage_user_folder_path': self.storage_user_folder_path  # 默认谷歌浏览器用户文件夹路径
            },
            '浏览器启动端口': {
                'browser_launch_port': '9222',
            },
            '有头模式': {
                'whether_head': 'True'    # 默认有头模式打开
            },
            '关闭浏览器': {
                'whether_close_browser': 'True'     # 默认执行完成后, 关闭浏览器
            },
            '是否静音': {
                'whether_mute': 'True'       # 默认静音打开浏览器
            },
        }

        # 浏览器设置路径
        self.browser_settings_path = os.path.join(app_dirs.data_dir(), 'browser_settings.ini')
        # 自愈: 旧配置里残留的其它电脑/失效浏览器路径, 自动修正为本机注册表探测到的路径
        need_read_browser_path_list = [('浏览器启动路径', 'browser_launch_path')]
        stored_browser_path = self.read_config_file(self.browser_settings_config, self.browser_settings_path, need_read_browser_path_list)[0] or ''
        if self.default_browser_path and not os.path.isfile(os.path.expandvars(stored_browser_path)):
            self.write_config_file(
                self.browser_settings_config,
                self.browser_settings_path,
                [('浏览器启动路径', 'browser_launch_path', self.default_browser_path)],
            )

        # 格式化今日日期
        self.today_date = datetime.now().strftime('%Y-%m-%d')
        # 只保存密钥摘要(SHA-256(明文 + KEY_SALT)), 源码与配置文件里都不出现明文密钥
        self.key_digest_dict = dict(KEY_DIGESTS)
        self.key_salt = KEY_SALT
        # 储存密钥configparser
        self.store_key_and_used_times_config = configparser.ConfigParser(interpolation=None)
        # 用字典统一管理文件配置
        self.store_key_and_used_times_dict_contents = {
            # KEY编码且反转后
            '--.- . -.-': {
                '--.- . -.-': ''
            },
            # DATE编码且反转后
            '. - -. ..-': {
                '. - -. ..-': self.today_date
            },
            # COUNT编码且反转后
            '- .- -.. --- .-.-': {
                '- .- -.. --- .-.-': '0'
            },
        }
        # 使用次数文件(used+3)
        self.store_key_and_used_times_file_path = os.path.join(app_dirs.data_dir(), 'xvhg.ini')

        # cookies configparser
        self.cookies_config = configparser.ConfigParser(interpolation=None)
        # 用字典统一管理cookies配置
        self.cookies_dict_contents = {
            '抖音cookies': {
                'dy_cookies': ''
            },
            '小红书cookies': {
                'xhs_cookies': ''
            },
            '哔哩哔哩cookies': {
                'bilibili_cookies': ''
            },
            '新片场cookies': {
                'xinpianchang_cookies': ''
            },
            '快手cookies': {
                'ks_cookies': ''
            },
            '爱给网cookies': {
                'agw_cookies': ''
            },
            'User': {
                'user-agent': ''
            },
        }
        # 保存cookies路径
        self.cookies_file_path = os.path.join(app_dirs.data_dir(), 'cookies.ini')

        # 用字典统一管理element_selector配置
        self.element_selector_dict_contents = {
            '_说明': '网站改版后只改这个文件, 不用动源码。值的格式跟原来代码里写的一样, 记得带 css: 或 xpath: 前缀',
            # 共享
            'close_window': 'css:.qKr0RhiL',
            'check_whether_login': 'css:.yBNbBhiC',
            # 抖音：视频弹幕
            '视频弹幕': {
                'find_barrage_icon': 'css:.CG3S3zjp',
                'click_barrage_list': 'css:.getvfC08',
                'auto_scroll': 'css:.Dvg9e_UM',
                'stop_element': 'css:.bymo8M07',
                'pop_word': '暂时没有更多了',
            },
            # 抖音：图文评论区
            '图文评论': {
                'comments_number': 'css:.JPPmtWk8',
                'auto_scroll': 'css:.IscY7J2u',
                'stop_element': 'css:.Fk1OBkgC',
                'pop_word': '暂时没有更多评论',
            },
            # 抖音: 视频评论区
            '视频评论': {
                'whether_exist_works': 'css:.RtDsoo01',
                'auto_scroll': 'css:.jZefMs6I',
                'stop_element': 'css:.Fk1OBkgC.BDhuhFv6',
                'pop_word': '暂时没有更多评论',
            },
            # 抖音: 个人主页
            '个人主页': {
                'whether_exist_works': 'css:.bb95GwHW',
                'stop_element': 'css:._98IcTwY',
                'pop_word': '暂时没有更多了',
            }

        }

        # 元素选择器: 为了防止网站频繁更新手动更改class元素
        self.element_selector_path = os.path.join(self.together_package_dir, 'element_selector.json')

    @property
    def together_package_dir(self):
        return self.__together_package_dir

    @together_package_dir.setter
    def together_package_dir(self, together_package_dir):
        # 开发环境使用TogetherPackage子目录, 打包环境时使用根目录
        package_folder = os.path.join(self.base_dir, 'TogetherPackage')
        self.__together_package_dir = package_folder if os.path.isdir(package_folder) else self.base_dir

    @property
    def error_file_path(self):
        return self.__error_file_path

    @error_file_path.setter
    def error_file_path(self, error_file_path):
        self.__error_file_path = error_file_path
        # 如果不存在就写入空文件
        if not os.path.exists(self.__error_file_path):
            # 写入默认路径文件
            with open(self.__error_file_path, 'w', encoding='utf-8') as f:
                # 默认路径
                f.write('')

    @property
    def app_settings_path(self):
        return self.__app_settings_path

    @app_settings_path.setter
    def app_settings_path(self, app_settings_path):
        # 打包环境
        self.__app_settings_path = app_settings_path
        # 配置统一存 settings.json：只补缺失项，不覆盖已有设置
        app_config.ensure_defaults(self.app_setting_dict_contents)

    @property
    def browser_settings_path(self):
        return self.__browser_settings_path

    @browser_settings_path.setter
    def browser_settings_path(self, browser_settings_path):
        # 打包环境
        self.__browser_settings_path = browser_settings_path
        app_config.ensure_defaults(self.browser_settings_dict_contents)

    @property
    def key_file_path(self):
        return self.__key_file_path

    @key_file_path.setter
    def key_file_path(self, key_file_path):
        # 赋值环境
        self.__key_file_path = key_file_path

        if not os.path.exists(self.__key_file_path):
            singer_list = ['嵩鼠', '麦小兜', '张杰', '麦小兜', '五月天', '周杰伦', '薛之谦', '汪苏泷', '赵雷', '许巍', '谦友', '周深']
            with open(self.__key_file_path, 'w', encoding='utf-8') as f:
                for num, singer in enumerate(singer_list, start=1):
                    f.write(str(num) + singer + '\n')

    @property
    def cookies_file_path(self):
        return self.__cookies_file_path

    @cookies_file_path.setter
    def cookies_file_path(self, cookies_file_path):
        # 打包环境
        self.__cookies_file_path = cookies_file_path
        app_config.ensure_defaults(self.cookies_dict_contents)

    @property
    def element_selector_path(self):
        return self.__element_selector_path

    @element_selector_path.setter
    def element_selector_path(self, element_selector_path):
        # 打包环境
        self.__element_selector_path = element_selector_path

        if not os.path.exists(self.__element_selector_path):
            with open(self.__element_selector_path, 'w', encoding='utf-8') as f:
                json.dump(self.element_selector_dict_contents, f, ensure_ascii=False, indent=2)

    @property
    def store_key_and_used_times_file_path(self):
        return self.__store_key_and_used_times_file_path

    @store_key_and_used_times_file_path.setter
    def store_key_and_used_times_file_path(self, store_key_and_used_times_file_path):
        """激活密钥/日期/次数也存 settings.json"""
        self.__store_key_and_used_times_file_path = store_key_and_used_times_file_path

        app_config.ensure_defaults(
            {
                section: {section: list(options.values())[0]}
                for section, options in self.store_key_and_used_times_dict_contents.items()
            }
        )

        # 日期/密钥列表
        need_read_list = [('. - -. ..-', '. - -. ..-'), ('--.- . -.-', '--.- . -.-')]
        # 读取config配置并返回【日期/密钥】信息
        date, key = self.read_config_file(self.store_key_and_used_times_config, self.__store_key_and_used_times_file_path, need_read_list)

        # 如果本地日期不等于文件日期, 则重新写入
        if self.today_date != date:
            # 需要写入的列表
            need_write_date_list = [('. - -. ..-', '. - -. ..-', self.today_date)]
            # 更新(重写)配置文件
            self.write_config_file(self.store_key_and_used_times_config, self.__store_key_and_used_times_file_path, need_write_date_list)

            # 需要写入的使用次数列表
            need_write_used_count_list = [('- .- -.. --- .-.-', '- .- -.. --- .-.-', '0')]
            # 如果密钥文件不等于字典内的就更新数量
            self.write_config_file(self.store_key_and_used_times_config, self.__store_key_and_used_times_file_path, need_write_used_count_list)

    def reset_all(self, option: int):
        """重置所有"""
        if option == 1:
            # ✅ 切片去掉最后一个（下载路径）
            content_dict = {
                k: v for k, v in list(self.app_setting_dict_contents.items())[:-1]
            }
            # 定义一个空列表
            need_write_list = []
            # 如果不存在文件就遍历写入
            for section in content_dict:
                # 获取所有的键值对
                items = list(content_dict[section].items())[0]
                # 需要写入的元组
                need_write_list.append((section,) + items)
            # 如果不存在self.app_settings_path, 则写入默认程序初始化设置
            self.write_config_file(self.app_settings_config, self.app_settings_path, need_write_list)
        elif option == 2:
            # 定义一个空列表
            need_write_list = []
            # 如果不存在文件就遍历写入
            for section in self.browser_settings_dict_contents:
                # 获取所有的键值对
                items = list(self.browser_settings_dict_contents[section].items())[0]
                # 需要写入的元组
                need_write_list.append((section,) + items)
            # 如果不存在self.app_settings_path, 则写入默认程序初始化设置
            self.write_config_file(self.browser_settings_config, self.browser_settings_path, need_write_list)


    # 按 Chrome -> Edge -> 其他 Chromium 系浏览器顺序探测, 只登记 exe 名, 不写死安装路径
    BROWSER_REGISTRY_TARGETS = (
        ('chrome.exe', 'Google Chrome'),
        ('msedge.exe', 'Microsoft Edge'),
        ('brave.exe', 'Brave'),
        ('chromium.exe', 'Chromium'),
        ('opera.exe', 'Opera'),
        ('vivaldi.exe', 'Vivaldi'),
        ('360chrome.exe', '360极速浏览器'),
        ('360se.exe', '360安全浏览器'),
        ('QQBrowser.exe', 'QQ浏览器'),
    )

    @staticmethod
    def _browser_path_from_registry(exe_name: str) -> str:
        """从 Windows 注册表 App Paths 读取某个浏览器 exe 的真实安装路径。"""
        sub_keys = (
            r'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths',
            r'SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\App Paths',
        )
        for registry_root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            for sub_key in sub_keys:
                try:
                    with winreg.OpenKey(registry_root, sub_key + '\\' + exe_name) as registry_key:
                        try:
                            value, _ = winreg.QueryValueEx(registry_key, '')
                        except OSError:
                            value = ''
                        path = str(value or '').strip().strip('"')
                        if path and os.path.isfile(path):
                            return path
                        try:
                            folder, _ = winreg.QueryValueEx(registry_key, 'Path')
                        except OSError:
                            folder = ''
                        if folder:
                            candidate = os.path.join(str(folder).strip().strip('"'), exe_name)
                            if os.path.isfile(candidate):
                                return candidate
                except OSError:
                    continue
        return ''

    @classmethod
    def detect_browser(cls):
        """按 Chrome -> Edge -> 其他 的顺序探测本机浏览器, 返回 (exe路径, 浏览器名称)。

        路径全部来自注册表, 代码里不写死任何绝对路径; 都找不到时返回 ('', '')。
        """
        for exe_name, display_name in cls.BROWSER_REGISTRY_TARGETS:
            path = cls._browser_path_from_registry(exe_name)
            if path:
                return path, display_name
        return '', ''

    @classmethod
    def get_default_chrome_path(cls) -> str:
        """兼容旧调用名: 返回自动探测到的浏览器路径。"""
        return cls.detect_browser()[0]


    def toggle_saved_folder(self, platform: str, save_option: tk.StringVar):
        """
        切换保存文件夹
        save_path: 切换至保存路径
        save_option: 保存选项
        """
        saved_folder_dict = {
            '抖音保存路径': {
                '配置节': '抖音保存路径',
                '配置键': 'dy_save_path',
                '配置值': self.app_setting_dict_contents['抖音保存路径']['dy_save_path'],
            },
            '小红书保存路径': {
                '配置节': '小红书保存路径',
                '配置键': 'xhs_save_path',
                '配置值': self.app_setting_dict_contents['小红书保存路径']['xhs_save_path'],
            },
            '哔哩哔哩保存路径': {
                '配置节': '哔哩哔哩保存路径',
                '配置键': 'bilibili_save_path',
                '配置值': self.app_setting_dict_contents['哔哩哔哩保存路径']['bilibili_save_path'],
            },
            '新片场保存路径': {
                '配置节': '新片场保存路径',
                '配置键': 'xinpianchang_save_path',
                '配置值': self.app_setting_dict_contents['新片场保存路径']['xinpianchang_save_path'],
            }
        }
        # 当前平台
        current_platform = saved_folder_dict[platform]
        if save_option.get() == 'custom':
            # 打开文件夹选择对话框
            folder_path = filedialog.askdirectory(
                title='选择保存文件夹',
            )
            # 需要写入的列表
            need_write_list = [(current_platform['配置节'], current_platform['配置键'], os.path.join(folder_path, platform))]
            if folder_path:
                self.write_config_file(self.app_settings_config, self.app_settings_path, need_write_list)
                return
        else:
            # 若选择为空或其他情况则重置
            self.write_config_file(self.app_settings_config, self.app_settings_path, [(current_platform['配置节'], current_platform['配置键'], current_platform['配置值'])])


    def toggle_browser_mode(self, mode_option: tk.BooleanVar):
        """切换浏览器模式：有头/无头"""
        browser_operating_mode_option_dict = {
            '配置节': '有头模式',
            '配置键': 'whether_head',
        }
        # 需要写入的列表
        need_write_list = [(browser_operating_mode_option_dict['配置节'], browser_operating_mode_option_dict['配置键'], str(mode_option.get()))]      # head/headless
        self.write_config_file(self.browser_settings_config, self.browser_settings_path, need_write_list)


    def whether_topmost(self, enable_topmost_option: tk.BooleanVar):
        """是否置顶"""
        whether_topmost_dict = {
            '配置节': '复制后置顶',
            '配置键': 'whether_topmost',
        }
        # 需要写入的列表
        need_write_list = [(whether_topmost_dict['配置节'], whether_topmost_dict['配置键'], str(enable_topmost_option.get()))]  # head/headless
        self.write_config_file(self.app_settings_config, self.app_settings_path, need_write_list)


    def whether_mute(self, enable_mute_option: tk.BooleanVar):
        """是否静音"""
        whether_mute_dict = {
            '配置节': '是否静音',
            '配置键': 'whether_mute',
        }
        # 需要写入的列表
        need_write_list = [(whether_mute_dict['配置节'], whether_mute_dict['配置键'], str(enable_mute_option.get()))]  # head/headless
        self.write_config_file(self.browser_settings_config, self.browser_settings_path, need_write_list)



    def toggle_whether_close_browser(self, close_browser_option: tk.BooleanVar):
        """是否关闭浏览器"""
        whether_close_browser_dict = {
            '配置节': '关闭浏览器',
            '配置键': 'whether_close_browser',
        }
        # 需要写入的列表
        need_write_list = [(whether_close_browser_dict['配置节'], whether_close_browser_dict['配置键'], str(close_browser_option.get()))]  # True/False
        self.write_config_file(self.browser_settings_config, self.browser_settings_path, need_write_list)


    def toggle_whether_enable_autopaste(self, enable_autopaste_option: tk.BooleanVar):
        """切换是否启用自动粘贴"""
        whether_enable_autopaste_dict = {
            '配置节': '启用自动粘贴',
            '配置键': 'whether_autopaste',
        }
        # 需要写入的列表
        need_write_list = [(whether_enable_autopaste_dict['配置节'], whether_enable_autopaste_dict['配置键'], str(enable_autopaste_option.get()))]  # True/False
        self.write_config_file(self.app_settings_config, self.app_settings_path, need_write_list)


    def toggle_whether_open_folder(self, open_folder_option: tk.BooleanVar):
        """切换是否打开文件夹"""
        whether_open_folder_dict = {
            '配置节': '打开文件夹',
            '配置键': 'whether_open_folder',
        }
        # 需要写入的列表
        need_write_list = [(whether_open_folder_dict['配置节'], whether_open_folder_dict['配置键'], str(open_folder_option.get()))]  # True/False
        self.write_config_file(self.app_settings_config, self.app_settings_path, need_write_list)


    def toggle_launch_browser(self, browser_option: tk.StringVar):
        """切换启动浏览器"""
        launch_browser_path_dict = {
            '配置节': '浏览器启动路径',
            '配置键': 'browser_launch_path',
            '默认值': self.default_browser_path
        }
        # 如果启动浏览器的选项是自定义
        if browser_option.get() == 'custom':
            # 打开文件夹选择对话框
            browser_path = filedialog.askopenfilename(
                title='选择启动浏览器',
                filetypes=[('可执行文件', '*.exe')]  # 限制文件类型
            )
            # 需要写入的列表
            need_write_list = [(launch_browser_path_dict['配置节'], launch_browser_path_dict['配置键'], browser_path)]
            if browser_path:
                self.write_config_file(self.browser_settings_config, self.browser_settings_path, need_write_list)
                return
        else:
            # 使用默认浏览器(谷歌)
            self.write_config_file(self.browser_settings_config, self.browser_settings_path, [(launch_browser_path_dict['配置节'], launch_browser_path_dict['配置键'], launch_browser_path_dict['默认值'])])


    def toggle_user_folder_path(self, user_folder_option):
        """切换用户文件夹路径"""
        user_folder_path_dict = {
            '配置节': '用户文件夹路径',
            '配置键': 'storage_user_folder_path',
            '默认值': self.storage_user_folder_path  # 默认
        }
        # 如果启动浏览器的选项是自定义
        if user_folder_option.get() == 'custom':
            # 打开文件夹选择对话框
            user_folder_path = filedialog.askdirectory(
                title='用户文件夹储存路径',
            )
            # 需要写入的列表
            need_write_list = [(user_folder_path_dict['配置节'], user_folder_path_dict['配置键'], os.path.join(user_folder_path, 'User Data'))]
            if user_folder_path:
                self.write_config_file(self.browser_settings_config, self.browser_settings_path, need_write_list)
                return
        else:
            # 使用默认用户文件夹路径
            self.write_config_file(self.browser_settings_config, self.browser_settings_path, [(user_folder_path_dict['配置节'], user_folder_path_dict['配置键'], user_folder_path_dict['默认值'])])


    def remove_user_folder_path(self, app_root, section: str='用户文件夹路径', key: str='storage_user_folder_path'):
        """移除用户文件夹路径"""
        # 需要读取的列表
        need_read_list = [(section, key)]
        # 从配置文件中读取对应节的save_path
        path_list = self.read_config_file(self.browser_settings_config, self.browser_settings_path, need_read_list)

        if path_list and os.path.exists(path_list[0]):
            # 删除路径
            shutil.rmtree(path_list[0])
            # 删除成功后提示
            PopupWindow.popup_showinfo('删除成功', '文件夹已被删除', app_root)


    @staticmethod
    def read_config_file(custom_config: configparser.ConfigParser, file_path: str, need_read_list: list) -> list:
        """
        读取配置（统一走 settings.json；非归口文件才按旧 ini 读）
        custom_config: 自定义config
        file_path: 文件路径
        need_read_list: 需要读取的列表
        :return 读取到的列表内容
        """
        if app_config.is_managed(file_path):
            return app_config.read_pairs(need_read_list)

        # 指定一个空的列表容器
        already_read_list = []
        # 若存在则读取已存在的配置文件
        custom_config.read(file_path, encoding='utf-8')
        # 通过遍历读取内容
        for section, key in need_read_list:
            # 从配置文件中读取对应节的content
            content = custom_config.get(section, key)
            # 追加到空列表
            already_read_list.append(content)

        return already_read_list



    @staticmethod
    def write_config_file(app_config_parser: configparser.ConfigParser, file_path: str, write_list: list):
        """
        写入配置信息（归口文件写进 settings.json，非归口文件保持旧 ini 写法）
        app_config: configparser.ConfigParser
        file_path: 文件路径
        write_list: 需要写入的【节/键】列表
        value: 需要写入/更新的值
        """
        if app_config.is_managed(file_path):
            app_config.write_pairs(write_list)
            return

        # 【关键】先读取现有的配置文件, 避免被覆盖掉
        if os.path.exists(file_path):
            app_config_parser.read(file_path, encoding='utf-8')

        # 遍历获得【节/键】拆分
        for section, key, value in write_list:
            # 如果不存在节点就创建
            if not app_config_parser.has_section(section):
                app_config_parser.add_section(section)
            # 向指定节中设置键值对
            app_config_parser.set(section, key, value)

        # 写入文件
        with open(file_path, 'w', encoding='utf-8') as f:
            app_config_parser.write(f)


    def view_save_path(self, parent_root, keywords: str):
        """查看当前路径"""
        # 从映射里面找对应的节
        mapping_dict = {
            'dy_path': {
                '配置节': '抖音保存路径',
                '配置键': 'dy_save_path',
            },
            'xhs_path': {
                '配置节': '小红书保存路径',
                '配置键': 'xhs_save_path',
            },
            'bilibili_path': {
                '配置节': '哔哩哔哩保存路径',
                '配置键': 'bilibili_save_path',
            },
            'xinpianchang_path': {
                '配置节': '新片场保存路径',
                '配置键': 'xinpianchang_save_path',
            },
        }
        # 需要读取的列表
        need_read_list = [(mapping_dict[keywords]['配置节'], mapping_dict[keywords]['配置键'])]
        # 从配置文件中读取对应节的save_path
        path_list = self.read_config_file(self.app_settings_config, self.app_settings_path, need_read_list)
        if path_list and path_list[0].strip():
            # 弹窗提示当前保存路径
            PopupWindow.popup_showinfo('当前保存路径', path_list[0], parent_root)


    def view_browser_path(self, parent_root, keywords: str):
        """查看当前路径"""
        # 从映射里面找对应的节
        mapping_dict = {
            'browser_path': {
                '配置节': '浏览器启动路径',
                '配置键': 'browser_launch_path',
            },
            'user_folder_path': {
                '配置节': '用户文件夹路径',
                '配置键': 'storage_user_folder_path',
            },
            'browser_launch_port': {
                '配置节': '浏览器启动端口',
                '配置键': 'browser_launch_port',
            }
        }
        # 需要读取的列表
        need_read_list = [(mapping_dict[keywords]['配置节'], mapping_dict[keywords]['配置键'])]
        # 从配置文件中读取对应节的save_path
        path_list = self.read_config_file(self.browser_settings_config, self.browser_settings_path, need_read_list)
        if path_list and path_list[0].strip():
            match keywords:
                case 'browser_path':
                    title = '浏览器启动路径'
                    message = path_list[0]
                case 'user_folder_path':
                    title = '用户储存路径'
                    message = path_list[0]
                case 'browser_launch_port':
                    title = '浏览器端口号'
                    message = f'当前端口号为【{path_list[0]}】'
                case _:
                    title, message = None, None
            # 弹窗提示当前保存路径
            PopupWindow.popup_showinfo(title, message, parent_root)


    # @staticmethod
    # def calculate_hash_value(converted_text):
    #     """
    #     计算SHA256哈希值
    #     converted_text: 要转换哈希值的文本
    #     """
    #     # 1. 将字符串编码为字节流（必须指定编码，通常使用 UTF-8）
    #     byte_data = converted_text.encode('utf-8')
    #     # 2. 创建一个 SHA256 哈希对象
    #     sha256_hash = hashlib.sha256()
    #     # 3. 更新哈希对象以处理字节流
    #     sha256_hash.update(byte_data)
    #     # 4. 获取最终的哈希值（以十六进制字符串形式返回）
    #     hash_hex = sha256_hash.hexdigest()
    #
    #     return hash_hex


    def normalize_key(self, value):
        """校验输入值, 返回 (是否有效, 应落盘的摘要)。

        兼容旧版本: 老用户 xvhg.ini 里存的是明文密钥, 升级后算摘要比对即可,
        并由调用方顺手把明文迁移成摘要。
        """
        expected = self.key_digest_dict.get(datetime.now().strftime('%m'))
        if not expected:
            return False, ''
        value = str(value or '').strip()
        if value == expected:
            return True, expected
        if digest_key(value) == expected:
            return True, expected
        return False, ''

    def update_key_file(self, input_key_frame, hash_key: str):
        """更新密钥文件(只落盘摘要, 不落盘明文)"""
        digest = digest_key(hash_key)
        # 需要写入的列表
        need_write_list = [('--.- . -.-', '--.- . -.-', digest)]
        # 更新密钥文件
        self.write_config_file(self.store_key_and_used_times_config, self.store_key_and_used_times_file_path, need_write_list)
        # 判断密钥是否匹配再进行不同的分支
        if digest == self.key_digest_dict.get(datetime.now().strftime('%m')):
            PopupWindow.popup_showinfo('哇塞~ 你真厉害', '快去使用程序吧！！', input_key_frame)
        else:
            PopupWindow.popup_showerror('不对哟~', '我的密钥可是很复杂的', input_key_frame)


    def read_key_file(self, user_input_entry):
        """读取密钥文件"""
        # 需要读取的列表
        need_read_list = [('--.- . -.-', '--.- . -.-')]
        # 读取密钥配置
        key_list = self.read_config_file(self.store_key_and_used_times_config, self.store_key_and_used_times_file_path, need_read_list)
        if key_list:
            # 清空插入
            user_input_entry.delete(0, tk.END)
            # Entry的插入方法
            user_input_entry.insert(0, key_list[0])
            user_input_entry.configure(foreground='#666', show='*')


    def read_key_and_used_count_file(self) -> tuple:
        """读取密钥以及使用次数文件"""
        # 需要读取的列表
        need_read_list = [('--.- . -.-', '--.- . -.-'), ('- .- -.. --- .-.-', '- .- -.. --- .-.-')]
        # 读取配置文件: 返回[密钥, 使用次数]列表, 解包后key_value和used_times_value为两个完整字符串
        key_value, used_times_value = File.read_config_file(self.store_key_and_used_times_config, self.store_key_and_used_times_file_path, need_read_list)
        try:
            # 先转化为整形判断
            used_times_int = int(used_times_value)
            if used_times_int < 0:
                # 使用次数归0
                used_times_int = 0
                # 需要写入的列表
                need_write_list = [('- .- -.. --- .-.-', '- .- -.. --- .-.-', str(used_times_int))]
                # 如果使用次数小于0, 则将使用次数强制修改为0
                self.write_config_file(self.store_key_and_used_times_config, self.store_key_and_used_times_file_path, need_write_list)
        except ValueError:
            # 使用次数归0
            used_times_int = 0
            # 需要写入的列表
            need_write_list = [('- .- -.. --- .-.-', '- .- -.. --- .-.-', str(used_times_int))]
            # 若整形转换失败, 也将使用次数强制修改为0
            self.write_config_file(self.store_key_and_used_times_config, self.store_key_and_used_times_file_path, need_write_list)
        # 判断当前密钥文件与本月摘要是否匹配, 兼容旧版明文并自动迁移为摘要
        valid, digest = self.normalize_key(key_value)
        if valid:
            if key_value != digest:
                self.write_config_file(
                    self.store_key_and_used_times_config,
                    self.store_key_and_used_times_file_path,
                    [('--.- . -.-', '--.- . -.-', digest)],
                )
            return True, used_times_int
        return False, used_times_int


    def update_usage_count(self):
        """更新使用次数"""
        # 需要读取的列表
        need_read_list = [('- .- -.. --- .-.-', '- .- -.. --- .-.-')]
        # 读取使用次数: COUNT
        used_times_list = File.read_config_file(self.store_key_and_used_times_config, self.store_key_and_used_times_file_path, need_read_list)
        # 把字符串转为整形, 并且使用次数 +1
        used_times_int = int(used_times_list[0]) + 1
        # 需要写入的列表
        need_write_list = [('- .- -.. --- .-.-', '- .- -.. --- .-.-', str(used_times_int))]
        # 需要读取的配置文件
        self.write_config_file(self.store_key_and_used_times_config, self.store_key_and_used_times_file_path, need_write_list)


    def check_cookies_hascontent(self, section: str, key: str) -> bool:
        """检查cookies是否有内容"""
        # cookies是否有效（统一配置里没有这个节/值为空都算无效）
        cookies_valid = True
        need_read_list = [(section, key), ('User', 'user-agent')]
        dy_cookies_list, user_agent_list = self.read_config_file(self.cookies_config, self.cookies_file_path, need_read_list)
        if not dy_cookies_list or not user_agent_list:
            cookies_valid = False
        return cookies_valid


    def judgment_current_option(self, all_settings_option_dict: dict) -> dict:
        """判断设置的当前选项"""
        # 需要读取的列表
        need_read_app_setting_list = [('抖音保存路径', 'dy_save_path'), ('小红书保存路径', 'xhs_save_path'), ('哔哩哔哩保存路径', 'bilibili_save_path'), ('新片场保存路径', 'xinpianchang_save_path'), ('打开文件夹', 'whether_open_folder'), ('启用自动粘贴', 'whether_autopaste'), ('复制后置顶', 'whether_topmost'), ('下载路径', 'download_path')]

        need_read_brower_setting_list = [('浏览器启动路径', 'browser_launch_path'), ('用户文件夹路径', 'storage_user_folder_path'), ('浏览器启动端口', 'browser_launch_port'), ('有头模式', 'whether_head'), ('关闭浏览器', 'whether_close_browser'), ('是否静音', 'whether_mute')]

        # 读取app设置实时更新选项
        dy_save_path, xhs_save_path, bilibili_save_path, xinpianchang_save_path, open_folder_option, enable_autopaste_option, enable_topmost_option, download_path = self.read_config_file(self.app_settings_config, self.app_settings_path, need_read_app_setting_list)
        # 读取浏览器设置实时更新选项
        browser_launch_path, storage_user_folder_path, browser_launch_port, head_mode_option, close_browser_option, mute_option = self.read_config_file(self.browser_settings_config, self.browser_settings_path, need_read_brower_setting_list)

        # 判断对比
        if dy_save_path == self.app_setting_dict_contents['抖音保存路径']['dy_save_path']:
            all_settings_option_dict['dy_save_option'].set('default')
        else:
            all_settings_option_dict['dy_save_option'].set('custom')

        if xhs_save_path == self.app_setting_dict_contents['小红书保存路径']['xhs_save_path']:
            all_settings_option_dict['xhs_save_option'].set('default')
        else:
            all_settings_option_dict['xhs_save_option'].set('custom')

        if bilibili_save_path == self.app_setting_dict_contents['哔哩哔哩保存路径']['bilibili_save_path']:
            all_settings_option_dict['bilibili_save_option'].set('default')
        else:
            all_settings_option_dict['bilibili_save_option'].set('custom')

        if xinpianchang_save_path == self.app_setting_dict_contents['新片场保存路径']['xinpianchang_save_path']:
            all_settings_option_dict['xinpianchang_save_option'].set('default')
        else:
            all_settings_option_dict['xinpianchang_save_option'].set('custom')

        if open_folder_option == 'True':
            all_settings_option_dict['open_folder_option'].set(True)
        else:
            all_settings_option_dict['open_folder_option'].set(False)

        if enable_autopaste_option == 'True':
            all_settings_option_dict['enable_autopaste_option'].set(True)
        else:
            all_settings_option_dict['enable_autopaste_option'].set(False)

        if enable_topmost_option == 'True':
            all_settings_option_dict['enable_topmost_option'].set(True)
        else:
            all_settings_option_dict['enable_topmost_option'].set(False)

        if download_path == self.app_setting_dict_contents['下载路径']['download_path']:
            all_settings_option_dict['download_path_option'].set(True)
        else:
            all_settings_option_dict['download_path_option'].set(False)


        if browser_launch_path == self.default_browser_path:
            all_settings_option_dict['launch_browser_option'].set('default')
        else:
            all_settings_option_dict['launch_browser_option'].set('custom')

        if storage_user_folder_path == self.browser_settings_dict_contents['用户文件夹路径']['storage_user_folder_path']:
            all_settings_option_dict['user_folder_option'].set('default')
        else:
            all_settings_option_dict['user_folder_option'].set('custom')

        if browser_launch_port == self.browser_settings_dict_contents['浏览器启动端口']['browser_launch_port']:
            all_settings_option_dict['browser_launch_port_option'].set('default')
        else:
            all_settings_option_dict['browser_launch_port_option'].set('custom')

        if head_mode_option == 'True':
            all_settings_option_dict['head_mode_option'].set(True)
        else:
            all_settings_option_dict['head_mode_option'].set(False)

        if close_browser_option == 'True':
            all_settings_option_dict['close_browser_option'].set(True)
        else:
            all_settings_option_dict['close_browser_option'].set(False)

        if mute_option == 'True':
            all_settings_option_dict['browser_mute_option'].set(True)
        else:
            all_settings_option_dict['browser_mute_option'].set(False)

        return all_settings_option_dict


    def write_csv_file(self, csv_path: str, fieldnames: list, data_lists: list):
        """
        将提取信息写入CSV文件
        """
        with open(csv_path, 'w', encoding='utf-8-sig', newline='') as f:
            # 创建DictWriter对象
            csv_writer = csv.DictWriter(f, fieldnames=fieldnames)
            # 写入表头
            csv_writer.writeheader()
            # 批量写入数据
            for data in data_lists:
                csv_writer.writerow(data)


    def write_error_message_to_file(self, error: str):
        """将错误信息追加到文件"""
        with open(self.error_file_path, 'a', encoding='utf-8') as f:
            date = datetime.now().strftime('%Y%m%d %H:%M:%S')
            error_message = f'【{date}】 {error}\n'
            f.write(error_message)


    def read_sign_js(self):
        """
        读取signature.js文件
        :return 返回js_code
        """
        # 指定编码为 utf-8 打开 signature.js 文件
        with open(self.js_file_path, 'r', encoding='utf-8') as file:
            # 读取内容并强制去掉GBK不支持的字符
            js_code = file.read().encode("gbk", "ignore").decode("gbk", "ignore")

        return js_code


    def write_to_txt(self, message: str, txt_file_path: str):
        """
        创建txt文件保存直播间信息
        :param message:
        :param txt_file_path:
        """
        try:
            with open(txt_file_path, 'a', encoding='utf-8-sig') as f:
                f.write(message + '\n')
        except Exception as e:
            ...


    def open_save_folder(self, file_class):
        """打开保存文件夹"""
        # 需要读取的列表
        need_read_list = [('下载路径', 'download_path')]
        # 读取下载路径
        download_path_list = self.read_config_file(self.app_settings_config, self.app_settings_path, need_read_list)

        if download_path_list:
            # 如果存在就打开保存路径
            os.startfile(download_path_list[0])


    def delete_save_folder(self, app_root):
        """删掉保存文件夹"""
        # 误触提示
        result = PopupWindow.popup_askokcancel('操作提示', '该操作为永久性删除, 是否继续', app_root)
        # 如果点击确定
        if result:
            # 需要读取的列表
            need_read_list = [('抖音保存路径', 'dy_save_path'), ('小红书保存路径', 'xhs_save_path'), ('哔哩哔哩保存路径', 'bilibili_save_path'), ('新片场保存路径', 'xinpianchang_save_path')]
            # 读取所有
            all_save_path_list = self.read_config_file(self.app_settings_config, self.app_settings_path, need_read_list)
            # 遍历删除所有
            for path in all_save_path_list:
                if os.path.exists(path):
                    # 如果路径存在才删除避免报错
                    shutil.rmtree(path)
            # 删除成功后提示
            PopupWindow.popup_showinfo('操作提示', '删除成功', app_root)


    def read_element_selector(self) -> dict:
        """
        : return 返回内部存储的字典元素
        """
        # 选择器json: 每个任务对象新建时读一遍, 改完文件下个任务就生效
        with open(self.element_selector_path, encoding='utf-8-sig') as f:
            elements = json.load(f)

        return elements
