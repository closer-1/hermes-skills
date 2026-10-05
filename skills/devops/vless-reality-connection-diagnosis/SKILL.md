---
name: vless-reality-connection-diagnosis
description: 诊断「VLESS+Reality 节点连不上」但同机其它协议(VMess/WS等)能连的问题。核心判据=逐连接 TLS 字节流里有没有 ApplicationData（服务端只回 9~11KB 纯 Handshake 证书链=认证被拒）。再用 ClientHello 的 SNI/session_id/扩展指纹找线索，用「自己的机器做对照 + 换链路(蜂窝) + 换端口」A/B 定位是客户端还是线路。含两个纯标准库 pcap 解析脚本和 check-host 全球可达性验证。
tags: [reality, vless, xray, 3x-ui, tcpdump, pcap, tls, troubleshooting, clienthello, proxy]
difficulty: advanced
---

# VLESS+Reality 客户端连不上 的诊断流程

## 何时用

- 用户说「节点连不上」，但**同一台服务器上其它协议（VMess+WS / Trojan 等）能正常连**
- 服务端自测通过，从第三方机器端到端实测也通过
- 需要区分：是**客户端配置错**、还是**网络被阻断**、还是**服务端问题**

## 核心判据：逐连接 TLS 字节流（唯一可靠的判据）

**不要用「转发时扩展数有没有被改写」判断成败 —— 那条启发式已被证伪。**
实测中我自己的**成功**连接同样在伪装目标侧留了中转副本，差点据此误判。

可靠判据是**单条连接内 TLS record 的类型构成**（用 `scripts/flow_analyze.py`）：

| | ✅ 认证成功 | ❌ 认证失败 |
|:---|:---|:---|
| 客户端→服务端 | ~5.4KB：`CCS, Handshake, **ApplicationData ×N**` | ~547B：`CCS, Handshake`（**零应用数据**） |
| 服务端→客户端 | `Handshake` + **`ApplicationData ×N`** | 9~11KB **纯 `Handshake`**（= 伪装目标的真实证书链），之后什么都没有 |
| 后续 | 隧道正常收发 | 客户端拿到目标站的证书 → 发现不是自己人 → 断开 → 重连循环 |

**一句话**：`ApplicationData` 出现 = 通；服务端只吐出纯 Handshake 证书链然后闭嘴 = Reality 认证被拒。

重连频率也是强信号：**每秒约 2 次、单会话几百次** = 客户端在失败重连循环，不是「连得慢」。

### 必须做对照实验（否则会误判）

在同一台服务器上同时抓 **已知可用的客户端**（自己的第三方机器）和**用户的失败客户端**，用同一个脚本比对。
本次实测：我的 5/5 全部 `ApplicationData`；用户的 383/383 全部零应用数据 —— 差异一目了然，且能立刻排除「服务端配置错」。

## 步骤

### 1. 先排服务端（1 分钟）

```bash
systemctl is-active x-ui                  # active
ss -tlnp | grep 443                       # 有监听
fail2ban-client status                    # 3x-ui 会自动装 3x-ipl jail，看有没有封用户 IP
```

入站是否启用（sqlite）：

```bash
python3 -c "
import sqlite3
c=sqlite3.connect('/etc/x-ui/x-ui.db')
for r in c.execute('select id,remark,port,protocol,enable from inbounds'): print(r)
"
```

⚠️ **不要用面板的 `client_traffics` 表当作「用户连过」的证据** —— 那里面很可能全是你自己的测试流量。
实际踩过：看到 down=11.4MB 以为用户连过，其实是自己刚跑的 10MB 测速。**先和自己的测试记录对数量级**。

### 2. 再排网络（30 秒，能直接区分「IP 被墙」和「客户端问题」）

check-host.net 有全球节点（含伊朗 ir / 以色列 il / 俄罗斯 ru / 土耳其 tr）：

```bash
RID=$(curl -s -H "Accept: application/json" \
  "https://check-host.net/check-tcp?host=IP:PORT&max_nodes=12" \
  | python3 -c "import sys,json;print(json.load(sys.stdin)['request_id'])")
sleep 20
curl -s -H "Accept: application/json" "https://check-host.net/check-result/$RID"
```

12/12 通 → **不是网络问题**，往客户端查。注意本机若设了 `HTTP_PROXY`，测国外站点要加 `--noproxy '*'`。

### 3. ClientHello 取证（决定性步骤）

服务端开抓包：

```bash
tcpdump -i any -nn -s 0 -w /tmp/reality_dbg.pcap "tcp port 443"
```

> ⚠️ `-i any` 写出的 pcap，链路层是 **Linux SLL（linktype 113/276），不是以太网**。
> 自写解析器必须处理，否则现象是「一个 ClientHello 都解析不出来」。

解析（用本 skill 的 `scripts/parse_hello.py`，纯标准库，不需要 scapy/tshark）：

```bash
python3 scripts/parse_hello.py /tmp/reality_dbg.pcap
```

每个来源输出：SNI、session_id 长度、session_id 前 8 字节、扩展数、cipher 列表 + 扩展列表。

