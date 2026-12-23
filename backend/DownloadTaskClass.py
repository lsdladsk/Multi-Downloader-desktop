# 执行任务
import re
from .CatchExceptionClass import ResponseFailed, DataPacketRetrieveFailed, WorksIsEmpty, AccountNotLogged, InvalidIndexError, MissingDependency, KeyNotFoundError, BrowserPortConflict, BrowserPathWrong, UserFolderNotExist
from .BrowserSettingsClass import BrowserSettings
import random
import time
import os
import subprocess
import sys
from datetime import datetime
import emoji
import json
from .PopupWindowClass import PopupWindow
import ast
import requests
# 导入并发模块/线程池
from concurrent.futures import ThreadPoolExecutor
from jsonpath import jsonpath
import execjs
from websocket import WebSocketApp
import ssl
import gzip
from .protobuf.douyin_pb2 import PushFrame, Message, Response, ChatMessage, GiftMessage, LikeMessage, MemberMessage, SocialMessage, RoomUserSeqMessage, FansclubMessage, EmojiChatMessage, RoomMessage, RoomStatsMessage, RoomRankMessage, ControlMessage
from bs4 import BeautifulSoup



# 规则字典
rule_dict = {
    '抖音分享链接': re.compile(r'https://v.douyin.com/[^\s]+'),
    '抖音主页链接': re.compile(r'https://www\.douyin\.com/user/MS4wLjABAAAA[^?\s]+'),
    '抖音直播间链接': re.compile(r'https://live\.douyin\.com/[0-9]+|https://www.douyin.com/follow/live/[0-9]+'),
    '小红书分享链接': re.compile(r'https?://(?:www\.xiaohongshu\.com/discovery/item/|xhslink\.(?:cn|com)/o/)\S*'),
    '小红书主页链接': re.compile(r'^https://www\.xiaohongshu\.com/user/profile/[a-zA-Z0-9]+(?:\?[a-zA-Z0-9_./?=&%-]*)?$'),
    '哔哩哔哩分享链接': re.compile(r'https://www\.bilibili\.com/video/BV[0-9A-Za-z]+/'),
    '哔哩哔哩动态链接': re.compile(r'https://www\.bilibili\.com/opus/[0-9]+'),
    '哔哩哔哩主页链接': re.compile(r'https://space\.bilibili\.com/[0-9]+/upload/video'),
    '哔哩哔哩番剧链接': re.compile(r'https://www\.bilibili\.com/bangumi/play/[0-9a-z]+/'),
    '新片场分享链接': re.compile(r'https://www\.xinpianchang\.com/a\d+'),
    '快手分享链接': re.compile(r'https://www\.kuaishou\.com/f/[\w-]+'),
    '爱给网分享链接': re.compile(r'https://www.aigei.com/item/[\w]+.html'),
}



class DownloadCancelled(Exception):
    """用户在界面上点了「终止下载」。"""


class DownloadTask:
    MATCHING_RULES_DICT = {
        '01': {
            'DY': rule_dict['抖音分享链接'],
            'XHS': rule_dict['小红书分享链接'],
            'BILIBILI': rule_dict['哔哩哔哩分享链接'],
            'XINPIANCHANG': rule_dict['新片场分享链接'],
            'KS': rule_dict['快手分享链接']
        },
        '02': {
            'DY': rule_dict['抖音分享链接'],
            'XHS': rule_dict['小红书分享链接'],
            'BILIBILI': rule_dict['哔哩哔哩动态链接']
        },
        '03': {
            'DY': rule_dict['抖音主页链接'],
            'XHS': rule_dict['小红书主页链接'],
            'BILIBILI': rule_dict['哔哩哔哩主页链接']
        },
        '04': {
            'DY': rule_dict['抖音分享链接'],
            'XHS': rule_dict['小红书分享链接'],
            'BILIBILI': rule_dict['哔哩哔哩分享链接']
        },
        '05': {
            'DY': rule_dict['抖音分享链接'],
            'XHS': rule_dict['小红书分享链接'],
            'BILIBILI': rule_dict['哔哩哔哩动态链接']
        },
        '06': {
            'DY': rule_dict['抖音分享链接'],
        },
        '07': {
            'DY': rule_dict['抖音直播间链接'],
        },
        '08': {
            'BILIBILI': rule_dict['哔哩哔哩主页链接']
        },
        '09': {
            'BILIBILI': rule_dict['哔哩哔哩番剧链接']
        },
        '10': {
            'BILIBILI': rule_dict['哔哩哔哩分享链接']
        },
        '11': {
            'BILIBILI': rule_dict['哔哩哔哩分享链接']
        },
        '12': {
            'AGW': rule_dict['爱给网分享链接']
        }
    }

    def __init__(self, app_class):
        # 重新赋值
        self.app_class = app_class
        self.file_class = app_class.file_class
        self.app_root = app_class.app_root
        # 进度条
        self.update_progress_bar = self.app_class.app_class.update_progress_bar
        # 采集数量
        self.download_number = app_class.app_class.download_number
        # 储存下载任务字典
        self.download_tasks_dict = {
            '01': self._download_single_video,
            '02': self._download_images,
            '03': self._collection_personal_information,
            '04': self._video_comment_crawler,
            '05': self._images_comment_crawler,
            '06': self._video_barrage_collection,
            '07': self._live_broadcast_barrage_collection,
            '08': self._batch_video_download,
            '09': self._download_drama_videos,
            '10': self._download_anthology_videos,
            '11': self._download_collection_videos,
            '12': self._download_single_audio,
        }
        self.all_settings_option_dict = self.app_class.app_class.all_settings_option_dict
        # 获取元素选择器里的字典元素
        self.element_selector = self.file_class.read_element_selector()


    @staticmethod
    def handle_same_file_name(file_path: str, title_name: str, file_extension: str) -> str:
        """
        处理相同的文件名称
        :param file_path:   文件路径
        :param title_name:  标题名称
        :param file_extension:   文件扩展名
        :return 返回处理后的文件路径
        """
        # 先解析提取当前文件夹路径
        dir_name = os.path.dirname(file_path)
        count = 1
        # 处理相似文件命名
        while os.path.exists(file_path):
            # 新标题名称
            file_path = os.path.join(dir_name, f'{title_name}_{count}{file_extension}')
            count += 1

        return file_path


    def save_video(self, video_file_path: str, response) -> bool:
        """
        实时显示进度条下载进度
        :return 返回执行结果
        """
        # 当前大小, 上次显示进度, 是否下载完成 初始化变量
        current_size, last_shown, download_finished = 0, 0, False
        # 获取文件大小
        total_size = int(response.headers.get('content-length', 0))
        checker = getattr(self.app_class, 'check_cancelled', None)
        # 用with open自动管理文件 ==========
        try:
            with open(video_file_path, 'wb') as f:
                # 分块下载，直接用f.write
                chunk = response.iter_content(chunk_size=1024 * 100, decode_unicode=False)
                while not download_finished:
                    # 用户点了「终止下载」：中断本次下载并丢掉半截文件
                    if checker:
                        checker()
                    # 当旗帜不等于True时执行下面的操作
                    try:
                        data = next(chunk)
                    except StopIteration:
                        break
                    if not data:
                        break
                    # 分区将数据写入到文件
                    f.write(data)
                    # 累加已下载大小
                    current_size += len(data)

                    # 校验是否拿到文件总大小
                    if total_size > 0:
                        # 进度条进度
                        progress = int((current_size / total_size) * 100)

                        if progress > last_shown:
                            # 实时更新进度条
                            self.app_root.after(0, lambda p=progress: self.update_progress_bar(update_value=p, display_text=f'正在下载视频 {p}%', mode='determinate'))
                            time.sleep(0.01)
                            last_shown = progress
                    # 校验是否下载完所有数据
                    if current_size >= total_size:
                        # 下载完成
                        download_finished = True
                        break
        except DownloadCancelled:
            try:
                if os.path.exists(video_file_path):
                    os.remove(video_file_path)
            except OSError:
                pass
            raise

        return download_finished


    @staticmethod
    def get_response(url: str, visit_url: str, cookies_section: str, cookies_key: str, file_class, params=None):
        """
        获取response
        url: 视频链接
        visit_url: 访问网页的链接
        cookies_key: 读取的cookies的键
        file_class: File类
        """
        # 读取cookies列表
        need_read_list = [(cookies_section, cookies_key), ('User', 'user-agent')]
        # 读取cookies和user_agent
        read_cookies, user_agent = file_class.read_config_file(file_class.cookies_config, file_class.cookies_file_path, need_read_list)

        headers = {
            'user-agent': user_agent,
            'referer': visit_url
        }
        # 转成python列表
        cookies_list = ast.literal_eval(read_cookies)
        # 将 cookies_list 转换为 requests 可用的 cookies 字典
        cookies_dict = {cookie['name']: cookie['value'] for cookie in cookies_list}
        if params is None:
            response = requests.get(url=url, headers=headers, cookies=cookies_dict)
        else:
            response = requests.get(url=url, headers=headers, cookies=cookies_dict, params=params)

        return response


    @staticmethod
    def generate_file_name(author: str, title: str, save_folder_path: str) -> tuple:
        """
        生成文件名称: 视频/音频/csv
        author_folder_name: 作者文件夹名称
        title_folder_name: 标题文件夹名称
        save_folder_path: 保存文件夹路径
        :return: 作者名称, 标题名称, 作者文件夹路径, 标题文件夹路径, 所有特殊字符
        """

        def remove_special_characters(original_text) -> tuple:
            """
            移除/清除特殊符号
            :param original_text: 原始文本
            :return: 处理完成的字符(长度控制在40), 被移除的字符串
            """
            # 定义特殊字符变量，无法被windows识别重命名的
            special_characters = r'[\\/:*"<>?|\n\t]'
            # 1. 仅清除表情
            only_clean_emoji = emoji.replace_emoji(original_text, replace='')
            # 2. 如果清除表情之后里面还有特殊字符，就找出来
            special_character_list = re.findall(special_characters, only_clean_emoji)
            # 3. 替换无法识别的特殊符号
            clean_special_character = re.sub(special_characters, '_', only_clean_emoji).strip()
            # 先获取需要被移除的表情
            removed_emojis = [item['emoji'] for item in emoji.emoji_list(original_text)]
            # 所有被移除的字符(包括表情符号和特殊符号)
            removed_char = ''.join(set(removed_emojis + special_character_list))
            return clean_special_character[:50], removed_char

        # 移除作者名称里的特殊字符, 返回处理后的作者名称和被移除的作者字符串
        author_name, author_removed_char = remove_special_characters(author)
        # 移除标题名称里的特殊字符, 返回处理后的标题名称和被移除的标题字符串
        title_name, title_removed_char = remove_special_characters(title)
        # 所有被移除的表情符号(作者+标题)
        all_removed_char = author_removed_char + title_removed_char

        # 以作者名称创建文件夹
        author_folder_path = os.path.join(save_folder_path, author_name)
        match_result = re.match(r'^\d+_(.*)', title_name)
        if match_result:
            title_folder_path = os.path.join(author_folder_path, match_result.group(1))
        else:
            title_folder_path = os.path.join(author_folder_path, title_name)

        return author_name, title_name, author_folder_path, title_folder_path, all_removed_char if all_removed_char else '无特殊符号与表情'


    def _download_single_video(self, share_url):
        ...


    def _download_images(self, share_url):
        ...


    def _collection_personal_information(self, share_url):
        ...


    def _video_comment_crawler(self, share_url):
        ...


    def _images_comment_crawler(self, share_url):
        ...


    def _video_barrage_collection(self, share_url):
        ...


    def _live_broadcast_barrage_collection(self, share_url):
        ...


    def _batch_video_download(self, homepage_link):
        ...


    def _download_drama_videos(self, share_url):
        ...


    def _download_anthology_videos(self, share_url):
        ...


    def _download_collection_videos(self, share_url):
        ...

    def _download_single_audio(self, share_url):
        ...


