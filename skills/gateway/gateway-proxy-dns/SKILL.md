---
name: gateway-proxy-dns
description: 排查Hermes Gateway在代理环境下无法连接Telegram/Discord等平台的问题。核心检查点：DNS解析是否正确（本地DNS可能返回错误IP）、SOCKS5远程DNS是否启用、依赖库是否安装。
---

# Gateway Proxy DNS Troubleshooting

## 问题症状
- Gateway进程运行中（PID存活），但无法收到或发送Telegram消息
- 直接 `curl --proxy socks5://...` 访问平台API超时
- 但用 `socks5h://`（远程DNS）可以连接

## 排查步骤

### 1. 检查Gateway进程状态
```bash
ps aux | grep '[g]ateway'
cat ~/.hermes/gateway_state.json
```

### 2. 检查代理连通性（区分本地DNS vs 远程DNS）
```bash
# 本地DNS解析（标准socks5）—— 被DNS污染时会超时
curl -s --proxy socks5://127.0.0.1:10808 --connect-timeout 10 https://api.telegram.org/bot -o /dev/null -w "socks5: HTTP %{http_code} (%{time_total}s)\n"

# 远程DNS解析（socks5h）—— 能通说明DNS问题
curl -s --proxy socks5h://127.0.0.1:10808 --connect-timeout 10 https://api.telegram.org/bot -o /dev/null -w "socks5h: HTTP %{http_code} (%{time_total}s)\n"
```

两条命令结果不同（socks5超时、socks5h正常） → **DNS问题**

### 3. 确认DNS返回的IP是否正确
```bash
# 用python检查DNS返回了什么IP
python3 -c "
import socket
ip = socket.gethostbyname('api.telegram.org')
print(f'DNS返回: {ip}')
"

# 测试这个IP通过代理是否可用
curl -s --resolve api.telegram.org:443:<IP> --proxy socks5://127.0.0.1:10808 --connect-timeout 5 https://api.telegram.org/bot -o /dev/null -w "HTTP %{http_code} (%{time_total}s)\n"
```

### 4. 检查Gateway的代理配置

#### 4a. 查看配置文件
```bash
cat ~/.hermes/start_gateway.sh
```

`start_gateway.sh` 必须包含：
```bash
export TELEGRAM_PROXY="socks5://127.0.0.1:10808"  # 关键！
```

#### 4b. 检查依赖库是否安装
Gateway的SOCKS5远程DNS依赖 `aiohttp-socks`，如果没装会被静默忽略：

```bash
source ~/.hermes/hermes-agent/venv/bin/activate
pip list | grep aiohttp_socks
```

如果没装：
```bash
pip install aiohttp-socks
```

### 5. 验证Gateway的代理生效逻辑

Gateway代码路径：`gateway/platforms/telegram.py` 第603行：
```python
proxy_url = resolve_proxy_url("TELEGRAM_PROXY")
```

`resolve_proxy_url()` 位于 `gateway/platforms/base.py` 第148行，检查顺序：
1. `TELEGRAM_PROXY` 环境变量（最高优先）
2. `HTTPS_PROXY` / `HTTP_PROXY` / `ALL_PROXY`（及小写变体）
3. macOS系统代理自动检测

当值为 `socks5://...` 时，底层调用 `aiohttp_socks.ProxyConnector.from_url(proxy_url, rdns=True)`。  
**`rdns=True` 是关键**——强制使用远程DNS解析，相当于 `socks5h://`。

### 6. 重启Gateway
```bash
kill $(cat ~/.hermes/gateway.pid 2>/dev/null) 2>/dev/null
bash ~/.hermes/start_gateway.sh &
```

## 其他排查技巧

### 查看Xray日志确认连接目标
```bash
journalctl -u xray --no-pager -n 50 | grep -E 'accepted tcp'
```
看Xray实际转发到了哪个IP（如果是 `31.13.83.2` 之类的Meta CDN IP，说明客户端DNS解析出了问题）。

### 测试指定TG IP通过代理
TG的正确后端IP通常是 `149.154.167.220`。测试：
```bash
curl -s --resolve api.telegram.org:443:149.154.167.220 --proxy socks5://127.0.0.1:10808 --connect-timeout 5 https://api.telegram.org/bot -o /dev/null -w "HTTP %{http_code} (%{time_total}s)\n"
```

## 常见陷阱

