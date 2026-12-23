class CatchException(Exception):
    """所有自定义异常的根类"""
    pass


class WorksIsEmpty(CatchException):
    """无作品无法向下滚动"""
    ...


class AccountNotLogged(CatchException):
    """账号未登录"""
    ...


class MissingDependency(CatchException):
    """缺少安装依赖"""
    ...


class ResponseFailed(CatchException):
    """获取响应失败"""
    ...


class KeyNotFoundError(CatchException):
    """没找到键"""
    ...


class InvalidIndexError(CatchException):
    """索引越界"""
    ...


class DataPacketRetrieveFailed(CatchException):
    """数据包获取失败"""
    ...


class BrowserPortConflict(CatchException):
    """浏览器端口冲突"""
    ...


class BrowserPathWrong(CatchException):
    """启动浏览器路径不存在"""
    ...


class UserFolderNotExist(CatchException):
    """用户文件夹不存在"""
    ...