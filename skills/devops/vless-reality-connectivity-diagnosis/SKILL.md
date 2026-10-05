---
name: vless-reality-connectivity-diagnosis
description: 诊断「VLESS+Reality 连不上，但同机 VMess/TLS 节点能连」的问题。用服务端 Xray debug 日志 + tcpdump 解析 ClientHello + 指纹对照实验，把「服务器端 vs 客户端」一次分清。含 3x-ui v3 开 debug 日志、客户端指纹兼容性实测结论
tags: [vless, reality, xray, 3x-ui, tcpdump, dpi, troubleshooting, shadowrocket]
difficulty: advanced
---

# VLESS+Reality 连不上：定位到客户端

## 何时用这个 skill

- 用户说「Reality 连不上 / 没有网」，但**同一台服务器上的 VMess+WS 或 VLESS+WS+TLS 能连**
- 需要判定是**服务器配置问题**还是**客户端 App 问题**
- 需要判断用户的流量是不是被链路中间设备改过

## 第 0 步：先理解 Reality 的失败形态（这是所有误判的根源）

| | VLESS + WS + TLS | VLESS + Reality |
|:---|:---|:---|
| 服务端如何认客户端 | 标准 TLS 握手 + 验证书 | **ClientHello 的 session_id 里塞了一段用「公钥」加密的密文**，服务端用私钥解出来才认 |
| 认证失败的后果 | 直接拒绝（用户看到明确报错） | **静默伪装**：把连接原样中转给 `dest` 目标站 |
| 用户侧表现 | 连接失败 | **能连上"某个东西"但没网**、疯狂重连、或报 `received real certificate` |

⚠️ **最容易误判的两点：**
1. Reality 认证失败**不会**报错给客户端，用户只会觉得"连上了但没网"。别指望用户描述能定位。
2. 服务端对**已认证和不认证**的连接**都会**把 ClientHello 中转给 dest（伪装机制），所以「看到转发了微验证书」本身**不能**判定失败。必须用下面的字节流/日志判据。

## 第 1 步：排除服务器（先做，最省事）

```bash
# a) 从另一台机器用完全相同的参数做对照连接，判据是「出口IP == 服务端IP」
# b) 全局可达性（不是本地防火墙问题）
curl -s -H "Accept: application/json" "https://check-host.net/check-tcp?host=<IP>:443&max_nodes=12"
#    等 ~20s 再查结果
curl -s -H "Accept: application/json" "https://check-host.net/check-result/<request_id>"
```

对照连接成功 + 多国节点可达 ⇒ **服务器没问题，锁定客户端**。

## 第 2 步：开服务端 debug 日志（决定性证据）

**Xray 会明确告诉你认证结果。** 但 3x-ui 面板的日志级别在它自己生成的 `config.json` 里，直接改会被覆盖。最省事的办法：**临时停面板，用独立实例接管同一端口，用户完全不用改配置。**

```bash
# 1) 停面板（它的 xray 子进程会一起停，端口释放）
systemctl stop x-ui

# 2) 写独立配置：Reality 参数照抄线上那份，只加 debug 日志
#    log: {"loglevel":"debug","error":"/var/log/xray-reality-debug.log","access":"/var/log/xray-reality-access.log"}
#    inbound: 同端口同 privateKey/serverNames/shortIds/dest，clients 列表照抄（含 flow 差异）
/usr/local/x-ui/bin/xray-linux-amd64 -test -c /root/xray-reality-debug.json   # 先验语法

# 3) 前台跑（用工具的后台模式保持挂起），让用户重连原节点
/usr/local/x-ui/bin/xray-linux-amd64 run -c /root/xray-reality-debug.json

# 4) 测完恢复
systemctl start x-ui
```

### 日志判据表（背下来）

| 日志行 | 含义 |
|:---|:---|
| `proxy/vless/inbound: received request for tcp:xxx` + access 日志 `... email: xxx` | ✅ **认证成功**，隧道建立 |
| `REALITY: processed invalid connection from <IP>:<port>: authentication failed or validation criteria not met` | ❌ **认证失败**，服务端没解出密文 |
| 客户端侧 `REALITY: received real certificate (potential MITM or redirection)` | ❌ 客户端收到真实目标站证书 = 服务端没认它，原样中转给 dest 了 |

`authentication failed or validation criteria not met` 覆盖：AEAD 解密失败（公钥不对）、shortId 不在列表、超出 maxTimeDiff/clientVer 限制。**日志无法进一步区分，需靠第 3/4 步。**

## 第 3 步：抓包看客户端到底发了什么

```bash
# 抓 ClientHello（-i any 是 Linux SLL 链路层，解析脚本已适配）
tcpdump -i any -nn -s 0 -w /tmp/dbg.pcap "tcp port 443"
# 拉回本地解析
python3 scripts/parse_client_hello.py /tmp/dbg.pcap        # 逐条明细
python3 scripts/flow_analyze.py  /tmp/dbg.pcap <客户端IP>   # 按连接汇总字节流
```

### 要看的四个字段

| 字段 | 正常值 | 异常含义 |
|:---|:---|:---|
| SNI | 必须 == 服务端 `serverNames` | 不匹配必然认证失败 |
| `session_id` 长度 | **32** | 不是 32 → 客户端根本没在做 Reality，只发了普通 TLS |
| **有 ALPN(16) 扩展吗** | 取决于 ClientHello 模板 | 客户端 UI 里设了 ALPN 却没有该扩展 ⇒ **包被链路改过**或 App 没按设置发包 |
| 扩展列表/顺序 | 对照一个已知能通的客户端 | 顺序完全不同 ⇒ 客户端用的指纹不是它 UI 上显示的那个 |

