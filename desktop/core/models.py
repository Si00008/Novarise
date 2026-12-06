# -*- coding: utf-8 -*-
"""心理学模型 ↔ 图 的对应表（右上角「!」浮层，2026.12.02 新增）。

一处定义、两处使用：
  · 桌面心情页的「!」——ui/widgets.py 的 HelpPop 用 rich_html() 渲染
  · 桌面导出报告——core/report_html.py 用 pop_html() + script() 渲染

网页端同一张表在 网页版/core/archive.js 的 MODEL_ROWS 里，逐字一致；
改表两边一起改，否则两端浮层会出现对不上的行。

内容来源：网页档案页 archive.html 右上角那张表（用户 2026-11-30 定的口径）。
"""
from urllib.parse import quote

TITLE = "模型 ↔ 图 的对应关系（点击模型名 → 百度百科）"
NOTE = "除开类型占比，其余模块均使用了合适的心理学模型，右上角有对应标注"

# name=模型 / where=用在哪 / what=它解决什么 / chart=对应的图
ROWS = (
    {"name": "峰终定律", "where": "心情·月", "what": "整体印象由最强那一刻和结尾决定",
     "chart": "日历热力图"},
    {"name": "效价-唤醒", "where": "心情·周", "what": "情绪两维：好不好 × 有没有劲",
     "chart": "折线只够画效价，二维要加“精力”"},
    {"name": "进度原则", "where": "待办·逐条", "what": "看得见的小进展比总数更能推动人",
     "chart": "每条一行，实心=已完成"},
    {"name": "目标梯度效应", "where": "待办/rating", "what": "越接近目标投入越猛",
     "chart": "进度条与距下一档差多少"},
    {"name": "损失厌恶", "where": "习惯打卡", "what": "断一天的痛大于连一天的快",
     "chart": "连续格子，断一天留空洞"},
    {"name": "刻意练习", "where": "单曲成长", "what": "在能力边缘练 + 即时反馈",
     "chart": "单曲折线 + 难度带"},
    {"name": "心流", "where": "难度选择", "what": "难度略高于当前最投入",
     "chart": "定数×达成率散点"},
    {"name": "自我决定理论", "where": "习惯标签", "what": "自主 / 胜任 / 归属",
     "chart": "文字标签，不画图"},
)


def link(name: str) -> str:
    """百度百科词条直链；用 search/word 而不是 item，生僻词也能落到结果页。"""
    return "https://baike.baidu.com/search/word?word=" + quote(name, safe="")


def rich_html(px: int = 12) -> str:
    """桌面浮层用：Qt 富文本只认子集，样式全部内联。"""
    style = 'style="font-size:%dpx;color:#333;"' % px
    head = 'style="font-size:%dpx;color:#8892a4;font-weight:500;"' % (px - 1)
    rows = "".join(
        '<tr>'
        '<td %s><a href="%s" style="color:#2f6f95;text-decoration:none;">%s</a></td>'
        '<td %s>%s</td><td %s>%s</td><td %s>%s</td>'
        '</tr>' % (style, link(r["name"]), r["name"], style, r["where"],
                   style, r["what"], style, r["chart"])
        for r in ROWS)
    return (
        '<div style="font-size:%dpx;color:#2f6f95;font-weight:600;margin-bottom:6px;">%s</div>'
        '<table width="100%%" cellspacing="0" cellpadding="3">'
        '<tr><th align="left" %s>模型</th><th align="left" %s>用在哪</th>'
        '<th align="left" %s>它解决什么</th><th align="left" %s>对应的图</th></tr>'
        '%s</table>'
        '<div style="font-size:%dpx;color:#9aa3b4;margin-top:6px;">%s</div>'
    ) % (px + 1, TITLE, head, head, head, head, rows, px - 1, NOTE)


def pop_html() -> str:
    """报告用：与网页端 .pop 结构一致，样式在同文件的 CSS 里。"""
    rows = "".join(
        '<tr><td><a href="%s" target="_blank" rel="noopener">%s</a></td>'
        '<td>%s</td><td>%s</td><td>%s</td></tr>'
        % (link(r["name"]), r["name"], r["where"], r["what"], r["chart"])
        for r in ROWS)
    return (
        '<div class="pop">'
        '<h4>%s</h4>'
        '<table><tr><th>模型</th><th>用在哪</th><th>它解决什么</th><th>对应的图</th></tr>%s</table>'
        '<p class="note">%s</p>'
        '</div>' % (TITLE, rows, NOTE)
    )


# 报告是自包含静态页，悬停 0.5s 的交互只能靠内联脚本；与 archive.html 同一段逻辑
HELP_SCRIPT = """
(function(){
  var helps=document.querySelectorAll('.help');
  for(var i=0;i<helps.length;i++){(function(help){
    var tmr=null;
    help.addEventListener('mouseenter',function(){
      if(tmr){clearTimeout(tmr);}
      tmr=setTimeout(function(){help.classList.add('show');},500);
    });
    help.addEventListener('mouseleave',function(){
      if(tmr){clearTimeout(tmr);tmr=null;}
      help.classList.remove('show');
    });
    var q=help.querySelector('.q');
    if(q){q.addEventListener('click',function(e){
      e.stopPropagation();
      if(tmr){clearTimeout(tmr);tmr=null;}
      help.classList.toggle('show');
    });}
    document.addEventListener('click',function(e){
      if(!help.contains(e.target)){help.classList.remove('show');}
    });
  })(helps[i]);}
})();
"""
