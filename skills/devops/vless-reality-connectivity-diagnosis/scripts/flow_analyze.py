#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
按 TCP 连接汇总字节流 + TLS record 类型，判定 Reality 握手是否真正完成。

判据（最重要的那条）：
  客户端是否发出 ApplicationData(0x17)
    ✅ 发出  → 握手成功，隧道建立
    ❌ 没发出 → 握手未完成。典型特征：客户端只发 ~547 字节
                (ClientHello + ChangeCipherSpec)，服务端回 9~11KB 纯 Handshake
                （= 真实目标站证书链），然后客户端断开重连。

用法：
    python3 flow_analyze.py /tmp/dbg.pcap              # 全部连接
    python3 flow_analyze.py /tmp/dbg.pcap 203.0.113.45 # 只看某个源 IP
"""
import sys
import struct
import collections

PCAP = sys.argv[1] if len(sys.argv) > 1 else "/tmp/dbg.pcap"
WATCH = sys.argv[2] if len(sys.argv) > 2 else None
TARGET_PORT = 443


def read_pcap(path):
    with open(path, "rb") as f:
        data = f.read()
    magic = data[:4]
    if magic in (b"\xd4\xc3\xb2\xa1", b"\x4d\x3c\xb2\xa1"):
        endian = "<"
    elif magic in (b"\xa1\xb2\xc3\xd4", b"\xa1\xb2\x3c\x4d"):
        endian = ">"
    else:
        raise SystemExit("unknown pcap magic %r" % magic[:4])
    linktype = struct.unpack(endian + "I", data[20:24])[0]
    offset = 24
    while offset + 16 <= len(data):
        _s, _u, incl_len, _o = struct.unpack(endian + "IIII", data[offset:offset + 16])
        offset += 16
        pkt = data[offset:offset + incl_len]
        offset += incl_len
        yield linktype, _s, pkt


def parse_tcp(linktype, pkt):
    if linktype == 1:
        if len(pkt) < 14:
            return None
        ethertype = struct.unpack("!H", pkt[12:14])[0]
        off = 14
        while ethertype == 0x8100:
            if len(pkt) < off + 4:
                return None
            ethertype = struct.unpack("!H", pkt[off + 2:off + 4])[0]
            off += 4
    elif linktype == 113:
        if len(pkt) < 16:
            return None
        ethertype = struct.unpack("!H", pkt[14:16])[0]
        off = 16
    elif linktype == 276:
        if len(pkt) < 20:
            return None
        ethertype = struct.unpack("!H", pkt[0:2])[0]
        off = 20
    else:
        return None

    if ethertype == 0x0800:
        ip_off = off
        if len(pkt) < ip_off + 20:
            return None
        ihl = (pkt[ip_off] & 0x0F) * 4
        if pkt[ip_off + 9] != 6:
            return None
        src = ".".join(str(b) for b in pkt[ip_off + 12:ip_off + 16])
        dst = ".".join(str(b) for b in pkt[ip_off + 16:ip_off + 20])
        if struct.unpack("!H", pkt[ip_off + 6:ip_off + 8])[0] & 0x1FFF:
            return None
        tcp_off = ip_off + ihl
    elif ethertype == 0x86DD:
        ip_off = off
        if len(pkt) < ip_off + 40:
            return None
        nh = pkt[ip_off + 6]
        if nh not in (6, 44):
            return None
        tcp_off = ip_off + (48 if nh == 44 else 40)
        src = ":".join("%02x%02x" % (pkt[ip_off + 8 + i], pkt[ip_off + 9 + i])
                       for i in range(0, 16, 2))
        dst = ":".join("%02x%02x" % (pkt[ip_off + 24 + i], pkt[ip_off + 25 + i])
                       for i in range(0, 16, 2))
    else:
        return None

    if len(pkt) < tcp_off + 20:
        return None
    sport, dport = struct.unpack("!HH", pkt[tcp_off:tcp_off + 4])
    data_off = (pkt[tcp_off + 12] >> 4) * 4
    return src, sport, dst, dport, pkt[tcp_off + data_off:]


TYPE_NAME = {20: "ChangeCipherSpec", 21: "Alert", 22: "Handshake", 23: "ApplicationData"}


def fmt(counter):
    return ", ".join("%s x%d" % (TYPE_NAME.get(k, k), v)
                     for k, v in sorted(counter.items())) or "无"


conns = collections.OrderedDict()
for linktype, ts, pkt in read_pcap(PCAP):
    r = parse_tcp(linktype, pkt)
    if not r:
        continue
    src, sport, dst, dport, payload = r
    if dport == TARGET_PORT:
        d = conns.setdefault((src, sport), {"c2s": 0, "s2c": 0,
                                            "c2s_types": collections.Counter(),
                                            "s2c_types": collections.Counter()})
        d["c2s"] += len(payload)
        if payload and payload[0] in TYPE_NAME:
            d["c2s_types"][payload[0]] += 1
    elif sport == TARGET_PORT:
        d = conns.get((dst, dport))
        if d is not None:
            d["s2c"] += len(payload)
            if payload and payload[0] in TYPE_NAME:
                d["s2c_types"][payload[0]] += 1

rows = list(conns.items())
if WATCH:
    rows = [(k, v) for k, v in rows if k[0] == WATCH]

print("总连接数: %d   显示: %d" % (len(conns), len(rows)))
print()
ok = fail = 0
shown = 0
for (ip, port), d in rows:
    has_app = d["c2s_types"].get(23, 0) > 0
    ok += 1 if has_app else 0
    fail += 0 if has_app else 1
    if shown < 8 or has_app:
        print("-" * 72)
        print("连接 %s:%d" % (ip, port))
        print("  客户端→服务器: %d 字节  [%s]" % (d["c2s"], fmt(d["c2s_types"])))
        print("  服务器→客户端: %d 字节  [%s]" % (d["s2c"], fmt(d["s2c_types"])))
        print("  客户端发出应用数据: %s" % ("是 ✅ 握手成功" if has_app
                                       else "否 ❌ 握手未完成（服务端未认证）"))
        shown += 1

print()
print("===== 汇总 =====")
print("认证成功（客户端发了应用数据）: %d" % ok)
print("认证失败（没发应用数据）      : %d" % fail)
