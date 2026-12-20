# -*- coding: utf-8 -*-
"""应用元信息与路径。

改版本号只改这里：VERSION 是桌面版自己的版本，DATA_VERSION 是数据结构版本，
后者必须和网页版 modules/life/app.js 里的 DATA_VERSION 保持一致，否则导出的
备份网页读不懂。
"""
import json
import os

APP_NAME = "冉星"
APP_EN = "Novarise"
APP_TITLE = "冉星 Novarise"

# 桌面版版本号：四段，与网页版 2.x 是两条线，不要求同步
#   0.0.0000  新建文件夹，还跑不起来
#   1.0.0000  做出来能用了，但是毛坯
#   1.0.1000  LCU 已成功接入，进入测试阶段
#   后四位每完成一轮改动 +1 或 +N（当前 1.0.1072 = 第 72 轮：搬运版正文改空壳——正文一个数据字段都不留，
#   全量只进信封；导入按「信封→钥匙→签名→拉黑」判，钥匙验过即授权该设备；搬运版签不成就不出文件）
VERSION = "1.0.1072"
BUILD_DATE = "2026-12-21"

# 数据结构版本：网页版 app.js 第 270 行为 '2.4.12'
DATA_VERSION = "2.4.12"


def data_home() -> str:
    """默认数据目录：%APPDATA%\\Novarise，程序升级不覆盖这里。"""
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "Novarise")
    os.makedirs(d, exist_ok=True)
    return d


def data_root() -> str:
    """数据落地目录。

    2026.12.02 新增（台账 R11）：默认仍是 %APPDATA%\\Novarise，但用户可以在
    设置页把它指到别的盘 / 同步盘。这个值存在 settings.json 的 data_dir，
    而 settings.json 本身始终留在默认目录——否则「配置文件跟着数据走」
    会变成鸡生蛋：不知道配置在哪，就找不到数据在哪。
    """
    try:
        cfg_path = os.path.join(data_home(), "settings.json")
        with open(cfg_path, "r", encoding="utf-8") as f:
            obj = json.load(f)
        p = str(obj.get("data_dir") or "").strip()
        if p:
            os.makedirs(p, exist_ok=True)
            return p
    except Exception:
        pass
    return data_home()


def path_of(*parts) -> str:
    p = os.path.join(data_home(), *parts)
    parent = os.path.dirname(p)
    if parent:
        os.makedirs(parent, exist_ok=True)
    return p
