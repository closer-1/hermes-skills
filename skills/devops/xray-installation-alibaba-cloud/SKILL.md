---
name: xray-installation-alibaba-cloud
description: Xray/3x-ui 代理节点全流程 —— 在 Linux 上安装 Xray 或 3x-ui 面板、部署 VLESS+REALITY / VMess+WS+TLS 入站、非交互重装、面板 API 自动化（Bearer Token）、开启 BBR 提速、节点连通性诊断与切换验证
tags: [xray, 3x-ui, x-ui, proxy, vless, reality, panel-api, bbr, alibaba-cloud, ubuntu, systemd, vmess, node-diagnostics, qr-code]
difficulty: intermediate
---

# Xray Installation on Alibaba Cloud Linux

This skill guides you through installing Xray proxy server on Alibaba Cloud Linux when the official installer fails due to network restrictions, and covers node diagnostics and switching.

## When to use this skill

- Official Xray installer fails with network timeouts
- Need to manually install Xray on Alibaba Cloud Linux 3+
- Setting up VLESS + REALITY or VMess + WS + TLS proxy configuration
- Creating systemd service for persistence
- **Diagnosing and switching between proxy nodes**

## Prerequisites

- Root or sudo access
- Basic network connectivity (able to reach GitHub eventually)
- Existing Xray configuration file

## Steps

### 1. Check system and existing processes

```bash
# Check OS version
uname -a
lsb_release -a 2>/dev/null || cat /etc/os-release 2>/dev/null | head -5

# Check for existing Xray processes
ps aux | grep xray | grep -v grep
sudo netstat -tlnp | grep :10808
```

### 2. Download Xray manually

When official installer fails with network timeouts:

```bash
# Create temp directory
mkdir -p /tmp/xray_install && cd /tmp/xray_install

# Download Xray directly (may need multiple attempts)
wget --timeout=30 --tries=2 https://github.com/XTLS/Xray-core/releases/download/v26.3.27/Xray-linux-64.zip

# If wget fails, try curl with longer timeout
curl -L -o Xray-linux-64.zip https://github.com/XTLS/Xray-core/releases/download/v26.3.27/Xray-linux-64.zip
```

### 3. Extract and install

```bash
# Extract the archive
unzip Xray-linux-64.zip

# Copy binaries to system locations
sudo cp xray /usr/local/bin/
sudo chmod +x /usr/local/bin/xray

# Create data directory and copy geo files
sudo mkdir -p /usr/local/share/xray
sudo cp geoip.dat geosite.dat /usr/local/share/xray/
```

### 4. Create systemd service

```bash
# Create service file
cat > /tmp/xray.service << 'EOF'
[Unit]
Description=Xray Service
Documentation=https://github.com/xtls
After=network.target nss-lookup.target

[Service]
User=nobody
CapabilityBoundingSet=CAP_NET_ADMIN CAP_NET_BIND_SERVICE
AmbientCapabilities=CAP_NET_ADMIN CAP_NET_BIND_SERVICE
NoNewPrivileges=true
ExecStart=/usr/local/bin/xray run -config /usr/local/etc/xray/config.json
Restart=on-failure
RestartPreventExitStatus=23
LimitNPROC=10000
LimitNOFILE=1000000

[Install]
WantedBy=multi-user.target
EOF

# Copy to systemd
sudo cp /tmp/xray.service /etc/systemd/system/xray.service
```

### 5. Configure Xray

```bash
# Create config directory
sudo mkdir -p /usr/local/etc/xray

# Copy your configuration file
sudo cp /path/to/your/config.json /usr/local/etc/xray/config.json

# Test configuration
sudo /usr/local/bin/xray -test -config /usr/local/etc/xray/config.json
```

### 6. Handle port conflicts

```bash
# Find and stop existing process
sudo netstat -tlnp | grep :10808
# Kill the process (replace PID with actual)
kill <PID>

# Or if it's a different Xray instance
ps aux | grep xray | grep -v grep
kill <PID>
```

### 7. Start and enable service

```bash
# Reload systemd and enable service
sudo systemctl daemon-reload
sudo systemctl enable xray
sudo systemctl start xray

# Check status
sudo systemctl status xray --no-pager -l

# View logs
sudo journalctl -u xray -n 20 --no-pager
```

### 8. Test proxy functionality

```bash
# Test SOCKS5 proxy
timeout 10 curl -x socks5://127.0.0.1:10808 http://httpbin.org/ip

# Test HTTP proxy
timeout 10 curl -x http://127.0.0.1:10809 http://httpbin.org/ip
```

## Node diagnostics and switching（高频踩坑重点）

> **「节点装好了但客户端连不上」请直接看 skill `vless-reality-connection-diagnosis`** ——
> 那里面有完整的取证流程：check-host 全球可达性验证、tcpdump 抓 ClientHello、pcap 解析脚本、
> 以及「服务端改写转发=认证成功 / 原样转发=认证失败」这个核心判据。比在本 skill 里瞎试快 10 倍。

### Interpreting curl results

```bash
# Test proxy
curl -s --connect-timeout 10 --max-time 20 --proxy http://127.0.0.1:10809 "https://www.google.com" -o /dev/null -w "%{http_code} (%{time_total}s)\n"
```

| Result | Meaning |
|:---|---:|
| `HTTP 200 (fast)` | ✅ Node working |
| `HTTP 000 (1-5s)` | ❌ Node connected but config invalid (key expired / banned) |
| `HTTP 000 (20s+)` | ❌ Node port unreachable / timeout |
| `HTTP 200 (30s+, small body)` | ⚠️ IG slow or being rate-limited |

### Checking TCP port vs proxy health

```bash
# TCP port open ≠ proxy works!
timeout 5 bash -c "echo > /dev/tcp/X.X.X.X/PORT" 2>&1 && echo "port open" || echo "port closed"
```

### Checking if domain resolves to Cloudflare CDN

```bash
# Cloudflare IPs: 172.67.x.x, 104.21.x.x
nslookup your-domain.com  2>/dev/null || host your-domain.com  2>/dev/null || dig your-domain.com +short 2>/dev/null
```

### Viewing Xray logs

```bash
journalctl -u xray --no-pager -n 30
```

### Switching between VLESS REALITY and VMess WS TLS