**关键判读（flow_analyze.py）：**
- ✅ 成功连接：客户端会发出 **ApplicationData(0x17)**
- ❌ 失败连接：客户端只发 547 字节（ClientHello + CCS）就没了；服务端回 9~11KB **纯 Handshake**（真实目标站证书链），**零 ApplicationData**

## 第 4 步：指纹对照实验（定位到 App 的具体毛病）

用本机 xray 客户端换 `fingerprint` 逐个试，同一套密钥：

| 指纹 | Xray 26.x 结果 |
|:---|:---|
| `chrome` | ✅ |
| `firefox` | ✅ |
| `safari` | ✅ |
| **`ios`** | ❌ **认证失败**（uTLS HelloIOS 无法承载 Reality 认证数据） |

⇒ **Xray 的 REALITY 不兼容某些 uTLS 指纹模板。**

**实测结论（2026-09，Xray 26.x）**：Shadowrocket 在 Reality 模式下**即使 UI 选了 Chrome，实际发出的仍是 iOS 形态 ClientHello**（无 ALPN、扩展顺序为 iOS 系统栈顺序）→ 服务端一律认证失败。
**修复只有一条路：换客户端。** iOS 上换 Xray/sing-box 核心的 App（FoXray / Streisand / Stash / sing-box），或确认用的是 App Store 最新正版（破解版/共享账号版的 Reality 模块常被改坏）。
**改服务端参数救不了**——认证在服务端拿到 ClientHello 那一刻就决定了。

## 第 5 步：给不依赖 Reality 的可用备选（一定要给）

用户卡在这里时，先给他一条**能用的 VLESS**，别让他裸奔。用 Let's Encrypt 的 **IP 证书**做 VLESS+WS+TLS 是最优解：

```bash
# acme.sh 已有 IP 证书（shortlived profile，约 6 天有效，自动续期）
~/.acme.sh/acme.sh --list
# 装证书 + 续期后自动重启面板
~/.acme.sh/acme.sh --install-cert -d <IP> \
  --cert-file /root/cert/ip/cert.pem --key-file /root/cert/ip/privkey.pem \
  --fullchain-file /root/cert/ip/fullchain.pem \
  --reloadcmd "systemctl restart x-ui"
```

对应的入站要点：`security=tls`、`wsSettings.path=/xxx`、证书走 `tlsSettings.certificates`。
**必须设 `alpn: ["http/1.1"]`** —— WS 跑在 HTTP/1.1 上，协商成 h2 会直接断。
分享链接：`sni=<IP>`（证书 SAN 就是 IP，验证能过；实测 `Verify return code: 0`），`alpn=http/1.1`。

## 常见误判与坑

| 坑 | 表现 | 解法 |
|:---|:---|:---|
| 拿"服务端转了目标站证书"当失败证据 | 得出错误结论 | 中转在成功/失败时都发生。**只看 debug 日志和 ApplicationData** |
| `pkill -f xxx.json` 杀掉自己 | 命令 exit_code **-15**、无任何输出 | 命令行本身也含该串。用 `pkill -f 'xxx\.jso[n]'`，或从 `ss -tlnp` 取 PID 再 `kill -9 $PID` |
| 并发测试脚本端口冲突 / TIME_WAIT | 出现**假阴性**（好指纹也报失败） | 每个用例用**不同端口**；测之前必须确认 `ss -tlnp` 里有该 socks 端口在监听 |
| 一条命令里 `setsid ... &` 又跑测试 | 整条被 SIGTERM(-15) | 用工具的后台模式起进程，测试另开一条命令 |
| Xray 26.x 客户端配置 `allowInsecure` | 启动即失败 `feature "allowInsecure" has been removed` | 改用 `pinnedPeerCertSha256`，或直接不带（证书有效时不需要） |
| 3x-ui v3 的 `/panel/api/inbounds/setEnable/<id>/false` | 返回空、状态没变 | 不要依赖它。要腾端口直接 `systemctl stop x-ui` |
| 以为 3x-ui 生成的 `config.json` 是唯一真相 | 读到 `inbounds` 只有 api 一条 | 面板会在启动时才把入站写全；读文件遇到"不全"先重读一次 |

## 协议选型速查（用户常问）

| | VLESS+Reality | VMess+WS(明文) | VLESS+WS+TLS |
|:---|:---|:---|:---|
| 速度 | 略快（少一层 WS 封装） | 略慢 | 中等 |
| 抗 DPI / 主动探测 | **最强** | 最弱（固定头模式，易识别） | 中（真 TLS，但证书签给 IP 这点可被识别） |
| 需要域名/证书 | 不需要 | 不需要 | 需要（IP 证书可用） |
| 适合 | 长期主力 | 临时顶 | Reality 不可用时的过渡 |

**给跨境电商/多账号用户的架构建议**：入口用 Reality（抗封锁 = 入口 IP 稳定），出口走**固定住宅 IP**（账户看到的脸不变）。**出口 IP 的干净度决定账号存活，与协议无关**；机房 IP 跑多账号必被标记。