class DouYinDownload(DownloadTask):
    def __init__(self, app_class):
        super().__init__(app_class)
        self.visit_url = 'https://www.douyin.com/?recommend=1'
        # 弹幕输出窗口函数
        self.display_barrage_window = self.app_class.app_class.display_barrage_window


    def _download_single_video(self, share_link):
        """
        01.下载抖音单个视频
        share_link: 用户输入的视频链接
        """
        author, title, save_type, save_state, save_folder, all_removed_char, error_message = '', '', '采集视频', '保存失败', '', '', ''
        try:
            # 需监听的api
            listening = 'aweme/v1/web/aweme/detail/'
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='1. 正在配置浏览器'))
            # 添加浏览器配置, 返回配置变量
            co, current_settings_dict = BrowserSettings.add_browser_configuration(self.file_class, self.all_settings_option_dict)
            # 需要读取的列表
            need_read_list = [('抖音保存路径', 'dy_save_path')]
            # 获取保存路径
            douyin_save_path = self.file_class.read_config_file(self.file_class.app_settings_config, self.file_class.app_settings_path, need_read_list)[0]
            # 调用自动化浏览器
            driver = BrowserSettings.launch_browser(co, listening, share_link)
            # 等待数据包加载
            resp = driver.listen.wait(timeout=5)
            if not resp:
                raise DataPacketRetrieveFailed('数据包加载失败')
            # 获取json数据
            json_data = resp.response.body
            # 随机休眠
            time.sleep(random.uniform(0.5, 2.2))
            # 更新进度条
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='2. 正在提取视频信息'))
            # 提取作者名称, 视频标题, 视频url（分辨率/时长/大小/封面由下载后的 ffmpeg 统一算）
            author, title, video_url = DouYinDownload.extract_video_url(json_data)
            # 提取成功后,判断是否关闭浏览器
            if current_settings_dict['close_browser_option'].get():
                driver.quit()
            # 是否启动转码：由「设置 - 下载」里的开关同步到适配层，默认关
            enable_transcode = True
            try:
                transcode_var = self.app_class.all_settings_option_dict.get('enable_transcode_option')
                if transcode_var is not None:
                    enable_transcode = bool(transcode_var.get())
            except Exception:
                pass
            # 生成文件名称: 保存文件夹, 视频文件保存路径, 所有特殊字符, 视频转码路径
            save_folder, video_file_path, all_removed_char, video_transcoding_path = DouYinDownload.generate_file_name(author, title, os.path.join(douyin_save_path, '01_抖音视频下载器'), '.mp4', enable_transcode=enable_transcode)
            # 更新进度条
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='3. 正在获取response'))
            # 获取response
            response = DownloadTask.get_response(video_url, self.visit_url, '抖音cookies', 'dy_cookies', self.file_class)
            # 保存视频, 传入字典解包 返回下载结果
            download_result = self.save_video(video_file_path, response)
            if download_result:
                if enable_transcode and video_transcoding_path:
                    # 更新进度条
                    self.app_root.after(300, lambda: self.update_progress_bar(display_text='4. 正在视频转码'))
                    # 视频转码
                    self.video_transcode(video_file_path, video_transcoding_path)
                # 下载成功后, 是否打开文件夹
                if current_settings_dict['open_folder_option'].get():
                    # 打开保存路径_作者文件夹
                    os.startfile(save_folder)
                # 重新赋值保存状态, 保存路径
                save_state = '保存成功'
        except (InvalidIndexError, KeyNotFoundError, DataPacketRetrieveFailed, BrowserPathWrong, UserFolderNotExist, Exception) as e:
            error_message = str(e)
        finally:
            # 将执行结果通知主线程
            self.app_class.handle_thread_result(error=error_message, save_state=save_state)

        return author, title, share_link, save_type, save_state, save_folder, all_removed_char, error_message


    def _download_images(self, share_link):
        """
        02.下载抖音图片
        share_link: 用户输入的图文链接
        """
        author, title, save_type, save_state, save_folder, all_removed_char, error_message = '', '', '采集图片', '保存失败', '', '', ''
        image_list, count = [], 1
        self.collection_successful = 0
        try:
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='1. 正在配置浏览器'))
            # 添加浏览器配置, 返回配置变量
            co, current_settings_dict = BrowserSettings.add_browser_configuration(self.file_class, self.all_settings_option_dict)
            # 需要读取的列表
            need_read_list = [('抖音保存路径', 'dy_save_path')]
            # 获取保存路径
            douyin_save_path = self.file_class.read_config_file(self.file_class.app_settings_config, self.file_class.app_settings_path, need_read_list)[0]
            # 调用自动化浏览器
            driver = BrowserSettings.launch_browser(co, '', share_link)
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='2. 正在获取作者信息'))
            # 提取作者名称和标题
            author, title = self.get_title_and_author(2, driver)
            # 获取图片链接
            pics = driver.eles('xpath: //div[@class="gs_wZ1QO O9EAnrPF"]/img')
            for pic in pics:
                time.sleep(random.uniform(1.2, 2))
                # 更新进度条文本内容
                self.app_root.after(0, lambda: self.update_progress_bar(display_text=f'正在提取图片链接{count}'))
                # 提取视频链接
                pic_url = pic.attr('src')
                # 将视频url追加到图片列表
                image_list.append(pic_url)
                count += 1
            # 提取成功后,判断是否关闭浏览器
            if current_settings_dict['close_browser_option'].get():
                driver.quit()
            # 批量下载图片
            save_folder = self._batch_save_images(image_list, author, title, douyin_save_path)
            # 是否打开文件夹
            if current_settings_dict['open_folder_option'].get():
                # 打开保存路径_标题文件夹
                os.startfile(save_folder)
            # 重新赋值保存状态, 保存路径
            save_state = '保存成功'
        except (InvalidIndexError, KeyNotFoundError, BrowserPathWrong, UserFolderNotExist, Exception) as e:
            error_message = str(e)
        finally:
            # 采集失败 = 总数 - 成功 的数量
            collection_failed = len(image_list) - self.collection_successful
            # 将执行结果通知主线程
            self.app_class.handle_thread_result(error=error_message, message=f'共采集成功【{self.collection_successful}】个,采集失败【{collection_failed}】个', save_state=save_state)

        return author, title, share_link, save_type, save_state, save_folder, all_removed_char, error_message


    def _collection_personal_information(self, homepage_link: str):
        """
        03.根据个人主页链接采集主页信息
        homepage_link: 用户主页链接
        """
        author, title, save_type, save_state, save_folder, all_removed_char, error_message = '', '', '采集主页信息', '保存失败', '', '', ''
        # 设置表头
        fieldnames = ['名称', '区域', '头像', 'UID(唯一身份标识)', '视频类型', '封面', '视频id', '创建时间', '标题', '分享链接', '点赞数', '评论数', '分享数', '收藏数', '视频链接', '音频链接', '视频时长', '分辨率', '话题', '标签']
        page, all_video_data_list, current_video_data_list = 1, [], []
        try:
            listening = '/aweme/v1/web/aweme/post/'
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='1. 正在配置浏览器'))
            # 添加浏览器配置, 返回配置变量
            co, current_settings_dict = BrowserSettings.add_browser_configuration(self.file_class, self.all_settings_option_dict)
            # 需要读取的列表
            need_read_list = [('抖音保存路径', 'dy_save_path')]
            # 获取保存路径
            douyin_save_path = self.file_class.read_config_file(self.file_class.app_settings_config, self.file_class.app_settings_path, need_read_list)[0]
            # 调用自动化浏览器
            driver = BrowserSettings.launch_browser(co, listening, homepage_link)
            # 延迟后关闭登录窗口
            time.sleep(random.uniform(1.5, 2))
            # 先检查账号内容是否可获取
            BrowserSettings.whether_exist_works(driver, self.element_selector['个人主页']['whether_exist_works'])
            # 再检查账号是否已登录
            BrowserSettings.check_account_whether_login(driver, self.element_selector['check_whether_login'])
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='2. 正在执行自动下滑'))
            # 自动下滑
            BrowserSettings.scrolling_page(
                driver,
                self.element_selector['个人主页']['stop_element'],
                self.element_selector['个人主页']['pop_word']
            )
            while True:
                # 更新进度条文本内容
                self.app_root.after(0, lambda: self.update_progress_bar(display_text=f'当前正在爬取第{page}页'))
                # 随机休眠
                time.sleep(random.uniform(1.0, 3.0))
                resp = driver.listen.wait()
                json_data = resp.response.body
                # 调用提取数据的功能
                has_more, author = self.extract_per_page_data(json_data, current_video_data_list)
                # 将当前页追加到所有页数据列表
                all_video_data_list.extend(current_video_data_list.copy())
                # 清空current_page_data_list，为下一页数据提取做准备
                current_video_data_list = []
                page += 1
                # 判断has_more是否为0
                if not has_more:
                    break
            # 提取成功后,判断是否关闭浏览器
            if current_settings_dict['close_browser_option'].get():
                driver.quit()
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='3. 正在写入csv文件'))
            # 生成文件名称: 保存文件夹, csv文件保存路径, 所有特殊字符, 视频转码路径
            save_folder, csv_file_path, all_removed_char, _ = DouYinDownload.generate_file_name(author, title, os.path.join(douyin_save_path, '03_抖音主页信息采集'), '.csv')
            # 写入csv数据
            self.file_class.write_csv_file(csv_file_path, fieldnames, all_video_data_list)
            # 下载成功后, 是否打开文件夹
            if current_settings_dict['open_folder_option'].get():
                # 打开保存路径_作者文件夹
                os.startfile(save_folder)
            # 重新赋值保存状态, 保存路径
            save_state = '保存成功'
        except (WorksIsEmpty, AccountNotLogged, BrowserPathWrong, UserFolderNotExist, Exception) as e:
            # 将异常转化为字符串
            error_message = str(e)
        finally:
            # 将执行结果通知主线程
            self.app_class.handle_thread_result(error=error_message, save_state=save_state)

        return author, title, homepage_link, save_type, save_state, save_folder, all_removed_char, error_message


    def _video_comment_crawler(self, share_link: str):
        """04. 视频评论爬取"""
        author, title, save_type, save_state, save_folder, all_removed_char, error_message = '', '', '采集视频评论区', '保存失败', '', '', ''
        # 设置表头
        fieldnames = ['视频id', '总评论量', '区域', '头像', '抖音号(用户自定义)', 'UID(唯一身份标识)', '昵称', 'ip属地', '评论来源', '评论类型', '评论时间', '点赞量', '回复量', '作者是否喜欢', '是否热门评论', '评论内容', '评论图片']
        page, all_comment_list, current_comment_list = 1, [], []
        try:
            # 监听视频评论区
            listening_comments = 'aweme/v1/web/comment/list/'
            # 监听作者和标题
            listening_get_title_and_author = 'aweme/v1/web/aweme/detail/'
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='1. 正在配置浏览器'))
            # 添加浏览器配置, 返回配置变量
            co, current_settings_dict = BrowserSettings.add_browser_configuration(self.file_class, self.all_settings_option_dict)
            # 需要读取的列表
            need_read_list = [('抖音保存路径', 'dy_save_path')]
            # 获取保存路径
            douyin_save_path = self.file_class.read_config_file(self.file_class.app_settings_config, self.file_class.app_settings_path, need_read_list)[0]
            # 调用自动化浏览器
            driver = BrowserSettings.launch_browser(co, listening_get_title_and_author, share_link)
            # 先检查视频下是否存在评论内容
            BrowserSettings.whether_exist_works(driver, self.element_selector['视频评论']['whether_exist_works'])
            # 检查账号是否登录
            BrowserSettings.check_account_whether_login(driver, self.element_selector['check_whether_login'])
            # 提取作者名称和标题
            author, title = self.get_title_and_author(1, driver)
            time.sleep(random.randint(1, 2))
            # 停止过往监听
            driver.listen.stop()
            # 重新监听
            driver.listen.start(listening_comments)
            # 刷新页面
            driver.refresh()
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='2. 正在执行自动下滑'))
            # 再自动下滑
            BrowserSettings.scrolling_page(
                driver,
                self.element_selector['视频评论']['stop_element'],
                self.element_selector['视频评论']['pop_word'],
                self.element_selector['视频评论']['auto_scroll']
            )
            while True:
                # 更新进度条文本内容
                self.app_root.after(0, lambda: self.update_progress_bar(display_text=f'当前正在爬取第{page}页'))
                # 随机休眠
                time.sleep(random.uniform(1.0, 3.0))
                resp = driver.listen.wait()
                json_data = resp.response.body
                # 提取视频评论数据
                has_more = self.extract_comment_data(json_data, current_comment_list)
                all_comment_list.extend(current_comment_list.copy())
                # 清空per_page_dict，为下一页数据提取做准备
                current_comment_list = []
                page += 1
                # 判断has_more是否为0
                if not has_more:
                    break
            # 提取成功后,判断是否关闭浏览器
            if current_settings_dict['close_browser_option'].get():
                driver.quit()
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='3. 正在写入csv文件'))
            # 生成文件名称: 保存文件夹, csv文件保存路径, 所有特殊字符, 视频转码路径
            save_folder, csv_file_path, all_removed_char, _ = DouYinDownload.generate_file_name(author, title, os.path.join(douyin_save_path, '04_抖音视频评论区采集'), '.csv', True)
            # 写入csv数据
            self.file_class.write_csv_file(csv_file_path, fieldnames, all_comment_list)
            # 下载成功后, 是否打开文件夹
            if current_settings_dict['open_folder_option'].get():
                # 打开保存路径_作者文件夹
                os.startfile(save_folder)
            # 重新赋值保存状态, 保存路径
            save_state = '保存成功'
        except (InvalidIndexError, KeyNotFoundError, WorksIsEmpty, AccountNotLogged, BrowserPathWrong, UserFolderNotExist, Exception) as e:
            error_message = str(e)
        finally:
            # 将执行结果通知主线程
            self.app_class.handle_thread_result(error=error_message, save_state=save_state)

        return author, title, share_link, save_type, save_state, save_folder, all_removed_char, error_message


    def _images_comment_crawler(self, share_link: str):
        """05. 图集评论区采集"""
        author, title, save_type, save_state, save_folder, all_removed_char, error_message = '', '', '采集图片评论区', '保存失败', '', '', ''
        # 设置表头
        fieldnames = ['视频id', '总评论量', '区域', '头像', '抖音号(用户自定义)', 'UID(唯一身份标识)', '昵称', 'ip属地', '评论来源', '评论类型', '评论时间', '点赞量', '回复量', '作者是否喜欢', '是否热门评论', '评论内容', '评论图片']
        page, all_comment_list, current_comment_list = 1, [], []
        try:
            # 监听视频评论区
            listening_comments = 'aweme/v1/web/comment/list/'
            # 监听作者和标题
            listening_get_title_and_author = 'aweme/v1/web/aweme/detail/'
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='1. 正在配置浏览器'))
            # 添加浏览器配置, 返回配置变量
            co, current_settings_dict = BrowserSettings.add_browser_configuration(self.file_class, self.all_settings_option_dict)
            # 需要读取的列表
            need_read_list = [('抖音保存路径', 'dy_save_path')]
            # 获取保存路径
            douyin_save_path = self.file_class.read_config_file(self.file_class.app_settings_config, self.file_class.app_settings_path, need_read_list)[0]
            # 调用自动化浏览器
            driver = BrowserSettings.launch_browser(co, listening_get_title_and_author, share_link)
            # 先检查图文下是否存在评论内容
            BrowserSettings.whether_exist_works(driver, self.element_selector['图文评论']['comments_number'])
            # 检查账号是否登录
            # BrowserSettings.check_account_whether_login(driver, self.element_selector['check_whether_login'])
            # 提取作者名称和标题
            author, title = self.get_title_and_author(2, driver)
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='2. 正在查找元素'))
            # 停止过往监听
            driver.listen.stop()
            # 重新监听
            driver.listen.start(listening_comments)
            # 刷新页面
            driver.refresh()
            # 延迟后关闭登录窗口
            time.sleep(random.uniform(1.5, 2))
            # 若存在登录窗口则关闭
            BrowserSettings.close_login_window(driver, self.element_selector['close_window'])
            # 延迟后点击评论区(评论)
            time.sleep(random.uniform(1, 2))
            driver.ele(self.element_selector['图文评论']['comments_number'], timeout=2).click()
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='3. 正在执行自动下滑'))
            # 自动下滑
            BrowserSettings.scrolling_page(
                driver,
                self.element_selector['图文评论']['stop_element'],
                self.element_selector['图文评论']['pop_word'],
                self.element_selector['图文评论']['auto_scroll'],
            )
            while True:
                # 更新进度条文本内容
                self.app_root.after(0, lambda: self.update_progress_bar(display_text=f'当前正在爬取第{page}页'))
                # 随机休眠
                time.sleep(random.uniform(1.0, 3.0))
                resp = driver.listen.wait()
                json_data = resp.response.body
                # 提取视频评论数据
                has_more = self.extract_comment_data(json_data, current_comment_list)
                all_comment_list.extend(current_comment_list.copy())
                # 清空per_page_dict，为下一页数据提取做准备
                current_comment_list = []
                page += 1
                # 判断has_more是否为0
                if not has_more:
                    break
            # 提取成功后,判断是否关闭浏览器
            if current_settings_dict['close_browser_option'].get():
                driver.quit()
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.app_class.update_progress_bar(display_text='4. 正在写入csv文件'))
            # 生成文件名称: 保存文件夹, csv文件保存路径, 所有特殊字符, 视频转码路径
            save_folder, csv_file_path, all_removed_char, _ = DouYinDownload.generate_file_name(author, title, os.path.join(douyin_save_path, '05_抖音图文评论区采集'), '.csv', True)
            # 写入csv数据
            self.file_class.write_csv_file(csv_file_path, fieldnames, all_comment_list)
            # 下载成功后, 是否打开文件夹
            if current_settings_dict['open_folder_option'].get():
                # 打开保存路径_作者文件夹
                os.startfile(save_folder)
            # 重新赋值保存状态, 保存路径
            save_state = '保存成功'
        except (InvalidIndexError, KeyNotFoundError, WorksIsEmpty, AccountNotLogged, BrowserPathWrong, UserFolderNotExist, Exception) as e:
            error_message = str(e)
        finally:
            # 将执行结果通知主线程
            self.app_class.handle_thread_result(error=error_message, save_state=save_state)

        return author, title, share_link, save_type, save_state, save_folder, all_removed_char, error_message


    def _video_barrage_collection(self, share_link: str):
        """06.视频弹幕采集"""
        author, title, save_type, save_state, save_folder, all_removed_char, error_message = '', '', '采集视频弹幕', '保存失败', '', '', ''
        # 设置表头
        fieldnames = ['弹幕id', 'UID', '弹幕出现时间', '是否存在表情', '弹幕内容']
        page, all_danmaku_list, current_danmaku_list = 1, [], []
        try:
            # 监听视频评论区
            listening_comments = 'danmaku/list'
            # 监听作者和标题
            listening_get_title_and_author = 'aweme/v1/web/aweme/detail/'
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='1. 正在配置浏览器'))
            # 添加浏览器配置, 返回配置变量
            co, current_settings_dict = BrowserSettings.add_browser_configuration(self.file_class, self.all_settings_option_dict)
            # 需要读取的列表
            need_read_list = [('抖音保存路径', 'dy_save_path')]
            # 获取保存路径
            douyin_save_path = self.file_class.read_config_file(self.file_class.app_settings_config, self.file_class.app_settings_path, need_read_list)[0]
            # 调用自动化浏览器
            driver = BrowserSettings.launch_browser(co, listening_get_title_and_author, share_link)
            # 提取作者名称和标题
            author, title = self.get_title_and_author(2, driver)
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='2. 正在查找元素'))
            # 停止过往监听
            driver.listen.stop()
            # 重新监听
            driver.listen.start(listening_comments)
            # 刷新页面
            driver.refresh()
            # 延迟后关闭登录窗口
            time.sleep(random.uniform(1.5, 2))
            # 查找元素
            BrowserSettings.find_element(
                driver,
                self.element_selector['close_window'],
                self.element_selector['视频弹幕']['find_barrage_icon'],
                self.element_selector['视频弹幕']['click_barrage_list']
            )
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='3. 正在执行自动下滑'))
            # 自动下滑
            BrowserSettings.scrolling_page(
                driver,
                self.element_selector['视频弹幕']['stop_element'],
                self.element_selector['视频弹幕']['pop_word'],
                self.element_selector['视频弹幕']['auto_scroll'],
            )
            while True:
                time.sleep(random.randint(1, 3))
                # 更新进度条文本内容
                self.app_root.after(0, lambda: self.update_progress_bar(display_text=f'当前正在爬取第{page}页'))
                # 等待数据包加载
                resp = driver.listen.wait()
                # 获取返回的数据
                json_data = resp.response.body
                # 调用提取弹幕函数
                has_more = self.extract_video_barrage(json_data, current_danmaku_list)
                all_danmaku_list.extend(current_danmaku_list.copy())
                # 清空current_danmaku_list，为下一页数据提取做准备
                current_danmaku_list = []
                # 翻页数 + 1
                page += 1
                if not has_more:
                    break
            # 提取成功后,判断是否关闭浏览器
            if current_settings_dict['close_browser_option'].get():
                driver.quit()
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='4. 正在写入csv文件'))
            # 生成文件名称: 保存文件夹, csv文件保存路径, 所有特殊字符, 视频转码路径
            save_folder, csv_file_path, all_removed_char, _ = self.generate_file_name(author, title, os.path.join(douyin_save_path, '06_抖音视频弹幕采集'), '.csv', True)
            # 写入csv数据
            self.file_class.write_csv_file(csv_file_path, fieldnames, all_danmaku_list)
            # 下载成功后, 是否打开文件夹
            if current_settings_dict['open_folder_option'].get():
                # 打开保存路径_作者文件夹
                os.startfile(save_folder)
            # 重新赋值保存状态, 保存路径
            save_state = '保存成功'
        except (InvalidIndexError, KeyNotFoundError, WorksIsEmpty, AccountNotLogged, BrowserPathWrong, UserFolderNotExist, Exception) as e:
            error_message = str(e)
        finally:
            # 将执行结果通知主线程
            self.app_class.handle_thread_result(error=error_message, save_state=save_state)

        return author, title, share_link, save_type, save_state, save_folder, all_removed_char, error_message


    def _live_broadcast_barrage_collection(self, share_link: str):
        """
        07.根据roomid爬取直播间弹幕
        :return:
        """
        author, title, save_type, save_state, save_folder, all_removed_char, error_message = '', '', '采集直播间弹幕', '保存失败', '', '', ''
        try:
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='1. 正在获取roomid'))
            # 调用获取roomid函数
            author, room_id, ttwid = self.get_roomid(share_link)
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='正在安装必要依赖'))
            # 检测依赖是否安装
            self.check_is_dependency_installed()
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='2. 正在解析signature'))
            # 获取node_modules路径
            node_modules_path = os.path.dirname(self.file_class.crypto_js_path)
            # 编译并调用 JavaScript 函数
            signature_code = execjs.compile(self.file_class.read_sign_js(), cwd=node_modules_path).call('get_signature', room_id)
            # 需要读取的列表
            need_read_list = [('抖音保存路径', 'dy_save_path')]
            # 获取保存路径
            douyin_save_path = self.file_class.read_config_file(self.file_class.app_settings_config, self.file_class.app_settings_path, need_read_list)[0]
            # 生成txt保存文件
            save_folder, self.txt_file_path, all_removed_char, _ = self.generate_file_name(author, title, os.path.join(douyin_save_path, '07_抖音直播间弹幕采集'), '.txt')
            # 写入保存路径
            need_write_list = [('下载路径', 'download_path', save_folder)]
            self.file_class.write_config_file(self.file_class.app_settings_config, self.file_class.app_settings_path, need_write_list)
            # 运行websocket
            self.run_websocket(room_id, ttwid, signature_code, save_folder)
            save_state = '保存成功'
        except (MissingDependency, BrowserPathWrong, UserFolderNotExist, Exception) as e:
            error_message = str(e)
        finally:
            # 将执行结果通知主线程
            self.app_class.handle_thread_result(error=error_message, save_state=save_state)
            if error_message == '请先安装必要依赖nvm(Node.js版本管理工具)':
                # 打开软件
                self.app_root.after(20, lambda: os.startfile(self.file_class.nvm_tool_path))

        return author, title, share_link, save_type, save_state, save_folder, all_removed_char, error_message


    def run_websocket(self, room_id: str, ttwid: str, signature_code: str, save_folder: str):
        """
        运行websocket
        :param room_id:
        :param room_id:
        :param save_folder: 弹幕保存文件夹
        """
        wss_url = f'wss://webcast5-ws-web-hl.douyin.com/webcast/im/push/v2/?app_name=douyin_web&version_code=180800&webcast_sdk_version=1.0.14-beta.0&update_version_code=1.0.14-beta.0&compress=gzip&device_platform=web&cookie_enabled=true&screen_width=1707&screen_height=1067&browser_language=zh-CN&browser_platform=Win32&browser_name=Mozilla&browser_version=5.0%20(Windows%20NT%2010.0;%20Win64;%20x64)%20AppleWebKit/537.36%20(KHTML,%20like%20Gecko)%20Chrome/134.0.0.0%20Safari/537.36%20Edg/134.0.0.0&browser_online=true&tz_name=Asia/Shanghai&cursor=t-1741508549295_r-1_d-1_u-1_fh-7479721153919177754&internal_ext=internal_src:dim|wss_push_room_id:7479565272853367589|wss_push_did:7446641092219438644|first_req_ms:1741508549145|fetch_time:1741508549295|seq:1|wss_info:0-1741508549295-0-0|wrds_v:7479722259364449834&host=https://live.douyin.com&aid=6383&live_id=1&did_rule=3&endpoint=live_pc&support_wrds=1&user_unique_id=7446641092219438644&im_path=/webcast/im/fetch/&identity=audience&need_persist_msg_count=15&insert_task_id=&live_reason=&room_id={room_id}&heartbeatDuration=0&signature={signature_code}'
        # 读取cookies配置, 获取user_agent
        need_read_list = [('User', 'user-agent')]
        # 读取cookies和user_agent
        user_agent = self.file_class.read_config_file(self.file_class.cookies_config, self.file_class.cookies_file_path, need_read_list)
        ws = WebSocketApp(
            url=wss_url,
            header={
                'user-agent': user_agent[0],
            },
            cookie=f'ttwid={ttwid}',
            on_open=self.on_open,
            on_message=self.on_message,
            on_error=self.on_error,
            on_close=lambda ws, code, msg: self.on_close(ws, code, msg, save_folder),
        )
        self.websocket = ws
        # 把连接交给适配层保管，界面上点「断开」时才有东西可关
        self.app_class.app_class.set_barrage_socket(ws)

        # 弹幕不用再开独立窗口：display_barrage_window 会攒批推给前端面板

        # 注意：run_forever()是阻塞函数，会卡在这一行，直到调用close()
        self.websocket.run_forever(
            sslopt={'cert_reqs': ssl.CERT_NONE},
            ping_interval=10,
            ping_timeout=5
        )


    def on_message(self, ws, message):
        # 回调函数，直接接收到抖音的弹幕信息
        # (1)PushFrame反序列化
        frame = PushFrame()
        frame.ParseFromString(message)
        # (2)Response解压缩与反序列化
        origin_bytes = gzip.decompress(frame.payload)
        res = Response()
        res.ParseFromString(origin_bytes)

        if res.needAck:
            s = PushFrame()
            s.payloadType = 'ack'
            s.logId = frame.logId
            ws.send(s.SerializeToString())

        for msg in res.messagesList:
            method = msg.method
            try:
                {
                    'WebcastChatMessage': self.parse_chat_msg,  # 聊天消息
                    'WebcastGiftMessage': self.parse_gift_msg,  # 礼物消息
                    'WebcastLikeMessage': self.parse_like_msg,  # 点赞消息
                    'WebcastMemberMessage': self.parse_member_msg,  # 进入直播间消息
                    'WebcastSocialMessage': self.parse_social_msg,  # 关注消息
                    'WebcastRoomUserSeqMessage': self.parse_room_user_seq_msg,  # 直播间统计
                    'WebcastFansclubMessage': self.parse_fans_club_msg,  # 粉丝团消息
                    'WebcastControlMessage': self.parse_control_msg,  # 直播间状态消息
                    'WebcastRoomStatsMessage': self.parse_room_stats_msg,  # 直播间统计信息
                }.get(method)(msg.payload)

            except Exception:
                ...


    def parse_control_msg(self, payload, ws):
        """直播间状态消息"""
        message = ControlMessage()
        message.ParseFromString(payload)
        if message.status == 3:
            # 输出信息
            self.display_barrage_window('直播间已结束')
            ws.close()


    def parse_fans_club_msg(self, payload):
        """粉丝团消息"""
        message = FansclubMessage()
        message.ParseFromString(payload)
        content = message.content
        output_message = f'【粉丝团msg】 {content}'
        # 输出信息
        self.display_barrage_window(output_message)
        self.file_class.write_to_txt(output_message, self.txt_file_path)


    def parse_chat_msg(self, payload):
        """聊天消息"""
        message = ChatMessage()
        message.ParseFromString(payload)
        user_name = message.user.nickName
        douyin_id = message.user.shortId
        gender = ['未知性别', '男', '女'][message.user.gender]
        content = message.content
        output_message = f'【聊天msg】{user_name}({douyin_id})[{gender}]: {content}'
        self.display_barrage_window(f'【聊天msg】{user_name}: {content}')
        self.file_class.write_to_txt(output_message, self.txt_file_path)


    def parse_gift_msg(self, payload):
        """礼物消息"""
        message = GiftMessage()
        message.ParseFromString(payload)
        user_name = message.user.nickName
        douyin_id = message.user.shortId
        gift_name = message.gift.name
        gift_cnt = message.comboCount
        gender = ['未知性别', '男', '女'][message.user.gender]
        output_message = f'【礼物msg】{user_name}({douyin_id})[{gender}] 送出了 {gift_name}x{gift_cnt}'
        self.display_barrage_window(f'【礼物msg】{user_name}: {gift_cnt}')
        self.file_class.write_to_txt(output_message, self.txt_file_path)


    def parse_like_msg(self, payload):
        """点赞消息"""
        message = LikeMessage()
        message.ParseFromString(payload)
        user_name = message.user.nickName
        douyin_id = message.user.shortId
        count = message.count
        gender = ['未知性别', '男', '女'][message.user.gender]
        output_message = f'【点赞msg】{user_name}({douyin_id})[{gender}] 点了{count}个赞'
        self.display_barrage_window(f'【点赞msg】{user_name} 点了{count}个赞')
        self.file_class.write_to_txt(output_message, self.txt_file_path)


    def parse_member_msg(self, payload):
        """进入直播间消息"""
        message = MemberMessage()
        message.ParseFromString(payload)
        user_name = message.user.nickName
        douyin_id = message.user.shortId
        # user_id = message.user.id
        gender = ['未知性别', '男', '女'][message.user.gender]
        output_message = f'【进场msg】{user_name}({douyin_id})[{gender}] 进入了直播间'
        self.display_barrage_window(f'【进场msg】{user_name} 进入了直播间')
        self.file_class.write_to_txt(output_message, self.txt_file_path)


    def parse_room_stats_msg(self, payload):
        """直播间统计信息"""
        message = RoomStatsMessage()
        message.ParseFromString(payload)
        display_long = message.displayLong
        output_message = f'【直播间统计msg】{display_long}'
        self.display_barrage_window(output_message)
        self.file_class.write_to_txt(output_message, self.txt_file_path)


    def parse_room_user_seq_msg(self, payload):
        """直播间统计"""
        message = RoomUserSeqMessage()
        message.ParseFromString(payload)
        current = message.total
        total = message.totalPvForAnchor
        output_message = f'【统计msg】当前观看人数: {current}, 累计观看人数: {total}'
        self.display_barrage_window(f'【统计msg】当前观看人数: {current}')
        self.file_class.write_to_txt(output_message, self.txt_file_path)


    def parse_social_msg(self, payload):
        """关注消息"""
        message = SocialMessage()
        message.ParseFromString(payload)
        user_name = message.user.nickName
        douyin_id = message.user.shortId
        user_shortId = message.user.shortId
        gender = ['未知性别', '男', '女'][message.user.gender]
        output_message = f'【关注msg】{user_name}({douyin_id})[{gender}][{user_shortId}] 关注了主播'
        self.display_barrage_window(f'【关注msg】{user_name} 关注了主播')
        self.file_class.write_to_txt(output_message, self.txt_file_path)


    def on_open(self, ws):
        # 更新进度条文本内容
        self.app_root.after(0, lambda: self.update_progress_bar(display_text='3. 正在创建实时通信'))


    def on_error(self, ws, error):
        """WebSocket错误回调"""
        # 如果执行失败, 主线程处理错误弹窗
        self.app_root.after(10, lambda: PopupWindow.popup_showerror('连接错误', f'WebSocket错误: {error}', self.app_root))


    def on_close(self, ws, close_status_code, close_msg, save_folder):
        """WebSocket关闭回调"""
        # 是否打开文件夹
        if self.current_settings_dict['open_folder_option'].get():
            # 打开保存路径_作者文件夹
            os.startfile(save_folder)
        # 原来这里弹 Tk 提示框，web 版没有 Tk 主循环，会直接抛异常；
        # 改成走适配层的通知，前端收到 notice 事件后出轻提示
        self.app_class.app_class.popup_showinfo('断开连接', 'WebSocket连接已断开')


    def get_roomid(self, room_link: str):
        """08.获取直播间roomid"""
        response = DownloadTask.get_response(room_link, self.visit_url, '抖音cookies', 'dy_cookies', self.file_class)
        html = response.text
        room_id = re.findall(r'\\"roomId\\":\\"(\d+)\\"', html)[0]
        author = re.findall(r'\\"nickname\\":\\"(.*?)\\"', html)[-1]
        ttwid = response.cookies.get_dict()['ttwid']

        return author, room_id, ttwid


    def check_is_dependency_installed(self):
        """检查nodejs和npm依赖包是否安装"""
        try:
            # 尝试执行 nvm -v 命令，如果成功则说明 nvm -v 已安装
            subprocess.run(['nvm', '-v'], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, shell=True)
        except (subprocess.CalledProcessError, FileNotFoundError):
            raise MissingDependency('请先安装必要依赖nvm(Node.js版本管理工具)')

        try:
            # 尝试执行 nvm -v 命令，如果成功则说明 nvm -v 已安装
            subprocess.run(['node', '-v'], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, shell=True)
        except (subprocess.CalledProcessError, FileNotFoundError):
            # 安装16版本
            subprocess.run(['nvm', 'install', '16'], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, shell=True)
            # 使用16版本
            subprocess.run(['nvm', 'use', '16'], stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True, shell=True)

        # 如果不存在crypto_js_path文件夹就执行下面操作
        if not os.path.exists(self.file_class.dependency_libraries_path):
            # 如果不存在dependency_libraries 文件夹就创建
            os.makedirs(self.file_class.dependency_libraries_path, exist_ok=True)
            # 使用 subprocess 调用 npm 安装 crypto-js到指定目录
            subprocess.run(['npm', 'install', 'crypto-js', '--prefix', self.file_class.dependency_libraries_path], shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)


    def extract_video_barrage(self, json_data, current_danmaku_list: list) -> bool:
        """提取视频弹幕"""
        # 提取 has_more 字段
        has_more = json_data['has_more']
        danmaku_list = json_data['danmaku_list']

        # 遍历弹幕列表，提取每个弹幕的文本
        for danmaku in danmaku_list:
            minutes, seconds = divmod(int(danmaku['offset_time'] // 1000), 60)
            offset_time = f'{minutes:02d}:{seconds:02d}'
            # 是否存在表情
            whether_exist_expression = {
                False: '否',
                True: '是'
            }.get(danmaku['has_emoji'])
            # 转换偏移时间为 00:00 格式
            danmaku_dict = {
                '弹幕id': danmaku['danmaku_id'],
                'UID': f"'{danmaku['user_id']}",
                '弹幕出现时间': offset_time,
                '是否存在表情': whether_exist_expression,
                '弹幕内容': danmaku['text'],
            }
            current_danmaku_list.append(danmaku_dict)

        if has_more == 0:
            # 若has_more==0，则返回False
            return False
        # 返回 (成功标志, True)
        return True


    def extract_per_page_data(self, json_data, video_list: list) -> tuple:
        """
        提取每页的数据
        current_video_list 当前视频列表
        """
        author = ''
        # 解析数据,提取内容
        has_more = json_data['has_more']

        for index in json_data['aweme_list']:
            # 如果不存在作者才提取
            author = index['author']['nickname']
            # 提取视频链接
            video = index['video']['play_addr']['url_list']
            # 如果存在则提取否则返回NONE
            video_url = video[0] if video else None
            # 提取音频链接
            match_music = jsonpath(index, '$.music.play_url.url_list')
            # 如果存在则提取否则返回NONE
            audio_url = match_music[0] if match_music else None
            # 头像
            match_avatar = jsonpath(index, '$.author.avatar_thumb.url_list')
            # 如果存在则提取否则返回NONE, 匹配所有数字x数字的尺寸格式（如100x100、200x200）
            avatar_url = re.sub(r'(\d+)x(\d+)', '1080x1080', match_avatar[0][0]) if match_avatar else None
            # 视频类型
            video_type = {
                0: '短视频',
                61: '一键成片',
                68: '图集',
            }.get(index['aweme_type'], index['aweme_type'])  # 如果不在映射中则保持原值
            # 视频持续时间
            minutes, seconds = divmod(index['duration'] // 1000, 60)
            video_length = f'{minutes}: {seconds:02d}'
            # 区域
            region = index.get('region', '未知区域')
            # 封面
            match_cover = jsonpath(index, '$.video.cover.url_list')
            # 如果存在则提取否则返回NONE
            cover_url = match_cover[-1] if match_cover else None
            # 视频分辨率, 宽*高
            video_resolution = f'{index["video"]["width"]} * {index["video"]["height"]}'

            # 视频信息字典
            video_data_dict = {
                '名称': author,  # 名称
                '区域': region,
                '头像': avatar_url,  # 头像
                'UID(唯一身份标识)': index['author_user_id'],  # uid
                '视频类型': video_type,
                '封面': cover_url,  # 封面
                '视频id': index['aweme_id'],  # 视频aweme_id
                '创建时间': ' ' + str(datetime.fromtimestamp(index['create_time'])),  # 创建时间
                '标题': index['desc'],  # 标题
                '分享链接': index['share_info']['share_url'],  # 分享链接
                '点赞数': index['statistics']['digg_count'],  # 点赞
                '评论数': index['statistics']['comment_count'],  # 评论
                '分享数': index['statistics']['share_count'],  # 分享
                '收藏数': index['statistics']['collect_count'],  # 收藏
                '视频链接': video_url,  # 视频链接
                '音频链接': audio_url,  # 音频
                '视频时长': video_length,
                '分辨率': video_resolution,
                '话题': ', '.join([topic_dict['hashtag_name'] for topic_dict in index['text_extra'] if 'hashtag_name' in topic_dict]),    # 话题
                '标签': ', '.join([tag_dict['tag_name'] for tag_dict in index['video_tag'] if 'tag_name' in tag_dict]),   # 标签
            }
            # 将当前视频字典数据添加到视频列表
            video_list.append(video_data_dict)

        if has_more == 0:
            # 若has_more==0，则返回False
            return False, author
        # 返回 (成功标志, True)
        return True, author


    def extract_comment_data(self, json_data, comment_list: list) -> bool:
        """05.提取评论所在列表"""
        # 解析数据,提取内容
        has_more = json_data.get('has_more', 0)

        for index in json_data['comments']:
            # 初始化空列表，用于存储所有图片和贴纸URL
            image_urls = []
            # 图片列表
            image_list = index.get('image_list', [])
            if image_list:
                # 使用普通循环替代列表推导式
                for origin_url in image_list:
                    url_list = jsonpath(origin_url, '$.origin_url.url_list')[0]
                    image_urls.append(url_list[0])  # 逐个添加URL到列表
            # 贴纸
            sticker_list = jsonpath(index, '$.sticker.static_url.url_list')
            if sticker_list:
                image_urls.append(sticker_list[0][0])
            # 评论类型(安全获取 content_type)
            content_type = {
                1: '文字评论',
                2: '图片评论',
                3: '图文评论',
            }.get(index['content_type'], index['content_type'])  # 如果不在映射中则保持原值
            # 评论来源
            comment_source = {
                'homepage_hot': '首页热门',
                'others_homepage': '他人主页',
                'homepage_fresh': '首页最新',
                'homepage_familiar': '首页熟悉',
                'homepage_follow': '首页关注',
                'general_search': '常规搜索',
                'folder_other_page': '其他页面',
                'media_history': '历史记录',
                'recommend': '推荐',
                'discover': '发现',
                'homepage_mediumvideo': '首页中视频',
                'message': '消息',
                'web': '网页端',
                'chat': '聊天',
                'video_detail': '视频详情页',
                'follow': '关注',
                'challenge': '参与挑战',
                'ad_award_draw': '广告抽奖',
                'search_middle_page': '搜索中间页',
                'recent_update': '最近更新',
                'playlet': '短剧',
                'playlet_center_page_stream': '短剧首页的信息流',
                'link': '链接',
                'following_unread_feed': '关注未读',
                'livesdk_co_play': '一起看',
                'personal_homepage': '个人主页',
                'homepage_square': '首页广场'
            }.get(index.get('enter_from'), index.get('enter_from'))
            # 区域
            match_region = jsonpath(index, '$.user.region')
            region = match_region[0] if match_region else '未知区域'
            # 作者是否点赞
            whether_author_like = {
                False: '否',
                True: '是'
            }.get(index['is_author_digged'], index['is_author_digged'])
            # 是否热门评论
            whether_hot = {
                False: '否',
                True: '是'
            }.get(index['is_hot'], index['is_hot'])
            # 评论日期
            create_time = index['create_time']
            # 如果存在则提取否则返回NONE
            comment_date = ' ' + str(datetime.fromtimestamp(create_time)) if create_time else None
            # 头像
            match_avatar = jsonpath(index, '$.user.avatar_thumb.url_list')[0]
            # 如果存在则提取否则返回NONE, 匹配所有数字x数字的尺寸格式（如100x100、200x200）
            avatar_url = re.sub(r'(\d+)x(\d+)', '1080x1080', match_avatar[0]) if match_avatar else None
            # 总评论数
            total_comments = index.get('item_comment_total', {})
            # 唯一id
            match_id = jsonpath(index, '$.user.uid')
            uid = match_id[0] if match_id else ''
            # 抖音号
            douyin_id = index['user']['short_id']
            # 昵称
            nickname = index['user']['nickname']
            # 每条评论
            current_comment_data_dict = {
                '视频id': index['aweme_id'],  # 视频id
                '总评论量': total_comments,
                '区域': region,
                '头像': avatar_url,  # 头像
                '抖音号(用户自定义)': douyin_id,  # 抖音号
                'UID(唯一身份标识)': uid,
                '昵称': nickname,  # 昵称
                'ip属地': index['ip_label'],  # ip地址
                '评论来源': comment_source,
                '评论类型': content_type,  # 评论类型
                '评论时间': comment_date,  # 时间戳
                '点赞量': index['digg_count'],  # 点赞
                '回复量': index['reply_comment_total'],  # 评论
                '作者是否喜欢': whether_author_like,
                '是否热门评论': whether_hot,
                '评论内容': index['text'],  # 评论
                '评论图片': ','.join(image_urls),
                }
            # 将单条评论信息添加到每组列表
            comment_list.append(current_comment_data_dict)
        if has_more == 0:
            # 若has_more==0，则返回False
            return False
        # 返回 (成功标志, True)
        return True


    def _batch_save_images(self, image_list: list, author: str, title: str, douyin_save_path):
        """
        批量保存图片
        :return: 返回图片的保存路径
        """
        image_tasks, all_results = [], []
        # 提取动态信息
        for number, image_url in enumerate(image_list, start=1):
            image_tasks.append({
                'author': author,
                'title': title,
                'image_url': image_url,
                'picture_title': f'{number}_{title}',
                'save_path': douyin_save_path,
                'number': number,
            })
        # 使用线程池并发下载（根据网络情况调整max_workers)
        with ThreadPoolExecutor(max_workers=5) as executor:
            # 提交所有下载任务
            results = executor.map(
                self._batch_download_images,
                image_tasks,
            )
            # 遍历迭代器，拿到每个任务的返回值
            for save_folder in results:
                all_results.append(save_folder)

            return all_results[0]


    def _batch_download_images(self, tasks: dict):
        """批量下载图片： 返回保存路径"""
        time.sleep(random.randint(1, 4))
        # 生成文件名称: 保存文件夹, 图片文件保存路径, 所有特殊字符, 视频转码路径
        save_folder, picture_file_path, all_removed_char, _ = self.generate_file_name(tasks['author'], tasks['picture_title'], os.path.join(tasks['save_path'], '02_抖音图集下载器'), '.png')
        # 更新进度条文本内容
        self.app_root.after(10, lambda: self.update_progress_bar(display_text=f'3. 正在保存图片{tasks["number"]}'))
        # 保存图片
        self.save_image(tasks['image_url'], picture_file_path)
        # 采集成功 +1
        self.collection_successful += 1

        return save_folder


    def save_image(self, image_url: str, image_file_path: str):
        """保存图片"""
        image_content = DownloadTask.get_response(image_url, self.visit_url, '抖音cookies', 'dy_cookies', self.file_class).content

        # 如果不存在二进制数据就返回
        if not image_content:
            return

        # 保存视频
        with open(image_file_path, 'wb') as f:
            f.write(image_content)

        return image_file_path


    @staticmethod
    def get_title_and_author(option, driver):
        """提取视频评论区的标题和作者名"""
        title, author = '未识别到作品标题', '未识别到作者名称'
        try:
            # 等待页面加载
            time.sleep(random.uniform(0.5, 1.2))
            if option == 1:
                resp = driver.listen.wait()
                json_data = resp.response.body
                # 提取作者名称, 视频标题, 视频url
                author, title = DouYinDownload.extract_video_url(json_data)[:2]

                return author, title
            else:
                # 元素是否存在
                text = driver.ele('xpath: //meta[@name="description"]').attr('content')
                if text:
                    # 匹配作者和标题
                    pattern = r'(.*) - (.*?)于\d+'
                    match = re.search(pattern, text, re.DOTALL)
                    if match:
                        title, author = match.group(1), match.group(2)

                return author, title
        except (InvalidIndexError, KeyNotFoundError) as e:
            raise e
        except Exception as e:
            return None, None, e


    @staticmethod
    def extract_video_url(json_data):
        """01.提取视频信息：作者名称、视频标题、视频链接"""
        try:
            # 作者名称
            author = json_data['aweme_detail']['author']['nickname']
            # 视频标题
            title = json_data['aweme_detail']['desc']
            # 视频链接
            video_url = json_data['aweme_detail']['video']['bit_rate'][0]['play_addr']['url_list'][-1]

            # 分辨率/时长/大小/封面不再从这里取：下载完成后由 ffmpeg 和文件本身统一算
            return author, title, video_url
        except IndexError as e:
            raise InvalidIndexError('索引错误, 列表索引超出范围')
        except KeyError as e:
            raise KeyNotFoundError('访问了字典中不存在的键')


    def video_transcode(self, video_file_path: str, transcoding_file_path: str):
        """
        视频文件转码
        video_file_path: 源路径
        transcoding_file_path: 转码后的路径
        """
        # 转码,需具备ffmpeg
        try:
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = subprocess.SW_HIDE
            # 编译脚本
            cmd = [self.file_class.ffmpeg_file_path, '-i', video_file_path, '-c:v', 'copy', '-c:a', 'aac', transcoding_file_path]
            # 执行cmd脚本
            subprocess.run(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                startupinfo=startupinfo,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
        except FileNotFoundError:
            self.app_root.after(0, lambda: PopupWindow.popup_showwarning('操作提示', '转码失败,请手动安装ffmpeg', self.app_root))


    @staticmethod
    def generate_file_name(author: str, title: str, douyin_save_path: str, file_extension: str = None, need_title_folder: bool = False, enable_transcode: bool = True) -> tuple:
        """
        重写子类
        :param author: 作者
        :param title: 标题
        :param douyin_save_path: 抖音保存路径
        :param file_extension: 文件扩展名
        :param need_title_folder: 是否需要标题文件夹
        :param enable_transcode: 是否创建转码文件夹并转码
        :return: 保存文件夹, 保存的文件路径, 所有的特殊字符, 转码后的文件路径
        """
        # 返回被去除特殊字符的作者, 标题, 作者文件夹和标题文件夹, 还有所有被移除的特殊字符
        author_name, title_name, author_folder, title_folder, all_removed_char = DownloadTask.generate_file_name(author, title, douyin_save_path)
        match file_extension:
            case '.mp4':
                # 先确保作者文件夹存在（旧版靠创建「转码文件夹」顺带建出它，关掉转码后必须单独建）
                os.makedirs(author_folder, exist_ok=True)
                # 视频文件路径
                video_file_path = os.path.join(author_folder, f'{title_name}.mp4')
                # 处理视频文件的相似命名
                new_video_file_path = DownloadTask.handle_same_file_name(video_file_path, title_name, file_extension)
                # 不开转码时不创建「转码文件夹」，也不返回转码路径
                if not enable_transcode:
                    return author_folder, new_video_file_path, all_removed_char, ''
                # 创建转码文件夹
                transcoding_folder = os.path.join(author_folder, '转码文件夹')
                # 视频转码名称,文件名称+时间标识符
                transcoding_file_path = os.path.join(transcoding_folder, f'{title_name}.mp4')
                # 若不存在则自动创建
                os.makedirs(transcoding_folder, exist_ok=True)
                # 处理转码视频文件的相似命名
                new_transcoding_file_path = DownloadTask.handle_same_file_name(transcoding_file_path, title_name, file_extension)

                return author_folder, new_video_file_path, all_removed_char, new_transcoding_file_path
            case '.png':
                # 图片文件路径
                picture_file_path = os.path.join(title_folder, f'{title_name}.png')
                # 若不存在则自动创建
                os.makedirs(title_folder, exist_ok=True)
                # 处理图片文件的相似命名
                new_picture_file_path = DownloadTask.handle_same_file_name(picture_file_path, title_name, file_extension)

                return title_folder, new_picture_file_path, all_removed_char, ''
            case '.csv':
                if need_title_folder:
                    # 生成文件名称
                    csv_file_path = os.path.join(title_folder, f'{title_name}.csv')
                    # 若不存在则自动创建
                    os.makedirs(title_folder, exist_ok=True)
                    # 处理csv文件的相似命名
                    new_csv_file_path = DownloadTask.handle_same_file_name(csv_file_path, title_name, file_extension)

                    return title_folder, new_csv_file_path, all_removed_char, ''
                else:
                    # 生成文件名称
                    csv_file_path = os.path.join(author_folder, f'{author_name}.csv')
                    # 若不存在则自动创建
                    os.makedirs(author_folder, exist_ok=True)
                    # 处理csv文件的相似命名
                    new_csv_file_path = DownloadTask.handle_same_file_name(csv_file_path, author_name, file_extension)

                    return author_folder, new_csv_file_path, all_removed_char, ''
            case '.txt':
                # 若不存在则自动创建
                os.makedirs(author_folder, exist_ok=True)
                # 生成带时间戳的文件名（确保唯一性）
                timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
                txt_file_path = os.path.join(author_folder, f'{author_name}_{timestamp}.txt')
                # 可选：创建空文件并写入头部信息
                with open(txt_file_path, 'w', encoding='utf-8') as f:
                    f.write(f'-------------------- 直播间弹幕记录 - {timestamp} ----------\n')

                return author_folder, txt_file_path, all_removed_char, ''


class XHSDownload(DownloadTask):
    def __init__(self, app_class):
        super().__init__(app_class)
        self.visit_url = 'https://www.xiaohongshu.com/explore'


    def _download_single_video(self, share_link: str):
        """
        01.下载小红书单个视频
        share_link: 用户输入的视频链接
        """
        author, title, save_type, save_state, save_folder, all_removed_char, error_message = '', '', '采集视频', '保存失败', '', '', ''

        try:
            # 需监听的api
            listening = 'stream'
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='1. 正在配置浏览器'))
            # 添加浏览器配置, 返回配置变量
            co, current_settings_dict = BrowserSettings.add_browser_configuration(self.file_class, self.all_settings_option_dict)
            # 需要读取的列表
            need_read_list = [('小红书保存路径', 'xhs_save_path')]
            # 获取保存路径
            xhs_save_path = self.file_class.read_config_file(self.file_class.app_settings_config, self.file_class.app_settings_path, need_read_list)[0]
            # 调用自动化浏览器
            driver = BrowserSettings.launch_browser(co, listening, share_link)
            # 等待数据包加载
            resp = driver.listen.wait(timeout=5)
            if not resp:
                raise DataPacketRetrieveFailed('数据包加载失败')
            # 提取视频链接
            video_url = resp.url
            time.sleep(random.uniform(0.5, 2.2))
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='2. 正在提取视频信息'))
            title, author = self.extract_video_title_and_author(share_link)
            # 提取成功后,判断是否关闭浏览器
            if current_settings_dict['close_browser_option'].get():
                driver.quit()
            # 生成文件名称: 保存文件夹, 视频文件保存路径, 所有特殊字符, 视频转码路径
            save_folder, video_file_path, all_removed_char = XHSDownload.generate_file_name(author, title, os.path.join(xhs_save_path, '01_小红书视频下载器'), '.mp4')
            # 更新进度条
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='3. 正在获取response'))
            # 获取response
            response = DownloadTask.get_response(video_url, self.visit_url, '小红书cookies', 'xhs_cookies', self.file_class)
            # 保存视频, 传入字典解包 返回下载结果
            download_result = self.save_video(video_file_path, response)
            if download_result:
                # 下载成功后, 是否打开文件夹
                if current_settings_dict['open_folder_option'].get():
                    # 打开保存路径_作者文件夹
                    os.startfile(save_folder)
                # 重新赋值保存状态, 保存路径
                save_state = '保存成功'
        except (DataPacketRetrieveFailed, ResponseFailed, BrowserPathWrong, UserFolderNotExist, Exception) as e:
            error_message = str(e)
        finally:
            # 将执行结果通知主线程
            self.app_class.handle_thread_result(error=error_message, save_state=save_state)

        return author, title, share_link, save_type, save_state, save_folder, all_removed_char, error_message


    def _download_images(self, share_link):
        """
        02.下载小红书图片
        share_link: 用户输入的图文链接
        """
        author, title, save_type, save_state, save_folder, all_removed_char, error_message = '', '', '采集图片', '保存失败', '', '', ''
        image_list, count = [], 1
        self.collection_successful = 0
        try:
            # 添加浏览器配置, 返回配置变量
            _, current_settings_dict = BrowserSettings.add_browser_configuration(self.file_class, self.all_settings_option_dict)
            # 需要读取的列表
            need_read_list = [('小红书保存路径', 'xhs_save_path')]
            # 获取保存路径
            xhs_save_path = self.file_class.read_config_file(self.file_class.app_settings_config, self.file_class.app_settings_path, need_read_list)[0]
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='1. 正在提取图片链接'))
            # 提取图片信息
            image_list, author, title = self.get_images_info(share_link)
            # 批量下载图片
            save_folder = self._batch_save_images(image_list, author, title, xhs_save_path)
            # 是否打开文件夹
            if current_settings_dict['open_folder_option'].get():
                # 打开保存路径_标题文件夹
                os.startfile(save_folder)
            # 重新赋值保存状态, 保存路径
            save_state = '保存成功'
        except (BrowserPathWrong, UserFolderNotExist, Exception) as e:
            error_message = str(e)
        finally:
            # 采集失败 = 总数 - 成功 的数量
            collection_failed = len(image_list) - self.collection_successful
            # 将执行结果通知主线程
            self.app_class.handle_thread_result(error=error_message, message=f'共采集成功【{self.collection_successful}】个,采集失败【{collection_failed}】个', save_state=save_state)

        return author, title, share_link, save_type, save_state, save_folder, all_removed_char, error_message


    def _collection_personal_information(self, homepage_link: str):
        """
        03.根据个人主页链接采集主页信息
        homepage_link: 用户主页链接
        """
        author, title, save_type, save_state, save_folder, all_removed_char, error_message = '', '', '采集主页信息', '保存失败', '', '', ''
        # 设置表头
        fieldnames = ['作者', '个签', '小红书号', 'ip地址', '关注量', '粉丝量', '获赞与收藏', '视频链接', '视频标题', '编辑时间', '视频描述', '点赞量', '收藏量', '评论量', '视频时长']
        page, all_note_data_list, current_note_data_list = 1, [], []
        try:
            # 添加浏览器配置, 返回配置变量
            _, current_settings_dict = BrowserSettings.add_browser_configuration(self.file_class, self.all_settings_option_dict)
            # 需要读取的列表
            need_read_list = [('小红书保存路径', 'xhs_save_path')]
            # 获取保存路径
            xhs_save_path = self.file_class.read_config_file(self.file_class.app_settings_config, self.file_class.app_settings_path, need_read_list)[0]
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='1. 提取个人主页信息'))
            # 提取个人主页信息
            personal_profile_dict = self.extract_personal_profile_info(homepage_link)
            # 提取作者名称, 赋值
            author = personal_profile_dict['author']
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='2. 正在提取笔记信息'))
            # 遍历视频链接列表
            for link in personal_profile_dict['link_list']:
                time.sleep(random.uniform(1, 3))
                # 更新进度条文本内容
                self.app_root.after(0, lambda: self.update_progress_bar(display_text=f'当前正在爬取第{page}个作品'))
                # 拼接笔记url链接
                note_url = 'https://www.xiaohongshu.com' + link
                # 获取笔记信息
                note_dict = self.get_note_info(note_url)
                # 将信息写入字典
                note_data = {
                    '作者': personal_profile_dict['author'],
                    '个签': personal_profile_dict['personal_signature'],
                    '小红书号': personal_profile_dict['redbook_number'],
                    'ip地址': personal_profile_dict['ip_address'],
                    '关注量': personal_profile_dict['follow_num'],
                    '粉丝量': personal_profile_dict['fan_num'],
                    '获赞与收藏': personal_profile_dict['like_and_collection'],
                    '视频链接': note_url,
                    '视频标题': note_dict['note_title'],
                    '编辑时间': note_dict['edit_time'],
                    '视频描述': note_dict['note_dec'],
                    '点赞量': note_dict['like_num'],
                    '收藏量': note_dict['collection_num'],
                    '评论量': note_dict['comment_num'],
                    '视频时长': note_dict['video_length'],
                }
                current_note_data_list.append(note_data)
                all_note_data_list.extend(current_note_data_list.copy())
                current_note_data_list = []
                page += 1
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='3. 正在写入csv文件'))
            # 生成文件名称: 保存文件夹, csv文件保存路径, 所有特殊字符, 视频转码路径
            save_folder, csv_file_path, all_removed_char = self.generate_file_name(author, title, os.path.join(xhs_save_path, '03_小红书主页信息采集'), '.csv')
            # 写入csv数据
            self.file_class.write_csv_file(csv_file_path, fieldnames, all_note_data_list)
            # 下载成功后, 是否打开文件夹
            if current_settings_dict['open_folder_option'].get():
                # 打开保存路径_作者文件夹
                os.startfile(save_folder)
            # 重新赋值保存状态, 保存路径
            save_state = '保存成功'
        except (AccountNotLogged, BrowserPathWrong, UserFolderNotExist, Exception) as e:
            error_message = str(e)
        finally:
            # 将执行结果通知主线程
            self.app_class.handle_thread_result(error=error_message, save_state=save_state)

        return author, title, homepage_link, save_type, save_state, save_folder, all_removed_char, error_message


    def _video_comment_crawler(self, share_link: str):
        """04. 视频评论爬取"""
        author, title, save_type, save_state, save_folder, all_removed_char, error_message = '', '', '采集视频评论区', '保存失败', '', '', ''
        # 设置表头
        fieldnames = ['笔记id', '用户昵称', '用户id', '用户令牌', '头像', 'ip属地', '评论时间', '用户评论', '点赞量', '回复量', '被作者喜欢', 'ip属地(子)', '评论时间(子)', '回复评论(子)', '点赞量(子)', '被作者喜欢(子)']
        page, all_comment_list, current_comment_list = 1, [], []
        try:
            listening = 'api/sns/web/v2/comment/'
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='1. 正在提取标题和作者信息'))
            # 获取作者与标题信息函数
            title, author = self.extract_video_title_and_author(share_link)
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='2. 正在配置浏览器'))
            # 添加浏览器配置, 返回配置变量
            co, current_settings_dict = BrowserSettings.add_browser_configuration(self.file_class, self.all_settings_option_dict)
            # 需要读取的列表
            need_read_list = [('小红书保存路径', 'xhs_save_path')]
            # 获取保存路径
            xhs_save_path = self.file_class.read_config_file(self.file_class.app_settings_config, self.file_class.app_settings_path, need_read_list)[0]
            # 强制改变窗口尺寸
            co.set_argument('--window-size', '800,800')
            # 调用自动化浏览器
            driver = BrowserSettings.launch_browser(co, listening, share_link)
            # 检查账号是否登录
            BrowserSettings.check_account_whether_login(driver, 'xpath: //span[@class="login-btn"]')
            # 若存在登录窗口则关闭
            BrowserSettings.close_login_window(driver, 'css:.icon-btn-wrapper')
            # 随机休眠
            time.sleep(random.uniform(0.8, 1.2))
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='3. 正在执行自动下滑'))
            # 自动下滑
            BrowserSettings.scrolling_page(driver, 'css:.end-container', '- THE END -', 'css:.note-container')
            while True:
                # 更新进度条文本内容
                self.app_root.after(0, lambda: self.update_progress_bar(display_text=f'当前正在爬取第{page}页'))
                # 随机休眠
                time.sleep(random.uniform(1.0, 3.0))
                resp = driver.listen.wait()
                json_data = resp.response.body
                # 调用提取数据的功能
                has_more = self.extract_comment_info(json_data, current_comment_list)
                # 将当前页追加到所有页数据列表
                all_comment_list.extend(current_comment_list.copy())
                # 清空current_page_data_list，为下一页数据提取做准备
                current_comment_list = []
                page += 1
                # 判断has_more是否为0
                if not has_more:
                    break
            # 提取成功后,判断是否关闭浏览器
            if current_settings_dict['close_browser_option'].get():
                driver.quit()
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='4. 正在写入csv文件'))
            # 生成文件名称: 保存文件夹, csv文件保存路径, 所有特殊字符, 视频转码路径
            save_folder, csv_file_path, all_removed_char = self.generate_file_name(author, title, os.path.join(xhs_save_path, '04_小红书评论区采集'), '.csv', True)
            # 写入csv数据
            self.file_class.write_csv_file(csv_file_path, fieldnames, all_comment_list)
            # 下载成功后, 是否打开文件夹
            if current_settings_dict['open_folder_option'].get():
                # 打开保存路径_作者文件夹
                os.startfile(save_folder)
            # 重新赋值保存状态, 保存路径
            save_state, is_completed = '保存成功', True
        except (AccountNotLogged, ResponseFailed, BrowserPathWrong, UserFolderNotExist, Exception) as e:
            error_message = str(e)
        finally:
            # 将执行结果通知主线程
            self.app_class.handle_thread_result(error=error_message, save_state=save_state)

        return author, title, share_link, save_type, save_state, save_folder, all_removed_char, error_message


    def _images_comment_crawler(self, share_link: str):
        """05. 图文评论爬取"""
        author, title, share_link, save_type, save_state, save_folder, all_removed_char, error_message = self._video_comment_crawler(share_link)

        return author, title, share_link, '采集图片评论区', save_state, save_folder, all_removed_char, error_message

    def extract_comment_info(self, json_data, comment_list: list) -> bool:
        """提取评论信息"""
        # 获取has_more
        has_more = json_data['data']['has_more']
        # 获取comments字典,如果不存在则为空字典
        comments_list = json_data['data'].get('comments', [])
        for comment in comments_list:
            # 子评论, 子评论创建时间, 子评论点赞, 子评论ip地址, 子评论被作者点赞
            sub_comment, sub_comment_create_time, sub_comment_like, sub_comment_ip_location, sub_comment_liked = None, None, None, None, None
            # 子评论列表
            sub_comments_list = comment.get('sub_comments', [])
            if sub_comments_list:
                for sub_comments in sub_comments_list:
                    sub_comment = sub_comments.get('content', None)
                    sub_comment_create_time = sub_comments.get('create_time', None)
                    sub_comment_like = sub_comments.get('like_count', None)
                    sub_comment_ip_location = sub_comments.get('ip_location', None)
                    sub_comment_liked = sub_comments.get('liked', None)

            # 写入字典
            every_page_dict = {
                '笔记id': comment['note_id'],     # 笔记id
                '用户昵称': comment.get('user_info', {}).get('nickname', ''),   # 用户昵称
                '用户id': comment.get('user_info', {}).get('user_id', ''),    # uid
                '用户令牌': comment.get('user_info', {}).get('xsec_token', ''),     # xsec_token
                '头像':  comment.get('user_info', {}).get('image', ''),   # 头像
                'ip属地': comment.get('ip_location', '无ip地址'),    # ip地址
                '评论时间': ' ' + str(datetime.fromtimestamp(comment['create_time'] / 1000)) if comment['create_time'] else '',
                '用户评论': comment['content'],     # 用户评论
                '点赞量': comment['like_count'],   # 点赞量
                '回复量':  comment['sub_comment_count'],   # 回复量
                '被作者喜欢': '是' if comment['liked'] else '否',
                'ip属地(子)': sub_comment_ip_location,
                '评论时间(子)': ' ' + str(datetime.fromtimestamp(sub_comment_create_time / 1000)) if sub_comment_create_time else '',
                '回复评论(子)': sub_comment,
                '点赞量(子)': sub_comment_like,
                '被作者喜欢(子)': '是' if sub_comment_liked else '否'
            }
            comment_list.append(every_page_dict)

        return has_more


    def get_images_info(self, share_url: str) -> tuple:
        """获取图片url,作者与标题"""
        try:
            html = DownloadTask.get_response(share_url, self.visit_url, '小红书cookies', 'xhs_cookies', self.file_class).text
            # 图片所有url
            img_urls = re.findall('<meta property="og:image" content="(.*?)">', html)
            # 筛选合适的url
            extract_img_urls = [u for u in img_urls if u.startswith(('http', 'https:'))]
            # 作者
            author = re.findall(r'<span\s+class="username"(?:\s+[^>]*?)?>(.*?)</span>', html)
            # 提取作者
            extract_author = author[0] if author else ''
            # 标题
            title = re.findall('<title>(.*?)</title>', html)
            # 提取标题
            extract_title = title[0].split('-')[0] if title else ''
        except Exception as e:
            raise ResponseFailed('获取响应失败')

        return extract_img_urls, extract_author, extract_title


    def _batch_save_images(self, image_list: list, author: str, title: str, xhs_save_path):
        """
        批量保存图片
        :return: 返回图片的保存路径
        """
        image_tasks, all_results = [], []
        # 提取动态信息
        for number, image_url in enumerate(image_list, start=1):
            image_tasks.append({
                'author': author,
                'title': title,
                'image_url': image_url,
                'picture_title': f'{number}_{title}',
                'save_path': xhs_save_path,
                'number': number,
            })
        # 使用线程池并发下载（根据网络情况调整max_workers)
        with ThreadPoolExecutor(max_workers=5) as executor:
            # 提交所有下载任务
            results = executor.map(
                self._batch_download_images,
                image_tasks,
            )
            # 遍历迭代器，拿到每个任务的返回值
            for save_folder in results:
                all_results.append(save_folder)

            return all_results[0]


    def _batch_download_images(self, tasks: dict):
        """批量下载图片： 返回保存路径"""
        time.sleep(random.randint(1, 4))
        # 生成文件名称: 保存文件夹, 图片文件保存路径, 所有特殊字符, 视频转码路径
        save_folder, picture_file_path, all_removed_char = self.generate_file_name(tasks['author'], tasks['picture_title'], os.path.join(tasks['save_path'], '02_小红书图集下载器'), '.png')
        # 更新进度条文本内容
        self.app_root.after(10, lambda: self.update_progress_bar(display_text=f'3. 正在保存图片{tasks["number"]}'))
        # 保存图片
        self.save_image(tasks['image_url'], picture_file_path)
        # 采集成功 +1
        self.collection_successful += 1

        return save_folder


    def save_image(self, image_url: str, image_file_path: str):
        """保存图片"""
        image_content = DownloadTask.get_response(image_url, self.visit_url, '小红书cookies', 'xhs_cookies', self.file_class).content
        # 如果不存在二进制数据就返回
        if not image_content:
            return
        # 保存图片
        with open(image_file_path, 'wb') as f:
            f.write(image_content)

        return image_file_path


    def extract_personal_profile_info(self, homepage_link: str) -> dict:
        html = DownloadTask.get_response(homepage_link, self.visit_url, '小红书cookies', 'xhs_cookies', self.file_class).text
        # 个签
        personal_signature = re.findall(r'<div class="user-desc"(?:\s+[^>]*?)?>([\s\S]*?)</div>', html)
        # 提取个签
        extract_personal_signature = personal_signature[0] if personal_signature else '空'
        # 小红书号
        redbook_number = re.findall(r'<span class="user-redId"(?:\s+[^>]*?)?>小红书号：(.*?)</span>', html)
        # 提取小红书号
        extract_redbook_number = redbook_number[0] if redbook_number else '空'
        # ip地址
        ip_address = re.findall(r'<span class="user-IP"(?:\s+[^>]*?)?> IP属地：(.*?)</span>', html)
        # 提取ip地址
        extract_ip_address = ip_address[0] if ip_address else '未知IP'
        # 匹配其他选项
        match_author_and_fans = re.findall('<meta name="description" content="(.*?)在「小红书」上有(.*?)位粉丝，(已关注(.*?)人，)?来「小红书」查看更多(.*?)分享的视频和笔记">', html)
        # 作者名称
        author = match_author_and_fans[0][0] if match_author_and_fans else '未知作者'
        # 粉丝数
        fan_num = match_author_and_fans[0][1] if match_author_and_fans else '0'
        # 提取关注数, 粉丝数, 获赞和收藏, 使用re.DOTALL和re.VERBOSE标志
        match_follow_and_like = re.findall(r'<span\s+class="count"[^>]*?>(.*?)</span>.*?<span\s+class="shows"[^>]*?>(.*?)</span>.*?', html, re.DOTALL | re.VERBOSE)
        # 关注
        follow_num = match_follow_and_like[0][0]
        # 喜欢和收藏
        like_and_collection = match_follow_and_like[2][0]
        # 粉丝数量
        if fan_num == '10+' or follow_num == '10+' or like_and_collection == '10+':
            raise AccountNotLogged('请登录账号后, 重新获取cookies')
        # 提取视频链接
        link_list = re.findall(r'<a[^>]*?class="cover mask"[^>]*?href="([^"]+?)"', html)
        # 提取视频标题
        title_list = re.findall(r'<a.*?data-v-c091d9e8 target="_self" class="title" <span[^>]*?>(.*?)</span>', html)
        # 提取视频点赞
        dig_list = re.findall(r'<span class="count".*?>(.*?)</span>', html)

        return {
            'personal_signature': extract_personal_signature,   # 个签
            'redbook_number': extract_redbook_number,   # 小红书号
            'ip_address': extract_ip_address,   # ip地址
            'author': author,   # 作者名称
            'fan_num': fan_num,     # 粉丝数量
            'follow_num': follow_num,   # 关注数
            'like_and_collection': like_and_collection,     # 喜欢和收藏
            'link_list': link_list,     # 视频链接
            'title_list': title_list,       # 标题
            'dig_list': dig_list,       # 点赞列表
        }


    def get_note_info(self, note_url: str) -> dict:
        """获取笔记信息"""
        try:
            html = DownloadTask.get_response(note_url, self.visit_url, '小红书cookies', 'xhs_cookies', self.file_class).text
            # 视频标题
            note_title = re.findall('<title>(.*?)</title>', html)
            # 提取笔记标题
            extract_note_title = note_title[0].split('-')[0] if note_title else ''
            # 视频描述
            note_dec = re.findall('<meta name="description" content="(.*?)">', html)
            # 提取笔记详情
            extract_note_dec = note_dec[0] if note_dec else '空'
            # 编辑时间
            edit_time = re.findall('<span class="date".*?>(.*?)</span>', html)
            # 提取编辑时间
            extract_edit_time = ' ' + edit_time[0] if edit_time else ''
            # 点赞量
            like_num = re.findall('<meta property="og:xhs:note_like" content="(.*?)">', html)
            # 提取点赞量
            extract_like_num = str(like_num[0]) if like_num else ''
            # 收藏量
            collection_num = re.findall('<meta property="og:xhs:note_collect" content="(.*?)">', html)
            # 提取收藏量
            extract_collection_num = collection_num[0] if collection_num else ''
            # 评论量
            comment_num = re.findall('<meta property="og:xhs:note_comment" content="(.*?)">', html)
            # 提取评论量
            extract_comment_num = comment_num[0] if comment_num else ''
            # 视频时长
            video_length = re.findall('<meta property="og:videotime" content="(.*?)">', html)
            # 提取视频时长
            extract_video_length = video_length[0] if video_length else '图文'
        except Exception as e:
            raise ResponseFailed('获取响应失败')

        return {
            'note_title': extract_note_title,
            'note_dec': extract_note_dec,
            'edit_time': extract_edit_time,
            'like_num': extract_like_num,
            'collection_num': extract_collection_num,
            'comment_num': extract_comment_num,
            'video_length': extract_video_length,
        }


    def extract_video_title_and_author(self, share_link: str):
        """提取视频标题和作者"""
        try:
            # 获取response
            response = DownloadTask.get_response(share_link, self.visit_url, '小红书cookies', 'xhs_cookies', self.file_class)
            html = response.text
            # 提取视频名称,分割字符
            title = re.findall('<title>(.*?)</title>', html)
            # 提取标题
            extract_title = title[0].split('-')[0] if title else '未提取到标题信息'
            # 提取作者名称
            author = re.findall(r'<span\s+class="username"(?:\s+[^>]*?)?>(.*?)</span>', html)
            extract_author = author[0] if author else '未提取到标题名称'

            return extract_title, extract_author
        except Exception as e:
            raise ResponseFailed('获取响应失败')


    @staticmethod
    def generate_file_name(author: str, title: str, xhs_save_path: str, file_extension: str = None, need_title_folder: bool = False) -> tuple:
        """
        重写子类
        :param author: 作者
        :param title: 标题
        :param xhs_save_path: 小红书保存路径
        :param file_extension: 文件扩展名
        :param need_title_folder: 是否需要标题文件夹
        :return: 保存文件夹, 保存的文件路径, 所有的特殊字符, 转码后的文件路径
        """
        # 返回被去除特殊字符的作者, 标题, 作者文件夹和标题文件夹, 还有所有被移除的特殊字符
        author_name, title_name, author_folder, title_folder, all_removed_char = DownloadTask.generate_file_name(author, title, xhs_save_path)
        match file_extension:
            case '.mp4':
                # 视频文件路径
                video_file_path = os.path.join(author_folder, f'{title_name}.mp4')
                # 若不存在则自动创建
                os.makedirs(author_folder, exist_ok=True)
                # 处理视频文件的相似命名
                new_video_file_path = DownloadTask.handle_same_file_name(video_file_path, title_name, file_extension)

                return author_folder, new_video_file_path, all_removed_char
            case '.png':
                # 图片文件路径
                picture_file_path = os.path.join(title_folder, f'{title_name}.png')
                # 若不存在则自动创建
                os.makedirs(title_folder, exist_ok=True)
                # 处理图片文件的相似命名
                new_picture_file_path = DownloadTask.handle_same_file_name(picture_file_path, title_name, file_extension)

                return title_folder, new_picture_file_path, all_removed_char
            case '.csv':
                if need_title_folder:
                    # 生成文件名称
                    csv_file_path = os.path.join(title_folder, f'{title_name}.csv')
                    # 若不存在则自动创建
                    os.makedirs(title_folder, exist_ok=True)
                    # 处理csv文件的相似命名
                    new_csv_file_path = DownloadTask.handle_same_file_name(csv_file_path, title_name, file_extension)

                    return title_folder, new_csv_file_path, all_removed_char
                else:
                    # 生成文件名称
                    csv_file_path = os.path.join(author_folder, f'{author_name}.csv')
                    # 若不存在则自动创建
                    os.makedirs(author_folder, exist_ok=True)
                    # 处理csv文件的相似命名
                    new_csv_file_path = DownloadTask.handle_same_file_name(csv_file_path, author_name, file_extension)

                    return author_folder, new_csv_file_path, all_removed_char