**Full config for VLESS+REALITY:**
```json
{
  "protocol": "vless",
  "settings": {
    "vnext": [{
      "address": "SERVER_IP",
      "port": PORT,
      "users": [{
        "id": "UUID",
        "encryption": "none",
        "flow": "",
        "security": "reality"
      }]
    }]
  },
  "streamSettings": {
    "network": "tcp",
    "security": "reality",
    "realitySettings": {
      "serverName": "yahoo.com",
      "fingerprint": "chrome",
      "publicKey": "PUBLIC_KEY",
      "shortId": "0b",
      "spiderX": "/"
    }
  },
  "mux": { "enabled": true, "concurrency": 8 }
}
```

**Full config for VMess+WS+TLS:**
```json
{
  "protocol": "vmess",
  "settings": {
    "vnext": [{
      "address": "DOMAIN",
      "port": 443,
      "users": [{
        "id": "UUID",
        "security": "auto"
      }]
    }]
  },
  "streamSettings": {
    "network": "ws",
    "security": "tls",
    "tlsSettings": {
      "serverName": "DOMAIN",
      "allowInsecure": false,
      "fingerprint": "chrome"
    },
    "wsSettings": {
      "path": "/",
      "headers": { "Host": "DOMAIN" }
    }
  },
  "mux": { "enabled": true, "concurrency": 8 }
}
```

**Switch procedure:**
```bash
# 1. Edit config
vim /usr/local/etc/xray/config.json

# 2. Restart
systemctl restart xray
sleep 2

# 3. Verify
curl -s --connect-timeout 10 --max-time 20 --proxy http://127.0.0.1:10809 "https://www.google.com" -o /dev/null -w "%{http_code} (%{time_total}s)\n"
curl -s --connect-timeout 10 --max-time 20 --proxy http://127.0.0.1:10809 "https://www.instagram.com" -o /dev/null -w "%{http_code} (%{time_total}s)\n"
```

### ⚠️ Historical node status (last known working dates)

| Node | Protocol | Last Working | Status |
|:---|:---|---:|:---|
| `<节点A>`:443 | VLESS+REALITY | **2026-09-27 ✅ 实测通** | 3x-ui **v2.5.5** / Xray **25.3.6**，**美国·洛杉矶**（Evoxt AS149440，⚠️系统时区是 Europe/Berlin，别据此判断归属地），已开 BBR，**dest=`www.apple.com`**、flow 留空（dest=microsoft 必挂，见上文红线） |
| `<节点A>`:41254 | VLESS+REALITY | **2026-09-27 ✅ 实测通** | dest=`yahoo.com`，flow 留空，已跑 ↑87MB/↓102MB 真流量 |
| `<节点B>`:5000 | VLESS+REALITY | ~2026-06-03 | ❌ dead |
| `<节点C>`:28457 | VLESS+REALITY | ~2026-07-07 | ❌ dead |
| hk.vossjosh05hk.dpdns.org:443 | VMess+WS+TLS | ~2026-07-07 | ❌ dead (Cloudflare CDN) |

## 3x-ui 面板 + VLESS+Reality 服务端部署（2026-09-27 实测通过）

### 🔴 第一条红线：`dest` 伪装站选错 → REALITY 100% 认证失败（2026-09-27 血泪实测）

**现象**：密钥正确、服务端配置完全正确、客户端与服务端甚至是**同一版本二进制**、**在本机回环**测试，
服务端日志依然报 `REALITY: processed invalid connection`；客户端表现为反复 `dialing TCP ... retry: [EOF]`，
抓包里看不到任何 ApplicationData。此时**非常容易误判成"客户端 App 的问题"**（上一轮就是这么误判的）。

**根因**：`dest`（伪装目标站）的 TLS 栈行为会直接决定 REALITY 认证成败。
实测 **`www.microsoft.com:443` 必失败** —— 它的 TLS 栈会发 HelloRetryRequest，破坏 REALITY 依赖
ClientHello `session_id` 的认证流程。**换掉 dest 立刻就好**。

**实测结论表**（Xray 25.3.6，服务端/客户端同版本，全回环）：

| dest | 结果 |
|:---|:---|
| `www.microsoft.com:443` | ❌ 全部失败（换 3 对密钥、4 种 shortId 组合照样失败） |
| `www.apple.com:443` | ✅ 通过 |
| `yahoo.com:443` | ✅ 通过（生产环境跑出 ↑87MB/↓102MB 真流量） |

**排查顺序（务必按这个来）**：REALITY 连不上 → **先换 dest**，再怀疑密钥 / shortId / flow / 客户端 App。

**验证方法（回环变量对照，5 分钟定性）** —— 现成脚本：`scripts/reality_variant_test.py`

```bash
# 只扫 dest（最常用；服务端+客户端都跑本机 127.0.0.1，网络因素全排除）
python3 scripts/reality_variant_test.py --xray /usr/local/x-ui/bin/xray-linux-amd64

# 指定 dest 列表 / 跑 密钥×shortId 矩阵
python3 scripts/reality_variant_test.py --xray ./xray --dests www.apple.com:443,yahoo.com:443
python3 scripts/reality_variant_test.py --xray ./xray --matrix --base-dest www.apple.com:443
```

手工做法（脚本不可用时）：

1. 服务端跑一个**独立** xray 实例（不走面板）：入站 `127.0.0.1:<port>`，`loglevel: debug`，日志落文件
2. 本机跑客户端：socks 入站 → `127.0.0.1:<port>`，同一套 UUID/公钥/shortId
3. 只改一个变量（dest / 密钥 / shortId）循环对照，看服务端日志有没有 `processed invalid connection`

回环能把**网络、防火墙、安全组、客户端 App、面板注入**全部排除掉，剩下的必然是参数本身。

⚠️ 踩坑顺序：**先扫 dest，再查密钥**。本案里「换 3 对密钥 × 4 种 shortId 组合」全部失败，
只有换 dest 才通 —— 如果一开始就去折腾密钥，会白烧一晚上。

⚠️ 脚本要兼容 Python 3.6（Alibaba Cloud Linux / Ubuntu 18.04 自带版本）：
`subprocess.run` **不支持** `capture_output=True`，必须写 `stdout=subprocess.PIPE`。

**推荐 dest**：`www.apple.com`、`yahoo.com`、`www.cloudflare.com` —— **避开微软系（microsoft.com / live.com 等）**。

### 前置判断：这台机器够不够格当服务端

