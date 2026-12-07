# -*- coding: utf-8 -*-
"""桌面版自己的更新日志（版本变化），和运行日志分开两个文件、两个入口。

两个日志都放用户数据目录，名字一眼能分清：
  %APPDATA%\\Novarise\\logs\\运行日志.log   —— 运行时出错/异常流水（程序自己写）
  %APPDATA%\\Novarise\\更新日志.md          —— 版本改了什么（本模块维护）

更新日志首次运行自动写成文件；以后升版本，若文件里还没有当前版本段落，自动补一段。
"""
import os

from .appinfo import VERSION, BUILD_DATE, path_of

# 内置的当前版本段落，也是首次生成文件的全部内容
SEED = """# 冉星 桌面版 · 更新日志

只记软件本身的版本变化，不掺项目决策。每条不超过 75 字，一个版本最多 5 条。

## {ver} · {date}

- 对局席位图里本方 5 席能点了：点一下进这名队友的档案，Esc 或返回键回席位图
- 档案给名字、等级、段位、LP，加近 10 场逐场：英雄、胜负、KDA、补刀、时长、时间
- 每场按这场的数算 0-10 分（S/A/B/C），页面写明是本地估算、不是官方评分
- 同一人 60 秒内不重复拉；换人重拉，也有颗「重新拉取」手动刷新
- 对手战绩这一版不接：点了没反应，等真机验证客户端给不给
- 对局视图入口不变：常态页「查看对局 ›」，对局页「‹ 回到游戏数据」
""".format(ver=VERSION, date=BUILD_DATE)


def user_path() -> str:
    """更新日志落在用户数据目录根下，和 logs\\ 并列。"""
    return path_of("更新日志.md")


def ensure() -> str:
    p = user_path()
    try:
        if not os.path.exists(p):
            with open(p, "w", encoding="utf-8", newline="\n") as f:
                f.write(SEED)
            return p
        with open(p, encoding="utf-8") as f:
            text = f.read()
        if ("## %s" % VERSION) not in text:
            # 升版本了，把这个版本的段落接在后面；只留当前版本那段，别重复历史
            block = SEED.split("\n## ", 1)[1]
            with open(p, "a", encoding="utf-8", newline="\n") as f:
                f.write("\n## " + block + "\n")
    except Exception:
        pass
    return p


def read_text() -> str:
    p = ensure()
    try:
        with open(p, encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        return "读不到更新日志：%s\n（路径：%s）" % (e, p)


def latest_block(max_items: int = 3) -> str:
    """取最新一个版本号 + 前几条改动，给设置页当摘要。

    段落是按版本往后追加的，最新的一段在文件末尾。原来从第一个「## 」开始读，
    升过一次版本就永远停在最老的那版——这里改成取最后一段。
    """
    lines = [l.strip() for l in read_text().splitlines()]
    idx = [i for i, l in enumerate(lines) if l.startswith("## ")]
    if not idx:
        return "还没有记录"
    start = idx[-1]
    out = [lines[start][3:]]
    for l in lines[start + 1:]:
        if l.startswith("## "):
            break
        if l.startswith("- "):
            out.append("· " + l[2:])
            if len(out) > max_items:
                break
    return "\n".join(out)