同目录还带一个 `scripts/flow_analyze.py` —— **它才是判成败的那个**（逐连接 TLS record 构成）：

```bash
python3 scripts/flow_analyze.py /tmp/reality_dbg.pcap              # 全部连接
python3 scripts/flow_analyze.py /tmp/reality_dbg.pcap 116.5.61.193 # 只看某个源 IP
```

### 判读表

| 观察 | 含义 |
|:---|:---|
| SNI ≠ 服务端 `serverNames`（或为空） | 客户端 SNI 填错 → 必然失败 |
| session_id 不是 32 字节 | 客户端**没在做 REALITY**（普通 TLS 栈 session_id 长度不定） |
| session_id 32B + SNI 正确 + 仍认证失败 | 公钥或 shortId 对不上。session_id 是按公钥加密的，**读不出来，只能靠排除法**（见下面「参数全对却仍失败」） |
| 扩展里缺 ALPN(16)、带 padding(21)、顺序是 iOS 系统栈 | 若 App 里**明确设了 ALPN**（如 `h2,http/1.1`）却抓不到该扩展 → 高度怀疑**包在链路上被改过**，而不是客户端没配 |
| 扩展里有 GREASE 值且每条连接都变（0xFAFA/0x5A5A/0x3A3A…） | 确定是 uTLS 类客户端在发包，不是裸系统栈 —— 可排除「App 完全没实现 Reality」 |
| **cipher 列表的形态** | 一眼认出客户端实际用的模板（见下表），比扩展列表更稳 |

#### 用 cipher 列表认模板（本次最有用的一招）

| 模板 | cipher suite 特征 | Reality 兼容性 |
|:---|:---|:---|
| Chrome / uTLS chrome | `35466, 4865, 4866, 4867, 49195, 49199, 49196, 49200, 52393, 52392, 49171, 49172, 156, 157, 47, 53` —— **短列表，无 CBC 套件** | ✅ 通 |
| iOS / Safari / uTLS HelloIOS | 前面同样是 TLS1.3 套件，**后面还拖一串 CBC 老套件**：`…49162, 49161, 49172, 49171, 157, 156, 53, 47, **49160, 49170, 10**` —— 长列表 | ❌ **Xray 26.x 认证必失败** |

含 `49160/49170/10`（CBC）是 iOS/Safari 模板的标志。**App UI 写着 Chrome、cipher 列表却是 iOS 形态 ⇒ UI 设置没生效**，换客户端是唯一解，改服务端救不了。

### 3.5 参数全对却仍认证失败时，做这两个 A/B 对照

用户的 App 截图能证明参数值填对了（公钥/短ID/SNI/指纹/UUID 全对），但服务器仍然认不出 —— 此时**只剩两类原因**，用对照实验分开：

| 对照 | 做法 | 结果含义 |
|:---|:---|:---|
| **换链路** | 让用户**关掉 WiFi 用蜂窝/4G** 连同一个节点 | 蜂窝通 = **用户那条宽带/路由器在改包**（对应上面「缺 ALPN」的现象）；蜂窝也不通 = 客户端 App 问题 |
| **换端口** | 同参数在**非 443 端口**（如 9443）再建一个入站 | 换端口通 = 线路对 **443** 有特殊处理；不通 = 与端口无关 |

**2026-09 实测结论：换端口这条路多数是死胡同。** 用户 443 与 9443 上发出的 ClientHello 是**同一个模板**（都不含 ALPN、cipher 列表相同、扩展顺序相同）→ 与端口无关，直指客户端。
判定方法：**两个端口同时抓包**，再逐字段对比同一源 IP 的包：
`tcpdump -i any -nn -s 0 -w /tmp/port_cmp.pcap "tcp port 443 or tcp port 9443"`
同模板 ⇒ 排掉端口因素；形态不同 ⇒ 线路对某端口做了手脚。

两个对照都给出「换一个二维码 + 手动参数表」，别只给二维码（扫码丢字段是高频坑）。

### 4. 根因与修法

| 根因 | 修法 |
|:---|:---|
| `flow` 不一致（服务端 `xtls-rprx-vision`、客户端没带；或反之） | 两边必须**严格一致**。给用户加一个 **flow 为空**的客户端做对照 |
| shortId 对不上，或客户端把该字段丢了 | 服务端 `realitySettings.shortIds` 里**追加空字符串 `""`** 做容错。实测：加空值后「空 shortId 客户端」可正常连接 |
| 公钥 pbk 错 | 服务端私钥反推：`xray x25519 -i <privateKey>`，输出里的 **Password (PublicKey)** 就是 pbk |
| 客户端 TLS 类型没选 REALITY（选了 none/TLS） | 这会让 App 只发普通 TLS。**手动录入 > 扫码**，扫码常丢字段 |
| SNI 填成 IP 或留空 | 必须等于服务端 `serverNames`（如 `www.microsoft.com`） |

**万能兜底**：给用户一份「最宽容配置」= flow 空 + shortId 可空 + **手动参数表（不要只给二维码）**。

