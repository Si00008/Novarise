# -*- coding: utf-8 -*-
"""主题：一套 QSS，浅色 / 深色可切，主题色可改。

为什么用 QSS 而不是手搓样式：Qt 的样式表接近 CSS，改外观不用碰布局，
和你网页那套 .css 的心智是一致的。
"""
import os
import sys


def _asset(rel: str) -> str:
    """取 assets 下的资源绝对路径。源码跑取源码目录，打包后取解包目录。"""
    for base in (getattr(sys, "_MEIPASS", ""),
                 os.path.dirname(os.path.dirname(os.path.abspath(__file__)))):
        if not base:
            continue
        p = os.path.join(base, "assets", rel)
        if os.path.isfile(p):
            return p.replace("\\", "/")
    return ""


CHECK_ICON = _asset("勾选.png")

LIGHT = {
    "bg": "#F4F6FA",
    "card": "#FFFFFF",
    "border": "#E3E8EF",
    "text": "#1F2937",
    "text2": "#6B7280",
    "text3": "#9CA3AF",
    "hover": "#EAF2FB",
    "input": "#FFFFFF",
    "danger": "#C0453E",
    # 【2026.12.06 A44】胜负配色：前景色与整行底色，两个主题各一套，页面只从这里取
    # 【2026.12.18 R201】底色加深：BP 战绩表的胜/负整行在浅色底上几乎看不出是「带」，
    # 底色压深一档（白卡对比 1.10 → 1.21 / 1.14 → 1.32），文字同步加深，
    # 胜负文字与底色的对比都从 3.12 / 4.41 提到 5.11 / 5.02（AA 正文要 4.5）。
    "win": "#126F4A",
    "lose": "#A8332D",
    "win_bg": "#D8EFE1",
    "lose_bg": "#FAD9D5",
}

DARK = {
    "bg": "#161A22",
    "card": "#1F2530",
    "border": "#2E3746",
    "text": "#E8EDF5",
    "text2": "#9BA6B8",
    "text3": "#6B7789",
    "hover": "#26303F",
    "input": "#232B38",
    "danger": "#E06C75",
    # 【2026.12.18 R201】同浅色：底色往同色相再压一档，色更实、跟卡片底差得更开；
    # 负场的字提亮一档，免得压深底色后红字糊住（5.72 / 4.41 → 5.28 / 5.14）
    "win": "#3DBE8B",
    "lose": "#E88088",
    "win_bg": "#1B3A2F",
    "lose_bg": "#44242A",
}