class BiliBiliDownload(DownloadTask):
    def __init__(self, app_class):
        super().__init__(app_class)
        self.visit_url = 'https://www.bilibili.com/'


    def _download_single_video(self, share_link: str):
        """
        01.下载哔哩哔哩单个视频
        share_link: 用户输入的视频链接
        """
        download_result_list, is_delete, video_file_path, audio_file_path = [], False, '', ''
        author, title, save_type, save_state, save_folder, all_removed_char, error_message = '', '', '采集视频', '保存失败', '', '', ''
        try:
            # 添加浏览器配置, 返回配置变量
            _, current_settings_dict = BrowserSettings.add_browser_configuration(self.file_class, self.all_settings_option_dict)
            # 需要读取的列表
            need_read_list = [('哔哩哔哩保存路径', 'bilibili_save_path')]
            # 获取保存路径
            bilibili_save_path = self.file_class.read_config_file(self.file_class.app_settings_config, self.file_class.app_settings_path, need_read_list)[0]
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='1. 正在提取视频信息'))
            # 调用得到视频信息函数：视频url，音频url，作者和标题
            video_url, audio_url, author, title = self.get_video_info(share_link)
            # 生成文件名称: 保存文件夹, 视频文件保存路径, 所有特殊字符, 视频转码路径
            save_folder, video_file_path, audio_file_path, video_and_audio_file_path, all_removed_char = BiliBiliDownload.generate_file_name(author, title, os.path.join(bilibili_save_path, '01_哔哩哔哩视频下载器'), '.mp4')
            # 更新进度条
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='2. 正在获取response'))
            # 分别遍历下载音视频
            for url, file_path in [(video_url, video_file_path), (audio_url, audio_file_path)]:
                # 获取response
                response = DownloadTask.get_response(url, self.visit_url, '哔哩哔哩cookies', 'bilibili_cookies', self.file_class)
                # 保存response
                download_result = self.save_video(file_path, response)
                # 保存下载结果
                download_result_list.append(download_result)

            if all(download_result_list):
                # 更新进度条
                self.app_root.after(0, lambda: self.update_progress_bar(display_text='4. 正在合并音视频'))
                # 合并音视频
                is_delete = self.merge_audio_and_video(video_file_path, audio_file_path, video_and_audio_file_path)
                # 是否打开文件夹
                if current_settings_dict['open_folder_option'].get():
                    # 打开保存路径_作者文件夹
                    os.startfile(save_folder)
                # 重新赋值保存状态, 保存路径
                save_state = '保存成功'
        except (KeyNotFoundError, BrowserPathWrong, UserFolderNotExist, Exception) as e:
            error_message = str(e)
        finally:
            # 将执行结果通知主线程
            self.app_class.handle_thread_result(error=error_message, save_state=save_state)
            # 删除音视频
            if not is_delete:
                self.app_root.after(0, lambda: PopupWindow.popup_showwarning('合并失败', '未识别到ffmpeg, 无法合并音视频'))
            else:
                # 删除音视频路径
                os.remove(video_file_path)
                os.remove(audio_file_path)


        return author, title, share_link, save_type, save_state, save_folder, all_removed_char, error_message


    def _download_images(self, share_link: str):
        """
        02. 哔哩哔哩下载图片
        share_link: 视频的链接
        """
        author, title, save_type, save_state, save_folder, all_removed_char, error_message = '', '', '采集图片', '保存失败', '', '', ''
        # 存储图片列表
        image_list, self.collection_successful = [], 0
        try:
            # 添加浏览器配置, 返回配置变量
            _, current_settings_dict = BrowserSettings.add_browser_configuration(self.file_class, self.all_settings_option_dict)
            # 需要读取的列表
            need_read_list = [('哔哩哔哩保存路径', 'bilibili_save_path')]
            # 获取保存路径
            bilibili_save_path = self.file_class.read_config_file(self.file_class.app_settings_config, self.file_class.app_settings_path,need_read_list)[0]
            # 获取网页文本内容
            html = DownloadTask.get_response(share_link, self.visit_url, '哔哩哔哩cookies', 'bilibili_cookies', self.file_class).text
            # 解析HTML
            soup = BeautifulSoup(html, 'html.parser')
            # 提取图片列表
            img_lists = soup.select('div.bili-album__preview__picture__img')
            # 遍历获取图片列表
            for container in img_lists:
                img_tag = container.find('img')
                if img_tag and img_tag.get('src'):
                    img_url = 'https:' + img_tag.get('src').replace('@264w_264h_1e_1c', '@1052w')
                    image_list.append(img_url)
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='1. 正在提取作者信息'))
            # 提取动态信息
            author, title = self.extract_dynamic_information(soup)
            # 批量采集图片
            save_folder = self._batch_save_images(image_list, author, title, bilibili_save_path)
            # 是否打开文件夹
            if current_settings_dict['open_folder_option'].get():
                # 打开保存路径_标题文件夹
                os.startfile(save_folder)
            # 重新赋值保存状态, 保存路径
            save_state = '保存成功'
        except (BrowserPathWrong, UserFolderNotExist, Exception) as e:
            error_message = str(e)
        finally:
            # 采集失败 = 总数 - 成功 的数量
            collection_failed = len(image_list) - self.collection_successful
            # 将执行结果通知主线程
            self.app_class.handle_thread_result(error=error_message, message=f'共采集成功【{self.collection_successful}】个,采集失败【{collection_failed}】个', save_state=save_state)

        return author, title, share_link, save_type, save_state, save_folder, all_removed_char, error_message


    def _collection_personal_information(self, homepage_link: str):
        """
        03. 哔哩哔哩主页信息采集
        homepage_link: 个人主页的链接
        """
        author, title, save_type, save_state, save_folder, all_removed_char, error_message = '', '', '采集主页信息', '保存失败', '', '', ''
        # 设置表头
        fieldnames = ['作者名称', '当前视频页数', '视频总数', '充电视频数量', '标签[id][数量]', '版权', '发布时间', '封面', 'aid', 'bvid', 'mid', '视频类型', '视频长度', '播放量', '评论量', '弹幕量', '视频描述', '标题', '是否充电']
        page, all_note_data_list, current_note_data_list = 1, [], []
        try:
            # 监听内容
            listening = 'x/space/wbi/arc/search'
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='1. 正在配置浏览器'))
            # 添加浏览器配置, 返回配置变量
            co, current_settings_dict = BrowserSettings.add_browser_configuration(self.file_class, self.all_settings_option_dict)
            # 需要读取的列表
            need_read_list = [('哔哩哔哩保存路径', 'bilibili_save_path')]
            # 获取保存路径
            bilibili_save_path = self.file_class.read_config_file(self.file_class.app_settings_config, self.file_class.app_settings_path, need_read_list)[0]
            # 调用自动化浏览器
            driver = BrowserSettings.launch_browser(co, listening, homepage_link)
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='2. 正在提取主页信息'))
            while True:
                # 随机休眠
                time.sleep(random.randint(1, 4))
                # 更新进度条文本内容
                self.app_root.after(0, lambda: self.update_progress_bar(display_text=f'正在采集第{page}页信息'))
                resp = driver.listen.wait()
                json_data = resp.response.body
                # 调用提取数据的功能
                total_pages, author, title = self.extract_per_page_data(json_data, current_note_data_list)
                all_note_data_list.extend(current_note_data_list.copy())
                if page == total_pages:
                    break
                # 清空per_page_dict，为下一页数据提取做准备
                current_note_data_list = []
                page += 1
                time.sleep(random.uniform(1, 2))
                # 模拟鼠标点击下一页
                driver.ele('css:.vui_pagenation--btn-side:nth-last-of-type(1)').click()
            # 提取成功后,判断是否关闭浏览器
            if current_settings_dict['close_browser_option'].get():
                driver.quit()
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='3. 正在写入csv文件'))
            # 生成文件名称: 保存文件夹, csv文件保存路径, 所有特殊字符, 视频转码路径
            save_folder, csv_file_path, all_removed_char = self.generate_file_name(author, title, os.path.join(bilibili_save_path, '03_哔哩哔哩主页信息采集'), '.csv')
            # 写入csv数据
            self.file_class.write_csv_file(csv_file_path, fieldnames, all_note_data_list)
            # 下载成功后, 是否打开文件夹
            if current_settings_dict['open_folder_option'].get():
                # 打开保存路径_作者文件夹
                os.startfile(save_folder)
            # 重新赋值保存状态, 保存路径
            save_state = '保存成功'
        except (BrowserPathWrong, UserFolderNotExist, Exception) as e:
            error_message = str(e)
        finally:
            # 将执行结果通知主线程
            self.app_class.handle_thread_result(error=error_message, save_state=save_state)

        return author, title, homepage_link, save_type, save_state, save_folder, all_removed_char, error_message


    def _video_comment_crawler(self, share_link: str):
        """
        04. 哔哩哔哩爬取视频评论区
        share_link: 视频的链接
        """
        author, title, save_type, save_state, save_folder, all_removed_char, error_message = '', '', '采集视频评论区', '保存失败', '', '', ''
        # 设置表头
        fieldnames = ['昵称', '性别', '头像', 'ip属地', '个签', 'mid号', 'oid号', '总评论数量', '时间描述', '点赞', '回复数量', '发布时间', '作者喜欢', '作者回复', '评论']
        page, all_comment_data_list, current_comment_data_list = 1, [], []
        try:
            # 监听内容
            listening = 'api.bilibili.com/x/v2/reply/wbi/main'
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='1. 正在配置浏览器'))
            # 添加浏览器配置, 返回配置变量
            co, current_settings_dict = BrowserSettings.add_browser_configuration(self.file_class, self.all_settings_option_dict)
            # 需要读取的列表
            need_read_list = [('哔哩哔哩保存路径', 'bilibili_save_path')]
            # 获取保存路径
            bilibili_save_path = self.file_class.read_config_file(self.file_class.app_settings_config, self.file_class.app_settings_path, need_read_list)[0]
            # 调用自动化浏览器
            driver = BrowserSettings.launch_browser(co, listening, share_link)
            # 检查账号是否登录
            BrowserSettings.check_account_whether_login(driver, 'css:.header-login-entry')
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='2. 正在执行自动下滑'))
            # 自动下滑
            BrowserSettings.scrolling_page(driver, 'css:.bottombar', '没有更多评论')
            while True:
                # 更新进度条文本内容
                self.app_root.after(0, lambda: self.update_progress_bar(display_text=f'当前正在爬取第{page}页'))
                # 随机休眠
                time.sleep(random.uniform(1.0, 3.0))
                resp = driver.listen.wait()
                json_data = resp.response.body
                # 提取数据并获取标志
                is_end = self.extract_comment_data(json_data, current_comment_data_list)
                # 将当前页追加到所有页数据列表
                all_comment_data_list.extend(current_comment_data_list.copy())
                # 跳出
                if is_end:
                    break
                # 清空current_comment_data_list，为下一页数据提取做准备
                current_comment_data_list = []
                page += 1
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='3. 正在提取作者信息'))
            # 获取response
            response = DownloadTask.get_response(share_link, self.visit_url, '哔哩哔哩cookies', 'bilibili_cookies', self.file_class)
            html = response.text
            # 调用得到标题和作者函数
            author, title = self.get_title_and_author(html)
            # 提取成功后,判断是否关闭浏览器
            if current_settings_dict['close_browser_option'].get():
                driver.quit()
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='3. 正在写入csv文件'))
            # 生成文件名称: 保存文件夹, csv文件保存路径, 所有特殊字符, 视频转码路径
            save_folder, csv_file_path, all_removed_char, _ = DouYinDownload.generate_file_name(author, title, os.path.join(bilibili_save_path, '04_哔哩哔哩视频评论区采集'), '.csv', True)
            # 写入csv数据
            self.file_class.write_csv_file(csv_file_path, fieldnames, all_comment_data_list)
            # 下载成功后, 是否打开文件夹
            if current_settings_dict['open_folder_option'].get():
                # 打开保存路径_作者文件夹
                os.startfile(save_folder)
            # 重新赋值保存状态, 保存路径
            save_state = '保存成功'
        except (WorksIsEmpty, AccountNotLogged, ResponseFailed, BrowserPathWrong, UserFolderNotExist, Exception) as e:
            error_message = str(e)
        finally:
            # 将执行结果通知主线程
            self.app_class.handle_thread_result(error=error_message, save_state=save_state)

        return author, title, share_link, save_type, save_state, save_folder, all_removed_char, error_message


    def _images_comment_crawler(self, share_link: str):
        """
        05. 哔哩哔哩爬取动态评论区
        share_link: 动态的链接
        """
        author, title, save_type, save_state, save_folder, all_removed_char, error_message = '', '', '采集图片评论区', '保存失败', '', '', ''
        # 设置表头
        fieldnames = ['昵称', '性别', '头像', 'ip属地', '个签', 'mid号', 'oid号', '总评论数量', '时间描述', '点赞', '回复数量', '发布时间', '作者喜欢', '作者回复', '评论']
        page, all_comment_data_list, current_comment_data_list = 1, [], []
        try:
            # 监听内容
            listening = 'api.bilibili.com/x/v2/reply/wbi/main'
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='1. 正在配置浏览器'))
            # 添加浏览器配置, 返回配置变量
            co, current_settings_dict = BrowserSettings.add_browser_configuration(self.file_class, self.all_settings_option_dict)
            # 需要读取的列表
            need_read_list = [('哔哩哔哩保存路径', 'bilibili_save_path')]
            # 获取保存路径
            bilibili_save_path = self.file_class.read_config_file(self.file_class.app_settings_config, self.file_class.app_settings_path, need_read_list)[0]
            # 调用自动化浏览器
            driver = BrowserSettings.launch_browser(co, listening, share_link)
            # 检查账号是否登录
            BrowserSettings.check_account_whether_login(driver, 'css:.header-login-entry')
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='2. 正在执行自动下滑'))
            # 自动下滑
            BrowserSettings.scrolling_page(driver, 'css:.bottombar', '没有更多评论')
            while True:
                # 更新进度条文本内容
                self.app_root.after(0, lambda: self.update_progress_bar(display_text=f'当前正在爬取第{page}页'))
                # 随机休眠
                time.sleep(random.uniform(1.0, 3.0))
                resp = driver.listen.wait()
                json_data = resp.response.body
                # 提取数据并获取标志
                is_end = self.extract_comment_data(json_data, current_comment_data_list)
                # 将当前页追加到所有页数据列表
                all_comment_data_list.extend(current_comment_data_list.copy())
                # 跳出
                if is_end:
                    break
                # 清空current_comment_data_list，为下一页数据提取做准备
                current_comment_data_list = []
                page += 1
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='3. 正在提取作者信息'))
            # 获取response
            html = DownloadTask.get_response(share_link, self.visit_url, '哔哩哔哩cookies', 'bilibili_cookies', self.file_class).text
            # 解析HTML
            soup = BeautifulSoup(html, 'html.parser')
            # 提取动态信息
            author, title = self.extract_dynamic_information(soup)
            # 提取成功后,判断是否关闭浏览器
            if current_settings_dict['close_browser_option'].get():
                driver.quit()
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='3. 正在写入csv文件'))
            # 生成文件名称: 保存文件夹, csv文件保存路径, 所有特殊字符, 视频转码路径
            save_folder, csv_file_path, all_removed_char, _ = DouYinDownload.generate_file_name(author, title, os.path.join(bilibili_save_path, '05_哔哩哔哩动态评论区采集'), '.csv', True)
            # 写入csv数据
            self.file_class.write_csv_file(csv_file_path, fieldnames, all_comment_data_list)
            # 下载成功后, 是否打开文件夹
            if current_settings_dict['open_folder_option'].get():
                # 打开保存路径_作者文件夹
                os.startfile(save_folder)
            # 重新赋值保存状态, 保存路径
            save_state = '保存成功'
        except (WorksIsEmpty, AccountNotLogged, ResponseFailed, BrowserPathWrong, UserFolderNotExist, Exception) as e:
            error_message = str(e)
        finally:
            # 将执行结果通知主线程
            self.app_class.handle_thread_result(error=error_message, save_state=save_state)

        return author, title[:120], share_link, save_type, save_state, save_folder, all_removed_char, error_message


    def _batch_video_download(self, homepage_link):
        """
        08.哔哩哔哩下载批量视频
        :param homepage_link: 用户主页的链接
        :return:
        """
        author, title, save_type, save_state, save_folder, all_removed_char, error_message = '', '', '采集批量视频', '保存失败', '', '', ''
        page, all_page_video_link_list, current_page_video_link_list = 1, [], []
        # 下载成功时
        self.collection_successful, self.is_folder_opened = 0, False
        try:
            # 监听对象
            listening = 'api.bilibili.com/x/space/wbi/arc/search'
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='1. 正在配置浏览器'))
            # 添加浏览器配置, 返回配置变量
            co, self.current_settings_dict = BrowserSettings.add_browser_configuration(self.file_class, self.all_settings_option_dict)
            # 需要读取的列表
            need_read_list = [('哔哩哔哩保存路径', 'bilibili_save_path')]
            # 获取保存路径
            bilibili_save_path = self.file_class.read_config_file(self.file_class.app_settings_config, self.file_class.app_settings_path,need_read_list)[0]
            # 调用自动化浏览器
            driver = BrowserSettings.launch_browser(co, listening, homepage_link)
            # 随机休眠
            time.sleep(random.uniform(0.8, 2.2))
            while True:
                stop_flag = False
                # 随机休眠
                time.sleep(random.randint(1, 4))
                resp = driver.listen.wait()
                json_data = resp.response.body
                # 得到bv号并且保存视频
                total_pages, video_total_nums = self.get_video_url(json_data, current_page_video_link_list, all_page_video_link_list)
                all_page_video_link_list.extend(current_page_video_link_list)
                # 已经采集数量
                collected_total = len(all_page_video_link_list)
                # 停止条件
                if page == total_pages:
                    # 当采集到最后一页就停止采集
                    stop_flag = True
                if 0 < self.download_number <= collected_total:
                    # 保底操作预防超采
                    all_page_video_link_list = all_page_video_link_list[:self.download_number]
                    stop_flag = True
                if stop_flag:
                    break
                # 清空current_page_video_link_list，为下一页数据提取做准备
                current_page_video_link_list = []
                page += 1
                time.sleep(random.uniform(1, 2))
                # 模拟鼠标点击下一页
                driver.ele('css:.vui_pagenation--btn-side:nth-last-of-type(1)').click()
            # 提取成功后,判断是否关闭浏览器
            if self.current_settings_dict['close_browser_option'].get():
                driver.quit()
            # 批量保存视频
            author, save_folder, all_removed_char = self._batch_save_video(all_page_video_link_list, bilibili_save_path)
            # 重新赋值保存状态, 保存路径
            save_state = '保存成功'
        except (BrowserPathWrong, UserFolderNotExist, Exception) as e:
            error_message = str(e)
        finally:
            # 采集失败 = 总数 - 成功 的数量
            collection_failed = len(all_page_video_link_list) - self.collection_successful
            # 将执行结果通知主线程
            self.app_class.handle_thread_result(error=error_message, message=f'共采集成功【{self.collection_successful}】个,采集失败【{collection_failed}】个', save_state=save_state)


        return author, author, homepage_link, save_type, save_state, save_folder, all_removed_char, error_message


    def _download_drama_videos(self, drama_link: str):
        """
        09.哔哩哔哩下载番剧视频
        drama_link: 番剧的链接
        """
        author, title, save_type, save_state, save_folder, all_removed_char, error_message = '', '', '采集番剧视频', '保存失败', '', '', ''
        # 重置三个空列表
        video_list, audio_list, title_list = [], [], []
        # 采集成功
        self.collection_successful, self.is_folder_opened = 0, False
        try:
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='1. 正在提取视频信息'))
            # 添加浏览器配置, 返回配置变量
            co, self.current_settings_dict = BrowserSettings.add_browser_configuration(self.file_class, self.all_settings_option_dict)
            # 需要读取的列表
            need_read_list = [('哔哩哔哩保存路径', 'bilibili_save_path')]
            # 获取保存路径
            bilibili_save_path = self.file_class.read_config_file(self.file_class.app_settings_config, self.file_class.app_settings_path, need_read_list)[0]
            # 提取视频信息
            data_list = self.get_lis_info(drama_link)
            # 遍历提取到的所有列表信息
            for num, data_tuple in enumerate(data_list, start=1):
                # 将元组再拆包
                ep_id, title, aid, cid = data_tuple
                # 得到番剧标题
                drama_title = f"{title.split('_')[0]}"
                # 更新进度条文本内容
                self.app_root.after(0, lambda: self.update_progress_bar(display_text=f'正在采集【{drama_title}】'))
                time.sleep(random.uniform(2, 5))
                # 提取文件夹名称
                match = re.search('《(.*?)》', title)
                # 如果匹配的话, 将提取值作为文件夹名称
                author = match.group(1) if match else '未命名文件夹'
                # 获取音视频url
                video_url, audio_url = self.get_drama_video_info(ep_id, aid, cid)
                # 将音视频链接追加到列表
                video_list.append(video_url)
                audio_list.append(audio_url)
                # 将标题追加到列表
                title_list.append(title)
            # 批量保存番剧视频
            _, save_folder, all_removed_char = self._batch_save_drama_video(video_list, audio_list, title_list, author, bilibili_save_path)
            # 重新赋值保存状态, 保存路径
            save_state = '保存成功'
        except (KeyNotFoundError, BrowserPathWrong, UserFolderNotExist, Exception) as e:
            error_message = str(e)
        finally:
            # 采集失败 = 总数 - 成功 的数量
            collection_failed = len(video_list) - self.collection_successful
            # 将执行结果通知主线程
            self.app_class.handle_thread_result(error=error_message, message=f'共采集成功【{self.collection_successful}】个,采集失败【{collection_failed}】个', save_state=save_state)


        return author, author, drama_link, save_type, save_state, save_folder, all_removed_char, error_message


    def _download_anthology_videos(self, share_link: str):
        """
        10. 哔哩哔哩下载选集视频
        share_link: 视频的链接
        """
        author, title, save_type, save_state, save_folder, all_removed_char, error_message = '', '', '采集选集视频', '保存失败', '', '', ''
        pages, self.collection_successful, self.is_folder_opened = [], 0, False
        try:
            listening = 'web-interface/wbi/view/detail'
            # 获取response
            response = DownloadTask.get_response(share_link, self.visit_url, '哔哩哔哩cookies', 'bilibili_cookies', self.file_class)
            html = response.text
            # 解析数据,得到作者和标题
            author, _ = self.get_title_and_author(html)
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='1. 正在配置浏览器'))
            # 添加浏览器配置, 返回配置变量
            co, self.current_settings_dict = BrowserSettings.add_browser_configuration(self.file_class, self.all_settings_option_dict)
            # 需要读取的列表
            need_read_list = [('哔哩哔哩保存路径', 'bilibili_save_path')]
            # 获取保存路径
            bilibili_save_path = self.file_class.read_config_file(self.file_class.app_settings_config, self.file_class.app_settings_path, need_read_list)[0]
            # 调用自动化浏览器
            driver = BrowserSettings.launch_browser(co, listening, share_link)
            # 随机休眠
            time.sleep(random.uniform(0.8, 2.2))
            while True:
                # 如果存在第二项元素就点击
                result = BrowserSettings.close_login_window(driver, 'css:.simple-base-item:nth-of-type(2)')
                if result:
                    break
                else:
                    driver.refresh()
            # 等待数据包加载
            resp = driver.listen.wait()
            json_data = resp.response.body
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='2. 正在提取视频信息'))
            # 提取视频信息
            pages, avid, bvid = self.extract_video_information(json_data, self.download_number)
            # 提取成功后,判断是否关闭浏览器
            if self.current_settings_dict['close_browser_option'].get():
                driver.quit()
            # 批量保存选集视频
            author, save_folder, all_removed_char = self._batch_save_anthology_video(pages, avid, bvid, author, bilibili_save_path)
            # 重新赋值保存状态, 保存路径
            save_state = '保存成功'
        finally:
            # 采集失败 = 总数 - 成功 的数量
            collection_failed = len(pages) - self.collection_successful
            # 将执行结果通知主线程
            self.app_class.handle_thread_result(error=error_message, message=f'共采集成功【{self.collection_successful}】个,采集失败【{collection_failed}】个', save_state=save_state)

        return author, author, share_link, save_type, save_state, save_folder, all_removed_char, error_message


    def _download_collection_videos(self, share_link: str):
        """
        11. 哔哩哔哩下载合集视频
        share_link: 视频的链接
        """
        author, title, save_type, save_state, save_folder, all_removed_char, error_message = '', '', '采集合集视频', '保存失败', '', '', ''
        video_list, self.is_folder_opened, self.collection_successful = [], False, 0
        try:
            listening = 'web-interface/wbi/view/detail'
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='1. 正在配置浏览器'))
            # 添加浏览器配置, 返回配置变量
            co, self.current_settings_dict = BrowserSettings.add_browser_configuration(self.file_class, self.all_settings_option_dict)
            # 需要读取的列表
            need_read_list = [('哔哩哔哩保存路径', 'bilibili_save_path')]
            # 获取保存路径
            bilibili_save_path = self.file_class.read_config_file(self.file_class.app_settings_config, self.file_class.app_settings_path, need_read_list)[0]
            # 调用自动化浏览器
            driver = BrowserSettings.launch_browser(co, listening, share_link)
            # 随机休眠
            time.sleep(random.uniform(0.8, 2.2))
            while True:
                # 如果存在第二项元素就点击
                result = BrowserSettings.close_login_window(driver, 'css:.pod-item:nth-of-type(2)')
                if result:
                    break
                else:
                    driver.refresh()
            # 等待数据包加载
            resp = driver.listen.wait()
            json_data = resp.response.body
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='2. 正在提取视频信息'))
            title, video_list = self.extract_collection_video_information(json_data, self.download_number)
            # 提取成功后,判断是否关闭浏览器
            if self.current_settings_dict['close_browser_option'].get():
                driver.quit()
            # 批量下载合集视频
            _, save_folder, all_removed_char = self._batch_save_collection_video(video_list, bilibili_save_path)
            # 重新赋值保存状态, 保存路径
            save_state = '保存成功'
        finally:
            # 采集失败 = 总数 - 成功 的数量
            collection_failed = len(video_list) - self.collection_successful
            # 将执行结果通知主线程
            self.app_class.handle_thread_result(error=error_message, message=f'共采集成功【{self.collection_successful}】个,采集失败【{collection_failed}】个', save_state=save_state)

        return author, title, share_link, save_type, save_state, save_folder, all_removed_char, error_message


    def _batch_save_collection_video(self, video_list: list, bilibili_save_path: str):
        """批量保存合集视频"""
        number, video_tasks, all_results = 1, [], []
        for video_link in video_list:
            try:
                # 获取视频信息
                video_url, audio_url, author, title = self.get_video_info(video_link)
                video_tasks.append({
                    'video_url': video_url,
                    'audio_url': audio_url,
                    'title': f'{number}_{title}',
                    'save_path': os.path.join(bilibili_save_path, '11_哔哩哔哩合集视频下载器'),
                    'author': author,
                })
            except KeyNotFoundError:
                ...
            finally:
                number += 1

        # 使用线程池并发下载（根据网络情况调整max_workers）
        with ThreadPoolExecutor(max_workers=5) as executor:
            # 提交所有下载任务
            results = executor.map(
                self._batch_download_video,
                video_tasks,
            )
        # 遍历迭代器，拿到每个任务的返回值
        for save_folder in results:
            all_results.append(save_folder)

        return all_results[0]


    @staticmethod
    def extract_collection_video_information(json_data, target_nums: int):
        """获取合集视频信息"""
        # 获得epid列表
        episodes = json_data['data']['View']['ugc_season']['sections'][0]['episodes']
        title = json_data['data']['View']['ugc_season']['title']
        if target_nums == 0:
            process_nums = episodes
        else:
            process_nums = episodes[:target_nums]

        bv_list = []
        # 遍历cid和标题
        for episode in process_nums:
            bvid = episode['bvid']
            bv_list.append(f'https://www.bilibili.com/video/{bvid}/')

        return title, bv_list


    def _batch_save_anthology_video(self, pages, avid, bvid, author, bilibili_save_path):
        """批量保存选集视频"""
        number, video_tasks, all_results = 1, [], []
        # 遍历cid和标题
        for page in pages:
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text=f'正在提取视频{number}'))
            time.sleep(random.randint(2, 4))
            cid = page['cid']
            # 当前选集视频标题
            title = page['part']
            link = f'https://api.bilibili.com/x/player/wbi/playurl?avid={avid}&bvid={bvid}&cid={cid}&qn=116&fnver=0&fnval=4048&fourk=1'
            try:
                # 获取link_data
                link_data = DownloadTask.get_response(link, self.visit_url, '哔哩哔哩cookies', 'bilibili_cookies', self.file_class).json()
                # 提取音视频链接
                audio_url = link_data['data']['dash']['audio'][0]['baseUrl']
                video_url = link_data['data']['dash']['video'][0]['baseUrl']
                # 将任务追加到字典
                video_tasks.append({
                    'video_url': video_url,
                    'audio_url': audio_url,
                    'title': f'{number}_{title}',
                    'author': author,
                    'save_path': os.path.join(bilibili_save_path, '10_哔哩哔哩选集视频下载器'),
                })
            except KeyNotFoundError:
                ...
            finally:
                number += 1

        # 使用线程池并发下载（根据网络情况调整max_workers）
        with ThreadPoolExecutor(max_workers=5) as executor:
            # 提交所有下载任务
            results = executor.map(
                self._batch_download_video,
                video_tasks,
            )
        # 遍历迭代器，拿到每个任务的返回值
        for save_folder in results:
            all_results.append(save_folder)

        return all_results[0]


    def extract_video_information(self, json_data, target_nums) -> tuple:
        """
        提取视频信息
        json_data 传入json_data数据
        return 作者, 页数信息(list), avid, bvid
        """
        # 视频信息分页
        pages = json_data['data']['View']['pages']
        avid = json_data['data']['View']['aid']
        bvid = json_data['data']['View']['bvid']

        if target_nums == 0:
            # 如果等于0，则采集所有
            return pages, avid, bvid
        else:
            return pages[:target_nums], avid, bvid


    def _batch_save_drama_video(self, video_list: list, audio_list: list, title_list: list, author: str, bilibili_save_path: str):
        """提取批量番剧视频"""
        number, video_tasks, all_results = 1, [], []
        for video_url, audio_url, title in zip(video_list, audio_list, title_list):
            video_tasks.append({
                'video_url': video_url,
                'audio_url': audio_url,
                'title': title.split('》')[1],
                'author': author,
                'save_path': os.path.join(bilibili_save_path, '09_哔哩哔哩番剧视频下载器')
            })
            number += 1


        # 使用线程池并发下载（根据网络情况调整max_workers）
        with ThreadPoolExecutor(max_workers=5) as executor:
            # 提交所有下载任务
            results = executor.map(
                self._batch_download_video,
                video_tasks,
            )

        # 遍历迭代器，拿到每个任务的返回值
        for save_folder in results:
            all_results.append(save_folder)

        return all_results[0]


    def get_drama_video_info(self, epid: str, aid: str, cid: str):
        """获取番剧音视频链接"""
        data = {
            'support_multi_audio': 'true',
            'avid': aid,
            'cid': cid,
            'qn': '0',
            'fnver': '0',
            'fnval': '4048',
            'fourk': '1',
            'gaia_source': '',
            'from_client': 'BROWSER',
            'ep_id': epid,
            'session': '852683464f9ce73d1043185634dab151',
            'drm_tech_type': '2'
        }
        link = 'https://api.bilibili.com/pgc/player/web/v2/playurl'
        # 获取link_data
        link_data = DownloadTask.get_response(link, self.visit_url, '哔哩哔哩cookies', 'bilibili_cookies', self.file_class, data).json()
        try:
            # 提取音视频信息
            video_url = link_data['result']['video_info']['dash']['video'][0]['baseUrl']
            audio_url = link_data['result']['video_info']['dash']['audio'][0]['baseUrl']
            return video_url, audio_url
        except KeyError:
            raise KeyNotFoundError('请检查是否拥有观看权限')


    def get_lis_info(self, drama_link: str):
        """根据前缀ep_id来构造请求url，获取番剧剧集信息列表"""
        data_list = []
        # 提取视频id
        video_id = re.search(r'\d+', drama_link).group()
        url = f'https://api.bilibili.com/pgc/view/web/ep/list?ep_id={video_id}'
        time.sleep(random.randint(1, 4))
        # 获取response
        response = DownloadTask.get_response(url, self.visit_url, '哔哩哔哩cookies', 'bilibili_cookies', self.file_class)
        json_data = response.json()
        # 解析数据,提取列表信息
        video_list = json_data['result']['episodes']
        if self.download_number == 0:
            # 如果等于0，则采集所有
            process_list = video_list
        else:
            process_list = video_list[:self.download_number]

        # 得到epid,title
        for li in process_list:
            aid = li['aid']
            cid = li['cid']
            epid = li['ep_id']
            title = li['share_copy'].replace(' ', '_')
            data_list.append((epid, title, aid, cid))

        return data_list


    def _batch_save_video(self, all_page_video_link_list: list, bilibili_save_path: str):
        """02.提取批量视频"""
        # 更新进度标签
        number, video_tasks, all_results = 1, [], []
        # 构建待下载的视频任务列表
        for web_link in all_page_video_link_list:
            self.app_root.after(0, lambda: self.update_progress_bar(display_text=f'正在提取视频{number}...'))
            try:
                # 调用得到视频信息函数
                video_url, audio_url, author, title = self.get_video_info(web_link)
                video_tasks.append({
                    'video_url': video_url,
                    'audio_url': audio_url,
                    'title': f'{number}_{title}',
                    'author': author,
                    'save_path': os.path.join(bilibili_save_path, '08_哔哩哔哩批量视频下载器'),
                })
            except KeyNotFoundError:
                ...
            finally:
                number += 1


        # 使用线程池并发下载（根据网络情况调整max_workers）
        with ThreadPoolExecutor(max_workers=5) as executor:
            # 提交所有下载任务
            results = executor.map(
                self._batch_download_video,
                video_tasks,
            )
        # 遍历迭代器，拿到每个任务的返回值
        for save_folder in results:
            all_results.append(save_folder)

        return all_results[0]


    def _batch_download_video(self, tasks: dict):
        """
        批量下载视频
        task: 要执行的任务字典
        init_dict: 初始化字典
        """
        is_delete, download_result_list, video_file_path, audio_file_path = False, [], '', ''
        try:
            # 添加随机延迟，避免请求过于频繁
            time.sleep(random.randint(1, 4))
            # 生成文件名称: 保存文件夹, 视频文件保存路径, 所有特殊字符, 视频转码路径
            save_folder, video_file_path, audio_file_path, video_and_audio_file_path, all_removed_char = BiliBiliDownload.generate_file_name(tasks['author'], tasks['title'], tasks['save_path'], '.mp4')
            # 更新进度条
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='2. 正在获取response'))
            # 分别遍历下载音视频
            for url, file_path in [(tasks['video_url'], video_file_path), (tasks['audio_url'], audio_file_path)]:
                # 获取response
                response = DownloadTask.get_response(url, self.visit_url, '哔哩哔哩cookies', 'bilibili_cookies', self.file_class)
                # 保存response
                download_result = self.save_video(file_path, response)
                # 保存下载结果
                download_result_list.append(download_result)

            if all(download_result_list):
                # 合并音视频
                is_delete = self.merge_audio_and_video(video_file_path, audio_file_path, video_and_audio_file_path)
                # 是否打开文件夹
                if self.current_settings_dict['open_folder_option'].get() and not self.is_folder_opened:
                    # 打开保存路径_作者文件夹
                    os.startfile(save_folder)
                # 采集成功时数量+1
                self.collection_successful += 1
        finally:
            # 删除音视频
            if not is_delete:
                self.app_root.after(0, lambda: PopupWindow.popup_showwarning('合并失败', '未识别到ffmpeg, 无法合并音视频'))
            else:
                # 删除音视频路径
                os.remove(video_file_path)
                os.remove(audio_file_path)

        return tasks['author'], save_folder, all_removed_char


    def get_video_url(self, json_data, video_link_list: list, all_video_link_list: list) -> tuple:
        """
        获取视频url链接
        return: 返回总页数和总数量
        """
        # 视频总数
        video_total_nums = json_data['data']['page']['count']
        # 根据结果是否存在余数走不同分支
        if video_total_nums % 40 == 0:
            total_pages = video_total_nums // 40  # 无余数，商即为页数
        else:
            total_pages = (video_total_nums // 40) + 1  # 有余数，商+1

        # 当前页的所有视频列表
        video_list = json_data['data']['list']['vlist']
        # 计算 [还需要采集的剩余条数](跨页控量关键!)
        collected_total = len(all_video_link_list)

        # 如果目标数量大于0, 计算 [还需要采集的剩余条数](跨页控量关键!)
        if self.download_number > 0:
            # 待收集数量 = 收集总量 - 当前数量
            remain_nums = self.download_number - collected_total
            if 0 < remain_nums < 40:
                process_list = video_list[:remain_nums]
            else:
                process_list = video_list[:40]
        else:
            # 如果等于0 则采集所有
            process_list = video_list
        count = 1
        # 遍历得到bvid号
        for index in process_list:
            self.app_root.after(0, lambda: self.update_progress_bar(display_text=f'正在采集视频{count + collected_total}'))
            # 随机休眠2-5s
            time.sleep(random.randint(2, 5))
            # 提取bv号
            bv = index['bvid']
            # 获取视频链接
            web_link = f'https://www.bilibili.com/video/{bv}/'
            video_link_list.append(web_link)
            count += 1

        return total_pages, video_total_nums


    def extract_comment_data(self, json_data, comment_list: list):
        """提取视频评论区信息"""
        # 是否结束
        is_end = json_data['data']['cursor']['is_end']
        # 评论数量
        comment_count = json_data['data']['cursor']['all_count']
        # 提取评论所在列表
        comments = json_data['data']['replies']
        # 如果不存在评论
        if not comments:
            return is_end

        for index in comments:
            # 作者喜欢
            whether_author_like = index['up_action']['like']
            author_like = {
                True: '是',
                False: '否',
            }.get(whether_author_like, whether_author_like)  # 如果不在映射中则保持原值
            # 作者回复
            whether_author_reply = index['up_action']['reply']
            author_reply = {
                True: '是',
                False: '否',
            }.get(whether_author_reply, whether_author_reply)  # 如果不在映射中则保持原值

            comment_dict = {
                '昵称': index['member']['uname'],
                '性别': index['member']['sex'],
                '头像': index['member']['avatar'],
                'ip属地': index['reply_control'].get('location', '未知'),
                '个签': index['member']['sign'],
                'mid号': index['mid'],
                'oid号': index['oid'],
                '总评论数量': comment_count,
                '时间描述': index['reply_control']['time_desc'],
                '作者喜欢': author_like,
                '作者回复': author_reply,
                '点赞': index['like'],
                '回复数量': index['count'],
                '发布时间': ' ' + str(datetime.fromtimestamp(index['ctime'])),
                '评论': index['content']['message'],
            }
            comment_list.append(comment_dict)

        return is_end


    @staticmethod
    def extract_per_page_data(json_data, current_note_list: list) -> tuple:
        """提取每页信息:个人主页"""
        # 标签列表
        tags_list, author, title = [], '', ''
        # 视频总数
        video_total_nums = json_data['data']['page']['count']
        # 根据结果是否存在余数走不同分支
        if video_total_nums % 40 == 0:
            total_pages = video_total_nums // 40  # 无余数，商即为页数
        else:
            total_pages = (video_total_nums // 40) + 1  # 有余数，商+1

        # 当前视频页数
        video_page = json_data['data']['page']['pn']
        # 充电
        slist = json_data.get('data', {}).get('list', {}).get('slist', [])
        if slist:
            charging_video_count = slist[0]['count']
        else:
            charging_video_count = 0

        # 提取标签
        tlist = json_data.get('data', {}).get('list', {}).get('tlist', [])
        if tlist:
            for key, item in tlist.items():
                # 标签名称: 音乐[3][599]、时尚[15][6]、生活[36][10]
                tag_name_id_count = f"{item['name']}[{item['tid']}][{item['count']}]"
                tags_list.append(tag_name_id_count)

        # 提取其他信息
        for index in json_data['data']['list']['vlist']:
            author = index['author']
            title = index['title']
            # 评论类型(安全获取 content_type)
            copyright_type = {
                '1': '原创',
            }.get(index['copyright'], index['copyright'])  # 如果不在映射中则保持原值

            charge_type = {
                True: '是',
                False: '否',
            }.get(index['is_charging_arc'], index['is_charging_arc'])  # 如果不在映射中则保持原值

            per_group_dict = {
                '作者名称': author,  # 作者
                '当前视频页数': video_page,
                '视频总数': video_total_nums,
                '充电视频数量': charging_video_count,
                '标签[id][数量]': ','.join(tags_list),
                '版权': copyright_type,  # 版权
                '发布时间': ' ' + str(datetime.fromtimestamp(index['created'])),  # 创建时间
                '封面': index['pic'],  # 封面
                'aid': index['aid'],  # aid
                'bvid': index['bvid'],  # bv号
                'mid': index['mid'],  # mid号
                '视频类型': index['typeid'],  # 类型ID
                '视频长度': index['length'],  # 视频长度
                '播放量': index['play'],  # 播放量
                '评论量': index['comment'],  # 评论数量
                '弹幕量': index['video_review'],  # 弹幕数量
                '视频描述': index['description'],  # 视频描述
                '标题': title,  # 标题,
                '是否充电': charge_type,  # 标题,
            }
            current_note_list.append(per_group_dict)

        return total_pages, author, title


    def _batch_save_images(self, image_list: list, author: str, title: str, bilibili_save_path):
        """
        批量保存图片
        :return: 返回图片的保存路径
        """
        image_tasks, all_results = [], []
        # 提取动态信息
        for number, image_url in enumerate(image_list, start=1):
            image_tasks.append({
                'author': author,
                'title': title,
                'image_url': image_url,
                'picture_title': f'{number}_{title}',
                'save_path': bilibili_save_path,
                'number': number,
            })
        # 使用线程池并发下载（根据网络情况调整max_workers)
        with ThreadPoolExecutor(max_workers=5) as executor:
            # 提交所有下载任务
            results = executor.map(
                self._batch_download_images,
                image_tasks,
            )
            # 遍历迭代器，拿到每个任务的返回值
            for save_folder in results:
                all_results.append(save_folder)

            return all_results[0]


    def _batch_download_images(self, tasks: dict):
        """批量下载图片： 返回保存路径"""
        time.sleep(random.randint(1, 4))
        # 生成文件名称: 保存文件夹, 图片文件保存路径, 所有特殊字符, 视频转码路径
        save_folder, picture_file_path, all_removed_char = self.generate_file_name(tasks['author'], tasks['picture_title'], os.path.join(tasks['save_path'], '02_哔哩哔哩图片下载器'), '.png')
        # 更新进度条文本内容
        self.app_root.after(10, lambda: self.update_progress_bar(display_text=f'2. 正在保存图片{tasks["number"]}'))
        # 保存图片
        self.save_image(tasks['image_url'], picture_file_path)
        # 采集成功 +1
        self.collection_successful += 1

        return save_folder


    def save_image(self, image_url: str, image_file_path: str):
        """保存图片"""
        image_content = DownloadTask.get_response(image_url, self.visit_url, '哔哩哔哩cookies', 'bilibili_cookies', self.file_class).content

        # 如果不存在二进制数据就返回
        if not image_content:
            return

        # 保存视频
        with open(image_file_path, 'wb') as f:
            f.write(image_content)

        return image_file_path


    @staticmethod
    def extract_dynamic_information(soup) -> tuple:
        """提取动态信息"""
        # 提取作者标签
        author_tag = soup.select_one('div.opus-module-author__name')
        # 提取作者信息
        author = author_tag.get_text(strip=True) if author_tag else '未提取到作者名称'
        # 直接定位到 div > p > span
        span_tags = soup.select('div.opus-module-content > p > span')
        if span_tags:
            combined_text = ''.join(span.get_text(strip=True) for span in span_tags)
            title = combined_text
        else:
            # 发布日期
            release_date_tag = soup.select_one('div.opus-module-author__pub__text')
            if release_date_tag:
                release_date = release_date_tag.get_text(strip=True)
                title = f'{author}_{release_date}'
            else:
                title = '未提取到标题名称'

        return author, title


    def get_video_info(self, video_link: str):
        """获取视频信息"""
        time.sleep(random.uniform(1.2, 2.2))
        # 获取response
        response = DownloadTask.get_response(video_link, self.visit_url, '哔哩哔哩cookies', 'bilibili_cookies', self.file_class)
        html = response.text
        # 解析数据,得到作者和标题
        author, title = BiliBiliDownload.get_title_and_author(html)
        # 提取视频信息
        info = re.findall('<script>window.__playinfo__=(.*?)</script>', html)[0]
        # json字符串数据转成json字典数据
        json_data = json.loads(info)
        try:
            # 提取视频链接
            video_url = json_data['data']['dash']['video'][0]['base_url']
            # 提取音频链接
            audio_url = json_data['data']['dash']['audio'][0]['base_url']
        except KeyError as e:
            raise KeyNotFoundError('请检查是否拥有观看权限')

        return video_url, audio_url, author, title


    @staticmethod
    def get_title_and_author(html):
        """提取标题和作者"""
        # 作者名称
        author = re.findall('<meta data-vue-meta="true" name="author" content="(.*?)">', html)
        # 提取作者
        extract_author = author[0] if author else '未提取到作者名称'
        # 标题
        # title = re.findall('<meta data-vue-meta="true" name="title" content="(.*?)">', html)
        title = re.findall('<title>(.*?)</title>', html)
        # 提取标题
        extract_title = title[0].split('_哔哩哔哩')[0] if title else '未提取到视频标题'

        return extract_author, extract_title


    @staticmethod
    def generate_file_name(author: str, title: str, bilibili_save_path: str, file_extension: str = None, need_title_folder: bool = False) -> tuple:
        """
        重写子类
        :param author: 作者
        :param title: 标题
        :param bilibili_save_path: 哔哩哔哩保存路径
        :param file_extension: 文件扩展名
        :param need_title_folder: 是否需要标题文件夹
        :return: 保存文件夹, 保存的文件路径, 所有的特殊字符, 转码后的文件路径
        """
        # 返回被去除特殊字符的作者, 标题, 作者文件夹和标题文件夹, 还有所有被移除的特殊字符
        author_name, title_name, author_folder, title_folder, all_removed_char = DownloadTask.generate_file_name(author, title, bilibili_save_path)
        match file_extension:
            case '.mp4':
                # 若不存在则自动创建
                os.makedirs(author_folder, exist_ok=True)
                # 定义文件路径
                video_file_path = os.path.join(author_folder, f'{title_name}.mp4')
                audio_file_path = os.path.join(author_folder, f'{title_name}.mp3')
                video_and_audio_file_path = os.path.join(author_folder, f'{title_name}output.mp4')
                # 处理视频文件的相似命名
                new_video_file_path = DownloadTask.handle_same_file_name(video_and_audio_file_path, title_name, file_extension)

                return author_folder, video_file_path, audio_file_path, new_video_file_path, all_removed_char
            case '.png':
                # 图片文件路径
                picture_file_path = os.path.join(title_folder, f'{title_name}.png')
                # 若不存在则自动创建
                os.makedirs(title_folder, exist_ok=True)
                # 处理图片文件的相似命名
                new_picture_file_path = DownloadTask.handle_same_file_name(picture_file_path, title_name, file_extension)

                return title_folder, new_picture_file_path, all_removed_char
            case '.csv':
                if need_title_folder:
                    # 生成文件名称
                    csv_file_path = os.path.join(title_folder, f'{title_name}.csv')
                    # 若不存在则自动创建
                    os.makedirs(title_folder, exist_ok=True)
                    # 处理csv文件的相似命名
                    new_csv_file_path = DownloadTask.handle_same_file_name(csv_file_path, title_name, file_extension)

                    return title_folder, new_csv_file_path, all_removed_char
                else:
                    # 生成文件名称
                    csv_file_path = os.path.join(author_folder, f'{author_name}.csv')
                    # 若不存在则自动创建
                    os.makedirs(author_folder, exist_ok=True)
                    # 处理csv文件的相似命名
                    new_csv_file_path = DownloadTask.handle_same_file_name(csv_file_path, author_name, file_extension)

                    return author_folder, new_csv_file_path, all_removed_char


    def merge_audio_and_video(self, video_file_path: str, audio_file_path: str, video_and_audio_file_path: str) -> bool:
        """合并音视频"""
        try:
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startupinfo.wShowWindow = subprocess.SW_HIDE
            # ffmpeg合并音视频
            cmd = [self.file_class.ffmpeg_file_path, '-i', video_file_path, '-i', audio_file_path, '-c:v', 'copy', '-c:a', 'aac', '-strict','experimental', video_and_audio_file_path]
            subprocess.run(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                startupinfo=startupinfo,
                creationflags=subprocess.CREATE_NO_WINDOW
            )
            return True
        except FileNotFoundError:
            # 不删除音视频
            return False


class XINPIANCHANGDownload(DownloadTask):
    def __init__(self, app_class):
        super().__init__(app_class)
        self.visit_url = 'https://www.xinpianchang.com/'


    def _download_single_video(self, share_link):
        """
        01.下载新片场单个视频
        share_link: 用户输入的视频链接
        """
        author, title, save_type, save_state, save_folder, all_removed_char, error_message = '', '', '采集视频', '保存失败', '', '', ''
        try:
            # 添加浏览器配置, 返回配置变量
            co, current_settings_dict = BrowserSettings.add_browser_configuration(self.file_class, self.all_settings_option_dict)
            # 需要读取的列表
            need_read_list = [('新片场保存路径', 'xinpianchang_save_path')]
            # 获取保存路径
            xinpianchang_save_path = self.file_class.read_config_file(self.file_class.app_settings_config, self.file_class.app_settings_path, need_read_list)[0]
            # 调用自动化浏览器
            driver = BrowserSettings.launch_browser(co, '', share_link)
            # 随机休眠
            time.sleep(random.uniform(0.5, 2.2))
            # 更新进度条
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='1. 正在提取视频信息'))
            # 获取视频链接
            video_url = driver.ele('xpath: //div[@class="xpcplayer-video-wrap"]/video').attr('src')
            # 获取作者名称
            author = driver.ele('xpath: //span[@class="xpcplayer-author-follow-name"]').text
            # 获取标题名称
            title = driver.ele('xpath: //span[@class="xpcplayer-title"]').text
            # 提取成功后,判断是否关闭浏览器
            if current_settings_dict['close_browser_option'].get():
                driver.quit()
            # 生成文件名称: 保存文件夹, 视频文件保存路径, 所有特殊字符, 视频转码路径
            save_folder, video_file_path, all_removed_char = XINPIANCHANGDownload.generate_file_name(author, title, os.path.join(xinpianchang_save_path, '01_新片场视频下载器'), '.mp4')
            # 更新进度条
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='2. 正在获取response'))
            # 获取response
            response = XINPIANCHANGDownload.get_response(video_url, self.visit_url, '新片场cookies', 'xinpianchang_cookies', self.file_class)
            # 保存视频, 传入字典解包 返回下载结果
            download_result = self.save_video(video_file_path, response)
            if download_result:
                # 下载成功后, 是否打开文件夹
                if current_settings_dict['open_folder_option'].get():
                    # 打开保存路径_作者文件夹
                    os.startfile(save_folder)
                # 重新赋值保存状态, 保存路径
                save_state = '保存成功'
        except (InvalidIndexError, KeyNotFoundError, DataPacketRetrieveFailed, BrowserPortConflict, BrowserPathWrong, UserFolderNotExist, Exception) as e:
            error_message = str(e)
        finally:
            # 将执行结果通知主线程
            self.app_class.handle_thread_result(error=error_message, save_state=save_state)

        return author, title, share_link, save_type, save_state, save_folder, all_removed_char, error_message


    @staticmethod
    def generate_file_name(author: str, title: str, xpc_save_path: str, file_extension: str = None, need_title_folder: bool = False) -> tuple:
        """
        重写子类
        :param author: 作者
        :param title: 标题
        :param xpc_save_path: 新片场保存路径
        :param file_extension: 文件扩展名
        :param need_title_folder: 是否需要标题文件夹
        :return: 保存文件夹, 保存的文件路径, 所有的特殊字符, 转码后的文件路径
        """
        # 返回被去除特殊字符的作者, 标题, 作者文件夹和标题文件夹, 还有所有被移除的特殊字符
        author_name, title_name, author_folder, title_folder, all_removed_char = DownloadTask.generate_file_name(author, title, xpc_save_path)
        match file_extension:
            case '.mp4':
                # 视频文件路径
                video_file_path = os.path.join(author_folder, f'{title_name}.mp4')
                # 若不存在则自动创建
                os.makedirs(author_folder, exist_ok=True)
                # 处理视频文件的相似命名
                new_video_file_path = DownloadTask.handle_same_file_name(video_file_path, title_name, file_extension)

                return author_folder, new_video_file_path, all_removed_char


    @staticmethod
    def get_response(url: str, visit_url: str, cookies_section: str, cookies_key: str, file_class, params=None):
        """
        获取response
        url: 视频链接
        visit_url: 访问网页的链接
        cookies_key: 读取的cookies的键
        file_class: File类
        """
        # 读取cookies列表
        need_read_list = [(cookies_section, cookies_key), ('User', 'user-agent')]
        # 读取cookies和user_agent
        read_cookies, user_agent = file_class.read_config_file(file_class.cookies_config, file_class.cookies_file_path, need_read_list)

        headers = {
            'user-agent': user_agent,
            'referer': visit_url,
            "Range": "bytes=0-"
        }
        # 转成python列表
        cookies_list = ast.literal_eval(read_cookies)
        # 将 cookies_list 转换为 requests 可用的 cookies 字典
        cookies_dict = {cookie['name']: cookie['value'] for cookie in cookies_list}

        response = requests.get(url=url, headers=headers, cookies=cookies_dict)

        return response



