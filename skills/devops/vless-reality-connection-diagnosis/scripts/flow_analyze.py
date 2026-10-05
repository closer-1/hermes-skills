#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
逐连接分析 TLS 字节流，判定 Reality 认证是否成功。

判据（关键）：
  成功 → 客户端发出了 ApplicationData(0x17)，服务端也回 ApplicationData
  失败 → 客户端只发 ClientHello（约 547B，零应用数据），
         服务端只回 9~11KB 纯 Handshake（伪装目标的真实证书链）然后什么都没有

用法：
  python3 flow_analyze.py <pcap> [只看某个源IP]

依赖同目录的 parse_hello.py（纯标准库，处理了 Linux SLL 链路层）。
"""
import sys
import os
import collections
import importlib.util

_HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("ph", os.path.join(_HERE, "parse_hello.py"))
ph = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ph)

PCAP = sys.argv[1] if len(sys.argv) > 1 else "/tmp/reality_dbg.pcap"
WATCH = sys.argv[2] if len(sys.argv) > 2 else None

TYPE_NAME = {20: "ChangeCipherSpec", 21: "Alert", 22: "Handshake", 23: "ApplicationData"}

conns = collections.OrderedDict()

for linktype, ts, pkt in ph.read_pcap(PCAP):
    r = ph.parse_tcp(linktype, pkt)
    if not r:
        continue
    src, sport, dst, dport, payload = r
    if dport == ph.TARGET_PORT:                       # 客户端 → 服务端
        d = conns.setdefault((src, sport, dport),
                             {"c2s": 0, "s2c": 0,
                              "c2s_types": collections.Counter(),
                              "s2c_types": collections.Counter()})
        d["c2s"] += len(payload)
        if payload and payload[0] in TYPE_NAME:
            d["c2s_types"][payload[0]] += 1
    elif sport == ph.TARGET_PORT:                     # 服务端 → 客户端
        key = (dst, dport, sport)
        if key in conns:
            d = conns[key]
            d["s2c"] += len(payload)
            if payload and payload[0] in TYPE_NAME:
                d["s2c_types"][payload[0]] += 1


def fmt(counter):
    return ", ".join("%s x%d" % (TYPE_NAME[k], v) for k, v in sorted(counter.items())) or "无"


rows = [(k, v) for k, v in conns.items() if not WATCH or k[0] == WATCH]
print("总连接数: %d   显示: %d" % (len(conns), len(rows)))
print()

ok = fail = 0
for (ip, port, _), d in rows:
    has_app = d["c2s_types"].get(23, 0) > 0
    if has_app:
        ok += 1
    else:
        fail += 1
    print("-" * 72)
    print("连接 %s:%d" % (ip, port))
    print("  客户端→服务端: %d 字节  [%s]" % (d["c2s"], fmt(d["c2s_types"])))
    print("  服务器→客户端: %d 字节  [%s]" % (d["s2c"], fmt(d["s2c_types"])))
    print("  判定: %s" % ("✅ 认证成功（隧道建立）" if has_app
                        else "❌ 认证失败（客户端收到真目标证书后放弃）"))

print()
print("===== 汇总 =====")
print("成功: %d    失败: %d" % (ok, fail))
if ok == 0 and fail > 0:
    print("→ 全部失败，且服务端只回纯 Handshake 证书链：服务器未认证该客户端")
    print("→ 服务端配置本身没问题的话（用第三方机器对照测过），查客户端/链路（见 SKILL.md 3.5）")
