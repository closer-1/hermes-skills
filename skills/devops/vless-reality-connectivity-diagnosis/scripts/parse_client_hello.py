#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
从 pcap 中提取 TCP 443 的 TLS ClientHello 关键指纹。

提取字段：
  - SNI（server_name 扩展，明文）
  - session_id 长度与前 8 字节（Reality 客户端应为 32 字节）
  - 扩展编号列表（判断有无 ALPN=16、GREASE、扩展顺序）
  - JA3 前两段（ciphers|extensions）

用法：
    python3 parse_client_hello.py /tmp/dbg.pcap
    python3 parse_client_hello.py /tmp/dbg.pcap 443     # 指定端口

注意：tcpdump -i any 写出的 pcap 是 Linux SLL(113)/SLL2(276) 链路层，
      不是以太网。本脚本已适配，不要再按 14 字节以太网头写解析。
"""
import struct
import sys
import collections

PCAP = sys.argv[1] if len(sys.argv) > 1 else "/tmp/dbg.pcap"
TARGET_PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 443


def read_pcap(path):
    """逐包产出 (linktype, ts, pkt)"""
    with open(path, "rb") as f:
        data = f.read()
    magic = data[:4]
    if magic == b"\xd4\xc3\xb2\xa1":
        endian = "<"
    elif magic == b"\xa1\xb2\xc3\xd4":
        endian = ">"
    elif magic == b"\x4d\x3c\xb2\xa1":
        endian = "<"   # ns 精度
    elif magic == b"\xa1\xb2\x3c\x4d":
        endian = ">"
    else:
        raise SystemExit("unknown pcap magic %r" % magic[:4])
    linktype = struct.unpack(endian + "I", data[20:24])[0]
    offset = 24
    while offset + 16 <= len(data):
        _ts_sec, _ts_usec, incl_len, _orig_len = struct.unpack(
            endian + "IIII", data[offset:offset + 16])
        offset += 16
        pkt = data[offset:offset + incl_len]
        offset += incl_len
        yield linktype, _ts_sec, pkt


def parse_tcp(linktype, pkt):
    """返回 (src, sport, dst, dport, payload) 或 None"""
    if linktype == 1:              # Ethernet
        if len(pkt) < 14:
            return None
        ethertype = struct.unpack("!H", pkt[12:14])[0]
        off = 14
        while ethertype == 0x8100:  # 可能多层 VLAN
            if len(pkt) < off + 4:
                return None
            ethertype = struct.unpack("!H", pkt[off + 2:off + 4])[0]
            off += 4
    elif linktype == 113:          # Linux SLL
        if len(pkt) < 16:
            return None
        ethertype = struct.unpack("!H", pkt[14:16])[0]
        off = 16
    elif linktype == 276:          # Linux SLL2
        if len(pkt) < 20:
            return None
        ethertype = struct.unpack("!H", pkt[0:2])[0]
        off = 20
    else:
        return None

    if ethertype == 0x0800:        # IPv4
        ip_off = off
        if len(pkt) < ip_off + 20:
            return None
        ihl = (pkt[ip_off] & 0x0F) * 4
        if pkt[ip_off + 9] != 6:
            return None
        src = ".".join(str(b) for b in pkt[ip_off + 12:ip_off + 16])
        dst = ".".join(str(b) for b in pkt[ip_off + 16:ip_off + 20])
        frag = struct.unpack("!H", pkt[ip_off + 6:ip_off + 8])[0] & 0x1FFF
        if frag:                   # 跳过分片
            return None
        tcp_off = ip_off + ihl
    elif ethertype == 0x86DD:      # IPv6
        ip_off = off
        if len(pkt) < ip_off + 40:
            return None
        nh = pkt[ip_off + 6]
        if nh not in (6, 44):
            return None
        if nh == 44:
            if len(pkt) < ip_off + 48:
                return None
            if pkt[ip_off + 40] != 6:
                return None
            tcp_off = ip_off + 48
        else:
            tcp_off = ip_off + 40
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


def parse_client_hello(payload):
    """从 TLS 记录里提取 ClientHello 关键信息"""
    if len(payload) < 6 or payload[0] != 0x16 or payload[5] != 0x01:
        return None
    p = 5 + 4               # 跳过 record header(5) + handshake header(4)
    if len(payload) < p + 34:
        return None
    p += 2                  # legacy_version
    p += 32                 # random
    sid_len = payload[p]
    p += 1
    session_id = payload[p:p + sid_len]
    p += sid_len
    cs_len = struct.unpack("!H", payload[p:p + 2])[0]
    p += 2
    ciphers = [struct.unpack("!H", payload[p + i:p + i + 2])[0]
               for i in range(0, cs_len, 2)]
    p += cs_len
    comp_len = payload[p]
    p += 1 + comp_len
    ext_end = struct.unpack("!H", payload[p:p + 2])[0] if len(payload) >= p + 2 else 0
    p += 2
    sni = None
    exts = []
    limit = min(len(payload), p + ext_end)
    while p + 4 <= limit:
        etype, elen = struct.unpack("!HH", payload[p:p + 4])
        p += 4
        edata = payload[p:p + elen]
        p += elen
        exts.append(etype)
        if etype == 0 and len(edata) >= 5:      # server_name
            nlen = struct.unpack("!H", edata[3:5])[0]
            sni = edata[5:5 + nlen].decode("ascii", "replace")
    return {"session_id": session_id, "sid_len": sid_len, "sni": sni,
            "ciphers": ciphers, "extensions": exts}


GREASE = {0x0a0a, 0x1a1a, 0x2a2a, 0x3a3a, 0x4a4a, 0x5a5a, 0x6a6a, 0x7a7a,
          0x8a8a, 0x9a9a, 0xaaaa, 0xbaba, 0xcaca, 0xdada, 0xeaea, 0xfafa}


def ja3(ch):
    ciphers = [c for c in ch["ciphers"] if c not in GREASE]
    return ",".join(str(x) for x in ciphers) + "|" + \
        ",".join(str(e) for e in ch["extensions"])


def main():
    seen = collections.OrderedDict()
    for linktype, ts, pkt in read_pcap(PCAP):
        r = parse_tcp(linktype, pkt)
        if not r:
            continue
        src, sport, dst, dport, payload = r
        if dport != TARGET_PORT:
            continue
        ch = parse_client_hello(payload)
        if not ch:
            continue
        if (src, sport) in seen:
            continue
        seen[(src, sport)] = True
        sid_hex = ch["session_id"].hex()
        print("=" * 68)
        print("来源      : %s:%s" % (src, sport))
        print("时间      : %d" % ts)
        print("SNI       : %s" % (ch["sni"] or "(无)"))
        print("session_id 长度: %d   (Reality 客户端应为 32)" % ch["sid_len"])
        print("前8字节   : %s" % (sid_hex[:16] or "(空)"))
        print("扩展数量  : %d" % len(ch["extensions"]))
        print("扩展列表  : %s" % ch["extensions"])
        print("有ALPN(16): %s" % (16 in ch["extensions"]))
        print("JA3(ciphers|ext): %s" % ja3(ch))
    if not seen:
        print("(没有捕获到任何 ClientHello)")


if __name__ == "__main__":
    main()