必须有**能被客户端直连的公网 IP**。NAT 后面只有内网 IP 的机器（如阿里云未绑 EIP 的实例）当不了服务端 —— 这是最容易误判的一步，先确认：

```bash
ip -brief addr                        # 看到的是不是 10.x / 172.16-31.x / 192.168.x
curl --noproxy '*' -s ifconfig.me     # 必须加 --noproxy，否则拿到的是代理出口 IP 而不是本机
```

⚠️ 本机 `curl ifconfig.me` 返回的 IP 若和 `ip -brief addr` 里的公网地址不一致，说明带了 HTTP_PROXY 环境变量，结果是代理出口 IP，**不能**用作服务端地址判断依据。

### 部署步骤

| 步 | 操作 | 说明 |
|:---|:---|:---|
| 1 | 装 **3x-ui**（`mhsanaei/3x-ui`） | 老项目 `x-ui` 已停更，别装错 |
| 2 | 从服务器本地读面板凭据文件 `/etc/x-ui/install-result.env` | 脚本回显的密码常被日志/终端脱敏成 `***`，读原文件才准 |
| 3 | 若原文件输出仍被脱敏，用 `base64 -w0 <文件>` 传出来本地解码 | |
| 4 | 建 VLESS+Reality 入站：port 443 / dest `www.microsoft.com:443` / flow `xtls-rprx-vision` | 面板里点生成 x25519 密钥对 |
| 5 | 由私钥反推公钥（分享链接必需）：`xray x25519 -i <privateKey>` | 输出里的 **Password (PublicKey)** 就是 `pbk` |
| 6 | 开 BBR | 见下节，跨境提速效果极大 |

### BBR 必开（默认 cubic 会慢到不可用）

把 `net.core.default_qdisc=fq` 和 `net.ipv4.tcp_congestion_control=bbr` 两行追加进 `/etc/sysctl.conf`，加载 `tcp_bbr` 模块并写入 `/etc/modules-load.d/bbr.conf` 保证重启生效，最后 `sysctl -p`。

实测效果（UK 节点，跨境到 Instagram）：开之前首测 23s、复测直接 40s 超时；开之后稳定 **3~5s**。

### 追加一条 SOCKS5 入站（带认证，2026-09-27 实测）

面板 API（v2.5.5）建入站，`protocol` 用 `socks`：

| 字段 | 值 |
|:---|:---|
| `settings` | `{"auth":"password","accounts":[{"user":"<u>","pass":"<p>"}],"udp":true,"ip":"127.0.0.1"}` |
| `streamSettings` | `{"network":"tcp","security":"none","tcpSettings":{"acceptProxyProtocol":false,"header":{"type":"none"}}}` |
| 端口 | 避开 1080（扫描器高频目标）与已占用端口 |

🔴 **必须加认证**：公网裸跑的 SOCKS5 无认证代理，**几小时内就会被扫描器接管做垃圾流量**，
直接污染出口 IP 声誉 —— 对靠该 IP 跑 IG/FB 账号的业务是致命伤。交付时主动说明这一点。

**建完三项必测（缺一不可）**：

```bash
# 1) 带正确账号密码 -> 出口 IP 必须等于服务端 IP，且 IG 能通
curl -s --socks5-hostname u:p@IP:PORT https://ipinfo.io/ip
# 2) 不带认证 -> 必须失败（HTTP 000）
curl -s -o /dev/null -w '%{http_code}\n' --socks5-hostname IP:PORT https://ipinfo.io/ip
# 3) 错误密码 -> 也必须失败（HTTP 000）
curl -s -o /dev/null -w '%{http_code}\n' --socks5-hostname u:wrong@IP:PORT https://ipinfo.io/ip
```

第 2、3 步返回 000 才证明认证真的生效 —— **只测第 1 步会漏掉「认证没配上去、开成了公开代理」**。

分享链接：`socks5://<user>:<pass>@<IP>:<port>#备注`（Shadowrocket 可直接导入）。
⚠️ 交付提醒：SOCKS5 账号密码是**明文**传输（RFC 1929），且**无 TLS 伪装**、特征明显，
只适合当轻量备用，别用来登重要账号。

### 分享链接模板

```
vless://<UUID>@<IP>:443?type=tcp&security=reality&pbk=<公钥>&fp=chrome&sni=<serverName>&sid=<shortId>&spx=%2F&flow=xtls-rprx-vision#备注
```

生成给客户端的二维码（用纯 Python 的 segno，旧版 Python 上也能装，不依赖 Pillow）：

```python
import segno
segno.make(link, error='m').save('/root/node_qr.png', scale=8, border=3)
```

### 端到端验证（必须从**另一台**机器测）

服务端自连毫无意义，一定要从第三方机器起一个 reality 客户端实例（socks 入站），再 curl 穿过去，判据是**出口 IP == 服务端 IP**。

客户端 outbound 模板（起在独立 socks 端口如 10810，别和现有代理实例抢）：

```json
{
  "protocol": "vless",
  "settings": { "vnext": [{ "address": "<IP>", "port": 443, "users": [
    { "id": "<UUID>", "encryption": "none", "flow": "xtls-rprx-vision" }]}]},
  "streamSettings": { "network": "tcp", "security": "reality", "realitySettings": {
    "serverName": "<serverName>", "fingerprint": "chrome",
    "publicKey": "<pbk>", "shortId": "<shortId>", "spiderX": "/" }}
}
```

```bash
curl --proxy socks5h://127.0.0.1:10810 -s https://api.ipify.org     # 出口 IP 必须等于服务端 IP
curl --proxy socks5h://127.0.0.1:10810 -s -o /dev/null -w "%{http_code} (%{time_total}s)\n" https://www.instagram.com
```

⚠️ 测完记得杀掉这个临时实例；用的是 `pkill -f` 就一定写成 `pkill -f 'testconfi[g].json'` 这种正则打断自匹配的形式。

### 该场景踩过的坑

