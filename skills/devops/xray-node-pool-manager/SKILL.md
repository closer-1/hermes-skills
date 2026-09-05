---
name: xray-node-pool-manager
description: Manage a pool of Xray proxy nodes with automatic fallback rotation — when the active node dies, try the next one in the pool until connectivity is restored.
tags: [xray, proxy, vless, vmess, reality, node-pool, failover, telegram-gateway]
version: 1.0
created: 2026-07-10
---

# Xray Node Pool Manager

Use this skill when you need to:
- Switch Xray proxy nodes (because the current one is dead/stale)
- Set up automatic failover across a pool of nodes
- Parse VMess/VLESS share links into Xray JSON config
- Diagnose and fix proxy connectivity issues systematically

## ⚠️ 关键坑：每个节点有自己的 uuid/pbk/sid，绝不能复用

digitaldashcloud 机场订阅里的 **139 个节点每个都有独立的 uuid、publicKey(pbk)、shortId(sid)**。写 xray 配置时**必须从订阅里精确提取该节点自己的参数**，绝对不能用当前 `config.json` 里已有节点的 uuid 去套新节点——这会全部连接失败（HTTP 000）。

**正确提取**（vless:// 链接）：
```python
u = urllib.parse.urlparse(link)
# uuid = u.username
# pbk/sid/sni/fp 都在 query 里
```

**2026-08-01 教训**：监控脚本 `hermes-monitor.py` 的 `reload_xray()` 写死用旧 uuid，把所有香港/日本/新加坡节点"切换"成同一个错误 uuid，导致全部失效、连 google 都连不上。修复：`fetch_nodes()` 提取 `parsed.username` 为 uuid，`reload_xray` 用 `new_node.get("uuid") or uuid`。

**2026-08-01 节点情况**：香港/日本/新加坡节点全挂不可用，但订阅首页 meta 节点 `48898.cdn.digitaldashcloud.com:50999`（TCP 可达）工作正常，sni=`a0.awsstatic.com`。当全部区域节点失败时，优先测订阅里 title 为"剩余流量"的 cdn meta 节点。

**2026-08-01 晚 - IG监控节点修复（重要）**：meta节点(48898)虽能连Google/Youtube，但对**Instagram和Telegram返回SSL EOF / HTTP 000**（被阻断）。须用**venv python**(`/root/.hermes/hermes-agent/venv/bin/python`)测真实requests连通性，而不是curl（curl测IG总000误判）。经系统测试，**lite-新加坡01节点 `63369.cdn.digitaldashcloud.com:5414`**对IG稳定（5/5次200）且Sheets API可达(403=SSL正常),**成为IG监控/GSheets写入的新主力节点**。注意香港节点对IG时好时坏（间歇性SSL重置），会致cron监控中断。节点测试脚本：用venv python跑requests逐节点验证IG homepage 200。

## Node Pool Architecture

Instead of managing one node at a time, maintain a **priority-ordered pool** of nodes. When the active node fails, rotate to the next one automatically.

**Current pool (2026-07-10)** — update this as nodes change:
```
Node 1 (UK)      VMess+WS        23.27.13.107:50272    id=4eb44ebe-150e-4530-8d36-2bee53000825    ← active
Node 2 (NL)      VLESS TCP       142.111.194.235:52898  id=e3d6da16-fa5b-408e-b8fc-e2361e9b54fe
Node 3 (JP)      VLESS REALITY   166.88.97.47:10484     id=9aefbfb0-993a-45b8-87e2-80e5e3b63cfd    sni=yahoo.com
Node 4 (VN1)     VLESS REALITY   195.86.72.15:20793     id=58caf6af-560c-4ba1-8114-0c89a9f31cb1    sni=www.yahoo.com
Node 5 (VN2)     VLESS REALITY   195.86.72.158:38368    id=a79a0a19-7de0-49ff-9ecb-686d3efb7a82    sni=aws.amazon.com
```

## Parsing Share Links into Xray Config

### VMess (Base64-encoded JSON)
```python
import base64, json
# VMess link: vmess://base64encodedjson
b64 = link.replace('vmess://', '')
padded = b64 + '=' * (4 - len(b64) % 4) if len(b64) % 4 else b64
cfg = json.loads(base64.b64decode(padded))

# Map to Xray outbound:
# cfg['add'] → address, cfg['port'] → port, cfg['id'] → id
# cfg['net'] → streamSettings.network ('ws', 'tcp', etc.)
# cfg['tls'] → streamSettings.security ('tls' or 'none')
# cfg['path'] → streamSettings.wsSettings.path (if ws)
# cfg['host'] → streamSettings.wsSettings.headers.Host (if ws)
# cfg['scy'] → settings.vnext[0].users[0].security ('auto', 'chacha20-poly1305', etc.)
# cfg['ps'] → human-readable name/label (display only)
```