_TEMPLATE = """
QWidget {{
    background: {bg};
    color: {text};
    font-family: "Microsoft YaHei UI", "Microsoft YaHei", sans-serif;
    font-size: 13px;
}}
QLabel {{ background: transparent; }}
QLabel#H1 {{ font-size: 20px; font-weight: 600; }}
QLabel#H2 {{ font-size: 15px; font-weight: 600; }}
QLabel#Muted {{ color: {text2}; }}
QLabel#Dim {{ color: {text3}; font-size: 12px; }}
/* 【2026.12.18 增】打卡三态：达标 / 点过未达标 / 没点（没点继续用 #Dim） */
QLabel#Ok {{ color: {primary}; font-weight: 600; }}
QLabel#Soft {{ color: {text2}; }}
/* 三态那枚状态点：颜色只在这里定，深浅色与主题色切换自动跟上
   达标=主题色实心、点过未达标=次要灰实心（相当于网页 opacity .42 的淡点）、没点=边线色空心 */
QLabel#DotOk {{ color: {primary}; font-size: 13px; }}
QLabel#DotSoft {{ color: {text3}; font-size: 13px; }}
QLabel#DotNone {{ color: {border}; font-size: 13px; }}
/* 【2026.12.18 增，台账 R198】设置页头像预览框：圆角方形 + 细边，
   和网页端 .avatar-preview-sm 同一族观感；桌面这边多两点——点一下看大图、
   图片可以直接拖进来。悬停只换描边，不换底色，免得像一颗按钮抢焦点 */
QLabel#AvatarBox {{
    background: {input};
    border: 1px solid {border};
    border-radius: 14px;
    font-size: 24px;
    font-family: "Segoe UI Emoji", "Microsoft YaHei UI";
}}
QLabel#AvatarBox:hover {{ border-color: {primary}; }}

QFrame#Card {{
    background: {card};
    border: 1px solid {border};
    border-radius: 12px;
}}
QFrame#Side {{
    background: {card};
    border: none;
    border-right: 1px solid {border};
    border-radius: 0;
}}
QFrame#Sep {{ background: {border}; max-height: 1px; min-height: 1px; border: none; }}

QPushButton {{
    background: {card};
    border: 1px solid {border};
    border-radius: 8px;
    padding: 6px 14px;
    color: {text};
}}
QPushButton:hover {{ background: {hover}; border-color: {primary}; }}
QPushButton:pressed {{ background: {border}; }}
QPushButton:disabled {{ color: {text3}; border-color: {border}; }}
QPushButton#Primary {{
    background: {primary}; border: 1px solid {primary}; color: #FFFFFF; font-weight: 600;
}}
QPushButton#Primary:hover {{ background: {primary_dark}; border-color: {primary_dark}; }}
QPushButton#Ghost {{ background: transparent; border: 1px solid transparent; color: {text2}; padding: 4px 8px; }}
QPushButton#Ghost:hover {{ color: {primary}; border-color: transparent; }}

QLineEdit, QTextEdit, QComboBox, QSpinBox, QDateEdit {{
    background: {input};
    border: 1px solid {border};
    border-radius: 8px;
    padding: 6px 10px;
    color: {text};
    selection-background-color: {primary};
}}
QLineEdit:focus, QTextEdit:focus, QComboBox:focus {{ border-color: {primary}; }}
QComboBox::drop-down {{ border: none; width: 18px; }}

QListWidget {{
    background: transparent;
    border: none;
    outline: none;
    padding: 6px;
}}
QListWidget::item {{
    padding: 9px 12px;
    border-radius: 8px;
    color: {text2};
    margin-bottom: 2px;
}}
QListWidget::item:selected {{ background: {hover}; color: {primary}; font-weight: 600; }}
QListWidget::item:hover {{ background: {hover}; }}

QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {border}; border-radius: 5px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {text3}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollBar:horizontal {{ height: 0; }}

QTableWidget {{
    background: {card};
    border: 1px solid {border};
    border-radius: 8px;
    gridline-color: {border};
}}
QHeaderView::section {{
    background: {bg};
    color: {text2};
    border: none;
    border-bottom: 1px solid {border};
    padding: 6px;
}}
QTableWidget::item {{ padding: 4px; }}
QTableWidget::item:selected {{ background: {hover}; color: {primary}; }}

QCheckBox {{ color: {text}; spacing: 6px; background: transparent; }}
QRadioButton {{ background: transparent; }}
QCheckBox::indicator {{ width: 15px; height: 15px; border: 1px solid {border}; border-radius: 4px; background: {input}; }}
QCheckBox::indicator:checked {{ background: {primary}; border-color: {primary}; {check_rule} }}
QCheckBox::indicator:hover {{ border-color: {primary}; }}

/* 2026.12.02 新增：心情词表、历史小卡、日期框（R08/R09/R10） */
QFrame#MoodGroup {{ background: {bg}; border: 1px solid {border}; border-radius: 10px; }}
QFrame#MiniCard {{ background: {input}; border: 1px solid {border}; border-radius: 10px; }}
QFrame#MoodBlank {{ background: transparent; border: none; }}
QPushButton#MoodWord {{
    background: {input}; border: 1px solid {border}; border-radius: 12px;
    padding: 3px 10px; font-size: 13px; color: {text};
}}
QPushButton#MoodWord:hover {{ border-color: {primary}; color: {primary}; }}
QPushButton#MoodWord:checked {{
    background: {primary}; border-color: {primary}; color: #FFFFFF; font-weight: 600;
}}
QPushButton#DateField {{
    background: {input}; border: 1px solid {border}; border-radius: 8px;
    padding: 6px 12px; color: {text}; text-align: left;
}}
QPushButton#DateField:hover {{ border-color: {primary}; }}

/* 2026.12.06 新增：今日页合并版（R85）/ 待办卡片（R19）/ 打卡 ±1（R20）
   数值、分段按钮、条目卡片这三样在今日、待办、打卡三页都要用，统一放这里 */
QLabel#Num {{ font-size: 19px; font-weight: 600; color: {text}; }}
QPushButton#Seg {{
    background: {input}; border: 1px solid {border}; border-radius: 7px;
    padding: 4px 12px; color: {text2};
}}
QPushButton#Seg:hover {{ border-color: {primary}; color: {primary}; }}
QPushButton#Seg:checked {{
    background: {primary}; border-color: {primary}; color: #FFFFFF; font-weight: 600;
}}
QFrame#TodoCard {{ background: {input}; border: 1px solid {border}; border-radius: 10px; }}
QFrame#TodoCard:hover {{ border-color: {primary}; }}
QFrame#TodoCard[done="true"] {{ background: {bg}; }}
QProgressBar {{
    background: {border}; border: none; border-radius: 5px;
}}
QProgressBar::chunk {{ background: {primary}; border-radius: 5px; }}
QPushButton#Plus {{
    background: {input}; border: 1px solid {border}; border-radius: 7px;
    padding: 0px; color: {text2}; font-size: 14px; font-weight: 600;
}}
QPushButton#Plus:hover {{ border-color: {primary}; color: {primary}; }}
QTextEdit#Note {{ border: 1px dashed {border}; border-radius: 10px; background: {input}; }}

/* 2026.12.07 新增（R149 待办分组 / R150 打卡常识流）
   待办不再是单日一列，改成日期分组块：组块自己不画重边框，靠底色分层，
   免得一屏里套三层框（页卡 → 组 → 条目卡）。 */
QFrame#TodoGroup {{ background: {bg}; border: 1px solid {border}; border-radius: 12px; }}

/* 打卡常识卡片：两列网格里的一格，比 TodoCard 更松，标题两行不挤 */
QFrame#KbCard {{ background: {input}; border: 1px solid {border}; border-radius: 12px; }}
QFrame#KbCard:hover {{ border-color: {primary}; }}
QLabel#KbTitle {{ font-size: 14px; font-weight: 600; color: {text}; }}
QLabel#KbMeta {{ font-size: 11px; color: {text2}; }}
QLabel#KbSum {{ font-size: 12px; color: {text2}; }}

/* 2026.12.08 新增（R164）打卡推送记录浮窗（多推 / 喜欢）
   贴右侧固定，点一下收成「★ N」小标；底色用 card 压过下面的常识卡，浮起来才看得出是浮层 */
QFrame#MarkPanel {{ background: {card}; border: 1px solid {border}; border-radius: 12px; }}
QLabel#MarkTitle {{ font-size: 12px; font-weight: 600; color: {text}; }}
/* 计数做成小药丸：挂在标题右侧当角标，别裸奔一个数字 */
QLabel#MarkCount {{
    background: {hover}; border: 1px solid {border}; border-radius: 9px;
    color: {primary_dark}; font-size: 11px; font-weight: 700; padding: 0px 5px;
}}
QLabel#MarkRow {{ font-size: 11px; color: {text2}; }}
/* 2026.12.08 三次改（1.0.1039）：记录里带链接与删除 */
QFrame#MarkCard {{ background: transparent; border: none; }}
QLabel#MarkGlyph {{ font-size: 11px; font-weight: 700; color: {primary_dark}; }}
QLabel#MarkLink {{ font-size: 10px; color: {text3}; }}
QLabel#MarkLink:hover {{ color: {primary_dark}; }}
QPushButton#MarkDel {{
    background: transparent; border: none; color: {text3};
    font-size: 12px; font-weight: 700; padding: 0px;
}}
QPushButton#MarkDel:hover {{ color: {danger}; }}
QLabel#MarkHint {{ font-size: 10px; color: {text3}; }}
QPushButton#MarkTab {{
    background: {card}; border: 1px solid {border}; border-radius: 14px;
    color: {primary_dark}; font-size: 11px; font-weight: 700; padding: 0px 10px;
}}
QPushButton#MarkTab:hover {{ border-color: {primary}; color: {primary_dark}; }}

/* 右键菜单：2026.12.08 二次改（1.0.1038）。系统默认的灰色菜单跟冉星的白卡 + 淡蓝
   选中态完全不搭，这里统一成卡片底、圆角、悬停淡蓝。QMenu 的圆角要靠 padding
   撑出来，没 padding 的话选中块会顶到边框直角上。 */
QMenu {{
    background: {card}; border: 1px solid {border}; border-radius: 10px;
    padding: 6px; font-size: 12px;
}}
QMenu::item {{
    background: transparent; color: {text};
    padding: 8px 26px 8px 12px; border-radius: 7px;
}}
QMenu::item:selected {{ background: {hover}; color: {primary_dark}; }}
QMenu::item:disabled {{ color: {text3}; }}
QMenu::separator {{ height: 1px; background: {border}; margin: 5px 8px; }}
QMenu::right-arrow {{ width: 8px; height: 8px; }}

/* 回到顶部：只在滚动超过一屏半时出现，悬在右下、压住内容但不吃点击 */
QPushButton#ToTop {{
    background: {card}; border: 1px solid {border}; border-radius: 18px;
    color: {text2}; font-size: 15px; font-weight: 700; padding: 0px;
}}
QPushButton#ToTop:hover {{ border-color: {primary}; color: {primary}; }}

QToolTip {{ background: {card}; color: {text}; border: 1px solid {border}; padding: 4px; }}
QStatusBar {{ background: {card}; color: {text2}; border-top: 1px solid {border}; }}

/* 2026.12.02 新增：右上角「!」与模型对照浮层（心情页 / 报告同一口径） */
QPushButton#HelpQ {{
    background: {input}; border: 1px solid {border}; border-radius: 13px;
    color: {primary}; font-size: 14px; font-weight: 700; padding: 0px;
}}
QPushButton#HelpQ:hover {{ border-color: {primary}; }}
QFrame#HelpPop {{
    background: {card}; border: 1px solid {border}; border-radius: 12px;
}}

/* 2026.12.02 新增：日历浮层（R36），替代 QCalendarWidget 的原生 Windows 皮肤 */
QFrame#DatePop {{
    background: {card}; border: 1px solid {border}; border-radius: 14px;
}}
QPushButton#CalTitle {{
    background: transparent; border: 1px solid transparent; border-radius: 6px;
    color: {text}; font-size: 15px; font-weight: 600; padding: 3px 10px;
}}
QPushButton#CalTitle:hover {{ background: {hover}; color: {primary}; }}
QLineEdit#CalTitleEdit {{
    background: {input}; border: 1px solid {primary}; border-radius: 6px;
    padding: 2px 8px; font-size: 13px; color: {text};
}}
QPushButton#CalNav {{
    background: transparent; border: none; border-radius: 6px;
    color: {text2}; font-size: 16px; padding: 0px;
}}
QPushButton#CalNav:hover {{ background: {hover}; color: {primary}; }}
QLabel#CalHead {{ color: {text3}; font-size: 11px; background: transparent; }}
QPushButton#CalDay {{
    background: transparent; border: 1px solid transparent; border-radius: 10px;
    color: {text}; font-size: 13px; padding: 0px;
}}
QPushButton#CalDay:hover {{ background: {hover}; color: {primary}; border-color: transparent; }}
QPushButton#CalDay[out="true"] {{ color: {text3}; }}
QPushButton#CalDay[wday="true"] {{ color: {text2}; }}
QPushButton#CalDay[today="true"] {{
    border: 1px solid {primary}; color: {primary}; font-weight: 600;
}}
QPushButton#CalDay[sel="true"] {{
    background: {primary}; border: 1px solid {primary}; color: #FFFFFF; font-weight: 600;
}}

/* 2026.12.02 新增：确认弹窗（R38），替代 QMessageBox 的系统皮肤 */
QFrame#ConfirmCard {{
    background: {card}; border: 1px solid {border}; border-radius: 14px;
}}
QLabel#ConfirmTitle {{ font-size: 16px; font-weight: 600; color: {text}; }}
QLabel#ConfirmText {{ font-size: 13px; color: {text2}; }}
QPushButton#Danger {{
    background: {danger}; border: 1px solid {danger}; color: #FFFFFF; font-weight: 600;
}}
QPushButton#Danger:hover {{ background: {danger_dark}; border-color: {danger_dark}; }}
"""