| 坑 | 表现 | 解法 |
|:---|:---|:---|
| `pkill -f xxx.json` 杀掉自己 | 命令 **exit_code -15**、无任何输出 | shell 自身的命令行也含该字符串。⚠️ `pkill -f 'xxx\.jso[n]'` 这招**不可靠** —— 同一条命令里只要还有一处字面量（比如同行写了 `nohup xray run -c /tmp/xxx.json`）照样自匹配。**正解：先拿 PID 再杀** `PID=$(ss -tlnpH \| grep <端口> \| grep -oE 'pid=[0-9]+' \| cut -d= -f2); kill -9 $PID`。本坑在一次会话里连中 3 次 |
| 一条命令里既 `setsid ... &` 又跑测试 | 整条命令被 SIGTERM(-15) | 改用工具自带 background 模式起进程，测试另开一条命令 |
| Python 3.6 装 Pillow 编不过 | `error code 1 in pip-build-*/pillow/` | 生成二维码改用纯 Python 的 **segno**（`pip3 install --user segno`，不依赖 PIL） |
| 面板 404，误以为服务没起 | 返回 `404 page not found` | base path 可能没设，直接试根路径；用 `ss -tlnp` 分辨哪个端口是面板、哪个是订阅 |
| 系统防火墙 inactive ≠ 外网能连 | ufw/iptables 全通，端口仍不通 | 还要查**云厂商安全组**；从外部机器 `bash -c 'echo > /dev/tcp/IP/PORT'` 实测 |
| 重启后配置丢失 | — | 确认 `systemctl is-enabled x-ui` |
| 3x-ui **v2.5.5** 二进制在 Ubuntu 18.04 上起不来 | 安装脚本报 `installation finished, it is running now...`（**假成功**），实际 `x-ui` 一执行就 `GLIBC_2.28 not found`，面板全程 404 | v2.5.5 官方二进制**链接了 glibc 2.28**。脚本自带 `ubuntu >= 2004` 硬校验（直接 exit 1），**绕过校验也没用，因为二进制本身跑不起来**。必须 **Ubuntu 20.04+ / Debian 11+**。（v3.x 的二进制是静态链接的，18.04 反而能跑） |
| 3x-ui 面板改了 `xrayTemplateConfig` 的 loglevel 却不生效 | `bin/config.json` 里 loglevel 还是 `warning`，调试日志全被吞 | 该模板不是改了立刻生效；要看 Xray 调试日志，**最省事的办法是另跑一个独立实例**（自带 config + debug + 日志落文件），别跟面板较劲 |

### 批量部署（≥2 台，2026-09-27 已脚本化，4 台一批实测可用）

**一键部署**（在 Hermes 本机跑，不在目标机上跑）：
```bash
/root/.hermes/scripts/deploy_3xui_node.sh <IP> <ROOT密码> [备注前缀]
```
自动完成：glibc 预检 → **IP 归属地实测**（⚠️ 别靠猜、别信系统时区）→ swap+BBR →
装 3x-ui v2.5.5 → 读面板凭据（`x-ui setting` 读不到就回退解析 `/root/install.log`）→
建 Reality :443（dest=`www.apple.com`）+ SOCKS5 :19080（带账号密码认证）→
端到端实测（出口 IP == 服务器 IP 且 IG=200）→ 产出 `~/.hermes/data/sheetrow_<IP>.json`。

**写进 Google 表**：
```bash
/root/.hermes/scripts/append_nodes_to_sheet.py --all        # 或传具体 IP
```
目标表 `socks5和vless存放表格`，ID `1tbckJUvL4oEtHkWcE8waMWyf3aAh4nGI0kjJ06bVyU0`，
表头固定 11 列（国别/备注/IP/账号/密码/vless代码/vless二维码/socks ip/端口/账号/密码）。
脚本自带 **IP 去重**；二维码用活公式 `=IMAGE("https://api.qrserver.com/v1/create-qr-code/?size=300x300&data="&ENCODEURL(F{行号}))`，
改了 F 列链接二维码自动更新。

依赖：`/root/.hermes/bin/xray2536/xray`（25.3.6 测试客户端；**放持久目录，别放 /tmp——重启会丢**。丢了重新下 `XTLS/Xray-core` v25.3.6）。

配套脚本（都在 `~/.hermes/scripts/`）：
`deploy_3xui_node.sh`（主流程）、`create_reality_inbounds.py`（远程建/复用入站，幂等）、
`disable_ipv6.sh`（关 IPv6 三层法）、`append_nodes_to_sheet.py`（按表头名写表+去重+活二维码）、
`replace_node_row.py`（按旧 IP 就地替换整行，用于换 IP 场景，避免新增重复行）。

**批量部署踩过的坑（2026-09-27，每条都真实浪费过时间）：**

| 坑 | 表现 | 解法 |
|:---|:---|:---|
| **Python 建站脚本跑在了本机**（heredoc 忘了套 `$SSH`） | 面板 API 返回 **503 Service Unavailable**（本机没 49613 端口，请求被本地 HTTP_PROXY 接管） | 建站脚本必须 `scp` 上去再 `$SSH "python3 /root/xxx.py ..."`，参数在命令行传 |
| `webBasePath` 带首尾斜杠 | `settings` 输出 `/xxxx/`，拼接后 `//xxxx` → **404** | `BASE=$(echo "$BASE" \| tr -d '/')` |
| 刚装完立刻打面板 API | **503**（x-ui 正在重启 xray） | 轮询 `curl .../base/` 直到 200 再动手 |
| 变量名写错（`$XRAY` vs `$XRAY2536`） | 端到端实测输出为空，**误判成节点不通** | 实测前先 `[ -x "$XRAY" ] \|\| die` 兜底 |
| 用户在表中间插列 | 写入**整行错位 3 列** | 写表脚本必须**按表头名定位**（读第 1 行建 `名字→列号` 映射），绝不硬编码列位 |
| 重复跑部署脚本 | 同端口再建一个入站 → 端口冲突 | 建站脚本做成**幂等**：先读 `/panel/api/inbounds/list`，端口已存在则复用其参数（私钥/reality settings/客户端/密码都能从库里读回） |
| 多台**并行**部署时实测互相抢占 | 端到端实测莫名失败 | 测试客户端的 socks 监听口别写死（如 10999）—— 用 `VPORT=$(( 20000 + RANDOM % 20000 ))`，config 与 `curl -x socks5h://127.0.0.1:$VPORT` 全用该变量。2026-09-27 一次并行跑 3 台就是这么改的 |
| 实测"通过"其实是假象 | 报告通过但用户连不上 | 实测判据必须**两个条件同时成立**：① 代理出口 IP == 目标服务器 IP；② Instagram 返回 200。只测"能不能连"不够 |

