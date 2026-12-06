# -*- coding: utf-8 -*-
"""心情词表：用形容词代替表情包。

2026.12.02 新增（台账 R10）。依据是心理学里常用的罗素环形模型
（Russell circumplex model of affect）：任何情绪都能落在
「效价（喜欢 / 厌恶）× 唤醒（激动 / 平静）」这张二维图上。

这里是 3×3 共九组，每组三个词，程度由轻到重：
    好／中／差 × 高／中／低唤醒
同一个「开心」因此分出舒心、开心、雀跃三档，比一个 🙂 准得多，
回看历史时也能说清当时到底是什么状态。

数据形状（与网页版逐字一致）：
    mood["YYYY-MM-DD"] = {
        "word": "开心", "valence": "好", "arousal": "中",
        "intensity": 2, "emoji": "🙂", "note": "…"
    }
emoji 字段保留不删：网页版的日历圆点、旧备份都还认它。
"""

# 每一组：key / 效价 / 唤醒 / 三个词（轻→重）/ 对应的旧表情
MOOD_LEVELS = [
    {"key": "good-high",  "valence": "好", "arousal": "高", "words": ["来劲", "兴奋", "狂喜"], "emoji": "🥳"},
    {"key": "good-mid",   "valence": "好", "arousal": "中", "words": ["舒心", "开心", "雀跃"], "emoji": "🙂"},
    {"key": "good-low",   "valence": "好", "arousal": "低", "words": ["放松", "安宁", "惬意"], "emoji": "😌"},
    {"key": "plain-high", "valence": "中", "arousal": "高", "words": ["警觉", "忙碌", "紧绷"], "emoji": "😐"},
    {"key": "plain-mid",  "valence": "中", "arousal": "中", "words": ["平稳", "平常", "平淡"], "emoji": "😐"},
    {"key": "plain-low",  "valence": "中", "arousal": "低", "words": ["慵懒", "放空", "困倦"], "emoji": "😴"},
    {"key": "bad-high",   "valence": "差", "arousal": "高", "words": ["烦躁", "恼火", "愤怒"], "emoji": "😡"},
    {"key": "bad-mid",    "valence": "差", "arousal": "中", "words": ["失落", "沮丧", "难过"], "emoji": "😔"},
    {"key": "bad-low",    "valence": "差", "arousal": "低", "words": ["疲惫", "无力", "消沉"], "emoji": "😢"},
]

AROUSAL_ORDER = ["高", "中", "低"]
VALENCE_ORDER = ["好", "中", "差"]
INTENSITY_LABEL = ["轻", "中", "重"]

# 旧数据只有表情时，按这张表反查一个最接近的词；查不到就留空，不硬猜
EMOJI_TO_WORD = {
    "😄": "开心", "🥳": "狂喜", "🙂": "舒心", "😌": "安宁",
    "😐": "平常", "😔": "失落", "😢": "难过", "😡": "愤怒", "😴": "困倦",
}

WORD_INDEX = {}
for _lv in MOOD_LEVELS:
    for _i, _w in enumerate(_lv["words"]):
        WORD_INDEX[_w] = {
            "valence": _lv["valence"],
            "arousal": _lv["arousal"],
            "intensity": _i + 1,
            "emoji": _lv["emoji"],
            "key": _lv["key"],
        }

# ------------------------------------------------------------------
# 2026.12.02 新增（R17）：心情页只摆一排 7 个常用词，每个词配自己的 emoji。
# 27 词的九宫格信息量大但选起来慢，用户要的是「一眼挑一个」。
# MOOD_LEVELS 保留不删：旧数据反查、报告里的效价/唤醒说明还要用。
# 网页版 modules/life/app.js 的 MOOD_PICKS 是同一条表，两端逐字一致。
# ------------------------------------------------------------------
PICK_WORDS = [
    {"word": "兴奋", "emoji": "🤩", "valence": "好", "arousal": "高", "intensity": 3},
    {"word": "开心", "emoji": "😄", "valence": "好", "arousal": "中", "intensity": 2},
    {"word": "平静", "emoji": "🙂", "valence": "好", "arousal": "低", "intensity": 1},
    {"word": "平淡", "emoji": "😐", "valence": "中", "arousal": "中", "intensity": 1},
    {"word": "烦躁", "emoji": "😤", "valence": "差", "arousal": "高", "intensity": 2},
    {"word": "失落", "emoji": "😔", "valence": "差", "arousal": "中", "intensity": 2},
    {"word": "疲惫", "emoji": "😪", "valence": "差", "arousal": "低", "intensity": 2},
]
PICK_INDEX = {p["word"]: p for p in PICK_WORDS}

# 自己写的词没有固定情绪坐标，统一挂这个 emoji，日历圆点、历史卡片才有的显示
CUSTOM_EMOJI = "✍️"
CUSTOM_HINT = "或自己写一句，如：累但踏实"
CUSTOM_MAX = 12

SCIENCE_NOTE = (
    "心情记两个维度就够：效价（好受还是难受）× 唤醒（激动还是平静），"
    "这是心理学常用的罗素环形模型。一排七个是最常用的状态，"
    "对不上就自己写一句，比硬挑一个准。"
)


def pick_info(word: str) -> dict:
    """常用词按 PICK_WORDS 取坐标，其余回落 27 词表；都没有返回空字典。"""
    if word in PICK_INDEX:
        p = PICK_INDEX[word]
        return {"valence": p["valence"], "arousal": p["arousal"],
                "intensity": p["intensity"], "emoji": p["emoji"]}
    return WORD_INDEX.get(word, {})


def emoji_of_entry(entry) -> str:
    """取一条心情记录该显示的 emoji：新记录直接存了，自写的用 ✍️。"""
    if not isinstance(entry, dict):
        return ""
    e = str(entry.get("emoji") or "").strip()
    if e:
        return e
    w = str(entry.get("word") or "").strip()
    if w:
        return pick_info(w).get("emoji", CUSTOM_EMOJI)
    return ""


def word_of_entry(entry) -> str:
    """从一条心情记录里取出词；老记录只有 emoji 时按对照表兜一个。"""
    if not isinstance(entry, dict):
        return ""
    w = str(entry.get("word") or "").strip()
    if w:
        return w
    e = str(entry.get("emoji") or "").strip()
    return EMOJI_TO_WORD.get(e, "")
