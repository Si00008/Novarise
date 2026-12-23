# -*- coding: utf-8 -*-
"""后端访问封装。

只用标准库 urllib，不引第三方 HTTP 库——桌面版要打包成 exe，依赖越少越好。

后端接口（与网页版 game.js 完全同一套）：
  GET  /api/hello                       连通性
  GET  /api/get_game_data?game=xxx      游戏数据（maimai 需 X-Mx-ReqToken）
  POST /api/chat                        AI 聚合
"""
import json
import urllib.request
import urllib.parse
import urllib.error

# 网页版线上后端（game.js 第 20 行），设置页可改成本地 127.0.0.1:8080
DEFAULT_API_BASE = "https://si00008-novarise-api.ms.show"

# 2026-12-23 改（R233）：GAME_LABELS / fetch_game 随游戏模块一起删了。
# 现在这里只剩三件通用的事：连通性、AI 对话、统一的请求入口。


def _join(base: str, path: str, params: dict = None) -> str:
    base = (base or "").rstrip("/")
    url = base + path
    if params:
        url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v not in (None, "")})
    return url


def fetch_json(base: str, path: str, params: dict = None, headers: dict = None,
               timeout: int = 45, method: str = "GET", payload: dict = None):
    """统一入口。返回 (ok, obj 或 错误文本)。

    不抛异常：所有网络错误都变成 (False, 人话)。
    """
    url = _join(base, path, params)
    hdr = {"Accept": "application/json", "User-Agent": "NovariseDesktop/1.0"}
    if headers:
        hdr.update({k: v for k, v in headers.items() if v})
    body = None
    if payload is not None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        hdr["Content-Type"] = "application/json"

    req = urllib.request.Request(url, data=body, headers=hdr, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            text = resp.read().decode("utf-8", "replace")
            try:
                obj = json.loads(text)
            except json.JSONDecodeError:
                return True, text          # 非 JSON 也原样返回，由页面决定怎么显示
            return True, obj
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = json.loads(e.read().decode("utf-8", "replace")).get("detail", "")
        except Exception:
            pass
        return False, "HTTP %s %s%s" % (e.code, e.reason, (" " + str(detail)) if detail else "")
    except urllib.error.URLError as e:
        return False, "连不上后端：%s" % getattr(e, "reason", e)
    except Exception as e:
        return False, "%s: %s" % (type(e).__name__, e)


def health(base: str):
    return fetch_json(base, "/api/hello", timeout=10)


def chat(base: str, messages: list, model: str = None, timeout: int = 60):
    payload = {"messages": messages}
    if model:
        payload["model"] = model
    return fetch_json(base, "/api/chat", timeout=timeout, method="POST", payload=payload)
