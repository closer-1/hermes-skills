---
name: airport-subscription-node-switcher
description: 从机场订阅链接拉取节点列表，自动切换Xray出站节点。覆盖Base64解析、vless://链接解析、节点连通性测试、逐节点切换流程。
tags: [xray, proxy, vless, airport, subscription, node-switch, reality]
version: 1.2
created: 2026-07-27
---

# 机场订阅节点切换器

当Xray当前节点失效（所有节点都挂了）时，从机场订阅链接拉取节点列表，自动切到可用节点。

## 关键洞察：所有节点可能同时失效

2026-07-27实践中发现：**不仅当前节点挂了，记忆里所有节点（英/荷/日/越/港）都同时失效了**。原因是机场的节点会批量过期/被重置——不是节点服务器关了，而是REALITY密钥或端口变了。这时手动换节点没有用，必须回退到**机场订阅链接**重新拉取最新节点列表。

### 应对策略

碰到代理不通时的排查顺序：

1. 先测curl --proxy ↣ api.telegram.org → 如果000，说明当前节点挂了
2. 试切换记忆里其他节点（日本、越南等）→ 如果还是全挂
3. **直接去机场订阅拉最新节点列表**，不要一个个问用户要节点
4. 解订阅 → 解析vless:// → 按区域批量测试 → 切到第一个可用的

**用户期望**：遇到这种情况应该自己从订阅拉节点测试，而不是说"所有节点都不可用，需要新节点"等着用户给。机场订阅才是最新的节点来源。

## 系统兼容性坑

**RHEL/CentOS系统 Python 3.6 限制**：

```python
# ❌ 不行（Python 3.7+ only）
subprocess.run([cmd], capture_output=True, timeout=10)

# ✅ 兼容写法（Python 3.6+）
subprocess.run([cmd], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)
```

服务器是Alibaba Cloud Linux 3（兼容CentOS），系统Python是3.6，`capture_output` 是3.7才加的。写自动化脚本时一定要用PIPE方式，否则报 `TypeError: __init__() got an unexpected keyword argument 'capture_output'`。

正确写法：
```python
r = subprocess.run(["/usr/local/bin/xray", "run", "-test", "-config", "/usr/local/etc/xray/config.json"],
                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)
result = r.stdout.decode().strip()
```

## 大规模节点测试策略

135个节点全测一遍太慢（每个节点需要~10秒等超时）。正确策略：

1. **先解析+去重** → 按 `hostname:port` 去重后通常能降20%以上
2. **按区域分批测试** → 香港lite → 日本 → 新加坡 → 亚洲其他 → 美国
3. **挑前5个测试** → 找到一个可用就停，不用全测
4. 香港lite系列是首选（延迟最低，TG连接最稳），其次是日本

版本记录：2026-09-06 新增\"订阅token失效时用磁盘备用节点config回退\"策略。

## 场景A：订阅token也失效了（/ssone/TOKEN 返回403 "token is error"）

2026-09-06实践发现：当机场订阅 token 被重置后（返回 `{"status":"fail","message":"token is error"}`，HTTP 403），既不能拉新节点，也不能只靠记忆。**此时还有一个被忽略的节点来源：磁盘上的备份配置文件**。

### 应对策略（当订阅拉不到时）

1. `curl --proxy` ↣ api.telegram.org → 000，确认当前节点挂
2. 测所有记忆里的订阅URL token → 全 403「token is error」→ **订阅被机场重置**
3. **搜 `/usr/local/etc/xray/` 下的备份config**，它们是现成的可用节点参数来源
4. 逐个用**独立临时端口**起临时xray测连通性（勿碰主10809），切到第一个可用的 → 恢复
5. 若连备份都没有可用节点，才是真正需要向用户要新订阅链接的时候

**关键教训**：订阅URL/记忆节点 source 都不是唯一的。服务器本地可能有 `/usr/local/etc/xray/config.json.bak`、`config_backup_vmess.json` 等留存的**其他节点/旧节点config**，可能是 vmess格式（ws/tls/none都有），README里常用模板只教了vless+reality，**别漏了vmess备份节点**。

### 怎么从备份文件挖候选节点

