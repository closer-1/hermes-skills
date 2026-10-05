#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""REALITY 认证失败 —— 回环变量对照实验

用途
----
REALITY「连不上」时，用它把「参数问题」和「网络/客户端问题」一次性分开。
服务端和客户端都跑在**本机 127.0.0.1**，所以网络、防火墙、安全组、云厂商、
客户端 App、面板注入 全部被排除。剩下的必然是参数本身。

判读
----
服务端日志出现 `REALITY: processed invalid connection` = 该参数组合认证失败。
curl 通过 socks 拿到 200 = 该组合可用。

2026-09-27 实测结论（Xray 25.3.6，服务端/客户端同版本）：
  dest=www.microsoft.com  -> 100% 失败（其 TLS 栈发 HelloRetryRequest，
                             破坏 REALITY 依赖 ClientHello session_id 的认证）
  dest=www.apple.com      -> 通过
  dest=yahoo.com          -> 通过
  换密钥 / 换 shortId 组合  -> 对 microsoft 那条**毫无帮助**（别在这上面浪费时间）

用法
----
  # 1) 只扫 dest（最常用，先跑这个）
  python3 reality_variant_test.py --xray /usr/local/x-ui/bin/xray-linux-amd64

  # 2) 指定 dest 列表
  python3 reality_variant_test.py --xray ./xray --dests www.apple.com:443,yahoo.com:443

  # 3) 密钥 × shortId 全矩阵（dest 固定为已证实可用的那个）
  python3 reality_variant_test.py --xray ./xray --matrix --base-dest www.apple.com:443

