#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ig_dual_probe.py v2 — 判定 IG feed 端点的 spam 节流挂在 session 还是 IP

⚠️ v1 的判据是错的（2026-09-29 订正）：
   v1 用「裸探无 cookie 得 401」推断"IP 干净、标记挂 session" —— 逻辑漏洞。
   IG 检查顺序是 ①认证 → ②spam；没 cookie 在第①步就 401，走不到 spam 检查。
   所以裸探 401 只能证明"没登录"，证明不了 IP 干净。v1 会得出完全相反的结论。

v2 正确判据：先用 media 端点证明 cookie 有效，再用这枚有效 cookie 探 feed。
   media 端点与 feed 端点不在同一条风控线，被节流时 media 仍 200。

退出码: 0=恢复可全量 / 3=IP级节流(换cookie无效,需换出口IP)
        2=cookie失效 / 4=200非json / 5=未知
用法: python3 ig_dual_probe.py [probe_user]
"""
import json
import sys
import time

import requests

PROXY = {"http": "http://127.0.0.1:10809", "https": "http://127.0.0.1:10809"}
COOKIE_FILE = "/root/.hermes/cookies/instagram_cookies.json"
UA = ("Mozilla/5.0 (Linux; Android 14; Pixel 8 Pro) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/125.0.0.0 Mobile Safari/537.36")
PROBE_USER = sys.argv[1] if len(sys.argv) > 1 else "bagmaster6688"
FEED_EP = "https://www.instagram.com/api/v1/feed/user/%s/username/?count=6" % PROBE_USER

# 用于验证 cookie 是否有效的已知短码（media 端点在节流期仍可用）
VALIDITY_CODE = "Dd1O-ZagnlJ"
_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"


def shortcode_to_id(code):
    n = 0
    for c in code:
        n = n * 64 + _ALPHABET.index(c)
    return n


def headers(csrf=None):
    h = {"User-Agent": UA, "Accept": "*/*", "Accept-Language": "en-US,en;q=0.9",
         "X-IG-App-ID": "936619743392459", "X-Requested-With": "XMLHttpRequest",
         "Referer": "https://www.instagram.com/", "Origin": "https://www.instagram.com"}
    if csrf:
        h["X-CSRFToken"] = csrf
    return h


def build_session():
    """暖 session + 挂 cookie，返回 (session, raw_cookie)"""
    s = requests.Session()
    with open(COOKIE_FILE) as f:
        raw = json.load(f)
    for k, v in raw.items():
        s.cookies.set(k, v, domain=".instagram.com", path="/")
    s.headers.update(headers())
    s.get("https://www.instagram.com/", proxies=PROXY, timeout=30)
    s.headers.update(headers(s.cookies.get("csrftoken") or raw.get("csrftoken", "")))
    return s, raw


def probe_media(s):
    """步骤0：证明 cookie 有效（media 端点不在 feed 的节流线上）"""
    mid = shortcode_to_id(VALIDITY_CODE)
    r = s.get("https://www.instagram.com/api/v1/media/%d/info/" % mid,
              proxies=PROXY, timeout=30)
    if r.status_code == 200:
        try:
            it = r.json()["items"][0]
            return "OK", it.get("play_count")
        except Exception:
            return "200_bad_json", None
    if r.status_code == 401:
        return "REQUIRE_LOGIN", None
    return "HTTP_%d" % r.status_code, None


def probe_feed(s):
    r = s.get(FEED_EP, proxies=PROXY, timeout=30)
    ct = r.headers.get("Content-Type", "")
    if r.status_code == 200 and ("json" in ct or "javascript" in ct):
        try:
            if r.json().get("items"):
                return "OK"
        except Exception:
            pass
        return "200_empty"
    if r.status_code == 400:
        try:
            if r.json().get("spam"):
                return "SPAM"
        except Exception:
            pass
    if r.status_code == 401:
        return "REQUIRE_LOGIN"
    return "HTTP_%d" % r.status_code


def main():
    s, raw = build_session()
    acct = raw.get("sessionid", "").split("%")[0]
    print("cookie 账号: %s" % acct)

    media, play = probe_media(s)
    print("[step0] media 端点 (验 cookie 是否有效) -> %s%s" % (
        media, ("  play_count=%s" % play) if play is not None else ""))
    time.sleep(1.5)

    if media != "OK":
        print("=> cookie 本身无效/失效（media 端点就不通）→ 需重导 cookie")
        return 2

    feed = probe_feed(s)
    print("[step1] feed  端点 (带这枚有效 cookie) -> %s" % feed)

    if feed == "OK":
        print("=> feed 已恢复，可 resume cron / 全量跑")
        return 0
    if feed == "SPAM":
        print("=> cookie 有效但 feed 被 spam 节流")
        print("=> 节流挂在 IP/环境侧，【换 cookie 无效】，只能换出口 IP")
        return 3
    if feed == "REQUIRE_LOGIN":
        print("=> cookie 在 feed 上被拒（401）→ 重导 cookie")
        return 2
    if feed == "200_empty":
        print("=> 200 但无 items，可能账号无公开数据，换个 probe_user 再试")
        return 5
    print("=> 未知情况: %s，人工看响应体" % feed)
    return 5


if __name__ == "__main__":
    sys.exit(main())
