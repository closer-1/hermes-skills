---
name: telegram-gateway-auto-daemon
description: Deploy a self-healing Telegram Gateway with systemd process guardian + automatic proxy node switching from airport subscription
tags: [telegram, gateway, systemd, daemon, proxy, xray, autorecovery, monitor]
version: 1.0
created: 2026-07-27
---

# Telegram Gateway Auto-Daemon

Deploy a fault-tolerant dual-layer Telegram Gateway system on servers without public IPv4. Handles:

1. Process death -> systemd auto-restart within 10s
2. Proxy node expiry -> auto-fetch latest nodes from airport subscription and swap
3. Server reboot -> both services start automatically

## Architecture

- hermes-gateway.service: systemd managed, Restart=always
- hermes-monitor.service: Python script, checks every 60s
  - Checks proxy (curl TG API through proxy)
  - If proxy fails 2x -> fetch subscription -> test nodes -> update Xray
  - If gateway process dead -> restart it

## Prerequisites

- Xray installed and running
- Hermes gateway at ~/.hermes/hermes-agent/
- Airport subscription URL (Base64-encoded VLESS links)
- Xray config at /usr/local/etc/xray/config.json
- TG bot token in .env

## Step 1: Create gateway systemd service

Create /etc/systemd/system/hermes-gateway.service with:
- Type=simple, User=root
- WorkingDirectory=~/.hermes/hermes-agent
- ExecStart uses venv python with --replace flag
- Restart=always, RestartSec=10
- Environment HTTPS_PROXY and HTTP_PROXY set to http://127.0.0.1:10809

Key: --replace flag is critical. Without it, if a dangling gateway process exists, new gateway fails with token conflict.

## Step 2: Create monitoring script

Script at /root/.hermes/hermes-monitor.py does:
- Every 60s: curl TG API through proxy, check HTTP code
- If proxy fails 2 consecutive checks: fetch airport subscription, parse base64 vless:// links, try nodes until one works
- If gateway process missing: restart it via Popen + --replace
- Logs to /root/.hermes/hermes-monitor.log

Key design: 2 consecutive failures before switching (avoids flapping), priority order (HK->JP->SG->TW->US), caps at 30 tries.

## Step 3: Create monitor systemd service

Create /etc/systemd/system/hermes-monitor.service with:
- Type=simple, User=root
- ExecStart=/root/.hermes/hermes-monitor.py
- Restart=always, RestartSec=30

## Step 4: Enable

```bash
systemctl daemon-reload
systemctl enable --now hermes-monitor   # first
systemctl enable --now hermes-gateway   # second
```

Important: Clean up old gateway processes first with pkill -f "gateway run" to avoid token conflict.

## Step 5: Verify

Check both services active. Gateway log should show "telegram connected". Monitor log should be clean.

## Pitfalls

- pkill can kill the systemd-spawned process if timing overlaps. Clean up manually first.
- systemd does NOT inherit shell env vars -- proxy must be in Environment= lines.
- Use system units (/etc/systemd/system/), not user units (--user), for auto-start on boot.