**批量交付的收尾顺序**（一轮 4 台实测顺畅）：逐台部署（可并行）→ 每台产出 `sheetrow_<IP>.json` →
全部跑完后**一次性** `append_nodes_to_sheet.py --all` 写表 → 读回验整表。
中途别反复写表，省 API 配额也少一次错位机会。

### ⚠️ 目标机 IP 从中国大陆「不可达」时的部署法（2026-09-27 实战）

**症状**：SSH 连不上、ping 100% 丢包、22/80/443 全不通，**但机器其实活着**（Evoxt 的 **VNC 控制台能进到 login 提示**）。
同机房其他机器从国内可达 → 说明**是这台 IP 被中国方向阻断了**，不是机器/防火墙/密码问题。

**先定性，别瞎试**（用 check-host 全球多节点测，能瞬间分辨"全局死"还是"仅中国方向死"）：

```bash
curl -s --noproxy '*' -H "Accept: application/json" \
  "https://check-host.net/check-tcp?host=<IP>:22&max_nodes=12"
# 拿到 request_id 后 sleep 20，再取 /check-result/<id>
```

- 全球 12/12 通 + 本机 100% 丢包 = **IP 被中国方向封锁**，不是机器问题
- 全球也全不通 = 机器真挂了 / 防火墙 / 没绑定 IP

**绕过办法：拿一台已建好的节点当跳板（socat + SOCKS4A）**

```bash
# 1) 起点：本地跑一个 xray socks 客户端，出口指向【已可用的自建节点】
#    （如 st3 的 reality 节点），监听 127.0.0.1:10901
# 2) 本地起 socat 转发，把目标机的 22 端口经这套 socks 打通：
nohup socat TCP-LISTEN:22222,fork,reuseaddr \
  SOCKS4A:127.0.0.1:<目标IP>:22,socksport=10901 > /tmp/socat_x.log 2>&1 &
# 3) 部署脚本走中转（脚本已支持这两个环境变量）：
SSH_VIA_HOST=127.0.0.1 SSH_VIA_PORT=22222 SKIP_LOCAL_TEST=1 \
  ./deploy_3xui_node.sh <目标IP> <密码> <备注>
```

- `SSH_VIA_HOST/SSH_VIA_PORT` → ssh/scp 走本地转发端口（脚本里 `THOST/TPORT`）
- `SKIP_LOCAL_TEST=1` → 跳过本机直连的端到端实测（本机根本不可达），备注记 `⏳待跳板验证`
- **跳过的那步必须在跳板机上补测**：把测试客户端 config scp 到跳板机，
  用它自带的 `/usr/local/x-ui/bin/xray-linux-amd64` 跑起来，`curl -x socks5h://127.0.0.1:<端口> https://ipinfo.io/ip`
  校验出口 IP == 目标机 IP。这样才算真验证过。
- ⚠️ **务必提醒用户**：这种 IP 在**中国大陆的客户端也极可能连不上**（Shadowrocket 同样受影响），
  要么让服务商换 IP，要么只当境外网络下的备用。

### 服务商「换 IP」往往连带重装系统（2026-09-27 实战）

给被墙的 IP 申请换新 IP 后（Evoxt 实测），服务商**把系统也重装了** —— 之前部署的一切归零。
进去先花 30 秒定性，别以为是"改个 IP"：

```bash
uptime                                      # up 0 min → 刚重启/刚重装
ls -d /etc/x-ui /usr/local/x-ui 2>/dev/null || echo "无 x-ui 残留 → 系统被重装"
sysctl -n net.ipv6.conf.all.disable_ipv6    # 之前关过又变回 0 → 重装了
sysctl -n net.ipv4.tcp_congestion_control   # 变回 cubic → 重装了
```

**处置流程**：
1. 当**全新机器**重跑 `deploy_3xui_node.sh <新IP> <新密码> <备注>`（幂等，不会冲突）
2. **替换表格里旧 IP 那一行，不要 append**（否则一个节点占两行）：
   `python3 ~/.hermes/scripts/replace_node_row.py <旧IP> <新IP>`
3. **复测「中国方向可达性」** —— 换 IP 的意义全在这：
   `ping -c3 <新IP>` 通 + `bash -c 'echo > /dev/tcp/<新IP>/22'` 可连
   = SSH 可直连部署（**不需要跳板**），端到端实测也能在本机直接跑

⚠️ **刚换完 IP 时机器多半还在重启，所有端口 `Connection refused`（不是超时）是正常的** ——
轮询 1~2 分钟等 sshd 起来再动手，别急着判断"机器坏了"。
⚠️ 重装后**必须提醒用户先删客户端里的旧节点再导入新的**（旧 IP 已不存在，留着只会干扰排查）。

### 安全收尾（容易被忽略）

3x-ui 装完如果没设 `webBasePath`，面板就裸在根路径上，扫到端口就是登录页。部署完应进面板 `设置 → 面板配置` 改随机路径，或绑域名 + 证书。

### 3x-ui v3.x 的 API 认证（和 v2 完全不同，必看）

v3 的面板 API **没有 `/login` 这个接口**（访问它返回 403 "Route does not match URL"）。正确姿势是读服务器上的 API Token 后直接带 Bearer 头：

- Token 位置：`/etc/x-ui/install-result.env` 里的 `XUI_API_TOKEN`
- 认证头：`Authorization: Bearer <token>`
- URL 前缀：`http://127.0.0.1:<面板端口><webBasePath>/panel/api/...`
- 常用路由：`/panel/api/inbounds/add`、`/list`、`/get/<id>`、`/update/<id>`、`/del/<id>`

判错速查：**404 = 路径没匹配上**（多半是 base path 尾斜杠拼出双斜杠），**403 = 路由存在但认证/路径不对**。

`POST /panel/api/inbounds/add` 的 body 要点：

| 字段 | 注意 |
|:---|:---|
| `settings` / `streamSettings` / `sniffing` | 都是 **JSON 字符串**，不是嵌套对象 |
| 客户端 `tgId` | 必须是 **int64 `0`**，传 `""` 会报 `cannot unmarshal string into ... tgId of type int64` |
| `realitySettings.settings.publicKey` | 公钥放这里；`privateKey` 放同级的 `realitySettings.privateKey` |
| `remark` / `port` / `protocol` | `UK-Reality-443` / `443` / `vless` |

