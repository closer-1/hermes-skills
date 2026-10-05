#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""上传入口安全回归测试。
用法: TEST_PASS='<口令>' test_upload_auth.py [host:port]
注意: 最后会触发登录锁定，跑完必须 systemctl restart hermes-upload 清除。
"""
import hashlib
import http.cookiejar
import json
import os
import socket
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HOSTPORT = sys.argv[1] if len(sys.argv) > 1 else "23.27.47.58:8080"
HOST, PORT = HOSTPORT.split(":")
TLS = (os.environ.get("TEST_TLS") == "1") or (len(sys.argv) > 2 and sys.argv[2] == "--tls")
SCHEME = "https" if TLS else "http"
BASE = "%s://%s" % (SCHEME, HOSTPORT)
DEST = "/root/.hermes/uploads"

SSL_CTX = ssl.create_default_context(cafile="/root/.hermes/certs/ca.crt") if TLS else None

env = {}
for ln in open("/root/.hermes/upload.env"):
    if "=" in ln and not ln.startswith("#"):
        k, v = ln.strip().split("=", 1)
        env[k] = v
TOK = env["UPLOAD_TOKEN"]
USER = env["UPLOAD_USER"]
PASS = os.environ.get("TEST_PASS")
if not PASS:
    print("缺 TEST_PASS 环境变量", file=sys.stderr)
    sys.exit(2)
UP = "%s/%s" % (BASE, TOK)
UPLOAD_URL = UP + "/upload"
LOGIN_URL = UP + "/login"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """禁止自动跟随 3xx，才能断言 303 与 Set-Cookie。"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _handlers(*extra):
    hs = [urllib.request.ProxyHandler({})]
    if SSL_CTX is not None:
        hs.append(urllib.request.HTTPSHandler(context=SSL_CTX))
    hs.extend(extra)
    return hs


NO_PROXY = urllib.request.build_opener(*_handlers(NoRedirect))
results = []


def check(name, cond, detail=""):
    results.append((bool(cond), name, str(detail)[:160]))
    print("%s | %s | %s" % ("PASS" if cond else "FAIL", name, str(detail)[:120]))


def get(url, opener=None, headers=None):
    req = urllib.request.Request(url, headers=headers or {})
    try:
        r = (opener or NO_PROXY).open(req, timeout=30)
        return r.status, r.read().decode("utf-8", "replace"), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace"), dict(e.headers)


def post(url, data, opener=None, headers=None):
    h = {"Content-Type": "application/octet-stream"}
    h.update(headers or {})
    req = urllib.request.Request(url, data=data, headers=h, method="POST")
    try:
        r = (opener or NO_PROXY).open(req, timeout=90)
        return r.status, r.read().decode("utf-8", "replace"), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace"), dict(e.headers)


def raw(payload, wait=2.0):
    s = socket.create_connection((HOST, int(PORT)), timeout=20)
    if SSL_CTX is not None:
        s = SSL_CTX.wrap_socket(s, server_hostname=HOST)
    s.sendall(payload)
    time.sleep(wait)
    buf = b""
    try:
        while len(buf) < 32768:
            c = s.recv(8192)
            if not c:
                break
            buf += c
    except Exception:
        pass
    s.close()
    return buf


def status_of(rawbytes):
    return rawbytes.split(b"\r\n", 1)[0].decode("latin-1")


def body_of(rawbytes):
    parts = rawbytes.split(b"\r\n\r\n", 1)
    return parts[1].decode("utf-8", "replace") if len(parts) > 1 else ""


def file_contained(fn, raw_hdr):
    """文件名必须无路径分隔、非隐藏、无 .. 片段，且真实落在上传目录内。"""
    if not fn or "/" in fn or "\\" in fn or fn.startswith(".") or ".." in fn:
        return False, "名字可疑: %r" % fn
    p = os.path.join(DEST, fn)
    if not os.path.exists(p):
        return False, "未落盘: %s" % p
    if os.path.realpath(os.path.dirname(os.path.abspath(p))) != os.path.realpath(DEST):
        return False, "越界: %s" % p
    return True, fn


