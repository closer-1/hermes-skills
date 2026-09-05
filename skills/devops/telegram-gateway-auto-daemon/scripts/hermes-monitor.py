#!/root/.hermes/hermes-agent/venv/bin/python3
"""
Hermes 全自动监控脚本
- 每60秒检测代理连通性
- 检测TG Gateway进程
- 代理挂了自动换节点（从机场拉最新列表）
- Gateway挂了自动重启
"""

import json
import os
import subprocess
import time
import urllib.request
import base64
import urllib.parse
import sys

# 配置
PROXY_HTTP = "http://127.0.0.1:10809"
XRAY_CONFIG = "/usr/local/etc/xray/config.json"
XRAY_BIN = "/usr/local/bin/xray"
GATEWAY_DIR = "/root/.hermes/hermes-agent"
GATEWAY_VENV = "/root/.hermes/hermes-agent/venv/bin/python"
SUBS_URL = "http://8.138.113.193:65535/ssone/dfc2a792724726a2695863cc6cb368d4"
LOG_FILE = "/root/.hermes/hermes-monitor.log"

CHECK_INTERVAL = 60
PROXY_TIMEOUT = 15

def log(msg):
    t = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{t}] {msg}"
    print(line)
    with open(LOG_FILE, "a") as f:
        f.write(line + "\n")

def run(cmd, timeout=20):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return r.stdout.strip(), r.returncode
    except subprocess.TimeoutExpired:
        return "", -1
    except Exception as e:
        return str(e), -2

def check_proxy():
    cmd = [
        "curl", "-s", "--connect-timeout", str(PROXY_TIMEOUT),
        "--proxy", PROXY_HTTP,
        "https://api.telegram.org",
        "-o", "/dev/null", "-w", "%{http_code}"
    ]
    out, code = run(cmd, timeout=PROXY_TIMEOUT+5)
    return out == "302" or out == "200"

def check_gateway():
    out, _ = run(["ps", "aux"])
    return "hermes_cli.main gateway" in out

def restart_gateway():
    log("Restarting Gateway...")
    run(["pkill", "-f", "gateway run"], timeout=5)
    time.sleep(2)
    env = os.environ.copy()
    env["HTTPS_PROXY"] = "http://127.0.0.1:10809"
    env["HTTP_PROXY"] = "http://127.0.0.1:10809"
    cmd = [GATEWAY_VENV, "-m", "hermes_cli.main", "gateway", "run", "--replace"]
    subprocess.Popen(cmd, cwd=GATEWAY_DIR, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(3)
    if check_gateway():
        log("Gateway restarted OK")
        return True
    log("Gateway restart FAILED")
    return False

def reload_xray(new_node):
    try:
        with open(XRAY_CONFIG) as f:
            config = json.load(f)
    except:
        log("Failed to read config.json")
        return False

    uuid = config["outbounds"][0]["settings"]["vnext"][0]["users"][0]["id"]
    config["outbounds"][0] = {
        "protocol": "vless",
        "settings": {
            "vnext": [{
                "address": new_node["addr"],
                "port": new_node["port"],
                "users": [{
                    "id": uuid, "encryption": "none",
                    "flow": new_node.get("flow", "xtls-rprx-vision"),
                    "security": "reality"
                }]
            }]
        },
        "streamSettings": {
            "network": "tcp", "security": "reality",
            "realitySettings": {
                "serverName": new_node["sni"],
                "fingerprint": new_node.get("fp", "safari"),
                "show": False,
                "publicKey": new_node["pbk"],
                "shortId": new_node["sid"],
                "spiderX": "/"
            }
        },
        "mux": {"enabled": True, "concurrency": 8}
    }
    with open(XRAY_CONFIG, "w") as f:
        json.dump(config, f, indent=2)

    out, code = run([XRAY_BIN, "run", "-test", "-config", XRAY_CONFIG], timeout=10)
    if code != 0:
        return False
    run(["systemctl", "restart", "xray"], timeout=10)
    time.sleep(3)
    out, code = run(["systemctl", "is-active", "xray"], timeout=5)
    return "active" in out

def fetch_nodes():
    log("Fetching nodes from subscription...")
    try:
        req = urllib.request.Request(SUBS_URL)
        with urllib.request.urlopen(req, timeout=20) as resp:
            raw = resp.read().decode()
        decoded = base64.b64decode(raw).decode()
    except Exception as e:
        log(f"Fetch failed: {e}")
        return None

    nodes = []
    for line in decoded.strip().split("\n"):
        line = line.strip()
        if not line.startswith("vless://"):
            continue
        try:
            parsed = urllib.parse.urlparse(line)
            params = urllib.parse.parse_qs(parsed.query)
            pbk = params.get("pbk", [None])[0]
            if not pbk:
                continue
            sid = params.get("sid", [None])[0]
            sni = params.get("sni", [None])[0]
            fp = params.get("fp", ["safari"])[0]
            flow = params.get("flow", ["xtls-rprx-vision"])[0]
            name = urllib.parse.unquote(parsed.fragment or f"{parsed.hostname}:{parsed.port}")
            nodes.append({
                "name": name, "addr": parsed.hostname, "port": parsed.port,
                "pbk": pbk, "sni": sni, "sid": sid, "fp": fp, "flow": flow
            })
        except:
            continue
    log(f"Got {len(nodes)} nodes")
    return nodes

def find_working_node(nodes):
    priority = ["香港", "日本", "新加坡", "台湾", "美国"]
    sorted_nodes = []
    for p in priority:
        for n in nodes:
            if p in n.get("name", ""):
                sorted_nodes.append(n)
    for n in nodes:
        if n not in sorted_nodes:
            sorted_nodes.append(n)

    for node in sorted_nodes[:30]:
        log(f"Trying: {node['name']}")
        if reload_xray(node):
            time.sleep(2)
            if check_proxy():
                log(f"OK: {node['name']}")
                return node
        log(f"Failed: {node['name']}")
    return None

def main():
    log("=" * 50)
    log("Hermes Monitor started")
    log("=" * 50)

    fail_count = 0
    while True:
        try:
            proxy_ok = check_proxy()
            gateway_ok = check_gateway()

            if proxy_ok and gateway_ok:
                fail_count = 0
                time.sleep(CHECK_INTERVAL)
                continue

            if not proxy_ok:
                fail_count += 1
                log(f"Proxy dead ({fail_count}/2)")
                if fail_count >= 2:
                    log("Switching nodes...")
                    nodes = fetch_nodes()
                    if nodes:
                        new_node = find_working_node(nodes)
                        if new_node:
                            fail_count = 0
                            if not gateway_ok:
                                restart_gateway()
                        else:
                            log("ALL nodes failed!")
                    else:
                        log("Failed to fetch nodes")

            if not gateway_ok:
                log("Gateway process missing")
                restart_gateway()

            time.sleep(CHECK_INTERVAL)

        except KeyboardInterrupt:
            log("Monitor stopped")
            break
        except Exception as e:
            log(f"Monitor error: {e}")
            time.sleep(CHECK_INTERVAL)

if __name__ == "__main__":
    main()