1. **`aiohttp-socks` 缺失**：Gateway代码有fallback逻辑，没装库 = 设了socks5代理等于没设。**依赖缺失时不会报错，只有一条WARNING日志**。
2. **阿里云DNS的特殊性**：阿里云内网DNS（100.100.2.136）对海外域名返回本地CDN节点IP，这些IP通过代理可能不通。
3. **Xray的DNS hosts配置对SOCKS5入站无效**：SOCKS5的DNS解析发生在客户端，Xray的`dns.hosts`只影响Xray内部发起的连接。
4. **不建议修改系统hosts**：在受控服务器上可能被安全策略阻止。

## 最佳实践总结

| 场景 | 方案 |
|------|------|
| Gateway+代理 | 设 `TELEGRAM_PROXY=socks5://127.0.0.1:10808` + 装 `aiohttp-socks` |
| 手动测试 | 用 `socks5h://` 跳过本地DNS |
| 永久解决 | Gateway代码已内置SOCKS5+rdns=True |

## 自写服务/脚本也中同一枪（2026-09-28 实测）

Gateway 之外，**凡是在本机跑 Python 去连境外服务**（自建 web 服务发 TG 通知、cron 脚本、上传入口…）都会撞上同一个 DNS 污染，但报错长得完全不一样，很容易误判成"网络坏了"：

| 现象 | 真实原因 |
|:---|:---|
| `URLError(OSError(101, 'Network is unreachable'))` | `getaddrinfo()` 返回了**伪造的 IPv6**（如 `2a03:2880:...`），Python 先试 v6 → 本机 v6 无路由 → ENETUNREACH |
| 同一域名**直连时好时坏**（一会儿 200、一会儿挂 25s 超时） | 污染结果是随机的：有时撞上一个能通的 IP，有时是黑洞 |
| `curl` 通但 Python 不通 | 两者解析/优选地址族的行为不同，**别用 curl 的结果否定 Python 的问题** |

**定位方法**（一眼看穿）：

```python
import socket
print([(a[0].name, a[4][0]) for a in socket.getaddrinfo('api.telegram.org', 443, proto=socket.IPPROTO_TCP)])
```

返回里出现 `AF_INET6 2a03:2880:...`（Meta/Facebook 段）或明显不属于目标的 IPv4（如 `174.37.243.85`）= **DNS 被污染**（真 Telegram API 是 `149.154.x.x`）。

**通用修法（自写服务里就这么写）**：

```python
# 1) 强制只返回 IPv4，绕开"伪 v6 无路由 → ENETUNREACH"
_orig = socket.getaddrinfo
def _v4_first(host, port, family=0, type=0, proto=0, flags=0):
    infos = _orig(host, port, family, type, proto, flags)
    v4 = [i for i in infos if i[0] == socket.AF_INET]
    return v4 or infos
socket.getaddrinfo = _v4_first

# 2) 发请求走代理优先，直连只作兜底（本机 Xray: http 10809 / socks 10808）
opener = urllib.request.build_opener(
    urllib.request.ProxyHandler({'http': 'http://127.0.0.1:10809',
                                'https': 'http://127.0.0.1:10809'}))
```

重试顺序建议 **代理 → 代理 → 直连**，单次 `timeout` **压到 15s 内**（黑洞 IP 会一直挂到超时，直连放前面会让通知延迟几十秒）。

## 证书信任的坑：`SSL_CERT_FILE` 会盖掉系统信任库

本机 `SSL_CERT_FILE` 常被指向 venv 里的 **certifi/cacert.pem**（`.../site-packages/certifi/cacert.pem`）。
后果：你 `update-ca-trust` / 往 `/etc/pki/ca-trust/source/anchors/` 放了自签 CA，
**curl 和 Python 依旧报 `verify=20`（unable to get local issuer）**，看着像"证书没生效"。

```bash
env | grep -i SSL_CERT_FILE              # 先确认是不是被改了
python3 -c "import ssl;print(ssl.get_default_verify_paths())"   # 看实际用的 cafile
curl -V | head -2                        # 系统 curl 的 CA 路径
grep -c "你的CA名" /etc/pki/tls/certs/ca-bundle.crt   # 系统库其实已含，只是没人用它
```

**解法**（任选）：

- 把 CA 追加进实际生效的那个 bundle：`cat ca.crt >> "$SSL_CERT_FILE"`
- 或调用时显式指定：`curl --cacert ...` / `ssl.create_default_context(cafile=...)`
- 临时验证链路是否真的没问题：`openssl s_client -connect host:port -CAfile ca.crt | grep 'Verify return code'`（`0 (ok)` = 通）