print("=" * 72)
print("上传入口安全测试 -> %s   (user=%s)" % (BASE, USER))
print("=" * 72)

# ── 1. 门牌（token）与未授权 ──
check("T01 根路径无 token -> 404", get(BASE + "/")[0] == 404)
check("T02 错误 token -> 404", get(BASE + "/deadbeef/")[0] == 404)
c, b, _ = get(UP + "/")
check("T03 未登录 -> 登录页", c == 200 and "请先登录" in b, "code=%s" % c)
check("T04 未登录看不到上传页", "拖文件到这里" not in b)
c, b, _ = post(UPLOAD_URL, b"x" * 100, headers={"X-File-Name": "evil.bin"})
check("T05 未登录上传 -> 401", c == 401, "code=%s %s" % (c, b[:70]))

# ── 2. Cookie 伪造 / 篡改 ──
for hdr, label in [("hs=9999999999.deadbeef", "篡改签名"),
                   ("hs=9999999999", "缺签名"),
                   ("hs=abc.def", "短签名"),
                   ("hs=" + str(int(time.time()) + 9999) + "." + "a" * 64, "未来时间+假签名")]:
    c, b, _ = get(UP + "/", headers={"Cookie": hdr})
    check("T06 Cookie 伪造被拒(%s)" % label, c == 200 and "拖文件到这里" not in b, "code=%s" % c)
r = raw(b"GET /%s/ HTTP/1.1\r\nHost: x\r\nCookie: hs=\xff\xfe\xe4\xb8\xad\r\n\r\n" % TOK.encode())
check("T07 非法字节 Cookie 不崩", " 200 " in status_of(r), status_of(r))

# ── 3. 登录 ──
jar = http.cookiejar.CookieJar()
op = urllib.request.build_opener(*_handlers(urllib.request.HTTPCookieProcessor(jar), NoRedirect))
c, b, h = post(LOGIN_URL, urllib.parse.urlencode({"u": USER, "p": "wrong-pass-1"}).encode())
check("T08 错误口令 -> 303 回 e=1", c == 303 and "e=1" in h.get("Location", ""),
      "code=%s loc=%s" % (c, h.get("Location")))
check("T09 不回显所输口令", "wrong-pass-1" not in b)
c, b, h = post(LOGIN_URL, urllib.parse.urlencode({"u": "root", "p": PASS}).encode())
check("T10 错误用户名 -> e=1", c == 303 and "e=1" in h.get("Location", ""), h.get("Location"))

c, b, h = post(LOGIN_URL, urllib.parse.urlencode({"u": USER, "p": PASS}).encode(), opener=op)
sc = h.get("Set-Cookie", "")
check("T11 正确口令 -> 303 种 Cookie", c == 303 and sc.startswith("hs="), "code=%s" % c)
check("T12 Cookie HttpOnly + SameSite=Strict", "HttpOnly" in sc and "SameSite=Strict" in sc)
if TLS:
    check("T12b HTTPS 下 Cookie 带 Secure", "Secure" in sc, sc[-40:])
    c2, _, h2 = get("http://%s:8080/%s/" % (HOST, TOK))
    check("T12c 明文端口 -> 308 跳 HTTPS",
          c2 == 308 and h2.get("Location", "").startswith("https://"), "%s %s" % (c2, h2.get("Location")))
    c3, _, h3 = post("http://%s:8080/%s/login" % (HOST, TOK),
                     urllib.parse.urlencode({"u": USER, "p": PASS}).encode())
    check("T12d 明文端口不处理口令(仍 308)",
          c3 == 308 and "Set-Cookie" not in h3, "code=%s cookie=%s" % (c3, h3.get("Set-Cookie")))
