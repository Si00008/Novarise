# -*- coding: utf-8 -*-
"""本机设置：只管「跟这台电脑有关」的东西。

和数据分开存，是因为它们不该跟着账号/备份走：
  · 后端地址、各种 Token   —— 换了机器要重填，不该进备份
  · 窗口大小、主题          —— 属于这台机器的偏好
用户的数据（待办、打卡、心情）在 data.json，由 storage.py 管。
"""
import json
import os

from .appinfo import path_of
from .api import DEFAULT_API_BASE

DEFAULTS = {
    "api_base": DEFAULT_API_BASE,
    "dc_user_id": "",
    "dark": False,
    "theme_color": "#6CB4EE",
    "win_w": 1180,
    "win_h": 780,
    # 更新源：GitHub Pages 的托管目录，清单和安装包都放那儿
    "update_url": "https://si00008.github.io/Novarise/release/update.json",
    "auto_update_check": True,  # 启动后自动看一眼有没有新版本（只查不装）
    "last_update_check": "",   # 上次自动检查的时间戳，隔 24 小时才再查一次
    # 数据落地目录：留空 = 默认 %APPDATA%\Novarise；填了就按这里存 data.json 和快照
    "data_dir": "",
}


class Config:
    def __init__(self):
        self.path = path_of("settings.json")
        self.d = dict(DEFAULTS)
        self.load()

    def load(self) -> None:
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                obj = json.load(f)
            if isinstance(obj, dict):
                for k in DEFAULTS:
                    if k in obj:
                        self.d[k] = obj[k]
        except Exception:
            pass
        # 老版本的 settings.json 会把默认值整份写盘，那时 update_url 是空串。
        # 不迁移的话，升级上来的机器永远停在「不检查更新」。空串一律按出厂地址补齐——
        # 想关掉自动检查请关设置页那个勾选，别再靠清空地址。
        if not str(self.d.get("update_url") or "").strip():
            self.d["update_url"] = DEFAULTS["update_url"]

    def save(self) -> bool:
        try:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(self.d, ensure_ascii=False, indent=2))
            os.replace(tmp, self.path)
            return True
        except Exception:
            return False

    def get(self, key):
        return self.d.get(key, DEFAULTS.get(key))

    def set(self, key, value) -> None:
        self.d[key] = value
        self.save()
