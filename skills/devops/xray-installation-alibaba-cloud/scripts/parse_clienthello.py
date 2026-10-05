#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
parse_clienthello.py —— 从 pcap 里判读 Reality/TLS 连接到底发生了什么

用法:
    # 模式1: 列出每条 ClientHello 的 源IP / SNI / session_id / 扩展列表 / JA3
    python3 parse_clienthello.py dbg.pcap
    python3 parse_clienthello.py dbg.pcap --src 116.5.61.193      # 只看某个源
    python3 parse_clienthello.py dbg.pcap --port 8443             # 换目标端口

    # 模式2: 按 TCP 连接汇总字节流，判断握手有没有真的完成
    python3 parse_clienthello.py dbg.pcap --flows
    python3 parse_clienthello.py dbg.pcap --flows --src 116.5.61.193

抓包命令（服务器上）:
    tcpdump -i any -nn -s 0 -w dbg.pcap "tcp port 443"

判读要点:
  * 认证失败的 Reality 连接 = 客户端只发 ClientHello（~547B），
    服务器回 9~11KB 纯 Handshake（真实目标站的证书链），之后无数据。
  * 认证成功的连接 = 客户端发出 ApplicationData(0x17)，服务器回 Handshake + ApplicationData。
  * "服务器向 dest 转发" 成功/失败都会发生，不能单独作为判据。

坑:
  tcpdump -i any 写出的是 Linux SLL 链路层（linktype 113），不是以太网(1)。
  必须从 pcap global header 偏移 20 读 linktype 再分支，否则读不出任何包。