check("T13 Cookie 限定 Path=/%s/" % TOK, ("Path=/%s/" % TOK) in sc, sc[:110])
cookie_val = ""
for ck in jar:
    if ck.name == "hs":
        cookie_val = ck.value
check("T14 Cookie 已存入会话(供后续请求)", bool(cookie_val), cookie_val[:22] + "...")

c, b, _ = get(UP + "/", opener=op)
check("T15 登录后 -> 上传页", c == 200 and "拖文件到这里" in b, "code=%s" % c)
check("T16 上传页无登录表单", "请先登录" not in b)
c2, _, h2 = get(UP + "/", opener=op)
check("T17 安全响应头 nosniff/X-Frame/CSP", h2.get("X-Content-Type-Options") == "nosniff"
      and h2.get("X-Frame-Options") == "DENY" and bool(h2.get("Content-Security-Policy")),
      "nosniff=%s frame=%s csp=%s" % (h2.get("X-Content-Type-Options"), h2.get("X-Frame-Options"),
                                      (h2.get("Content-Security-Policy") or "")[:40]))

# ── 4. 正常上传 ──
payload = os.urandom(1024 * 1024)
md5 = hashlib.md5(payload).hexdigest()
c, b, _ = post(UPLOAD_URL, payload, opener=op,
               headers={"X-File-Name": urllib.parse.quote("测试视频.mp4")})
try:
    j = json.loads(b)
    p = os.path.join(DEST, j.get("file", ""))
    ok = j.get("ok") and j.get("bytes") == len(payload) and \
        hashlib.md5(open(p, "rb").read()).hexdigest() == md5
    det = "%s md5一致=%s" % (j.get("file"), ok)
except Exception as e:
    ok, det = False, "%s %r" % (b[:80], e)
check("T18 登录后上传 1MB -> 200 且 MD5 一致", c == 200 and ok, det)

# ── 5. 路径穿越 / 危险文件名（编码提交，模拟浏览器 JS） ──
danger = ["../../../../etc/cron.d/evil", "../../root/.ssh/authorized_keys",
          "....//....//etc/passwd", "..%2F..%2Fetc%2Fpasswd", ".bashrc", "..",
          "/etc/passwd", "a\x00b.sh", "shell.php", "x.jsp", "点号..包.mp4"]
bad = []
for d in danger:
    c, b, _ = post(UPLOAD_URL, b"pwn", opener=op,
                   headers={"X-File-Name": urllib.parse.quote(d, safe="")})
    try:
        fn = json.loads(b).get("file", "")
    except Exception:
        fn = ""
    okt, why = file_contained(fn, d)
    if c != 200 or not okt:
        bad.append("%s => %s (%s)" % (d[:26], fn or why, c))
check("T19 编码版危险文件名全部被消毒", not bad, "; ".join(bad) or "11 个全部安全落盘")

# ── 6. 路径穿越（裸 socket，未编码的原始头，模拟恶意客户端） ──
raww = []
for d in [b"../../../../etc/cron.d/evil", b"../../root/.ssh/authorized_keys", b"..\\..\\windows\\x"]:
    req = (b"POST /" + TOK.encode() + b"/upload HTTP/1.1\r\nHost: x\r\nCookie: hs=" +
           cookie_val.encode() + b"\r\nContent-Length: 3\r\nX-File-Name: " + d +
           b"\r\nConnection: close\r\n\r\npwn")
    rb = raw(req)
    try:
        fn = json.loads(body_of(rb)).get("file", "")
    except Exception:
        fn = ""
    okt, why = file_contained(fn, d)
    if not okt:
        raww.append("%r => %s (%s)" % (d, fn or why, status_of(rb)))
check("T20 原始头路径穿越被拦截", not raww, "; ".join(raww) or "3 个全部安全")
check("T21 系统文件未被创建", not os.path.exists("/etc/cron.d/evil"))

# ── 7. 畸形 Content-Length（已登录） ──
req = (b"POST /" + TOK.encode() + b"/upload HTTP/1.1\r\nHost: x\r\nCookie: hs=" + cookie_val.encode() +
       b"\r\nContent-Length: 99999999999\r\nX-File-Name: big.bin\r\nConnection: close\r\n\r\n")
