import os
import time
from DrissionPage import ChromiumPage, ChromiumOptions
from .CatchExceptionClass import AccountNotLogged, WorksIsEmpty, BrowserPortConflict, BrowserPathWrong, UserFolderNotExist
import random
# 导入浏览器错误库
from DrissionPage.errors import BrowserConnectError




class BrowserSettings:
    """浏览器配置"""
    @staticmethod
    def launch_browser(co, listening: str, url: str):
        """启动浏览器"""
        try:
            # 打开谷歌
            driver = ChromiumPage(addr_or_opts=co)
            # 开启监听
            driver.listen.start(listening)
            # 获取网址
            driver.get(url)
        except BrowserConnectError as e:
            raise BrowserPortConflict('端口冲突, 请切换浏览器端口')

        return driver


    @staticmethod
    def add_browser_configuration(file_class, all_settings_option_dict: dict):
        """添加浏览器配置"""
        # 先读取程序设置，并判断当前选项
        current_settings_dict = file_class.judgment_current_option(all_settings_option_dict)

        # 需要读取的列表
        need_read_list = [('浏览器启动路径', 'browser_launch_path'), ('有头模式', 'whether_head'), ('用户文件夹路径', 'storage_user_folder_path'), ('浏览器启动端口', 'browser_launch_port'), ('是否静音', 'whether_mute')]

        # 读取配置
        browser_launch_path, head_mode, user_folder_path, browser_launch_port, whether_mute = file_class.read_config_file(file_class.browser_settings_config, file_class.browser_settings_path, need_read_list)

        # 判断浏览器启动路径和用户文件夹是否存在
        if not browser_launch_path or not os.path.isfile(os.path.expandvars(browser_launch_path)):
            raise BrowserPathWrong('未找到可用的浏览器，请安装 Chrome 或 Edge，或在设置里手动指定浏览器路径')

        co = ChromiumOptions()
        # 把指定浏览器路径传入co
        co.set_browser_path(browser_launch_path)
        # 切换用户浏览器目录
        co.set_user_data_path(user_folder_path)
        # 使用指定浏览器端口
        co.set_local_port(browser_launch_port)
        # 把有头/无头传入co
        if head_mode == 'False':
            co.headless()
        # 设置初始窗口大小
        co.set_argument('--window-size', '1000, 800')
        # 设置启动时最大化
        # co.set_argument('--start-maximized')
        # 静音
        if whether_mute == 'True':
            co.mute(True)

        return co, current_settings_dict


    @staticmethod
    def close_login_window(driver, css_element: str):
        """关闭登录窗口"""
        is_click = driver.wait.eles_loaded(css_element, timeout=2)
        # 如果元素存在就点击
        if is_click:
            driver.ele(css_element).click()
            return True
        return False


    @staticmethod
    def check_account_whether_login(driver, css_element: str):
        # 是否存在作品
        is_exist_ = driver.wait.eles_loaded(css_element, timeout=2)
        if is_exist_:
            find_word = driver.ele(css_element, timeout=1)
            # 检查是否存在该元素
            if find_word.text == '登录':
                raise AccountNotLogged('请登录账号后重试获取')


    @staticmethod
    def find_element(driver, close_window, find_barrage_icon, click_barrage_list):
        """查找元素"""
        while True:
            # 若存在登录窗口则关闭
            BrowserSettings.close_login_window(driver, close_window)
            # 休眠
            time.sleep(random.uniform(0.8, 1.5))
            is_exist = driver.wait.eles_loaded(find_barrage_icon, 2)
            if is_exist:
                # 尝试点击元素
                driver.ele(find_barrage_icon).click()
                break
            else:
                driver.refresh()  # 刷新页面
                time.sleep(1)
        # 点击元素
        time.sleep(random.uniform(0.8, 1.2))
        is_exist = driver.wait.eles_loaded(click_barrage_list, 2)
        if is_exist:
            # 尝试点击元素
            driver.ele(click_barrage_list).click()


    @staticmethod
    def whether_exist_works(driver, find_element: str):
        """
        检查作品是否存在
        find_element: 查找目标元素
        text: 提示词
        """
        # 是否存在作品
        is_exist = driver.wait.eles_loaded(find_element, timeout=5)
        if is_exist:
            # 如果存在才点击
            find_word = driver.ele(find_element, timeout=1)
            # 检查是否存在该元素
            match find_word.text:
                case '私密账号':
                    raise WorksIsEmpty('当前账号为私密状态')
                case '暂无内容':
                    raise WorksIsEmpty('当前账号内容为空')
                case '暂无评论':
                    raise WorksIsEmpty('当前视频评论区为空')
                case '评论(0)':
                    raise WorksIsEmpty('当前图文评论区为空')


    @staticmethod
    def scrolling_page(driver: ChromiumPage, stop_element: str, pop_word: str, scroll_element: str = None):
        """
        滚动页面
        :param driver:             浏览器对象
        :param stop_element:       停止滚动元素
        :param pop_word:           停止词
        :param scroll_element:     滚动元素
        """
        if not scroll_element:
            # 定位元素向下滚动到底
            while True:
                js_code = f"document.documentElement.scrollTop = document.documentElement.scrollHeight * {1000}"
                driver.run_js(js_code)
                time.sleep(1.5)
                try:
                    # 尝试定位指定元素
                    target_element = driver.ele(stop_element, timeout=1)

                    if target_element.text == pop_word:
                        break
                except Exception:
                    # 未找到元素继续滚动
                    continue
        else:
            element = driver.ele(scroll_element)
            while True:
                # 滚动到元素底部
                element.scroll.to_bottom()
                # 等待一段时间，让页面有时间加载新内容
                time.sleep(0.5)
                # 尝试定位指定元素
                is_exist = driver.wait.eles_loaded(stop_element, timeout=0.5)
                if is_exist:
                    target_element = driver.ele(stop_element, timeout=0.5)
                    if target_element.text == pop_word:
                        return
                continue