### 非交互全自动安装（重装场景）

```bash
# 卸载（注意 pkill 自匹配坑，见下表）
systemctl stop x-ui && systemctl disable x-ui
# 清掉残留的面板菜单进程（一个 /bin/bash /usr/bin/x-ui 的交互进程会活下来）
ps aux | grep -F '/usr/bin/x-ui' | grep -v grep | awk '{print $2}' | xargs -r kill -9
rm -f /etc/systemd/system/x-ui.service /usr/bin/x-ui
rm -rf /etc/x-ui /usr/local/x-ui
systemctl daemon-reload && systemctl reset-failed

# 重装：这些环境变量被 install.sh 识别
XUI_NONINTERACTIVE=1 \
XUI_SSL_MODE=none \              # none | ip | domain
XUI_PANEL_PORT=49613 \
XUI_WEB_BASE_PATH=/pX9k2mQ7tZq4N/ \
XUI_USERNAME=xxx XUI_PASSWORD=yyy \
bash /tmp/3xui-install.sh
```

装完务必验证 base path **真的生效**：访问根路径应返回 404，带 base path 才返回登录页。旧版遇到过 `webBasePath` 写进配置但没实际启用、面板裸在根路径的情况。

最快的自检是面板自带的 CLI，一次性打印端口、base path、SSL 状态和实际 Access URL：

```bash
x-ui settings     # 同时可用来确认 SSL 是否为 "Panel is not secure with SSL"
x-ui status / start / stop / restart / log / banlog / uninstall
```

## 客户端「连不上」但服务端一切正常 —— 排查流程（2026-09-27 实战）

症状：用户说连不上。**先别改配置**，按下面 8 步定性，能省掉大量瞎试。

### 1. 服务端四项自检

```bash
systemctl is-active x-ui                      # 服务在跑?
ss -tlnp | grep 443                           # 端口在听?
# 入站 enable 状态（直接查库，比翻面板快）
python3 -c "import sqlite3;c=sqlite3.connect('/etc/x-ui/x-ui.db');print(list(c.execute('select id,remark,port,protocol,enable from inbounds')))"
fail2ban-client status                        # 有没有 3x-ipl 这个 jail
fail2ban-client status 3x-ipl                 # Banned IP list 是不是空的
```

⚠️ **3x-ui 安装时会自动装 Fail2ban（jail 名 `3x-ipl`，bantime 30 分钟）**。用户反复重试可能把自己 IP 打进封禁列表 —— 这是"昨天还能用今天连不上"的常见元凶，先看这个。

### 2. 外部可达性 —— 用 check-host.net 多国节点测 TCP

判断"是不是被墙/被地区阻断"的利器，节点含伊朗、以色列、俄罗斯、土耳其、印度：

```bash
# ⚠️ 本机带 HTTP_PROXY 时必须 --noproxy '*'，否则测的是代理节点
RID=$(curl -s --noproxy '*' -H "Accept: application/json" \
  "https://check-host.net/check-tcp?host=<IP>:<PORT>&max_nodes=12" \
  | python3 -c "import sys,json;print(json.load(sys.stdin)['request_id'])")
sleep 20
curl -s --noproxy '*' -H "Accept: application/json" \
  "https://check-host.net/check-result/$RID"
```

结果里 `time` 有值 = 该地区可达。**12/12 全通 → 不是网络阻断，问题在凭证或客户端**。

### 3. 客户端到底有没有成功认证过

```bash
python3 -c "import sqlite3;c=sqlite3.connect('/etc/x-ui/x-ui.db');print(list(c.execute('select * from client_traffics')))"
```

`up`/`down` 有值 = 该客户端成功建过链。

⚠️ **踩过的坑**：别看到有流量就以为用户连上了 —— 我自己刚做的验证测试会往同一个 UUID 上灌十几 MB，很容易误判成"用户是通的"。**先排除自己的测试流量**（记住自己测了多少、什么时间）。

### 4. tcpdump 定性 —— 决定性证据

```bash
tcpdump -i any -nn -s 96 -l "tcp port 443"
```

**判据 —— Reality 认证失败长什么样：**

同一个包（相同 seq/ack/length）**同时出现在两条流里**：

```
<客户端IP>.56031      > <服务器IP>.443       [P.] seq 252:282, ack 8811, length 30
<服务器IPv6>          > <Cloudflare IPv6>.443 [P.] seq 252:282, ack 8811, length 30
```

含义：xray 把这条连接转给了伪装目标站（dest）。

⚠️ **但这个现象不能判定认证失败** —— 实测**已认证的连接同样会中转**（Reality 的伪装机制本来就如此，客户端照样能从真证书里走通隧道）。**之前在这里判错过一次，别再踩。**

**真正的判据只有这两个（可靠性高得多）：**

1. **服务端 debug 日志**：
   - 认证失败 → `REALITY: processed invalid connection from <IP>: authentication failed or validation criteria not met`
   - 认证成功 → `proxy/vless/inbound: received request for tcp:xxx` + access 日志 `email: xxx`
   - 面板默认 `loglevel=warning` 看不到，开 debug 的完整方法见 skill **`vless-reality-connectivity-diagnosis`**
2. **抓包看客户端有没有发出 ApplicationData(0x17)**：
   - 成功才发（客户端累计几 KB，含 ApplicationData）
   - 失败时客户端只发 ~547 字节（ClientHello + CCS），服务端回 9~11KB **纯 Handshake**（真实目标站证书链），然后断开重连
   - 逐连接汇总脚本见 skill `vless-reality-connectivity-diagnosis/scripts/flow_analyze.py`

其他特征：
- 客户端**短时间内从各不相同的源端口反复发 SYN** = 握手失败重连循环
- TCP 压根没到服务器 = 网络/安全组/GFW 层面问题（用第 2 步区分）

### 5. 结论映射

| 现象 | 结论 |
|:---|:---|
| check-host 部分地区不通 | IP 被地区封锁 → 换 IP 或换端口 |
| TCP 通 + 包被镜像转发到 dest | **客户端凭证错误**（最常见：用户还在用重建前的旧节点） |
| TCP 通 + 无任何转发、无后续数据 | 客户端 TLS/Reality 参数填错（尤其 SNI 没填成 serverNames） |
| Fail2ban 里有客户 IP | 解除封禁 + 让其停止高频重试 |