st = status_of(raw(req))
check("T22 已登录+超大 Content-Length -> 413", " 413 " in st, st)

req = (b"POST /" + TOK.encode() + b"/upload HTTP/1.1\r\nHost: x\r\nCookie: hs=" + cookie_val.encode() +
       b"\r\nConnection: close\r\n\r\n")
st = status_of(raw(req))
check("T23 已登录+缺 Content-Length -> 411", " 411 " in st, st)

req = (b"POST /" + TOK.encode() + b"/upload HTTP/1.1\r\nHost: x\r\nCookie: hs=" + cookie_val.encode() +
       b"\r\nContent-Length: abc\r\nConnection: close\r\n\r\n")
st = status_of(raw(req))
check("T24 非法 Content-Length -> 400", " 400 " in st, st)

c, b, _ = post(LOGIN_URL, b"u=a&p=" + b"x" * 9000)
check("T25 超大登录表单 -> 413", c == 413, "code=%s" % c)

# ── 8. 未登录不得触碰上传逻辑 ──
req = (b"POST /" + TOK.encode() + b"/upload HTTP/1.1\r\nHost: x\r\nContent-Length: 99999999999\r\n"
       b"Connection: close\r\n\r\n")
check("T26 未登录超大请求 -> 401(先鉴权后读体)", " 401 " in status_of(raw(req)), status_of(raw(req)))

# ── 9. 爆破对抗：不得存在"被陌生人锁死"的 DoS ──
fails_seen = 0
pen_at = 0
for i in range(1, 9):
    c, b, h = post(LOGIN_URL, urllib.parse.urlencode({"u": USER, "p": "brute-%d" % i}).encode())
    if "e=2" in h.get("Location", ""):
        pen_at = i
    fails_seen += 1
check("T27 连续失败进入慢速模式(有告警)", pen_at > 0, "第 %d 次失败起显示慢速模式" % pen_at)
c, b, h = post(LOGIN_URL, urllib.parse.urlencode({"u": USER, "p": PASS}).encode())
check("T28 ★正确口令在大量失败后仍可登录(无锁死 DoS)",
      c == 303 and "hs=" in h.get("Set-Cookie", ""), "code=%s loc=%s" % (c, h.get("Location")))
c, b, _ = get(UP + "/")
check("T29 未登录仍拿不到上传页", c == 200 and "拖文件到这里" not in b, "code=%s" % c)

# ── 10. 请求走私语义 ──
req = (b"POST /" + TOK.encode() + b"/upload HTTP/1.1\r\nHost: x\r\nCookie: hs=" + cookie_val.encode() +
       b"\r\nContent-Length: 5\r\nContent-Length: 5\r\nConnection: close\r\n\r\nhello")
st = status_of(raw(req))
check("T30 重复 Content-Length -> 400", " 400 " in st, st)

req = (b"POST /" + TOK.encode() + b"/upload HTTP/1.1\r\nHost: x\r\nCookie: hs=" + cookie_val.encode() +
       b"\r\nTransfer-Encoding: chunked\r\nContent-Length: 5\r\nConnection: close\r\n\r\n5\r\nhello\r\n0\r\n\r\n")
st = status_of(raw(req))
check("T31 Transfer-Encoding -> 400", " 400 " in st, st)

req = (b"POST /" + TOK.encode() + b"/upload HTTP/1.1\r\nHost: x\r\nCookie: hs=" + cookie_val.encode() +
       b"\r\nContent-Length: 1_0\r\nConnection: close\r\n\r\nhello")
st = status_of(raw(req))
check("T32 下划线数字 Content-Length -> 400", " 400 " in st, st)