"""
import argparse
import collections
import struct
import sys

TLS_TYPE_NAME = {20: "ChangeCipherSpec", 21: "Alert", 22: "Handshake", 23: "ApplicationData"}


def read_pcap(path):
    """逐包 yield (linktype, ts_sec, raw_packet)"""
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
    n = len(data)
    while offset + 16 <= n:
        _ts, _us, incl_len, _orig = struct.unpack(endian + "IIII", data[offset:offset + 16])
        offset += 16
        yield linktype, _ts, data[offset:offset + incl_len]
        offset += incl_len


def parse_tcp(linktype, pkt):
    """返回 (src, sport, dst, dport, payload)；无法解析返回 None"""
    if linktype == 1:            # Ethernet
        if len(pkt) < 14:
            return None
        ethertype = struct.unpack("!H", pkt[12:14])[0]
        off = 14
        while ethertype == 0x8100:      # VLAN
            if len(pkt) < off + 4:
                return None
            ethertype = struct.unpack("!H", pkt[off + 2:off + 4])[0]
            off += 4
    elif linktype == 113:        # Linux SLL  ← tcpdump -i any
        if len(pkt) < 16:
            return None
        ethertype = struct.unpack("!H", pkt[14:16])[0]
        off = 16
    elif linktype == 276:        # Linux SLL2
        if len(pkt) < 20:
            return None
        ethertype = struct.unpack("!H", pkt[0:2])[0]
        off = 20
    else:
        return None

    if ethertype == 0x0800:          # IPv4
        if len(pkt) < off + 20:
            return None
        ihl = (pkt[off] & 0x0F) * 4
        if pkt[off + 9] != 6:
            return None
        if struct.unpack("!H", pkt[off + 6:off + 8])[0] & 0x1FFF:
            return None                  # 分片，跳过
        src = ".".join(str(b) for b in pkt[off + 12:off + 16])
        dst = ".".join(str(b) for b in pkt[off + 16:off + 20])
        tcp_off = off + ihl
    elif ethertype == 0x86DD:        # IPv6
        if len(pkt) < off + 40:
            return None
        nh = pkt[off + 6]
        if nh == 44:                     # fragment header
            if len(pkt) < off + 48 or pkt[off + 40] != 6:
                return None
            tcp_off = off + 48
        elif nh == 6:
            tcp_off = off + 40
        else:
            return None
        src = ":".join("%02x%02x" % (pkt[off + 8 + i], pkt[off + 9 + i]) for i in range(0, 16, 2))
        dst = ":".join("%02x%02x" % (pkt[off + 24 + i], pkt[off + 25 + i]) for i in range(0, 16, 2))
    else:
        return None

    if len(pkt) < tcp_off + 20:
        return None
    sport, dport = struct.unpack("!HH", pkt[tcp_off:tcp_off + 4])
    data_off = (pkt[tcp_off + 12] >> 4) * 4
    return src, sport, dst, dport, pkt[tcp_off + data_off:]


def parse_client_hello(payload):
    """从 TLS record 里取出 session_id / SNI / 扩展 / 密码套件；非 ClientHello 返回 None"""
    if len(payload) < 6 or payload[0] != 0x16 or payload[5] != 0x01:
        return None
    p = 5 + 4
    if len(payload) < p + 34:
        return None
    p += 2 + 32                      # legacy_version + random
    sid_len = payload[p]
    p += 1
    session_id = payload[p:p + sid_len]
    p += sid_len
    cs_len = struct.unpack("!H", payload[p:p + 2])[0]
    p += 2
    ciphers = [struct.unpack("!H", payload[p + i:p + i + 2])[0] for i in range(0, cs_len, 2)]
    p += cs_len
    p += 1 + payload[p]              # compression methods
    ext_end = struct.unpack("!H", payload[p:p + 2])[0] if len(payload) >= p + 2 else 0
    p += 2
    sni, exts = None, []
    limit = min(len(payload), p + ext_end)
    while p + 4 <= limit:
        etype, elen = struct.unpack("!HH", payload[p:p + 4])
        p += 4
        edata = payload[p:p + elen]
        p += elen
        exts.append(etype)
        if etype == 0 and len(edata) >= 5:
            nlen = struct.unpack("!H", edata[3:5])[0]
            sni = edata[5:5 + nlen].decode("ascii", "replace")
    return {"session_id": session_id, "sni": sni, "ciphers": ciphers,
            "extensions": exts, "sid_len": sid_len}


GREASE = {0x0a0a, 0x1a1a, 0x2a2a, 0x3a3a, 0x4a4a, 0x5a5a, 0x6a6a, 0x7a7a,
          0x8a8a, 0x9a9a, 0xaaaa, 0xbaba, 0xcaca, 0xdada, 0xeaea, 0xfafa}


def ja3(ch):
    ciphers = [c for c in ch["ciphers"] if c not in GREASE]
    return "%s|%s" % (",".join(str(c) for c in ciphers),
                      ",".join(str(e) for e in ch["extensions"]))


def mode_hello(pcap, src_filter, port):
    seen = set()
    count = collections.Counter()
    for linktype, ts, pkt in read_pcap(pcap):
        r = parse_tcp(linktype, pkt)
        if not r:
            continue
        src, sport, dst, dport, payload = r
        if dport != port:
            continue
        ch = parse_client_hello(payload)
        if not ch:
            continue
        count[src] += 1
        if src_filter and src != src_filter:
            continue
        key = (src, sport)
        if key in seen:
            continue
        seen.add(key)
        print("=" * 72)
        print("来源            : %s:%s   (ts=%d)" % (src, sport, ts))
        print("SNI             : %s" % (ch["sni"] or "(无)"))
        print("session_id 长度 : %d 字节" % ch["sid_len"])
        print("session_id      : %s" % (ch["session_id"].hex() or "(空)"))
        print("扩展数          : %d" % len(ch["extensions"]))
        print("扩展列表        : %s" % ch["extensions"])
        print("含 ALPN(16)?    : %s" % (16 in ch["extensions"]))
        print("JA3(ciphers|ext): %s" % ja3(ch))
    print()
    print("===== ClientHello 计数（按源 IP）=====")
    for ip, n in count.most_common(30):
        print("  %-44s %d" % (ip, n))


def mode_flows(pcap, src_filter, port):
    conns = collections.OrderedDict()
    for linktype, ts, pkt in read_pcap(pcap):
        r = parse_tcp(linktype, pkt)
        if not r:
            continue
        src, sport, dst, dport, payload = r
        if dport == port:
            key = (src, sport)
            d = conns.setdefault(key, {"c2s": 0, "s2c": 0,
                                       "c2s_t": collections.Counter(),
                                       "s2c_t": collections.Counter()})
            d["c2s"] += len(payload)
            if payload and payload[0] in TLS_TYPE_NAME:
                d["c2s_t"][payload[0]] += 1
        elif sport == port:
            key = (dst, dport)
            if key in conns:
                d = conns[key]
                d["s2c"] += len(payload)
                if payload and payload[0] in TLS_TYPE_NAME:
                    d["s2c_t"][payload[0]] += 1

    def fmt(c):
        return ", ".join("%s x%d" % (TLS_TYPE_NAME[k], v) for k, v in sorted(c.items())) or "无"

    ok = fail = 0
    for (ip, p), d in conns.items():
        good = d["c2s_t"].get(23, 0) > 0
        ok, fail = (ok + 1, fail) if good else (ok, fail + 1)
        if src_filter and ip != src_filter:
            continue
        print("-" * 72)
        print("连接 %s:%d" % (ip, p))
        print("  客户端→服务器: %d 字节  [%s]" % (d["c2s"], fmt(d["c2s_t"])))
        print("  服务器→客户端: %d 字节  [%s]" % (d["s2c"], fmt(d["s2c_t"])))
        print("  客户端发出应用数据(0x17): %s"
              % ("是 ✅ 握手成功" if good else "否 ❌ 握手未完成（Reality 认证多半失败）"))
    print()
    print("===== 汇总（全部源）=====")
    print("成功（客户端发出应用数据）: %d" % ok)
    print("失败（无应用数据）        : %d" % fail)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pcap")
    ap.add_argument("--flows", action="store_true", help="按连接汇总字节流而非列 ClientHello")
    ap.add_argument("--src", default=None, help="只看这个源 IP")
    ap.add_argument("--port", type=int, default=443, help="目标端口（默认 443）")
    a = ap.parse_args()
    if a.flows:
        mode_flows(a.pcap, a.src, a.port)
    else:
        mode_hello(a.pcap, a.src, a.port)


if __name__ == "__main__":
    main()
