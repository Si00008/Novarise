# -*- coding: utf-8 -*-
"""全局错误兜底。

网页版那套是「顶部黄条 + 本地留 5 条」；桌面版做同样三件事，落点换成本地文件：
  1. 接住未处理异常（主线程 excepthook、线程异常、Qt 槽里抛出的异常）
  2. 写日志 %APPDATA%\\Novarise\\logs\\运行日志.log，超过 200KB 滚动成 运行日志.log.1
  3. 最近 5 条存 errors.json，设置页能翻、能清空
  4. 通过 notified 信号让主窗口顶部黄条亮起来

原则：记错误这件事本身绝不能再抛异常，每个入口都包 try。
"""
import json
import os
import sys
import traceback
import datetime
import threading

from PySide6.QtCore import QObject, Signal

from .appinfo import path_of

MAX_RECENT = 5
LOG_MAX_BYTES = 200 * 1024


def _now() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class ErrorHub(QObject):
    notified = Signal(str)      # 参数是要显示在黄条上的文本

    def __init__(self, parent=None):
        super().__init__(parent)
        self.log_path = path_of("logs", "运行日志.log")
        self.json_path = path_of("errors.json")
        self._log_dir = os.path.dirname(self.log_path)
        os.makedirs(self._log_dir, exist_ok=True)
        self._migrate_old_log()

    def _migrate_old_log(self) -> None:
        """老版本写的是 app.log，第一次启动并到新名字，别在目录里留两份日志。"""
        try:
            old = path_of("logs", "app.log")
            if os.path.exists(old) and not os.path.exists(self.log_path):
                os.replace(old, self.log_path)
        except Exception:
            pass

    # ---------- 日志 ----------
    def _roll_log(self) -> None:
        try:
            if os.path.exists(self.log_path) and os.path.getsize(self.log_path) > LOG_MAX_BYTES:
                bak = self.log_path + ".1"
                if os.path.exists(bak):
                    os.remove(bak)
                os.replace(self.log_path, bak)
        except Exception:
            pass

    def log(self, text: str) -> None:
        try:
            self._roll_log()
            with open(self.log_path, "a", encoding="utf-8", newline="\n") as f:
                f.write(text.rstrip() + "\n")
        except Exception:
            pass

    # ---------- 最近 5 条 ----------
    def list_recent(self) -> list:
        try:
            with open(self.json_path, "r", encoding="utf-8") as f:
                arr = json.load(f)
            return arr if isinstance(arr, list) else []
        except Exception:
            return []

    def _save_recent(self, arr: list) -> None:
        try:
            tmp = self.json_path + ".tmp"
            with open(tmp, "w", encoding="utf-8", newline="\n") as f:
                f.write(json.dumps(arr[:MAX_RECENT], ensure_ascii=False, indent=2))
            os.replace(tmp, self.json_path)
        except Exception:
            pass

    def clear(self) -> None:
        self._save_recent([])

    # ---------- 记录 ----------
    def record(self, kind: str, msg: str, detail: str = "") -> None:
        """kind：报错 / 未处理 / 线程 / 启动。"""
        try:
            stamp = _now()
            self.log("[%s] [%s] %s | %s" % (stamp, kind, msg, detail))
            arr = self.list_recent()
            arr.insert(0, {"t": stamp, "k": kind, "m": str(msg)[:300], "d": str(detail)[:200]})
            self._save_recent(arr)
            self.notified.emit("[%s] %s" % (kind, msg))
        except Exception:
            pass

    # ---------- 安装钩子 ----------
    def install(self) -> None:
        hub = self

        def excepthook(exc_type, exc_value, exc_tb):
            try:
                tb = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
                hub.record("报错", "%s: %s" % (exc_type.__name__, exc_value),
                           tb.strip().splitlines()[-1] if tb.strip() else "")
                hub.log(tb)
            except Exception:
                pass

        sys.excepthook = excepthook

        # Python 3.8+ 线程异常钩子
        def thread_hook(args):
            try:
                hub.record("线程", "%s: %s" % (args.exc_type.__name__, args.exc_value),
                           args.thread.name if args.thread else "")
            except Exception:
                pass

        try:
            threading.excepthook = thread_hook
        except Exception:
            pass
