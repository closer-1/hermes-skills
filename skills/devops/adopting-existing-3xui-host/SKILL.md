---
name: adopting-existing-3xui-host
description: 接手一台「别人已经装好 3x-ui」的服务器 —— 用户只丢来「IP + SSH端口 + root密码」三行字、没说要干什么时用。含 60 秒体检一条命令、面板凭据三件套怎么取（账号是 bcrypt 无法反推）、不登录面板直接从 SQLite 读出入站参数、pbk 用 x25519 -i 反推、本机回连实测、check-host 中国方向定性、以及写进 socks5和vless存放表格时踩到的两个 gspread 坑。
tags: [xray, 3x-ui, x-ui, reality, vless, adoption, handover, sqlite, panel, check-host, gspread]
difficulty: intermediate
---

# 接手一台已装好 3x-ui 的机器

## 触发条件

用户发来三行字：`IP地址 / 端口 / 用户名 / 实例密码`，没有任何说明。
或明确说"登录下这台主机"、"把这台机器更新到表里"。

配套技能（先读这两个再动手）：

| 技能 | 用途 |
|:---|:---|
| `xray-installation-alibaba-cloud` | Reality dest 红线、BBR、SOCKS5 认证、批量部署脚本 |
| `google-sheets-service-account-delivery` | 按表头名定位写表、`=IMAGE()` 必 #REF!、gspread 坑 |

## 0. 心态：别先问"你要干什么"

用户的默认期望是「你看着办，按老流程」。**先花 60 秒体检并汇报，然后只问一句**要哪档处置：

1. 按标准流程办（Reality 443 + SOCKS5 带认证 + BBR + 1G swap，做完给链接）
2. 先别动，只做连通性/封锁定性
3. 只加固（BBR + swap + 关 IPv6），先不建节点
4. 这台有别的用途

> ⚠️ `clarify` 工具在 Telegram 通道下可能不可用（`Clarify tool is not available in this execution context`）。
> 那就把选项写进回复正文，让用户回个数字。

## 1. 一次性抓全状态

```bash
sshpass -p '<PW>' ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null \
  -o ConnectTimeout=20 -p <PORT> root@<IP> 'hostname; echo ---; \
  . /etc/os-release; echo $PRETTY_NAME $VERSION_ID; uname -r; \
  echo ---; nproc; free -h; df -h /; echo ---; \
  systemctl is-active x-ui 2>/dev/null; \
  ss -tlnp | head -20; echo ---; \
  sysctl net.ipv4.tcp_congestion_control; swapon --show; echo ---; \
  curl -s -m 8 ipinfo.io'
```

判读（**直接写进汇报**，别只说"已连接"）：

| 观察 | 结论 |
|:---|:---|
| `x-ui` active + 面板端口 + 随机字母 basePath | 已部署过 3x-ui → **别重装**，走"查漏补缺" |
| `ss` 里只有面板端口 + sshd，没有 443 之类 | **入站一个都没建** → 需要建节点 |
| `tcp_congestion_control = cubic` | BBR 没开，跨境必慢 |
| `swapon --show` 空 | 无 swap，1C1G 机器跑 xray 有 OOM 风险 |
| `ipinfo.io` 的 org/city | **必须实测**，别信系统时区（Evoxt 常是 Europe/Berlin 却在美国） |

汇报用表格（用户偏好）：主机名/系统/配置/位置/swap/BBR/面板端口/入站数量。

## 2. 面板三件套（地址 / 账号 / 密码）

```bash
x-ui settings        # ★ 一次给出 port / webBasePath / SSL / Access URL，最省事
```

输出形如：

```
Panel is secure with SSL
hasDefaultCredential: false
port: 28792
webBasePath: /Dx2aV1nmhpMTBYjwpn/
Database: SQLite (/etc/x-ui/x-ui.db)
Access URL: https://<IP>:28792/Dx2aV1nmhpMTBYjwpn/
```

⚠️ **`x-ui settings | grep -Ei "port|webBasePath|username|password"` 取不到账号密码** ——
只打印 port/webBasePath。要账号密码得直查 SQLite：

```bash
python3 -c "import sqlite3;c=sqlite3.connect('/etc/x-ui/x-ui.db');
print([d[0] for d in c.execute('select * from users').description]);
print(list(c.execute('select id,username,password,login_epoch from users')))"
```

| 事实 | 说明 |
|:---|:---|
| `users.password` 是 **bcrypt 哈希**（`$2a$10$...`，60 字符） | **无法反推**。要登面板只能重置，别骗用户"能查出来" |
| `settings` 表是 **key-value 三列**（id/key/value） | 别写 `select settings from settings`（报 no such column） |
| 面板证书路径在 `settings.webCertFile` | 常见 `/root/cert/ip/fullchain.pem`（acme IP 证书） |
| `hasDefaultCredential: false` | 已改过默认密码，不必再提醒"快改密码" |

交付格式（用户要能直接点开）：