```bash
ls -la /usr/local/etc/xray/   # 找 *.bak / config_backup_* 
python3 -m json.tool /usr/local/etc/xray/config.json.bak | grep -iE '"address"|"port"|serverName|"id"|protocol'
```

把每个 backup 里的 outbounds[0] 结构读懂（协议vless/vmess、ws/tls/reality、uuid、host）。

### 用临时端口起独立xray测节点（不碰主实例，生产无损）

不要直接改 `/usr/local/etc/xray/config.json` 去试错（会中断线上的10809代理）。正确做法：**写一个独立临时config，inbound端口换成10998/10999孤僻端口，起一个临时xray进程，测通了再切主config**。

```python
# 用venv python(3.11)跑，系统py3.6没有capture_output!
import json, subprocess, time, signal

def test_node(name, outbound, http_port=10999, socks_port=10998):
    cfg = {"inbounds":[{f"port": socks_port, "listen":"127.0.0.1","protocol":"socks","settings":{"udp":True}},
                       {f"port": http_port,"listen":"127.0.0.1","protocol":"http","settings":{}}],
           "outbounds":[outbound, {"protocol":"freedom","tag":"direct"}]}
    json.dump(cfg, open(f"/tmp/try_{name}.json","w"), indent=2)
    p = subprocess.Popen(["/usr/local/bin/xray","run","-config",f"/tmp/try_{name}.json"])
    time.sleep(2.5)
    for target in ["https://api.telegram.org","https://www.google.com"]:
        r = subprocess.run(["curl","-s","--connect-timeout","7",


- terminal返回exit 130（SIGINT）
- 后续所有terminal命令都报"Command interrupted"
- 需要等待当前对话进程恢复或重新连接

**安全做法**：
```bash
# 先看gateway进程PID
ps aux | grep "gateway.run" | grep -v grep | awk '{print $2}'
# 只杀gateway，不杀自己
kill PID  # 比pkill安全
# 或者用pkill但加限定
pkill -f "hermes_cli.main gateway"
```

## 🔴 Xray 26.x 移除了 `allowInsecure` —— 测 trojan/vless-TLS 节点会全部失败（2026-09-29 实测）

**症状**：用 Clash 订阅里的 trojan 节点转成 Xray outbound 测连通性，**8 个候选全部连不上**，
`curl --proxy` 一律 `HTTP 000`，连一个都通不了。看起来像"节点全挂"，其实不是。

**真实报错**（`xray run -test` 才看得到）：

```
Failed to build TLS config. > common/errors: The feature "allowInsecure" has been removed
and migrated to "pinnedPeerCertSha256". Please update your config(s) according to release note.
```

**根因**：Clash 订阅的 `skip-cert-verify: true` → 转 Xray 要写 `allowInsecure: true`，
但**Xray 26.x 已删除该字段**，配置直接构建失败（进程起不来，curl 只看到 000，极易误判成节点挂了）。

**解法：用机器上留存的旧版二进制测**（本机 `Xray 25.3.6` 仍支持）：

```bash
/usr/local/bin/xray version                      # Xray 26.3.27 —— 不支持 allowInsecure
/root/.hermes/bin/xray2536/xray version          # Xray 25.3.6  —— 支持 ✅

# 测节点时改用旧二进制
/root/.hermes/bin/xray2536/xray run -config /tmp/try.json
```

| 版本 | `allowInsecure` |
|:--|:--|
| Xray 25.3.6 | ✅ 支持 |
| Xray 26.x | ❌ 已移除，配置构建期就失败 |

**验证结果对比（同一节点 `207.246.97.36:33051`）**：
- 新 xray + 去掉 `allowInsecure` → `HTTP 000`（证书校验不过）
- 旧 xray + `allowInsecure: true` → ✅ 通，出口 `207.246.97.36` 洛杉矶

⚠️ 生产部署要换 trojan/TLS 节点时，要么换回旧二进制，要么改用 `pinnedPeerCertSha256`。

## ⚠️ 临时实例端口别写错（同次实测的第二个坑）

临时 config 里 socks 开 `10998`、http 开 `10999`，但 curl 写 `--proxy http://127.0.0.1:10998`
= 拿 HTTP 协议去连 SOCKS 端口 → **一律 000**。
统一用 http 入站端口：`--proxy http://127.0.0.1:10999`（或 `socks5://127.0.0.1:10998`）。

