---
name: telegram-gateway-troubleshooting
description: Systematic approach to diagnose and fix Telegram gateway connectivity issues
tags: [telegram, gateway, troubleshooting, connectivity, python]
version: 2.1
created: 2026-04-17
updated: 2026-06-03
---

# Telegram Gateway Troubleshooting

Use this skill when the Telegram gateway fails to connect or stops responding. This covers common issues like Python version conflicts, process conflicts, network problems, and systemd service conflicts.

## Common Symptoms

- "telegram failed to connect" in logs
- "Timed out" errors
- "Telegram bot token already in use" errors
- Gateway starts but Telegram messages don't get through
- Bot doesn't respond to /start or /help commands
- Messages appear in Telegram API but gateway doesn't process them
- Xray/V2Ray proxy running but all outbound requests through it time out
- `curl --proxy` returns HTTP 000 (timeout) even for google.com

## Diagnostic Checklist

### 1. Check Logs
```bash
tail -50 ~/.hermes/logs/agent.log | grep -i telegram
```

### 2. Check Running Processes
```bash
ps aux | grep -E "(gateway|telegram)" | grep -v grep
```
If multiple gateway processes exist, they conflict.

### 3. Verify Python Version
```bash
# System Python
python3 --version

# Venv Python (Hermes uses this)
~/.hermes/hermes-agent/venv/bin/python --version
```
Hermes requires Python 3.10+. If system Python is older, ensure you're using the venv Python.

### 4. Check Network Connectivity
```bash
# Test direct connection (if no proxy required)
curl -s https://api.telegram.org | head -5

# If proxy is configured, test through proxy too
curl -s --connect-timeout 10 --proxy http://127.0.0.1:10809 https://api.telegram.org -I

# If both timeout, check if proxy node is dead (Issue 7)
# Also test basic web access through proxy
curl -s --connect-timeout 10 --proxy http://127.0.0.1:10809 https://www.google.com -o /dev/null -w "%{http_code}"
```
Should return HTTP response (302 redirect is normal). Anything else = problem.

### 5. Check Systemd Service Status
```bash
systemctl --user status hermes-gateway 2>/dev/null || echo "No user systemd service found"
```

## Common Issues & Solutions

### Issue 1: Python Version Conflict
**Symptoms**: Type errors like `unsupported operand type(s) for |: 'type' and 'NoneType'`
**Solution**: Always use venv Python:
```bash
cd ~/.hermes/hermes-agent && ~/.hermes/hermes-agent/venv/bin/python -m hermes_cli.main gateway run --replace
```

### Issue 2: Process Conflict
**Symptoms**: "Telegram bot token already in use (PID XXXX)"
**Solution**: Stop all gateway processes:
```bash
pkill -f "gateway run"
sleep 2
ps aux | grep -E "(gateway|telegram)" | grep -v grep  # Verify clean
```

### Issue 3: Connection Timeout
**Symptoms**: "Timed out" errors in logs
**Causes**: 
1. Network blocking (firewall/proxy)
2. Process conflict (see Issue 2)
3. Bot token invalid/revoked
4. **Proxy outbound node expired/stale** — Xray process runs but its VLESS/REALITY node has gone dead

**Solutions**:
1. Test network: `curl -s https://api.telegram.org`
2. Check for process conflicts
3. **If proxy is configured**, test both with and without proxy:
   ```bash
   # Test direct (no proxy)
   curl -s --connect-timeout 10 https://api.telegram.org
   
   # Test through proxy
   curl -s --connect-timeout 10 --proxy http://127.0.0.1:10809 https://api.telegram.org
   
   # Important: if BOTH timeout, the proxy's outbound node is likely dead
   ```
4. If proxy process is running (`ps aux | grep xray`) but all outbound requests timeout, suspect a dead outbound node

### Issue 4: Proxy Node Stale / Outbound Server Down

