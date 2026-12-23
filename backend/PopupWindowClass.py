from tkinter import messagebox


class PopupWindow:
    """创建弹窗类"""
    @staticmethod
    def popup_showwarning(title: str, message: str, parent_frame=None):
        """弹窗警告"""
        return messagebox.showwarning(title, message, parent=parent_frame)


    @staticmethod
    def popup_showinfo(title: str, message: str, parent_frame):
        """弹窗提示"""
        return messagebox.showinfo(title, message, parent=parent_frame)


    @staticmethod
    def popup_showerror(title: str, message: str, parent_frame):
        """弹窗报错"""
        return messagebox.showerror(title, message, parent=parent_frame)


    @staticmethod
    def popup_askokcancel(title: str, message: str, parent_frame):
        """弹窗询问是否取消"""
        return messagebox.askokcancel(title, message, parent=parent_frame)