**这两个坑叠加起来，会让"节点全挂"的假象看起来非常可信。** 先 `xray run -test` 看配置能不能过，再谈连不通。

## 适用场景

- 所有Xray节点都挂了（日志显示 `tls: handshake failure` 或 `failed to find an available destination`）
- 有机场订阅URL（通常是 `http://IP:PORT/ssone/XXXX` 格式）
- 需要从138+个节点中挑出能用的

## 步骤

### 1. 拉取订阅

**关键：订阅地址通常是国内服务器IP，要用 `--noproxy '*'`直连拉，不要走代理！**

```bash
curl -s --connect-timeout 10 "订阅URL" --noproxy '*' -o /tmp/sub.txt -w "HTTP=%{http_code} SIZE=%{size_download}\n"
```

返回200+非空文件即成功。

### 2. 解析Base64 + 查看节点清单

```python
import base64, urllib.parse

with open('/tmp/sub.txt') as f:
    raw = f.read().strip()

# Base64 padding修正（关键！否则报错）
padding = 4 - len(raw) % 4
if padding != 4:
    raw += '=' * padding

decoded = base64.b64decode(raw).decode("utf-8", errors="replace")
lines = [l.strip() for l in decoded.split("\n") if l.strip()]

# 看节点名称
seen = set()
for line in lines:
    name_enc = line.split("#")[-1] if "#" in line else "未命名"
    name = urllib.parse.unquote(name_enc)
    if name not in seen:
        print(name)
        seen.add(name)
```

### 3. 挑目标节点 + 解析vless://链接

先看节点名挑区域（香港/日本/新加坡延迟最低），用python逐节点测试：

```python
import urllib.parse

# 解析vless://链接
parsed = urllib.parse.urlparse(line)
params = urllib.parse.parse_qs(parsed.query)

addr = parsed.hostname        # 服务器地址
port = parsed.port             # 端口
uuid = parsed.username         # UUID
pbk = params.get("pbk", [""])[0]   # REALITY公钥
sni = params.get("sni", [""])[0]   # TLS SNI
sid = params.get("sid", [""])[0]   # shortId
fp = params.get("fp", ["chrome"])[0]  # fingerprint
flow = params.get("flow", [""])[0]    # flow参数
spx = params.get("spx", ["/"])[0]    # spiderX
```

### 4. 构建Xray JSON并测试

直接替换 `outbounds[0]`，用json写入（**不要用patch编辑**，缩进容易出错）。

VLESS+REALITY配置模板：

```python
config["outbounds"][0] = {
    "protocol": "vless",
    "settings": {
        "vnext": [{
            "address": addr,
            "port": port,
            "users": [{
                "id": uuid,
                "encryption": "none",
                "flow": flow,
                "security": "reality"
            }]
        }]
    },
    "streamSettings": {
        "network": "tcp",
        "security": "reality",
        "realitySettings": {
            "serverName": sni,
            "fingerprint": fp,
            "show": False,
            "publicKey": pbk,
            "shortId": sid,
            "spiderX": spx
        }
    },
    "mux": {"enabled": True, "concurrency": 8}
}
```

### 5. 验证并测试连通性

```bash
# 验证配置
/usr/local/bin/xray run -test -config /usr/local/etc/xray/config.json

# 重启
systemctl restart xray
sleep 2

# 测试代理
curl -s --connect-timeout 10 --proxy http://127.0.0.1:10809 \
  https://api.telegram.org -o /dev/null -w "%{http_code} %{time_total}s"
```

期望结果：`302 0.5-2s`。返回 `000` 说明节点不行，继续试下一个。

### 6. 启动Telegram Gateway

```bash
cd ~/.hermes/hermes-agent && nohup ~/.hermes/hermes-agent/venv/bin/python \
  -m hermes_cli.main gateway run --replace > /dev/null 2>&1 &
sleep 5
cat ~/.hermes/gateway_state.json | python3 -m json.tool
```