def _shift(hex_color: str, amount: int) -> str:
    """把主题色压暗一点，用于按钮悬停态。"""
    try:
        h = hex_color.lstrip("#")
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
        r, g, b = [max(0, min(255, c + amount)) for c in (r, g, b)]
        return "#%02X%02X%02X" % (r, g, b)
    except Exception:
        return hex_color


def contrast_ratio(fg: str, bg: str) -> float:
    """算两色的 WCAG 对比度（1.0 ~ 21.0）。用来判断「胜负两字压在整行底色上」够不够看清：
    正文要求 >= 4.5，大字/粗字最低 3.0。自检里直接用它挡回归，别靠眼睛。"""
    def _lum(hex_color: str) -> float:
        h = hex_color.lstrip("#")
        ch = [int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
        ch = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in ch]
        return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2]

    a, b = _lum(fg), _lum(bg)
    hi, lo = max(a, b), min(a, b)
    return round((hi + 0.05) / (lo + 0.05), 2)


def qss(theme_color: str = "#6CB4EE", dark: bool = False) -> str:
    palette = dict(DARK if dark else LIGHT)
    palette["primary"] = theme_color or "#6CB4EE"
    palette["primary_dark"] = _shift(palette["primary"], -28)
    palette["danger_dark"] = _shift(palette["danger"], -28)
    # 勾选态的白勾：QSS 画不出对号，只能给一张白勾 PNG；资源缺失时退回纯色块，
    # 不写死一条空 url()，否则 Qt 会整条规则判无效、连底色都不上
    palette["check_rule"] = ('image: url("%s");' % CHECK_ICON) if CHECK_ICON else ""
    return _TEMPLATE.format(**palette)


# 黄条：全局错误提示（ErrBar）与新版本提示（UpdateBar）共用一套配色，两种主题都用高对比的琥珀色
BAR_QSS = """
QFrame#ErrBar, QFrame#UpdateBar {
    background: #FFF4CC; border: none; border-bottom: 1px solid #E5D089; border-radius: 0;
}
QFrame#ErrBar[dark="true"], QFrame#UpdateBar[dark="true"] {
    background: #3D300F; border-bottom: 1px solid #5A4720;
}
QLabel#ErrBarText, QLabel#UpdateBarText { color: #6B4E00; background: transparent; }
QFrame#ErrBar[dark="true"] QLabel#ErrBarText,
QFrame#UpdateBar[dark="true"] QLabel#UpdateBarText { color: #F1DC96; }
"""
