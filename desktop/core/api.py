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

GAME_LABELS = {
    "maimai": "舞萌 DX",
    "dancecube": "舞立方",
    "lol": "英雄联盟",
    "lolm": "英雄联盟手游",
}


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


def fetch_game(base: str, game: str, token: str = None, user_id: str = None, timeout: int = 45):
    """拉某个游戏的数据。

    maimai：token 走 X-Mx-ReqToken（Authorization 会被魔搭网关 403）
    dancecube：token 同样走该头，userId 走 query
    其余：不需要凭证
    """
    headers = {}
    params = {"game": game}
    if game == "maimai":
        if not token:
            return False, "未填舞萌 Token，先到设置里填"
        headers["X-Mx-ReqToken"] = token
    elif game == "dancecube":
        if not token or not user_id:
            return False, "舞立方要 Token 和 UserID 两个凭证"
        headers["X-Mx-ReqToken"] = token
        params["userId"] = user_id

    ok, obj = fetch_json(base, "/api/get_game_data", params=params, headers=headers, timeout=timeout)
    if not ok:
        return False, obj
    # 兼容 {code:0, data:{...}} 与直接给对象两种返回
    if isinstance(obj, dict) and isinstance(obj.get("data"), dict):
        return True, obj["data"]
    return True, obj


def chat(base: str, messages: list, model: str = None, timeout: int = 60):
    payload = {"messages": messages}
    if model:
        payload["model"] = model
    return fetch_json(base, "/api/chat", timeout=timeout, method="POST", payload=payload)
