# -*- coding: utf-8 -*-
"""AI 对话页。

走的是自家后端 /api/chat（后端里是 LiteLLM 聚合多模型），不是前端直连，
所以 Key 配在后端，桌面端不用存密钥。
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QTextBrowser, QTextEdit, QHBoxLayout

from ui.base import BasePage
from core.api import chat
from ui.async_task import run_async


class AiPage(BasePage):
    title = "AI 对话"

    def build(self):
        self.messages = []

        _, c = self.card()
        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(True)
        self.view.setMinimumHeight(320)
        self.view.setPlaceholderText("还没有对话")
        c.addWidget(self.view)

        self.state = QLabel("")
        self.state.setObjectName("Dim")
        c.addWidget(self.state)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.inp = QTextEdit()
        self.inp.setPlaceholderText("问点什么…  （Ctrl+Enter 发送）")
        self.inp.setFixedHeight(74)
        row.addWidget(self.inp, 1)

        b = self.primary_btn("发送")
        b.setFixedHeight(74)
        b.clicked.connect(self.send)
        row.addWidget(b)
        c.addLayout(row)

        tip = self.dim("后端地址在设置页里改；线上下不来时先用本地 127.0.0.1:8080。")
        c.addWidget(tip)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Return and (e.modifiers() & Qt.ControlModifier):
            self.send()
            return
        super().keyPressEvent(e)

    def _render(self):
        html = []
        for m in self.messages:
            if m["role"] == "user":
                html.append('<p style="margin:8px 0;"><b>我：</b>%s</p>' % self._esc(m["content"]))
            else:
                html.append('<p style="margin:8px 0;color:#4B5563;"><b>冉星：</b>%s</p>' % self._esc(m["content"]))
        self.view.setHtml("".join(html) if html else "")
        self.view.verticalScrollBar().setValue(self.view.verticalScrollBar().maximum())

    @staticmethod
    def _esc(s: str) -> str:
        return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                .replace("\n", "<br>"))

    def send(self):
        text = self.inp.toPlainText().strip()
        if not text:
            return
        base = self.ctx.config.get("api_base")
        self.messages.append({"role": "user", "content": text})
        self.inp.clear()
        self._render()
        self.state.setText("正在思考…")
        payload = list(self.messages)

        run_async(lambda: chat(base, payload), self.on_ok, self.on_fail)

    def on_fail(self, err: str):
        self.state.setText("失败")
        self.messages.append({"role": "assistant", "content": "请求失败：" + err})
        self._render()

    def on_ok(self, data):
        self.state.setText("")
        content = ""
        if isinstance(data, dict):
            # 兼容 OpenAI 风格与 {reply: "..."} 两种返回
            if isinstance(data.get("choices"), list) and data["choices"]:
                c0 = data["choices"][0]
                content = ((c0.get("message") or {}).get("content")) or c0.get("text") or ""
            elif data.get("reply"):
                content = data["reply"]
            elif data.get("content"):
                content = data["content"]
            else:
                content = str(data)[:1500]
        else:
            content = str(data)
        self.messages.append({"role": "assistant", "content": content or "（空回复）"})
        self._render()

    def refresh(self):
        pass
