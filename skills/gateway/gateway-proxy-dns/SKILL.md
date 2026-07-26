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
