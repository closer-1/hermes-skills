---
name: xray-installation-alibaba-cloud
description: Install Xray proxy on Alibaba Cloud Linux with manual download and systemd service setup — plus node diagnostics and switching between VLESS REALITY and VMess WS TLS
tags: [xray, proxy, vless, reality, alibaba-cloud, systemd, vmess, node-diagnostics]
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
| 104.194.87.38:5000 | VLESS+REALITY | ~2026-06-03 | ❌ dead |
| 38.213.192.166:28457 | VLESS+REALITY | ~2026-07-07 | ❌ dead |
| hk.vossjosh05hk.dpdns.org:443 | VMess+WS+TLS | ~2026-07-07 | ❌ dead (Cloudflare CDN) |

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
