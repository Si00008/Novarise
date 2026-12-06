# -*- coding: utf-8 -*-
"""异步任务小工具。

联网请求（游戏数据、AI 对话）必须离开主线程，否则窗口会假死。
用线程池 + 信号把结果送回主线程，页面只关心「拿到结果后怎么画」。
"""
from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal


class _Signals(QObject):
    ok = Signal(object)
    fail = Signal(str)


# 存活任务表：见 run_async 里的说明
_KEEP = []


class _Task(QRunnable):
    def __init__(self, fn, signals: _Signals):
        super().__init__()
        self.fn = fn
        self.signals = signals

    def run(self):
        try:
            result = self.fn()
            # 约定：函数返回 (ok, payload)
            if isinstance(result, tuple) and len(result) == 2 and isinstance(result[0], bool):
                if result[0]:
                    self.signals.ok.emit(result[1])
                else:
                    self.signals.fail.emit(str(result[1]))
            else:
                self.signals.ok.emit(result)
        except Exception as e:
            self.signals.fail.emit("%s: %s" % (type(e).__name__, e))


def run_async(fn, on_ok, on_fail=None) -> None:
    """fn 返回 (True, data) 或 (False, 错误文本)。"""
    sig = _Signals()
    sig.ok.connect(on_ok)
    if on_fail:
        sig.fail.connect(on_fail)
    task = _Task(fn, sig)
    # 必须留引用：信号对象若被回收，回调会静默丢失，甚至跨线程 emit 到死对象上直接崩进程
    _KEEP.append((sig, task))
    if len(_KEEP) > 200:
        del _KEEP[:100]
    QThreadPool.globalInstance().start(task)