检查 `telegram.state` 是否为 `"connected"`。

### 7. 启动Telegram Gateway（带代理）

**gateway必须带代理环境变量启动**，否则httpx库不走代理，节点通但gateway不通：

```bash
cd ~/.hermes/hermes-agent && \
TELEGRAM_PROXY="http://127.0.0.1:10809" \
HTTPS_PROXY="http://127.0.0.1:10809" \
HTTP_PROXY="http://127.0.0.1:10809" \
https_proxy="http://127.0.0.1:10809" \
http_proxy="http://127.0.0.1:10809" \
nohup ~/.hermes/hermes-agent/venv/bin/python \
  -m hermes_cli.main gateway run --replace > /dev/null 2>&1 &
sleep 6
cat ~/.hermes/gateway_state.json | python3 -m json.tool 2>/dev/null | grep -E '"state"|"error"'
```

**关键**：大写+小写 代理变量都要设（httpx识别大写，gateway内部识别小写）。

如果 `state` 不是 `"connected"`，检查日志：
```bash
tail -20 ~/.hermes/logs/agent.log | grep -i telegram
```

## Gateway启动后验证

换完节点、代理通后，要等gateway约10-15秒才能完全连上。`gateway_state.json` 的 `telegram.state` 一开始是null然后变成connecting最后才变connected。

**如果 curl --proxy ↣ TG返回302，但gateway_state显示state=null，要耐心等几秒**，别急着以为gateway挂了。

如果等了15秒还是null或retrying，检查：
```bash
# 检查gateway进程是否还在
ps aux | grep "gateway.run" | grep -v grep
# 查看日志
tail -20 ~/.hermes/logs/agent.log | grep -i "telegram\|error\|retry\|connect"
```

常见情况：gateway进程可能被之前的操作杀掉了，需要重新启动。

## 7层连通性验证（重要架构图）

```
curl --proxy → api.telegram.org 通  ⇒  Xray节点OK
                          ↓
gateway(httpx) → api.telegram.org 通  ⇒  Gateway OK
                          ↓
Telegram bot响应 /start          ⇒  ️ 全链路通
```

- Layer 1: Xray节点通（curl --proxy ↣ 200/302）
- Layer 2: Gateway通（gateway_state.json → "connected"）
- Layer 3: Bot响应（在TG里发/start有反应）

**常见故障**：Layer 1通了但Layer 2卡住 → 100%是gateway没走代理。

## 陷阱（Pitfalls）

- ❌ 订阅URL用国内服务器IP，**不能用代理去拉**，要用 `--noproxy '*'`
- ❌ Base64解码前必须修正padding，否则报错 `Incorrect padding` 或 `Invalid base64-encoded string`
- ❌ 不要用 `patch()` 编辑config.json，缩进会乱掉，用 `json.dump(indent=2)` + `write_file()`
- ❌ 不要把当前shell进程杀了——`pkill -f \"gateway run\"` 可能误杀当前对话的shell
- ❌ VLESS REALITY节点必须有 `publicKey`（pbk），否则报错 `empty \"password\"`
- ❌ gateway启动时不设代理环境变量，Xray节点通但gateway依然连不上（httpx不走系统代理）
- ⚠️ `flow` 参数不要漏，常见值 `xtls-rprx-vision` 或空字符串
- ⚠️ 139个节点的订阅里前几个可能是重复的（同一节点不同fingerprint/名称），往下翻找不同区域
- ⚠️ `pkill -f \"gateway run\"` 可能杀掉当前对话进程。在手机端/CLI操作时尤其危险——`pkill`完了terminal会反复返回exit 130。建议启动gateway前先确认不会有冲突
- ⚠️ gateway启动后观察4-6秒再查state，太快查可能还在connecting
- ✅ 用 `systemctl restart xray` 比直接kill更可靠
- ✅ 每次换节点前先读当前config存好UUID和入站配置，只替换outbounds[0]
- ✅ 节点名里的URL编码（%E4%BD%99%E9%87%8F等）用 `urllib.parse.unquote()` 解码才能看中文名