依赖：只有 python3 + curl + xray 二进制，不需要 pip 装东西。
兼容 Python 3.6（Alibaba Cloud Linux / 老 Ubuntu 自带版本）。
"""
import argparse
import json
import os
import subprocess
import sys
import time

TMP = "/tmp/reality_vt"          # 所有临时文件都放这里，跑完可整体删除
DEFAULT_DESTS = [
    "www.apple.com:443",
    "www.microsoft.com:443",
    "yahoo.com:443",
    "www.cloudflare.com:443",
    "dl.google.com:443",
]


def env_no_proxy():
    """去掉代理环境变量 —— 否则 curl 走的是本机代理，不是我们要测的节点。"""
    return {k: v for k, v in os.environ.items()
            if k.lower() not in ("http_proxy", "https_proxy", "all_proxy")}


def gen_pair(xray):
    """生成 REALITY 密钥对，返回 (private_key, public_key)。"""
    out = subprocess.check_output([xray, "x25519"]).decode()
    priv = [l.split(":", 1)[1].strip() for l in out.splitlines() if l.startswith("Private key")][0]
    pub = [l.split(":", 1)[1].strip() for l in out.splitlines() if l.startswith("Public key")][0]
    return priv, pub


def gen_uuid(xray):
    return subprocess.check_output([xray, "uuid"]).decode().strip()


def build_configs(port, uuid, priv, pub, sid, shorts, dest, flow):
    host = dest.split(":")[0]
    server = {
        "log": {"loglevel": "debug"},
        "inbounds": [{
            "listen": "127.0.0.1", "port": port, "protocol": "vless",
            "settings": {"clients": [{"id": uuid, "flow": flow}], "decryption": "none"},
            "streamSettings": {
                "network": "tcp", "security": "reality",
                "realitySettings": {
                    "show": False, "xver": 0, "dest": dest,
                    "serverNames": [host],
                    "privateKey": priv, "shortIds": shorts,
                },
            },
        }],
        "outbounds": [{"protocol": "freedom"}],
    }
    client = {
        "log": {"loglevel": "debug"},
        "inbounds": [{"listen": "127.0.0.1", "port": port + 1, "protocol": "socks",
                      "settings": {"udp": False}}],
        "outbounds": [{
            "protocol": "vless",
            "settings": {"vnext": [{"address": "127.0.0.1", "port": port,
                                    "users": [{"id": uuid, "encryption": "none", "flow": flow}]}]},
            "streamSettings": {
                "network": "tcp", "security": "reality",
                "realitySettings": {"serverName": host, "fingerprint": "chrome",
                                    "publicKey": pub, "shortId": sid, "spiderX": "/"},
            },
        }],
    }
    return server, client


def run_case(xray, label, port, uuid, priv, pub, sid, shorts, dest, flow="", wait=2.5, curl_to=15):
    """跑一组回环用例，返回 True/False。"""
    server, client = build_configs(port, uuid, priv, pub, sid, shorts, dest, flow)
    sp = os.path.join(TMP, "s_%d.json" % port)
    cp = os.path.join(TMP, "c_%d.json" % port)
    slog = os.path.join(TMP, "s_%d.log" % port)
    with open(sp, "w") as f:
        json.dump(server, f)
    with open(cp, "w") as f:
        json.dump(client, f)

    s = subprocess.Popen([xray, "run", "-c", sp], stdout=open(slog, "w"), stderr=subprocess.STDOUT)
    time.sleep(wait)
    c = subprocess.Popen([xray, "run", "-c", cp],
                         stdout=open(os.path.join(TMP, "c_%d.log" % port), "w"), stderr=subprocess.STDOUT)
    time.sleep(wait)
    code = subprocess.run(
        ["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}", "--max-time", str(curl_to),
         "-x", "socks5h://127.0.0.1:%d" % (port + 1), "http://example.com/"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env_no_proxy()).stdout.decode().strip()
    time.sleep(0.4)
    for p in (s, c):
        p.kill()
    try:
        log = open(slog).read()
    except Exception:
        log = ""
    invalid = log.count("invalid connection")
    ok = code == "200"
    print("  %-46s curl=%-4s invalid=%-3d %s" % (label, code, invalid, "OK  PASS" if ok else "FAIL"))
    return ok


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--xray", required=True, help="xray 二进制路径")
    ap.add_argument("--dests", default="", help="逗号分隔的 dest 列表")
    ap.add_argument("--matrix", action="store_true", help="跑 密钥 x shortId 矩阵")
    ap.add_argument("--base-dest", default="www.apple.com:443", help="矩阵模式使用的 dest")
    ap.add_argument("--sid", default="236384dc75ac3bb4", help="用作测试的 shortId")
    ap.add_argument("--start-port", type=int, default=8501)
    args = ap.parse_args()

    if not os.path.isdir(TMP):
        os.makedirs(TMP)

    uuid = gen_uuid(args.xray)
    port = args.start_port
    good = []

    print("xray: %s" % subprocess.check_output([args.xray, "version"]).decode().splitlines()[0])
    print("uuid: %s\n" % uuid)

    if args.matrix:
        print("=== 矩阵：换密钥 / 换 shortId（dest 固定 %s）===" % args.base_dest)
        p1, u1 = gen_pair(args.xray)
        p2, u2 = gen_pair(args.xray)
        cases = [
            ("keyA + shorts=[sid]", p1, u1, args.sid, [args.sid]),
            ("keyA + shorts=['',sid]", p1, u1, args.sid, ["", args.sid]),
            ("keyB + shorts=[sid]", p2, u2, args.sid, [args.sid]),
            ("keyB + shorts=['',sid]", p2, u2, args.sid, ["", args.sid]),
            ("keyA + client shortId empty", p1, u1, "", ["", args.sid]),
        ]
        for label, priv, pub, sid, shorts in cases:
            run_case(args.xray, label, port, uuid, priv, pub, sid, shorts, args.base_dest)
            port += 2
        print("\n矩阵说明：若 dest 本身是坏的，上面会**全军覆没**；"
              "这时别怀疑密钥，直接去扫 dest。")

    dests = [d.strip() for d in args.dests.split(",") if d.strip()] or DEFAULT_DESTS
    print("\n=== dest 扫描（同一套密钥，只改 dest）===")
    priv, pub = gen_pair(args.xray)
    for d in dests:
        try:
            if run_case(args.xray, d, port, uuid, priv, pub, args.sid, [args.sid], d):
                good.append(d)
        except Exception as e:
            print("  %-46s 异常: %s" % (d, e))
        port += 2

    print("\n可用 dest：%s" % (good if good else "（全挂 -> 先查密钥/服务端配置）"))
    print("临时文件：%s" % TMP)


if __name__ == "__main__":
    sys.exit(main())