class KSDownload(DownloadTask):
    def __init__(self, app_class):
        super().__init__(app_class)
        self.visit_url = 'https://www.kuaishou.com/new-reco' 
        # 弹幕输出窗口函数
        self.display_barrage_window = self.app_class.app_class.display_barrage_window


    def _download_single_video(self, share_link):
        """
        01.下载快手单个视频
        share_link: 用户输入的视频链接
        """
        author, title, save_type, save_state, save_folder, all_removed_char, error_message = '', '', '采集视频', '保存失败', '', '', ''
        try:
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='1. 正在配置浏览器'))
            # 添加浏览器配置, 返回配置变量
            co, current_settings_dict = BrowserSettings.add_browser_configuration(self.file_class, self.all_settings_option_dict)
            # 需要读取的列表
            need_read_list = [('快手保存路径', 'ks_save_path')]
            # 获取保存路径
            ks_save_path = self.file_class.read_config_file(self.file_class.app_settings_config, self.file_class.app_settings_path, need_read_list)[0]
            # 调用自动化浏览器
            driver = BrowserSettings.launch_browser(co, '', share_link)
            # 随机休眠
            time.sleep(random.uniform(0.5, 2.2))
            # 更新进度条
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='2. 正在提取视频信息'))
            # 直接在浏览器里执行 JS，返回这个对象
            ks_data = driver.run_js('return window.__APOLLO_STATE__;')
            # 作者
            extract_author = jsonpath(ks_data, '$..[?(@.__typename == "VisionVideoDetailAuthor")].name')
            author = extract_author[0] if extract_author else '空'
            # 标题
            extract_title = jsonpath(ks_data, "$..caption")
            title = extract_title[0] if extract_title else '空'
            # 视频链接
            url_list = jsonpath(ks_data, '$..adaptationSet..representation[*].url')
            video_url = url_list[0] if url_list else '空'
            # 提取成功后,判断是否关闭浏览器
            if current_settings_dict['close_browser_option'].get():
                driver.quit()
            # 生成文件名称: 保存文件夹, 视频文件保存路径, 所有特殊字符, 视频转码路径
            save_folder, video_file_path, all_removed_char = KSDownload.generate_file_name(author, title, os.path.join(ks_save_path, '01_快手视频下载器'), '.mp4')
            # 更新进度条
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='3. 正在获取response'))
            # 获取response
            response = DownloadTask.get_response(video_url, self.visit_url, '快手cookies', 'ks_cookies', self.file_class)
            # 保存视频, 传入字典解包 返回下载结果
            download_result = self.save_video(video_file_path, response)
            if download_result:
                # 下载成功后, 是否打开文件夹
                if current_settings_dict['open_folder_option'].get():
                    # 打开保存路径_作者文件夹
                    os.startfile(save_folder)
                # 重新赋值保存状态, 保存路径
                save_state = '保存成功'
        except (InvalidIndexError, KeyNotFoundError, DataPacketRetrieveFailed, BrowserPathWrong, UserFolderNotExist, Exception) as e:
            error_message = str(e)
        finally:
            # 将执行结果通知主线程
            self.app_class.handle_thread_result(error=error_message, save_state=save_state)

        return author, title, share_link, save_type, save_state, save_folder, all_removed_char, error_message


    @staticmethod
    def generate_file_name(author: str, title: str, ks_save_path: str, file_extension: str = None) -> tuple:
        """
        重写子类
        :param author: 作者
        :param title: 标题
        :param ks_save_path: 快手保存路径
        :param file_extension: 文件扩展名
        :return: 保存文件夹, 保存的文件路径, 所有的特殊字符, 转码后的文件路径
        """
        # 返回被去除特殊字符的作者, 标题, 作者文件夹和标题文件夹, 还有所有被移除的特殊字符
        author_name, title_name, author_folder, title_folder, all_removed_char = DownloadTask.generate_file_name(author, title, ks_save_path)
        match file_extension:
            case '.mp4':
                # 视频文件路径
                video_file_path = os.path.join(author_folder, f'{title_name}.mp4')
                # 若不存在则自动创建
                os.makedirs(author_folder, exist_ok=True)
                # 处理视频文件的相似命名
                new_video_file_path = DownloadTask.handle_same_file_name(video_file_path, title_name, file_extension)

                return author_folder, new_video_file_path, all_removed_char