# ── 11. 版本信息与安全头 ──
c, b, h = get(UP + "/")
srv = h.get("Server", "")
check("T33 Server 头不泄露 Python 版本", "Python" not in srv, srv)
check("T34 404/JSON 响应也带安全头 + CSP",
      h.get("X-Content-Type-Options") == "nosniff" and bool(h.get("Content-Security-Policy")),
      "nosniff=%s csp=%s" % (h.get("X-Content-Type-Options"), (h.get("Content-Security-Policy") or "")[:30]))
c, b, h = get(BASE + "/deadbeef/")
check("T35 404 也带 nosniff + CSP", h.get("X-Content-Type-Options") == "nosniff" and
      bool(h.get("Content-Security-Policy")), "csp=%s" % (h.get("Content-Security-Policy") or "")[:28])
check("T36 Permissions-Policy 存在", bool(h.get("Permissions-Policy")), h.get("Permissions-Policy") or "")

# ── 12. 并发许可不得泄漏（BoundedSemaphore 回归）──
import socket as _s
rejected_rounds = []
for rnd in range(3):
    socks = []
    try:
        for _ in range(20):
            try:
                # 用明文端口(8080)做这项测试：TLS 端口在"被拒"时回的是明文 503，
                # 客户端握手会失败、读不到状态码，而并发许可逻辑在同一份 Server 代码里。
                ss = _s.create_connection((HOST, 8080), timeout=6)
                socks.append(ss)
            except Exception:
                pass
        time.sleep(2.0)
        rej = 0
        for ss in socks:
            try:
                ss.settimeout(0.4)
                d = ss.recv(64)
                if d.startswith(b"HTTP/1.1 503"):
                    rej += 1
            except Exception:
                pass
        rejected_rounds.append(rej)
    finally:
        for ss in socks:
            try:
                ss.close()
            except Exception:
                pass
        time.sleep(1.5)
check("T37 并发许可未泄漏(3 轮被拒数量稳定)",
      all(r >= 8 for r in rejected_rounds), "各轮被拒: %s (20 连接 / 上限 8)" % rejected_rounds)

# ── 13. 审计日志 ──
alog = "/root/.hermes/logs/upload_audit.log"
before = os.path.getsize(alog) if os.path.exists(alog) else 0
post(LOGIN_URL, urllib.parse.urlencode({"u": USER, "p": "audit-probe"}).encode())
time.sleep(0.5)
after = os.path.getsize(alog) if os.path.exists(alog) else 0
txt = open(alog).read()[-4000:] if os.path.exists(alog) else ""
check("T38 失败登录被审计", "login_fail" in txt and after > before, "%d -> %d 字节" % (before, after))
check("T39 审计日志不含口令明文", "audit-probe" not in txt and "brute-" not in txt, "")
check("T40 审计日志不含 token", TOK not in txt, "")

# ── 14. 通知器跳过规则（不再误伤 x.part / x.meta.json）──
import importlib
tmpd = "/tmp/notify_skip_test"
os.makedirs(tmpd, exist_ok=True)
for f in ["uploads.log", ".hidden.part", "a.meta.json", "b", "b.meta.json", "c.part", "d.mp4"]:
    open(os.path.join(tmpd, f), "w").write("x")
os.environ["UPLOAD_DIR"] = tmpd
sys.path.insert(0, "/root/.hermes/scripts")
un = importlib.import_module("upload_notifier")
seen = set(un.snapshot().keys())
check("T41 通知器跳过规则正确", seen == {"a.meta.json", "b", "c.part", "d.mp4"},
      "识别到: %s (b 是主文件必须通知；b.meta.json 是边车才跳过)" % sorted(seen))
for f in os.listdir(tmpd):
    os.remove(os.path.join(tmpd, f))
os.rmdir(tmpd)

print("=" * 72)
fails = [r for r in results if not r[0]]
print("总计 %d 项 | 通过 %d | 失败 %d" % (len(results), len(results) - len(fails), len(fails)))
for f in fails:
    print("  ✗ %s | %s" % (f[1], f[2]))
sys.exit(1 if fails else 0)
