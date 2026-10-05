#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
从 pcap 中提取 TCP 443 的 TLS ClientHello 特征，用于诊断 VLESS+Reality 客户端连不上。

提取内容：SNI、session_id 长度 + 前 8 字节、扩展数、cipher 列表、扩展列表
纯标准库实现，不需要 scapy / tshark。

用法：
    python3 parse_hello.py /tmp/reality_dbg.pcap

抓包：
    tcpdump -i any -nn -s 0 -w /tmp/reality_dbg.pcap "tcp port 443"

判读要点：
  - 认证成功的连接，服务端转发给伪装目标时 ClientHello 会被「改写」（扩展数明显变少）
  - 认证失败的连接，ClientHello 被「原封不动」转发
  - padding(21) 存在 + ALPN(16) 缺失 + iOS 系统栈顺序 => 客户端很可能没做 REALITY
"""
import struct
import sys
import collections

PCAP = sys.argv[1] if len(sys.argv) > 1 else "/tmp/reality_dbg.pcap"
TARGET_PORT = 443


def read_pcap(path):
    """产出 (linktype, ts_sec, pkt)。处理 Ethernet(1) / Linux SLL(113) / SLL2(276)。"""
    with open(path, "rb") as f:
        data = f.read()
    magic = data[:4]
    if magic == b"\xd4\xc3\xb2\xa1":
        endian = "<"
    elif magic == b"\xa1\xb2\xc3\xd4":
        endian = ">"
    elif magic == b"\x4d\x3c\xb2\xa1":
        endian = "<"   # 纳秒精度
    elif magic == b"\xa1\xb2\x3c\x4d":
        endian = ">"
    else:
        raise SystemExit("unknown pcap magic %r" % magic[:4])
    linktype = struct.unpack(endian + "I", data[20:24])[0]
    offset = 24
    while offset + 16 <= len(data):
        ts_sec, ts_usec, incl_len, orig_len = struct.unpack(endian + "IIII", data[offset:offset + 16])
        offset += 16
        pkt = data[offset:offset + incl_len]
        offset += incl_len
        yield linktype, ts_sec, pkt


def parse_tcp(linktype, pkt):
    """返回 (src, sport, dst, dport, payload) 或 None"""
    # 链路层头：以太网 14 字节 / Linux SLL 16 字节 / SLL2 20 字节
    # ⚠️ tcpdump -i any 生成的是 SLL/SLL2，不处理就会「一个包都解析不出」
    if linktype == 1:            # Ethernet
        if len(pkt) < 14:
            return None
        ethertype = struct.unpack("!H", pkt[12:14])[0]
        off = 14
        while ethertype == 0x8100:      # 可能多层 VLAN
            if len(pkt) < off + 4:
                return None
            ethertype = struct.unpack("!H", pkt[off + 2:off + 4])[0]
            off += 4
    elif linktype == 113:        # Linux SLL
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

    if ethertype == 0x0800:      # IPv4
        ip_off = off
        if len(pkt) < ip_off + 20:
            return None
        ihl = (pkt[ip_off] & 0x0F) * 4
        if pkt[ip_off + 9] != 6:                # 只看 TCP
            return None
        src = ".".join(str(b) for b in pkt[ip_off + 12:ip_off + 16])
        dst = ".".join(str(b) for b in pkt[ip_off + 16:ip_off + 20])
        frag = struct.unpack("!H", pkt[ip_off + 6:ip_off + 8])[0] & 0x1FFF
        if frag:                                # 跳过分片
            return None
        tcp_off = ip_off + ihl
    elif ethertype == 0x86DD:    # IPv6
        ip_off = off
        if len(pkt) < ip_off + 40:
            return None
        nh = pkt[ip_off + 6]
        if nh not in (6, 44):
            return None
        if nh == 44:                            # 分片头
            if len(pkt) < ip_off + 48 or pkt[ip_off + 40] != 6:
                return None
            tcp_off = ip_off + 48
        else:
            tcp_off = ip_off + 40
        src = ":".join("%02x%02x" % (pkt[ip_off + 8 + i], pkt[ip_off + 9 + i]) for i in range(0, 16, 2))
        dst = ":".join("%02x%02x" % (pkt[ip_off + 24 + i], pkt[ip_off + 25 + i]) for i in range(0, 16, 2))
    else:
        return None

    if len(pkt) < tcp_off + 20:
        return None
    sport, dport = struct.unpack("!HH", pkt[tcp_off:tcp_off + 4])
    data_off = (pkt[tcp_off + 12] >> 4) * 4
    payload = pkt[tcp_off + data_off:]
    return src, sport, dst, dport, payload


def parse_client_hello(payload):
    """从 TLS 记录里提取 SNI / session_id / cipher 列表 / 扩展列表"""
    if len(payload) < 6:
        return None
    if payload[0] != 0x16:          # handshake 记录
        return None
    if payload[5] != 0x01:          # ClientHello
        return None
    p = 5 + 4
    if len(payload) < p + 34:
        return None
    p += 2                          # legacy_version
    p += 32                         # random
    sid_len = payload[p]
    p += 1
    session_id = payload[p:p + sid_len]
    p += sid_len
    cs_len = struct.unpack("!H", payload[p:p + 2])[0]
    p += 2
    ciphers = [struct.unpack("!H", payload[p + i:p + i + 2])[0] for i in range(0, cs_len, 2)]
    p += cs_len
    comp_len = payload[p]
    p += 1 + comp_len
    ext_end = struct.unpack("!H", payload[p:p + 2])[0] if len(payload) >= p + 2 else 0
    p += 2
    sni = None
    exts = []
    ext_limit = min(len(payload), p + ext_end)
    while p + 4 <= ext_limit:
        etype, elen = struct.unpack("!HH", payload[p:p + 4])
        p += 4
        edata = payload[p:p + elen]
        p += elen
        exts.append(etype)
        if etype == 0 and len(edata) >= 5:      # server_name
            nlen = struct.unpack("!H", edata[3:5])[0]
            sni = edata[5:5 + nlen].decode("ascii", "replace")
    return {"session_id": session_id, "sni": sni, "ciphers": ciphers,
            "extensions": exts, "sid_len": sid_len}


GREASE = set(range(0x0a0a, 0xfafa + 1, 0x1010))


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
        if not ch or (src, sport) in seen:
            continue
        seen[(src, sport)] = True
        sid_hex = ch["session_id"].hex()
        ciphers = [c for c in ch["ciphers"] if c not in GREASE]
        print("=" * 66)
        print("来源        : %s:%s" % (src, sport))
        print("时间        : %d" % ts)
        print("SNI         : %s" % (ch["sni"] or "(无)"))
        print("session_id  : %d 字节  (Reality 客户端应为 32)" % ch["sid_len"])
        print("  前8字节   : %s" % (sid_hex[:16] if sid_hex else "(空)"))
        print("  完整      : %s" % sid_hex)
        print("扩展数      : %d" % len(ch["extensions"]))
        print("cipher列表  : %s" % ",".join(str(x) for x in ciphers))
        print("扩展列表    : %s" % ",".join(str(x) for x in ch["extensions"]))
    if not seen:
        print("(没有捕获到任何 ClientHello)")
        print("检查：抓包过滤条件是否正确 / pcap 链路层是否为 SLL(113) 或 SLL2(276)")


if __name__ == "__main__":
    main()