class AigeiwangDownload(DownloadTask):
    def __init__(self, app_class):
        super().__init__(app_class)
        self.visit_url = 'https://www.aigei.com/'
        # 弹幕输出窗口函数
        self.display_barrage_window = self.app_class.app_class.display_barrage_window


    def _download_single_audio(self, share_link):
        """
        01.下载爱给网音频文件
        share_link: 用户输入的音频链接
        """
        author, title, save_type, save_state, save_folder, all_removed_char, error_message = '', '', '采集音频文件', '保存失败', '', '', ''
        try:
            # 需监听的api
            listening = 'aud/mp3/'
            # 更新进度条文本内容
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='1. 正在配置浏览器'))
            # 添加浏览器配置, 返回配置变量
            co, current_settings_dict = BrowserSettings.add_browser_configuration(self.file_class, self.all_settings_option_dict)
            # 需要读取的列表
            need_read_list = [('爱给网保存路径', 'agw_save_path')]
            # 获取保存路径
            agw_save_path = self.file_class.read_config_file(self.file_class.app_settings_config, self.file_class.app_settings_path, need_read_list)[0]
            # 调用自动化浏览器
            driver = BrowserSettings.launch_browser(co, listening, share_link)
            # 随机休眠
            time.sleep(random.uniform(0.5, 2.2))
            # 更新进度条
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='2. 正在提取视频信息'))
            # 点击
            driver.ele('xpath://span[@class="audio-player-btn"]').click()

            # 等待数据包加载
            resp = driver.listen.wait(timeout=5)
            if not resp:
                raise DataPacketRetrieveFailed('数据包加载失败')
            # 提取文件标题
            title = re.findall('<title>(.*?)</title>', driver.html)[0]
            # 获取当前日期
            author = datetime.now().strftime('%Y-%m-%d')
            # 获取真实 URL
            mp3_url = resp.url
            # 提取成功后,判断是否关闭浏览器
            if current_settings_dict['close_browser_option'].get():
                driver.quit()
            # 生成文件名称: 保存文件夹, 视频文件保存路径, 所有特殊字符, 视频转码路径
            save_folder, audio_file_path, all_removed_char = AigeiwangDownload.generate_file_name(author, title, os.path.join(agw_save_path, '01_爱给网下载器'), '.mp3')
            # 更新进度条
            self.app_root.after(0, lambda: self.update_progress_bar(display_text='3. 正在获取response'))
            # 获取response
            response = DownloadTask.get_response(mp3_url, self.visit_url, '爱给网cookies', 'agw_cookies', self.file_class)
            # 保存视频, 传入字典解包 返回下载结果
            download_result = self.save_video(audio_file_path, response)
            if download_result:
                # 下载成功后, 是否打开文件夹
                if current_settings_dict['open_folder_option'].get():
                    # 打开保存路径_作者文件夹
                    os.startfile(save_folder)
                # 重新赋值保存状态, 保存路径
                save_state = '保存成功'
        except (InvalidIndexError, KeyNotFoundError, DataPacketRetrieveFailed, BrowserPathWrong, UserFolderNotExist, Exception) as e:
            error_message = str(e)
        finally:
            # 将执行结果通知主线程
            self.app_class.handle_thread_result(error=error_message, save_state=save_state)

        return author, title, share_link, save_type, save_state, save_folder, all_removed_char, error_message


    @staticmethod
    def generate_file_name(author: str, title: str, agw_save_path: str, file_extension: str = None) -> tuple:
        """
        重写子类
        :param author: 作者
        :param title: 标题
        :param agw_save_path: 爱给网保存路径
        :param file_extension: 文件扩展名
        :return: 保存文件夹, 保存的文件路径, 所有的特殊字符, 转码后的文件路径
        """
        # 返回被去除特殊字符的作者, 标题, 作者文件夹和标题文件夹, 还有所有被移除的特殊字符
        author_name, title_name, author_folder, title_folder, all_removed_char = DownloadTask.generate_file_name(author, title, agw_save_path)
        match file_extension:
            case '.mp3':
                # 音频文件路径
                audio_file_path = os.path.join(author_folder, f'{title_name}.mp3')
                # 若不存在则自动创建
                os.makedirs(author_folder, exist_ok=True)
                # 处理音频文件的相似命名
                new_audio_file_path = DownloadTask.handle_same_file_name(audio_file_path, title_name, file_extension)

                return author_folder, new_audio_file_path, all_removed_char
