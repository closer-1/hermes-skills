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