```
https://<IP>:28792/<basePath>/
```
提醒：自签证书会报不安全 → 高级 → 继续访问；**路径必须带尾斜杠**，否则 404。

## 3. 不登录面板，直接从 SQLite 读出入站参数

```bash
python3 - <<'EOF'
import sqlite3
c = sqlite3.connect("/etc/x-ui/x-ui.db"); c.row_factory = sqlite3.Row
for r in c.execute("select id,port,protocol,remark,settings,stream_settings,enable from inbounds"):
    d = dict(r)
    print("## id=%s port=%s proto=%s remark=%r" % (d["id"], d["port"], d["protocol"], d["remark"]))
    print(d["settings"]); print(d["stream_settings"])
EOF
```

一次拿到建 VLESS 链接所需的全部字段：

| 链接参数 | SQLite 来源 |
|:---|:---|
| UUID | `settings.clients[0].id` |
| flow | `settings.clients[0].flow`（无则空） |
| SNI | `stream_settings.realitySettings.serverNames[0]` 或 `target` |
| dest | `stream_settings.realitySettings.target` |
| shortIds | `stream_settings.realitySettings.shortIds[]`（取第一个） |
| pbk | `stream_settings.realitySettings.settings.publicKey` |
| 端口 | `inbounds.port`，**以 `ss -tlnp` 复核** |

⚠️ 输出里 `password` 字段会被工具层脱敏成 `***`，但 **id/pbk/shortId 不受影响**，够用。

🔴 **`pbk` 不能用私钥手算**（私钥→公钥是 x25519 scalarmult），必须用服务端二进制反推：

```bash
/usr/local/x-ui/bin/xray-linux-amd64 x25519 -i "<privateKey>"
# Password (PublicKey): xxxx   ← 这就是 pbk
# 顺便和库里 settings.publicKey 对比，必须一致
```

⚠️ `mixed` 协议的 `ip` 字段常是 `127.0.0.1` → **只能本机用，外部连不进来**。
写表时**如实写 `127.0.0.1`** 并主动提醒用户，别让他以为外面能连。

## 4. 本机回连实测（写表前必须做）

在目标机自己起一个临时 xray 客户端实例，穿过去，判据是**出口 IP == 该机 IP**：

```bash
mkdir -p /tmp/xt
cat > /tmp/xt/c.json <<'EOF'
{"log":{"loglevel":"warning"},
 "inbounds":[{"tag":"s","port":10888,"listen":"127.0.0.1","protocol":"socks","settings":{"udp":false}}],
 "outbounds":[{"tag":"proxy","protocol":"vless","settings":{"vnext":[{"address":"<IP>","port":<PORT>,
   "users":[{"id":"<UUID>","encryption":"none","flow":""}]}]},
  "streamSettings":{"network":"tcp","security":"reality","realitySettings":{
   "serverName":"<SNI>","fingerprint":"chrome","publicKey":"<PBK>","shortId":"<SID>","spiderX":"/"}}}]}
EOF
nohup /usr/local/x-ui/bin/xray-linux-amd64 -c /tmp/xt/c.json > /tmp/xt/x.log 2>&1 &
sleep 4
curl -s -m 20 --socks5-hostname 127.0.0.1:10888 https://ipinfo.io/ip    # 必须等于 <IP>
curl -s -o /dev/null -m 20 -w "http=%{http_code} time=%{time_total}\n" \
  --socks5-hostname 127.0.0.1:10888 https://www.google.com/generate_204   # 期望 204
PID=$(ss -tlnpH | grep :10888 | grep -oE 'pid=[0-9]+' | cut -d= -f2); kill -9 $PID
```

⚠️ **杀进程先取 PID 再 kill**，别 `pkill -f` —— 同一条命令里只要有该字面量就会自匹配，
命令 `exit_code -15` 且无输出。

实测基线（154.21.193.160 / Xray 26.6.22 / dest=www.nvidia.com）：出口 IP 正确、Google `204 / 0.24s`。

## 5. 中国方向可达性定性（用户的老规矩，别省）

```bash
curl -s -m 25 -H "Accept: application/json" -A "Mozilla/5.0" \
  "https://check-host.net/check-tcp?host=<IP>:<PORT>&max_nodes=12"
# 拿 request_id，sleep 18
curl -s -m 25 -H "Accept: application/json" -A "Mozilla/5.0" \
  "https://check-host.net/check-result/<request_id>"
```

解析（`/usr/bin/python3`）：

```python
import sys, json
d = json.load(sys.stdin)
for k, v in d.items():
    if not v: print(k, "等待"); continue
    r = v[0]
    if isinstance(r, dict) and "time" in r: print(k, "通 %.3fs" % r["time"])
    elif isinstance(r, dict) and "error" in r: print(k, "失败", r["error"])
    else: print(k, r)
```

12/12 全通 = 不是 IP 被墙，问题只会出在客户端参数。
⚠️ 带 `error` 的节点**逐条列出**，别只报"全通"。`r[0]` 可能是 dict 也可能是 list，两种都兼容。