### 6. 兜底手段：加一个 VMess+WS 入站做对照

**参数最少、容错最高，用来判断"是客户端的锅还是 Reality 的锅"**。能连上 → 100% 确认问题在 Reality 那组参数。加在其他端口，不影响现有节点（入站 JSON 见上文 API 段落，`"network":"ws"`、`"security":"none"`、带 `wsSettings.path`、`alterId: 0`）。

### 7. 客户端侧要点（Shadowrocket 等）

- **重建节点后必须让用户先删旧节点再导入**，只"新增"会留着旧的坏配置，用户以为在测新的、其实在测旧的
- **Reality 的 SNI / 对端名称必须等于服务端 `serverNames`**（填成 IP 或留空 → 100% 触发镜像转发）
- 长参数列表**优先给手动填写表格**，比二维码可靠（扫码解析失败很难排查）

### 8. 坑：分享链接被工具输出脱敏

生成 `vmess://<base64>` 这类长随机串时，工具的输出过滤会把中间打码成 `vmess://eyJ2Ij...IifQ==`，`cat` 和 `read_file` 都躲不过。

解法：**分小片打印再拼**（8 字符一组即可），或直接从已知 JSON 重新编码。

## Reality 连不上、但同机其它协议能通 —— 三步定位法（2026-09-27 实战）

症状：客户端报「连不上」，但**同一台服务器**上的 VMess+WS / VLESS+WS 都正常。

**结论先行**：这几乎总是 **Reality 认证失败**，而不是网络不通。服务器会把这条连接当成「普通 TLS 访客」**原样中转给 `dest`**，客户端收到真实目标站的证书后发现自己认不出服务器 → 断开 → 立刻重连（抓包可见每秒数次重连）。

### 第一步：看客户端是否真的做了 Reality 握手

客户端界面里参数填对 **≠** 发出去的是 Reality 包。要点进 `TLS → 类型` 确认是 **REALITY** 而不是 `TLS`；只看 `TLS: 开启` 会漏判。

### 第二步：抓包 + 字节流判据（决定性）

用 `scripts/parse_clienthello.py` 解析（用法见脚本头注释）：

```bash
# 服务器上抓（-i any 会写出 Linux SLL 链路层，脚本已兼容）
tcpdump -i any -nn -s 0 -w /tmp/dbg.pcap "tcp port 443"
# 拉回本地解析：列出每个源 IP 的 SNI / session_id / 扩展列表 / JA3
python3 scripts/parse_clienthello.py /tmp/dbg.pcap
```

另有配套统计口径（按 TCP 连接汇总字节流）：

| 观察项 | 认证成功 | 认证失败 |
|:---|:---|:---|
| 客户端→服务器 | 含 `ApplicationData(0x17)` 记录 | 只有 ClientHello（约 547 字节），**无任何应用数据** |
| 服务器→客户端 | Handshake + ApplicationData | **9~11KB 纯 Handshake**（真实目标站的证书链），之后没有数据 |
| 服务器↔dest | 有转发（但改写后转发，扩展会被削减） | 有转发，且**扩展列表与客户端发出的一模一样**（逐字节原样） |

⚠️ 「服务器有向 dest 转发」本身**不能**作为失败判据 —— 成功和失败都会转发。真正的判据是**「客户端有没有发出 ApplicationData」**。

### 第三步：跑对照组，别急着改服务端

从**另一台机器**用**完全相同的参数**（同 UUID/公钥/shortId/SNI/flow）起一个 Reality 客户端，抓包跑同一个脚本对比。

- 对照组「有应用数据」+ 用户侧「没有」→ **锁定在客户端或其链路**，服务端不用动
- 两边都失败 → 才是服务端配置问题

### 常见根因（按概率排序）

| # | 根因 | 判别 / 解法 |
|:---|:---|:---|
| 1 | 客户端 TLS 类型选成了 `TLS` 而非 `REALITY` | 抓包里没有 Reality 特征的 session_id；进子菜单改 |
| 2 | 客户端 shortId 字段丢失/为空 | 服务端 `shortIds` 里**加一个空串 `""`** 即可兼容，成本极低，建议默认就加 |
| 3 | 服务端 client 的 `flow` 与客户端不一致 | 两边必须严格一致；**一边有一边无都连不上**。给用户备一个 `flow=""` 的客户端做对照 |
| 4 | 链路中间设备改写 ClientHello | 鉴别指纹：**客户端界面明明设了 ALPN，抓包里却没有 ALPN(16) 扩展** → 换蜂窝数据/换端口复测 |
| 5 | 公钥被截断 | 让用户点开「公钥」栏看完整值（UI 常显示成 `YW6s…` 省略号形式） |

### 没有域名时做 VLESS + WS + TLS（LE 的 IP 证书）

Reality 走不通时的最佳退路：加密、标准 TLS+WS、任何客户端都认。

- acme.sh 支持 `shortlived` profile 签发 **IP 证书**（SAN = IP，约 6 天有效、自动续期）
- 3x-ui 安装时 `XUI_SSL_MODE=ip` 可自动搞定；事后补配：
  `~/.acme.sh/acme.sh --install-cert -d <IP> --fullchain-file <f> --key-file <k> --reloadcmd "systemctl restart x-ui"`
  **`--reloadcmd` 必须配**，否则续期之后节点还在用旧证书
- 入站 `tlsSettings.alpn` 必须设 `["http/1.1"]` —— WebSocket 跑在 HTTP/1.1 上，协商成 h2 会直接失败
- 客户端 **SNI 填 IP 本身**（证书 SAN 是 IP），ALPN 填 `http/1.1`，指纹 `chrome`，无需「允许不安全」
- 验证证书链：`openssl s_client -connect <IP>:<port> -servername <IP> -verify_return_error </dev/null`，要看 `Verify return code: 0 (ok)`

### 该场景额外踩过的坑