**Symptoms**:
- Gateway starts, `gateway_state.json` shows `telegram.state = "connected"` or `"retrying"`
- `curl --proxy http://127.0.0.1:10809 https://api.telegram.org` times out (HTTP 000)
- `curl --proxy http://127.0.0.1:10809 https://www.google.com` also times out
- But Xray process is running, ports are listening (`ss -tlnp | grep 10809`)
- Xray logs show `accepted //api.telegram.org:443` but connections never complete

**Root Cause**: Xray's outbound proxy node (VLESS/VMess/Shadowsocks server) has gone stale — IP changed, server shut down, or the config expired. This is common with free or long-running proxy nodes (especially on Alibaba Cloud domestic servers that can't directly access foreign networks).

**Diagnostic Steps**:
1. Check Xray status: `systemctl is-active xray`
2. Check proxy ports: `ss -tlnp | grep -E "(10808|10809)"`
3. Test proxy connectivity:
```bash
curl -s --connect-timeout 10 --proxy http://127.0.0.1:10809 https://www.google.com -o /dev/null -w "HTTP %{http_code} (%{time_total}s)\\n"
curl -s --connect-timeout 10 --proxy http://127.0.0.1:10809 https://api.telegram.org -o /dev/null -w "HTTP %{http_code} (%{time_total}s)\\n"
```
4. **Check Xray journal for exact failure reason** — this is key to distinguishing dead node types:
   ```bash
   journalctl -u xray --no-pager -n 30
   ```
   Common failure signatures in the logs:
   - **`tls: handshake failure`** → Node server is alive but TLS cert/sni mismatch (most common for expired REALITY/VLESS nodes)
   - **`connection refused`** → Node server is down or port closed
   - **`i/o timeout`** → Node unreachable (network/routing issue)
   - **`failed to find an available destination`** → All retry attempts exhausted
   
   Also inspect config structure to confirm only one outbound:
   ```bash
   cat /usr/local/etc/xray/config.json | python3 -c "
   import json,sys
   d=json.load(sys.stdin)
   print('=== 入站 ===')
   for i in d.get('inbounds',[]):
       print(i.get('protocol',''), i.get('port',''))
   print('=== 出站 ===')
   for i,o in enumerate(d.get('outbounds',[])):
       tag=o.get('tag','')
       p=o.get('protocol','')
       addr=o.get('settings',{}).get('vnext',[{}])[0].get('address','')
       print(f'{i}: [{tag}] {p} -> {addr}')
   "
   ```
5. Inspect the current outbound config: `cat /usr/local/etc/xray/config.json | python3 -m json.tool`

**Solution**: Replace the outbound node with a working one. See below for two methods: **vless:// link** (most common) and **Clash format** (alternative).

### Replacing Xray Outbound Node from vless:// Link (Most Common)

When the user provides a `vless://` link (typically via Telegram/chat), use this method:

**Step 1: Parse the vless:// link**

Use Python to extract parameters:
```python
import urllib.parse
url = "vless://UUID@SERVER:PORT?type=tcp&encryption=none&security=reality&pbk=PUBKEY&fp=chrome&sni=SNI&sid=SHORTID"
parsed = urllib.parse.urlparse(url)
params = urllib.parse.parse_qs(parsed.query)
# extracted: parsed.hostname, parsed.port, parsed.username (uuid), params['pbk'][0], params['sni'][0], etc.
```

**Step 2: Build the Xray JSON config**

Key mapping for VLESS+REALITY (tcp):
| vless:// param | Xray JSON path |
|---|---|
| `UUID@SERVER:PORT` | `outbounds[0].settings.vnext[0].address/port/users[0].id` |
| `security=reality` | `outbounds[0].streamSettings.security: "reality"` |
| `pbk` | `outbounds[0].streamSettings.realitySettings.publicKey` |
| `sni` | `outbounds[0].streamSettings.realitySettings.serverName` |
| `sid` | `outbounds[0].streamSettings.realitySettings.shortId` |
| `fp=chrome` | `outbounds[0].streamSettings.realitySettings.fingerprint` |
| `spx=/` | `outbounds[0].streamSettings.realitySettings.spiderX` |
| `type=tcp` | `outbounds[0].streamSettings.network: "tcp"` |

