# -*- coding: utf-8 -*-
"""开机自启 / 后台守望开关。

为什么要它：用户要的效果是「我一开英雄联盟，冉星自己就起来了」。
这需要一个常驻的小尾巴（Novarise.exe --watch），它不占窗口，只每 3 秒看一眼
客户端进程，出现了就去把主程序拉起来。把这条命令写进注册表 Run 项，
开机就自动在后台待命。

只写当前用户（HKCU），不碰系统级设置，不用管理员。
"""
import os
import sys
import winreg

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "NovariseWatch"


def _command() -> str:
    """打包后是 exe 自己；源码运行时用 python + main.py。"""
    if getattr(sys, "frozen", False):
        return '"%s" --watch' % sys.executable
    py = sys.executable
    pyw = py.replace("python.exe", "pythonw.exe")
    if os.path.exists(pyw):
        py = pyw
    main_py = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "main.py")
    return '"%s" "%s" --watch' % (py, main_py)


def is_enabled() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ) as k:
            value, _ = winreg.QueryValueEx(k, VALUE_NAME)
            return bool(value)
    except OSError:
        return False


def enable() -> bool:
    try:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, VALUE_NAME, 0, winreg.REG_SZ, _command())
        return True
    except OSError:
        return False


def disable() -> bool:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            winreg.DeleteValue(k, VALUE_NAME)
        return True
    except FileNotFoundError:
        return True
    except OSError:
        return False