## 6. 补齐 BBR + swap

用 `write_file` 在远端生成一小段 shell，执行后**立刻复核**（比在一条 ssh 里堆 `&&`/`||` 安全）：

```bash
# 远端脚本内容（scp 上去再 bash 执行）
sysctl -w net.core.default_qdisc=fq
sysctl -w net.ipv4.tcp_congestion_control=bbr
sysctl -p | tail -3

swapon --show
```

持久化两项分别处理，写完**逐项复核**：

| 项 | 复核命令 | 期望 |
|:---|:---|:---|
| sysctl 持久化 | `tail -3 /etc/sysctl.conf` | 有 fq + bbr 两行 |
| fstab 持久化 | `grep -c swapfile /etc/fstab` | 恰好 `1` |
| swap 生效 | `swapon --show` | 有 `/swapfile 1024M` |
| BBR 生效 | `sysctl net.ipv4.tcp_congestion_control` | `= bbr` |

⚠️ `fallocate -l 1G /swapfile` 后必须 `chmod 600` + `mkswap` + `swapon` 三步齐全，
少 `swapon` 就只有文件不生效；`grep -c` 返 2 说明重复追加过，要手工去重。

## 7. 写表：没有 `sheetrow_<IP>.json` 时怎么办

`append_nodes_to_sheet.py` 是给 `deploy_3xui_node.sh` 产出的 json 用的；
**接手别人装好的机器时没有这个 json** → 手写小脚本，按表头名定位：

```python
hdr = [h.strip() for h in ws.row_values(1)]
idx = {h: i for i, h in enumerate(hdr)}
def build(vals): return [vals.get(h, "") for h in hdr]
```

目标表 `socks5和vless存放表格` = `1tbckJUvL4oEtHkWcE8waMWyf3aAh4nGI0kjJ06bVyU0`，工作表1（gid=0）。
**不要臆想列数** —— 该表从 11 列长到 **14 列**（用户中间插了「3x-ui地址/账号/密码」三列）。

### 链接模板

```
vless://<UUID>@<IP>:<PORT>?type=tcp&security=reality&pbk=<PBK>&fp=chrome&sni=<SNI>&sid=<SID>&spx=%2F&flow=none#<备注>
```

- `spx` 的 `/` 必须写成 `%2F`，否则链接在客户端里被截断
- `flow` 三处必须严格一致（服务端 client / 链接 / 客户端 App）；服务端为空就写 `flow=none`
- 二维码列用活公式：`=IMAGE("https://api.qrserver.com/v1/create-qr-code/?size=300x300&data="&ENCODEURL(I{行号}))`
  （⚠️ 在该环境下 `=IMAGE()` 实际会显示 `#REF!`，见 sheets 技能；仍按表中原有风格写，保持一致）
- 行高拉到 160px，否则二维码看不见

### 本次实测踩到的两个 gspread 坑

| 坑 | 表现 | 解法 |
|:---|:---|:---|
| 误以为"直连"更快，把代理环境变量清掉 | 脚本**空输出、exit 0**（被 timeout 杀但管道吞掉信号）；白等 2 轮 | 本机访问 Google API **必须走 `http://127.0.0.1:10809`**，脚本开头显式 `os.environ[k] = "http://127.0.0.1:10809"`，**不要清空** |
| `timeout 60 python3 x.py 2>&1 \| tail` | 只报 `[Command timed out after 60s]`，看不到 traceback | `terminal` 外层给 `timeout=200`，脚本内 `timeout 170`；先跑 5 秒探针确认 oauth 通 |

写入脚本骨架（含说明区插行、IP 去重、回验）见
`google-sheets-service-account-delivery` 的「往用户既有表追加行」+「表底有说明区时 insertDimension」。

## 8. 收尾要主动指出的三件事（用户一定会追问）

1. **面板密码取不到**（bcrypt）→ 问一句"要不要我重置"
2. **dest 若是 nvidia/yahoo 之类** → 建议再补一条 `www.apple.com` 的 443 入站
   （苹果国内可达、伪装更好；主技能明确：**避开微软系**，会 100% 认证失败）
3. **面板端口对公网全开** → 提议加 IP 白名单只放行用户出口 IP
   （用户对出口 IP 稳定性极敏感：入口被封 = 换 IP = 账号环境变 = 成本）

## 验收清单

- [ ] 体检表已回给用户（含实测 IP 归属，不是猜的）
- [ ] 面板 Access URL 完整（含尾斜杠）
- [ ] 明确说出"密码取不到、需重置"而不是编一个
- [ ] 回连实测：出口 IP == 机器 IP 且 Google 204
- [ ] check-host 12 节点逐条报（不是只报"全通"）
- [ ] BBR + swap 已开且写进持久化配置，四项复核都过
- [ ] 表按表头名写入，回验读回该行内容
- [ ] 主动提醒 socks 只监听 127.0.0.1（外部连不进）