If the link has `flow=xtls-rprx-vision` etc., set it in `users[0].flow`.

**Step 3: Update config.json**

IMPORTANT: DO NOT use `patch()` for this — the indentation in `config.json` uses 2-space indentation and the patch tool often creates indentation mismatches (12-space vs 8-space), producing invalid JSON. Use `write_file()` to rewrite the entire outbounds section instead.

```python
from hermes_tools import read_file, write_file
import json

config = json.loads(read_file("/usr/local/etc/xray/config.json")["content"])
# Replace outbounds[0] entirely with the new node
config["outbounds"][0] = {
  "protocol": "vless",
  "settings": {
    "vnext": [{
      "address": SERVER,
      "port": PORT,
      "users": [{
        "id": UUID,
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
      "serverName": SNI,
      "fingerprint": "chrome",
      "show": False,
      "publicKey": PUBKEY,
      "shortId": SHORTID,
      "spiderX": "/"
    }
  },
  "mux": {
    "enabled": True,
    "concurrency": 8
  }
}
# Write with proper indentation
write_file("/usr/local/etc/xray/config.json", json.dumps(config, indent=2))
```

**Step 4: Validate and restart**
```bash
/usr/local/bin/xray run -test -config /usr/local/etc/xray/config.json
systemctl restart xray
sleep 3
systemctl is-active xray
```

**Step 5: Test proxy**
```bash
curl -s --connect-timeout 10 --proxy http://127.0.0.1:10809 https://www.google.com -o /dev/null -w "HTTP %{http_code} (%{time_total}s)\\n"
curl -s --connect-timeout 10 --proxy http://127.0.0.1:10809 https://api.telegram.org -o /dev/null -w "HTTP %{http_code} (%{time_total}s)\\n"
```

Expected: Google → HTTP 200 (2-4s), Telegram API → HTTP 302 (0.5-2s)

**Step 6: Restart Telegram Gateway**
```bash
cd ~/.hermes/hermes-agent && ~/.hermes/hermes-agent/venv/bin/python -m hermes_cli.main gateway run --replace
```

**Pitfalls to avoid:**
- ❌ Do NOT use `patch()` to modify config.json — indentation mismatches always happen
- ✅ Use `write_file()` with `json.dumps(config, indent=2)` for clean JSON
- ❌ Don't forget `show: false` in realitySettings
- ❌ Don't forget the `mux` block — without it connections may be unstable
- ⚠️ If `pkill -f xray` kills the new process too, start Xray in a separate command step

### Converting Clash/Meta VMess Config to Xray JSON

Users often provide proxy configs in Clash format. Below is the conversion guide:

**Clash format:**
```yaml
proxies:
  - name: 香港直连节点-example
    type: vmess
    server: example.com
    port: 443
    uuid: xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx
    alterId: 0
    cipher: auto
    network: ws
    tls: true
    udp: true
    ws-opts:
      path: /
      headers:
        Host: example.com
```

**Equivalent Xray JSON outbound:**
```json
{
  "protocol": "vmess",
  "settings": {
    "vnext": [{
      "address": "example.com",
      "port": 443,
      "users": [{
        "id": "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx",
        "alterId": 0,
        "security": "auto"
      }]
    }]
  },
  "streamSettings": {
    "network": "ws",
    "security": "tls",
    "tlsSettings": {
      "serverName": "example.com",
      "fingerprint": "chrome"
    },
    "wsSettings": {
      "path": "/",
      "headers": {
        "Host": "example.com"
      }
    }
  }
}
```

