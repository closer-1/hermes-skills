#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
JP 站调研两个原子工具（2026-09-28 实测可用）

  python3 jp_fetch.py search "キーワード" [页码...]     # Yahoo Japan 搜索（JP 唯一稳定引擎）
  python3 jp_fetch.py fetch  <url> [name] [chromebot]  # 抓页面，403 自动换 Googlebot UA 重试

环境纪律（重要）：
  * 本机无公网直连 —— 所有请求必须走 --proxy http://127.0.0.1:10809
  * Python 3.6 —— 不要用 subprocess.run(capture_output=True, text=True)，会 TypeError
  * 依赖：只用标准库 + curl
"""
import html
import os
import re
import subprocess
import sys
import urllib.parse

PROXY = os.environ.get("LOCAL_PROXY", "http://127.0.0.1:10809")
UA_CHROME = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
             "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36")
UA_GOOGLEBOT = "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"

# Yahoo 自家/噪音域名，结果里必须剔掉
NOISE = re.compile(
    r"(search\.yahoo\.co\.jp|chat\.yahoo\.co\.jp|yahoo\.co\.jp|lycorp\.co\.jp|"
    r"r\.search|rd\.yahoo|promo\.yahoo|topics\.shopping\.yahoo|support\.yahoo-net)", re.I)


def curl(url, out, ua=UA_CHROME, extra=None):
    """返回 (status, size, path)；status 形如 '200|398463'"""
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    cmd = ["curl", "-s", "--max-time", "40", "--proxy", PROXY, "-A", ua,
           "-H", "Accept-Language: ja,en;q=0.9", "-L", "-o", out,
           "-w", "%{http_code}|%{size_download}", url]
    if extra:
        cmd[1:1] = extra
    r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       universal_newlines=True)
    return r.stdout.strip(), out


def fetch(url, name=None, chrome_only=False):
    """抓单个页面。403 → 自动换 Googlebot UA 重试（每份写不同文件，便于校验 title）。"""
    name = name or re.sub(r"[^A-Za-z0-9]+", "_", url)[-60:]
    st, p1 = curl(url, "/tmp/pages/%s.chrome.html" % name)
    if st.startswith("2"):
        return st, p1
    if chrome_only:
        return st, p1
    st2, p2 = curl(url, "/tmp/pages/%s.gbot.html" % name, ua=UA_GOOGLEBOT)
    return st2, p2


def title(p):
    try:
        h = open(p, errors="ignore").read()
    except Exception:
        return "?"
    m = re.search(r"<title>(.*?)</title>", h, re.S)
    t = re.sub(r"\s+", " ", m.group(1)).strip() if m else "?"
    return ("⚠️CF挑战页? " + t) if "Just a moment" in t or "Attention Required" in t else t


def plain(p):
    h = open(p, errors="ignore").read()
    t = re.sub(r"<script.*?</script>", " ", h, flags=re.S)
    t = re.sub(r"<style.*?</style>", " ", t, flags=re.S)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    t = re.sub(r"[ \t\u3000]+", " ", t)
    return h, re.sub(r"\n\s*\n+", "\n", t)


PRICE = re.compile(r"(?:¥|￥)\s?[0-9][0-9,]{2,7}|[0-9][0-9,]{2,7}\s?円")


def prices(p, span=110, limit=20):
    """去重后的价格上下文片段（按前 55 字去重，否则导航/推荐位会刷屏）"""
    _, t = plain(p)
    seen, out = set(), []
    for m in PRICE.finditer(t):
        frag = re.sub(r"\s+", " ", t[max(0, m.start() - span):m.end() + 30]).strip()
        k = frag[:55]
        if k in seen:
            continue
        seen.add(k)
        out.append(frag[:190])
        if len(out) >= limit:
            break
    return out


def search(q, page=1):
    """Yahoo Japan 搜索。判活：返回 ~400KB 才是真结果，<50KB 视为被挡。"""
    url = "https://search.yahoo.co.jp/search?p=%s&ei=UTF-8&b=%d" % (
        urllib.parse.quote(q), (page - 1) * 10 + 1)
    out = "/tmp/ys_%s_%d.html" % (abs(hash(q)), page)
    st, _ = curl(url, out)
    h = open(out, errors="ignore").read()
    res, seen = [], set()
    for m in re.finditer(r'<a[^>]+href="(https?://[^"]+)"[^>]*>(.*?)</a>', h, re.S):
        u = html.unescape(m.group(1))
        t = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", m.group(2)))).strip()
        if NOISE.search(u) or len(t) < 4:
            continue
        base = u.split("?")[0]
        if base in seen:
            continue
        seen.add(base)
        res.append((t, base))
    return st, len(h), res


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    mode = sys.argv[1]
    if mode == "search":
        for q in sys.argv[2:]:
            st, n, res = search(q)
            print("#" * 76)
            print("Q: %s   [%s, html=%d, hits=%d]" % (q, st, n, len(res)))
            if n < 50000:
                print("   ⚠️ 返回体过小 —— 判定被挡，换关键词或改用 Naver")
            for t, u in res[:20]:
                print("   -", t[:100])
                print("     ", u[:140])
    elif mode == "fetch":
        url = sys.argv[2]
        name = sys.argv[3] if len(sys.argv) > 3 else None
        chrome_only = len(sys.argv) > 4 and sys.argv[4] == "chromebot"
        st, p = fetch(url, name, chrome_only)
        print("status=%s  title=%s  file=%s" % (st, title(p)[:110], p))
        for x in prices(p):
            print("   PRICE:", x)