### 5. 加一个其它协议做 A/B 对照（强烈推荐）

同服务器加一个 **VMess+WS**（无 TLS）入站 —— 参数最少、容错最高：

- VMess 通 + Reality 不通 → **100% 客户端 Reality 配置问题**，不是网络也不是服务端
- 两个都不通 → 回到第 1/2 步

## 踩坑清单

| 坑 | 表现 | 解法 |
|:---|:---|:---|
| `pkill -f xxx.json` 杀掉自己 | 整条命令 **exit_code -15**、毫无输出 | 命令行里只要出现该字符串就会被自匹配 —— 同一行写了 `nohup xray run -c /tmp/xxx.json` 也会中招。改用 `PID=$(ss -tlnpH \| grep <端口> \| grep -oE 'pid=[0-9]+' \| cut -d= -f2); kill -9 $PID`。**一次会话里连中 3 次，务必先拿 PID** |
| 工具输出把长 base64/链接打码 | 打印出来是 `vmess://eyJ2Ij...IifQ==` | 分片打印（每 8~40 字符一行）再自己拼接 |
| `tcpdump -i any` 的 pcap 解析不出东西 | 0 个 ClientHello | 处理 linktype 113/276（SLL / SLL2） |
| 服务端自连测试通过但用户连不上 | — | 服务端自连毫无意义，必须从**第三方机器**起 reality 客户端实测，判据是出口 IP == 服务端 IP |
| 用「转发时扩展被改写」判成败 → 误判 | 自己的**成功**连接在伪装目标侧同样留了中转副本 | 改用 `flow_analyze.py` 看 `ApplicationData` 有没有出现 |
| 把 `client_traffics` 里有流量当成「用户连上了」 | down=11.4MB 实际是自己刚跑的 10MB 测速 | 和自己当次测试的量级对一下；也可看 VMess 那类旁证客户端的量 |
| 只给二维码就完事 | 扫码丢字段（公钥被截断等）防不胜防 | 二维码 **+ 手动参数表** 一起给，并让用户点开「公钥」栏核对完整值 |

## 3x-ui v3 相关的坑（做上面的操作会用到）

| 坑 | 表现 | 解法 |
|:---|:---|:---|
| API 403 `Route does not match URL` | 以为要登录 | v3 **没有 `/login` 接口**。用 `Authorization: Bearer <XUI_API_TOKEN>`，token 在 `/etc/x-ui/install-result.env` |
| API 404 | — | base path 末尾带 `/` 再拼 `/panel/...` 会变双斜杠。`BASE_PATH.rstrip("/")` 后拼接 |
| `add/inbound` 报 `cannot unmarshal string into ... tgId of type int64` | — | 客户端字段 `tgId` 必须是整数 `0`，不能是 `""` |
| 改入站 | — | `POST /panel/api/inbounds/update/<id>`，需回传完整 payload，且 `settings`/`streamSettings`/`sniffing` 都必须是 **JSON 字符串**而非嵌套对象 |

## 交付给用户时的话术要点

说人话、给对照实验，别只说「服务器没问题」：
1. 列出**已验证通过的项**（服务、端口、全球可达性、第三方实测）
2. 给出**抓包证据**（原样转发 vs 改写转发）
3. 给**两条对照线**（flow 空 / flow=vision；Reality / VMess）
4. 要用户提供：**App 名称+版本** + **节点编辑页截图**（看 TLS 类型有没有选 REALITY）
5. 先给一个已确认可用的协议顶着用

## 附录：重新下发全套密钥（排除「旧值被 App 缓存」）

用户换 App / 换手机后仍失败时，值得换一套全新密钥再试。要点：

1. 全新生成：`xray x25519` 取私钥/公钥 + `os.urandom(8).hex()` 作 shortId + 新 UUID
2. 用 `POST /panel/api/inbounds/update/<id>` 下发，`settings`/`streamSettings` 必须是 **JSON 字符串**
3. **同一入站内挂两个客户端**（一个 `flow=xtls-rprx-vision`、一个 `flow=""`），给用户两套链接做对照
4. ⚠️ **`/usr/local/x-ui/bin/config.json` 是滞后文件**：update 成功后读它可能还是旧值，但**运行中的 xray 已生效**（实测新密钥可直接连通）。别据此以为更新失败
5. 验证持久化必须走**数据库 + 重启**，否则重启后可能回退到旧密钥：

```bash
python3 -c "
import sqlite3, json
c = sqlite3.connect('/etc/x-ui/x-ui.db')
for r in c.execute('select stream_settings, settings from inbounds where port=443'):
    st, s = json.loads(r[0]), json.loads(r[1])
    print('priv:', st['realitySettings']['privateKey'])
    print('sids:', st['realitySettings']['shortIds'])
    print([(x['id'], x.get('flow', '')) for x in s['clients']])
"
systemctl restart x-ui && sleep 8
# 重启后再读一次 config.json，确认没有回退
```

6. 交付时**明确说明旧参数已作废**，并要求用户在客户端里**先删旧节点再导入**（同备注名的旧节点会继续用缓存配置）