**Key mapping table:**
| Clash field | Xray field | Notes |
|-------------|------------|-------|
| `type: vmess` | `protocol: "vmess"` | |
| `server` | `address` under `vnext[0]` | |
| `port` | `port` under `vnext[0]` | |
| `uuid` | `id` under `users[0]` | |
| `alterId` | `alterId` | VMess legacy, usually 0 |
| `cipher: auto` | `security: "auto"` | |
| `network: ws` | `network: "ws"` under `streamSettings` | |
| `tls: true` | `security: "tls"` under `streamSettings` | |
| `tls: true` | `tlsSettings.serverName` | Must match the server's TLS SNI |
| `ws-opts.path` | `wsSettings.path` | WebSocket path |
| `ws-opts.headers.Host` | `wsSettings.headers.Host` | WebSocket Host header |

After updating `/usr/local/etc/xray/config.json`:
1. **Validate config**: `/usr/local/bin/xray run -test -config /usr/local/etc/xray/config.json`
2. **Restart Xray**: `systemctl restart xray 2>/dev/null || (pkill -f xray && sleep 2 && /usr/local/bin/xray run -config /usr/local/etc/xray/config.json &>/dev/null &)`
3. **Verify new process**: `ps aux | grep xray | grep -v grep`
4. **Test proxy**: `curl -s --connect-timeout 10 --proxy http://127.0.0.1:10809 https://api.telegram.org -o /dev/null -w "HTTP %{http_code} (%{time_total}s)\n"` — should return 302 quickly

### Issue 6: Proxy Configuration Required (environment variables)
**Symptoms**: 
- Network works with proxy but gateway fails
- Logs show "Proxy detected" but connection still fails
- `httpx.ConnectError: All connection attempts failed` errors
- `curl` works with proxy but gateway doesn't
- Gateway attempts to use proxy but proxy service isn't running

**Root Cause**: Even when `http_proxy` and `https_proxy` environment variables are set, the Telegram gateway's HTTPX library may not inherit them properly. The gateway needs all three proxy variables explicitly passed. Additionally, the gateway checks BOTH uppercase (`HTTP_PROXY`, `HTTPS_PROXY`) and lowercase (`http_proxy`, `https_proxy`) environment variables.

**Key Diagnostic Insight**: CLI `curl` to TG API may work while gateway fails. This happens because your shell inherits proxy env vars, but the gateway process may NOT inherit them — especially when running via systemd.

**Diagnostic Steps**:
1. Check all proxy env vars: `env | grep -i proxy`
2. Test proxy connectivity: `curl -s --proxy http://127.0.0.1:10809 https://api.telegram.org -I`
3. Check if proxy service is running: `netstat -tlnp | grep :10809` or `systemctl status xray`
4. Check logs for "Proxy detected" message
5. Test without any env vars: `env -i curl -v --connect-timeout 10 https://api.telegram.org`
6. **Fast health check**: Read `cat ~/.hermes/gateway_state.json` and check `telegram.state` — "connected" is normal, anything else means trouble.

**Solution**:

### Option A: Manual start with proxy (for testing)
```bash
cd ~/.hermes/hermes-agent && \
env -i PATH=$PATH HOME=$HOME \
TELEGRAM_PROXY="http://127.0.0.1:10809" \
HTTPS_PROXY="http://127.0.0.1:10809" \
HTTP_PROXY="http://127.0.0.1:10809" \
~/.hermes/hermes-agent/venv/bin/python -m hermes_cli.main gateway run --replace
```

### Option B: Fix systemd service to inherit proxy (permanent fix)
This is the root cause when CLI works but systemd-managed gateway doesn't.

1. Edit the service file at `~/.config/systemd/user/hermes-gateway.service`
2. Add proxy env vars in the `[Service]` section:
```
Environment="http_proxy=http://127.0.0.1:10809"
Environment="https_proxy=http://127.0.0.1:10809"
Environment="HTTP_PROXY=http://127.0.0.1:10809"
Environment="HTTPS_PROXY=http://127.0.0.1:10809"
Environment="NO_PROXY=localhost,127.0.0.1"
```
3. Reload and restart:
```bash
systemctl --user daemon-reload
systemctl --user restart hermes-gateway
```
4. Verify: `cat ~/.hermes/gateway_state.json` → `telegram.state` should be `"connected"`