### VLESS (URL format)
```
vless://UUID@SERVER:PORT?type=tcp&encryption=none&security=reality&pbk=...&fp=chrome&sni=yahoo.com&sid=3c&spx=%2F#label
```

Map to Xray outbound:
| Parameter | Xray field |
|-----------|------------|
| UUID | `id` under `users[0]` |
| SERVER | `address` under `vnext[0]` |
| PORT | `port` under `vnext[0]` |
| type | `streamSettings.network` |
| security | `streamSettings.security` |
| encryption | `users[0].encryption` |
| pbk | `streamSettings.realitySettings.publicKey` |
| fp | `streamSettings.realitySettings.fingerprint` |
| sni | `streamSettings.realitySettings.serverName` |
| sid | `streamSettings.realitySettings.shortId` |
| spx | `streamSettings.realitySettings.spiderX` |

## Xray Config Templates

### VMess+WS (no TLS)
```json
{
  "protocol": "vmess",
  "settings": {
    "vnext": [{
      "address": "SERVER",
      "port": PORT,
      "users": [{
        "id": "UUID",
        "alterId": 0,
        "security": "auto"
      }]
    }]
  },
  "streamSettings": {
    "network": "ws",
    "security": "none",
    "wsSettings": {
      "path": "/",
      "headers": { "Host": "" }
    }
  }
}
```

### VLESS+TCP (no encryption, no TLS)
```json
{
  "protocol": "vless",
  "settings": {
    "vnext": [{
      "address": "SERVER",
      "port": PORT,
      "users": [{
        "id": "UUID",
        "encryption": "none"
      }]
    }]
  },
  "streamSettings": {
    "network": "tcp",
    "security": "none"
  }
}
```

### VLESS+REALITY
```json
{
  "protocol": "vless",
  "settings": {
    "vnext": [{
      "address": "SERVER",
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
      "serverName": "SNI",
      "fingerprint": "chrome",
      "publicKey": "PUBLIC_KEY",
      "shortId": "SHORT_ID",
      "spiderX": "/"
    }
  }
}
```

## 节点池过期 → 回退到机场订阅自动切换

当节点池里的所有节点都失效时（首次出现此情况），不再找用户要新节点——直接从机场订阅拉取最新节点列表按区域测试。

**机场订阅URL**（从记忆或用户历史获取）：
```
http://8.138.113.193:65535/ssone/dfc2a792724726a2695863cc6cb368d4
```

流程：
1. `curl --noproxy '*'` 直连拉取订阅（国内机场IP，走代理反而拉不到）
2. Base64解码（注意padding修正）
3. 解析所有vless://链接，提取addr/port/uuid/pbk/sni/sid/fp/flow/spx
4. 按区域顺序测试：香港lite → 香港pro → 日本 → 新加坡 → 美国
5. 挑第一个能用的写入config.json，重启xray
6. 启动TG gateway（记得设代理环境变量）
7. 更新记忆里的节点池记录

## Node Rotation Procedure

When current node fails (all proxy requests timeout with HTTP 000):

1. **Read current config** to determine which node is active
2. **Pick next node** from the pool by priority
3. **Write new config** — patch or rewrite the outbound section
4. **Validate**: `/usr/local/bin/xray run -test -config /usr/local/etc/xray/config.json`
5. **Restart Xray**: `systemctl restart xray` (or `pkill -f xray && sleep 2 && /usr/local/bin/xray run -config /usr/local/etc/xray/config.json &`)
6. **Test**: `curl -s --connect-timeout 10 --proxy http://127.0.0.1:10809 https://api.telegram.org -o /dev/null -w "%{http_code}"`
7. **If HTTP 000**: try next node. **If HTTP 302/200**: success, node swapped.
8. **Restart TG gateway**: if proxy works but Telegram was disconnected

## Important Notes

- Xray config lives at `/usr/local/etc/xray/config.json`
- Proxy ports: 10808 (SOCKS5), 10809 (HTTP)
- The config.json has `inbounds`, `outbounds` (single outbound), and `dns` sections
- **DO NOT** use `patch` for outbound changes — the JSON structure is finicky. Use `write_file` to rewrite the entire outbound section, or use the full config rewrite approach.
- Always `xray run -test` before restarting
- After restart, wait 2s before testing
- VMess is deprecated by Xray but still works — warnings are OK
- The `Host` in `wsSettings.headers` shows a deprecation warning but still works

## Cron Job for Auto-Health Check

Set up a cron job that runs periodically:
```bash
# Every 7 days at 10:00 AM
0 10 */7 * *
```

The cron checks:
1. gateway_state.json → telegram.state == "connected"?
2. If not connected → test proxy → if proxy dead → rotate node → restart gateway
3. If all nodes exhausted → report "all nodes dead, need new ones"