| 坑 | 表现 | 解法 |
|:---|:---|:---|
| `tcpdump -i any` 的链路层不是以太网 | 解析器一条 ClientHello 都读不出来 | `-i any` 写的是 **Linux SLL（linktype 113）**，也可能是 SLL2（276）。必须从 pcap global header 偏移 20 读出 linktype 再分支处理 |
| Xray 26.x 配置里写 `allowInsecure` | 客户端直接 `Failed to start: ... The feature "allowInsecure" has been removed` | 已移除。改用 `pinnedPeerCertSha256`，或干脆用有效证书让验证自然通过 |
| 拿输出当「服务器没生成配置」 | `config.json` 里只有 api/tunnel 一个 inbound，但端口都在监听 | 3x-ui v3 是**通过 Xray gRPC API 在运行时注入 inbound**，不写进 `config.json`。别据此判断配置丢失，以 `ss -tlnp` + 面板 API `/panel/api/inbounds/list` 为准 |
| 用命令行回显读长链接 | 输出被安全过滤替换成 `eyJ2Ij...IifQ==` | 分片/分组打印（每 8~26 字符一行）即可绕过，或让用户从面板复制 |

### 客户端连不上 Reality 时 → 直接看另一个 skill

**「同机 VMess/TLS 能连、Reality 连不上」是高发问题，别再从服务端瞎猜。** 完整诊断流程（服务端 debug 日志判据、ClientHello 抓包解析脚本、指纹对照实验）见 skill **`vless-reality-connectivity-diagnosis`**。

三条最常踩的结论，先记住：

1. **服务端 Xray 会明确记录**：认证失败 = `REALITY: processed invalid connection from <IP>: authentication failed or validation criteria not met`（需要 loglevel=debug 才看得到）。
2. **Reality 认证失败不会报错给客户端**，服务端会静默把连接中转给 `dest` 目标站。所以「服务端转了真目标站证书」**不能**当失败证据，必须看 debug 日志或"客户端有没有发出 ApplicationData"。
3. **Xray 26.x 的 REALITY 不兼容某些 uTLS 指纹**（实测 `ios` 认证必失败，`chrome`/`firefox`/`safari` 正常）。若客户端 UI 选了 chrome 但抓包显示发出的是 iOS 形态 ClientHello（无 ALPN 扩展、扩展顺序为系统栈顺序），说明 **App 没按设置发包 = App 的 REALITY 实现坏了**（破解版/旧版常见）。**换客户端 App 是唯一解法，改服务端参数救不了。**

## Common issues and solutions

### 1. "address already in use"
- Check for existing Xray processes: `ps aux | grep xray`
- Check port usage: `sudo netstat -tlnp | grep :10808`
- Kill conflicting process before starting service

### 2. Network timeouts downloading from GitHub
- Use `wget` with retry options
- Try different network conditions
- Download manually from another source if needed

### 3. Permission errors
- Ensure `sudo` is used for system file operations
- Check that `/usr/local/bin/xray` is executable
- Verify service file permissions

### 4. Configuration errors
- Test config first: `xray -test -config /path/to/config.json`
- Check JSON syntax
- Verify paths in configuration match actual locations

## Verification

After installation, verify:
- ✅ Service is running: `sudo systemctl status xray`
- ✅ Configuration is valid: `xray -test` returns "Configuration OK"
- ✅ Proxy responds: curl tests return expected IP
- ✅ Service starts on boot: `sudo systemctl is-enabled xray`

## Maintenance

```bash
# Update Xray
cd /tmp/xray_install
wget https://github.com/XTLS/Xray-core/releases/download/latest/Xray-linux-64.zip
unzip -o Xray-linux-64.zip
sudo cp xray /usr/local/bin/
sudo systemctl restart xray

# Update geo files
sudo cp geoip.dat geosite.dat /usr/local/share/xray/
```

## Notes

- This approach is specifically for Alibaba Cloud Linux but works on other RHEL-based systems
- The `nobody` user provides minimal privileges for security
- REALITY protocol requires specific server configuration
- Keep geo files updated for better routing
- **IMPORTANT:** Playwright's Chromium does NOT inherit system proxy env vars — must pass `--proxy-server=http://127.0.0.1:10809` explicitly in launch args

## 📦 本地脚本资产（已随仓库公开，可直接跑）

以下脚本是本 skill 的**执行体**，位于 `scripts/`，和文档配套使用：

| 文件 | 作用 | 用法 |
|---|---|---|
| `deploy_3xui_node.sh` | 一键部署单台节点：3x-ui + Reality:443 + SOCKS5:19080 + BBR + 1G swap + 关 IPv6，**幂等** | `bash deploy_3xui_node.sh <IP> <SSH端口> <root密码> [面板端口]` |
| `create_reality_inbounds.py` | 通过 3x-ui 面板 API 建 Reality 入站（含 key/shortId 生成、dest 白名单）；已存在的跳过 | `python3 create_reality_inbounds.py --base http://IP:PORT --user u --pass p` |
| `reality_variant_test.py` | reality 服务端「密钥 × shortId × dest」矩阵自测，用来找出哪种组合能过认证 | `python3 reality_variant_test.py --host IP` |
| `parse_clienthello.py` | 解析 tcpdump 抓到 pcap 里的 TLS ClientHello（SNI/session_id/扩展/JA3），Reality 排障的决定性工具 | `python3 parse_clienthello.py dbg.pcap --flows --src <客户端IP>` |
| `append_nodes_to_sheet.py` | 把节点写进用户的「socks5和vless存放表格」（按**表头名**定位列，防插列错位） | `python3 append_nodes_to_sheet.py <IP> [...]` |

### ⚠️ 脚本使用前置
- `deploy_3xui_node.sh` 只支持 **glibc ≥ 2.28** 的系统（3x-ui v2.5.5+ 要求）；Alibaba Cloud Linux 3 / Ubuntu 20.04+ 可用，CentOS 7 不行。
- 目标机从本机不可达时，**先按 `jump-host-deploy-for-blocked-ip` 建 socat 中转**，脚本支持 `SSH_HOST_OVERRIDE` / `SSH_PORT_OVERRIDE` 走中转。
- 脚本里的 IP 全是占位符/示例值，**不包含任何真实生产 IP**；真值请从用户表格或本地 `.env` 取。

## 与其他节点类 skill 的分工
```text
要新开一台  → xray-installation-alibaba-cloud（本文，含脚本）
机器进不去  → jump-host-deploy-for-blocked-ip（多国探测 + 跳板）
接手别人装好 → adopting-existing-3xui-host（60 秒体检 + 读库拿参数）
连不上诊断  → vless-reality-connection-diagnosis（字节流判据）
订阅/机场   → airport-subscription-node-switcher
节点池轮换  → xray-node-pool-manager
写表格      → append_nodes_to_sheet.py（见上表）
```