**Verification**: After starting, check either:
- Logs: `tail -5 ~/.hermes/logs/agent.log | grep -i "telegram connected"`
- State file: `cat ~/.hermes/gateway_state.json | grep -o '"state":"[^"]*"'`
  - Expected: `"state":"connected"` or `"state":"connecting"`
  - Troubleshoot if: `"state":"retrying"` or `"state":"failed"`

**Important**: 
- The gateway checks both uppercase and lowercase proxy variables
- Use `env -i` for complete environment isolation when troubleshooting
- Always verify proxy service is actually running before relying on it
- Check config.yaml for `network.force_ipv4: true` if IPv6 connectivity is problematic
- systemd user services do NOT inherit shell environment variables — proxy vars must be explicitly added to the service file

### Issue 7: Message Processing Issues
**Symptoms**: Messages appear in Telegram API but not processed by gateway, future timestamp issues
**Causes**: 
1. Telegram API returns messages with future timestamps
2. Unprocessed updates block new messages
3. Gateway restart needed after clearing stuck messages
4. System time mismatch between server and Telegram

**Solutions**:
1. **Check for stuck messages**: Use Telegram API to see pending updates
2. **Clear message queue**: If messages have future timestamps, they may need manual clearing
3. **Test with direct API**: Send a test message via API to verify bot can respond
4. **Restart gateway**: After clearing any stuck messages
5. **Check system time**: Verify server time matches real time

**Diagnostic approach**:
- Check if messages are accumulating in Telegram API
- Verify message timestamps are not in the future
- Clear stuck updates by calling getUpdates with offset parameter
- Restart gateway after clearing updates

### Issue 8: Systemd Service Conflict
**Symptoms**: Gateway keeps restarting automatically, "Replacing existing gateway instance" in logs
**Causes**: Systemd service is managing gateway, causing process conflicts
**Solution**: Check for and manage systemd service:
```bash
# Check if systemd service exists
systemctl --user status hermes-gateway 2>/dev/null || echo "No user systemd service"

# Stop and disable if interfering
systemctl --user stop hermes-gateway
systemctl --user disable hermes-gateway

# Verify no systemd processes remain
ps aux | grep -E "(gateway|telegram)" | grep -v grep
```

### Issue 9b: 网关"已连接"但消息无回复 —— LLM provider key 失效（2026-09-21 实战）
**症状（与网络故障的关键区别）**：
- `gateway_state.json` 里 `telegram.state = "connected"`，`systemctl is-active` = active
- 出站 Telegram API 完全正常：`curl -x http://127.0.0.1:10809 https://api.telegram.org/` → HTTP 302 (约 0.8s)；`send_message` 能发出消息（拿到 message_id）
- 但用户在 TG 发消息后**长则 1-10 分钟无回复，或直接不回**
- journalctl 里出现 `Provider: custom/deepseek Model: xxx` + `HTTP 401 Authentication Fails, Your api key: ****xxxx is invalid`

**根因**：不是 Telegram 链路问题，而是网关调用 LLM 的 key 失效。容易漏掉的坑：
1. Telegram 会话用的模型/provider 会**从 `.env` 读 key**（如 `DEEPSEEK_API_KEY`），而不是 `config.yaml` 里 `model.api_key`；两把 key 可能一把有效一把已废。
2. `config.yaml` 里残留的第三方中转 provider（如 `gemini-proxy.*.workers.dev`）会 403 Cloudflare `error code 1010` 或 401，导致每次调用先超时 90-570s 再报错。
3. 改完 config.yaml/.env 后，**运行中的 gateway 不会自动生效陈旧配置**，必须 restart。

