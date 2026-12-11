#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
在远程 3x-ui v2.5.5 面板上创建（或复用）VLESS+Reality 与 SOCKS5 入站。

用法:
  create_reality_inbounds.py <IP> <面板端口> <basePath> <面板用户> <面板密码> \
                             <Reality端口> <dest> <SOCKS端口> <SOCKS用户>

输出:
  远程 /tmp/node_out_<IP>.json  +  stdout 末尾的 =====NODE_JSON={...}

幂等: 目标端口已存在入站 → 复用其现有参数，不重复创建（避免端口冲突）。
必须在【远程服务器】上执行（它访问的是 127.0.0.1 的面板）。
"""
import json, random, secrets, string, subprocess, sys, urllib.parse, urllib.request, http.cookiejar

IP, PPORT, BASE, PUSER, PPASS, RPORT, DEST, SPORT, SUSER = sys.argv[1:10]
BASE = BASE.strip("/")                       # v2.5.5 的 settings 输出带首尾斜杠，必须去掉
PANEL = "http://127.0.0.1:%s/%s" % (PPORT, BASE)
XRAY = "/usr/local/x-ui/bin/xray-linux-amd64"
SNI = DEST.split(":")[0]

cj = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
resp = op.open(PANEL + "/login",
               data=urllib.parse.urlencode({"username": PUSER, "password": PPASS}).encode(),
               timeout=30)
print("登录面板:", resp.status, resp.read().decode()[:80])


def post(path, payload):
    req = urllib.request.Request(PANEL + path, data=json.dumps(payload, ensure_ascii=False).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    return json.load(op.open(req, timeout=60))


def gen():
    out = subprocess.check_output([XRAY, "x25519"]).decode()
    priv = [l.split(":", 1)[1].strip() for l in out.splitlines() if l.startswith("Private key")][0]
    pub = [l.split(":", 1)[1].strip() for l in out.splitlines() if l.startswith("Public key")][0]
    uuid = subprocess.check_output([XRAY, "uuid"]).decode().strip()
    return priv, pub, uuid


def derive_pub(priv):
    out = subprocess.check_output([XRAY, "x25519", "-i", priv]).decode()
    return [l.split(":", 1)[1].strip() for l in out.splitlines() if l.startswith("Public key")][0]


def load_inbounds():
    d = json.load(op.open(PANEL + "/panel/api/inbounds/list", timeout=30))
    res = {}
    for i in (d.get("obj") or []):
        try:
            res[int(i["port"])] = i
        except (TypeError, ValueError, KeyError):
            pass
    return res


BY_PORT = load_inbounds()
print("现有入站端口:", sorted(BY_PORT.keys()))

# ---------------- VLESS + Reality ----------------
if int(RPORT) in BY_PORT:
    ib = BY_PORT[int(RPORT)]
    rs = json.loads(ib["streamSettings"])["realitySettings"]
    priv = rs["privateKey"]
    pub = (rs.get("settings") or {}).get("publicKey") or derive_pub(priv)
    sids = [s for s in (rs.get("shortIds") or []) if s]
    sid = sids[-1] if sids else secrets.token_hex(8)
    uuid = json.loads(ib["settings"])["clients"][0]["id"]
    dest_used = rs.get("dest", DEST)
    sni_used = (rs.get("serverNames") or [SNI])[0]
    print("⚠️  :%s 已有 Reality 入站，复用现有参数（不重复创建）" % RPORT)
else:
    priv, pub, uuid = gen()
    sid = secrets.token_hex(8)
    dest_used, sni_used = DEST, SNI
    settings = {"clients": [{"id": uuid, "flow": "", "email": "main", "limitIp": 0, "totalGB": 0,
                             "expiryTime": 0, "enable": True, "tgId": "", "subId": "reality",
                             "comment": "", "reset": 0}],
                "decryption": "none", "fallbacks": []}
    stream = {"network": "tcp", "security": "reality", "externalProxy": [],
              "realitySettings": {"show": False, "xver": 0, "dest": DEST, "serverNames": [SNI],
                                  "privateKey": priv, "minClient": "", "maxClient": "", "maxTimediff": 0,
                                  "shortIds": ["", sid],
                                  "settings": {"publicKey": pub, "fingerprint": "chrome",
                                               "serverName": "", "spiderX": "/"}},
              "tcpSettings": {"acceptProxyProtocol": False, "header": {"type": "none"}}}
    r = post("/panel/api/inbounds/add", {
        "upstream": {}, "listen": "", "port": int(RPORT), "protocol": "vless",
        "settings": json.dumps(settings, ensure_ascii=False),
        "streamSettings": json.dumps(stream, ensure_ascii=False),
        "sniffing": json.dumps({"enabled": True, "destOverride": ["http", "tls", "quic"],
                                "metadataOnly": False, "routeOnly": False}),
        "remark": "iphonexr", "enable": True, "expiryTime": 0, "tag": "inbound-443"})
    print("Reality 入站:", r.get("success"), r.get("msg"))

# ---------------- SOCKS5 ----------------
if int(SPORT) in BY_PORT:
    acc = (json.loads(BY_PORT[int(SPORT)]["settings"]).get("accounts") or [{}])[0]
    suser = acc.get("user", SUSER)
    spass = acc.get("pass", "")
    print("⚠️  :%s 已有 SOCKS5 入站，复用现有账号" % SPORT)
else:
    suser = SUSER
    spass = "".join(random.choice(string.ascii_lowercase + string.digits) for _ in range(12))
    r = post("/panel/api/inbounds/add", {
        "upstream": {}, "listen": "", "port": int(SPORT), "protocol": "socks",
        "settings": json.dumps({"auth": "password",
                                "accounts": [{"user": suser, "pass": spass}],
                                "udp": True, "ip": "127.0.0.1"}, ensure_ascii=False),
        "streamSettings": json.dumps({"network": "tcp", "security": "none",
                                      "tcpSettings": {"acceptProxyProtocol": False,
                                                      "header": {"type": "none"}}},
                                     ensure_ascii=False),
        "sniffing": json.dumps({"enabled": True, "destOverride": ["http", "tls", "quic"],
                                "metadataOnly": False, "routeOnly": False}, ensure_ascii=False),
        "remark": "iphonexr-socks5", "enable": True, "expiryTime": 0, "tag": "inbound-socks5"})
    print("SOCKS5 入站:", r.get("success"), r.get("msg"))

link = ("vless://%s@%s:%s?type=tcp&security=reality&pbk=%s&fp=chrome&sni=%s&sid=%s&spx=%%2F#iphonexr"
        % (uuid, IP, RPORT, pub, sni_used, sid))
out = {"ip": IP, "panel_port": PPORT, "panel_base": BASE, "panel_user": PUSER, "panel_pass": PPASS,
       "vless_link": link, "uuid": uuid, "pubkey": pub, "sni": sni_used, "shortid": sid,
       "dest": dest_used,
       "socks_ip": IP, "socks_port": SPORT, "socks_user": suser, "socks_pass": spass}
open("/tmp/node_out_%s.json" % IP, "w").write(json.dumps(out, ensure_ascii=False))
print("=====NODE_JSON=" + json.dumps(out, ensure_ascii=False))