**排查（一次跑完，直接定位是哪把 key 挂了）**：
```bash
cd /root/.hermes && python3 - <<'EOF'
import yaml, json, re, urllib.request
cfg = yaml.safe_load(open('config.yaml'))
keys = {'config.model.api_key': cfg['model'].get('api_key','')}
for p in cfg.get('custom_providers', []):
    keys['prov:'+p['name'][:20]] = p['api_key']
env = open('.env').read()
for m in re.finditer(r'^([A-Z_]*API_KEY)=(\S+)', env, re.M):
    keys['env:'+m.group(1)] = m.group(2)
groups={}
for n,k in keys.items():
    if isinstance(k,str) and k: groups.setdefault(k,[]).append(n)
for k,names in groups.items():
    body=json.dumps({"model":"deepseek-chat","messages":[{"role":"user","content":"hi"}],"max_tokens":3}).encode()
    req=urllib.request.Request('https://api.deepseek.com/v1/chat/completions', data=body,
        headers={"Authorization":"Bearer "+k,"Content-Type":"application/json"})
    try:
        urllib.request.urlopen(req,timeout=20); print('OK  ',names[0],f"...{k[-6:]}")
    except Exception as e:
        print('FAIL',names[0],f"...{k[-6:]}",getattr(e,'code',''))
EOF
```
（注意：拿 Google/OpenAI 的 key 打 deepseek 端点必然 401 — 只看**该 key 对应 provider 自己的端点**的结果，别误判。）

**修复**：把 `.env` 里失效的 `<X>_API_KEY` 换成 config.yaml 里已验证可用的那把，然后 restart：
```bash
cd /root/.hermes && cp -a .env .env.bak_$(date +%Y%m%d_%H%M%S)
# 用 python 原地替换，避免 sed 破坏格式 / 打印密钥
python3 - <<'EOF'
import yaml, re
good = yaml.safe_load(open('config.yaml'))['model']['api_key']
s = open('.env').read()
open('.env','w').write(re.sub(r'^DEEPSEEK_API_KEY=.*$', 'DEEPSEEK_API_KEY='+good, s, flags=re.M))
EOF
systemctl restart hermes-gateway && sleep 15
systemctl is-active hermes-gateway
journalctl -u hermes-gateway --no-pager --since "-3 min" | grep -E "401|403|ERROR"   # 空 = 修好
```
**验证**：`send_message` 发一条测试 TG 消息（验出站），再让用户回一条消息（验 agent 回复链路）。旧 PID 的历史报错仍会留在 journal 里，只认**重启后新 PID** 的日志。

### Issue 9: Complete Reset Procedure

When all else fails:

```bash
# 1. Stop everything
pkill -f "gateway run"

# 2. Check for systemd service
systemctl --user stop hermes-gateway 2>/dev/null || true

# 3. Wait for cleanup
sleep 3

# 4. Verify clean state
ps aux | grep -E "(gateway|telegram|hermes)" | grep -v grep

# 5. Start fresh with correct Python and proxy if needed
cd ~/.hermes/hermes-agent && ~/.hermes/hermes-agent/venv/bin/python -m hermes_cli.main gateway run --replace

# 6. Monitor logs
tail -f ~/.hermes/logs/agent.log | grep -i telegram
```

## Verification Steps

After fixing, verify:
1. ✅ Log shows "✓ telegram connected"
2. ✅ Process is running: `ps aux | grep gateway`
3. ✅ Bot responds to `/start` in Telegram
4. ✅ `/help` command shows available commands
5. ✅ No systemd service interference

## Prevention Tips

1. **Always use venv Python** for gateway commands
2. **Check for existing processes** before starting gateway
3. **Monitor logs** after changes: `tail -f ~/.hermes/logs/agent.log`
4. **Keep .env updated** with valid tokens and user allowlists
5. **Be aware of systemd services** that might auto-manage gateway
6. **Check for proxy requirements** in network-restricted environments

## Notes

- Bot token should be kept secure in `.env` file
- Use `pkill -f` instead of `pkill -9` when possible to allow graceful shutdown
- When using proxy, ensure all gateway processes inherit the proxy environment variables
- Systemd services can cause unexpected process management - check for them when troubleshooting