---
name: hermes-gateway-health-diagnosis
description: 诊断并修复「Hermes Telegram gateway 卡死/不回复/服务异常」。用户说"TG卡死了/重启tg服务/机器人不回消息"时用。覆盖双服务打架、真凶定位（LLM余额 vs gateway）、Python 3.6 坑、告警脚本。
---

# Hermes Gateway 健康诊断

## 触发场景
用户说："TG卡死了" / "重启tg的服务" / "机器人不回消息" / "gateway 挂了" / "tg 卡住"

## 核心心法（最重要）
**"TG卡死" 的真凶通常不是 gateway 本身。** 必须先分清是：
1. gateway 进程死了/没连上 Telegram → 服务层问题
2. gateway 活着，但底层 LLM API（DeepSeek等）调不通，消息在排队 → **API 层问题（最常见）**

判据：看 `logs/agent.log` 里 `response ready: ... time=XXXXs`。若 time 是几百上千秒，
说明 LLM API 卡住（常伴 `HTTP 402: Insufficient Balance`），不是 gateway 的锅。

---

## 步骤

### 0. 环境事实（本机固定）
- gateway 真实服务 = **system 服务**：`/etc/systemd/system/hermes-gateway.service`
- 僵尸用户服务 = `~/.config/systemd/user/hermes-gateway.service`（已于2026-10-15清理）
- 日志真实位置（**不在 journalctl**，journalctl 只有 systemd 噪音）：
  - `/root/.hermes/logs/agent.log`（主日志，含 connection/response 记录）
  - `/root/.hermes/logs/errors.log`（错误，含 402、断连）
- 代理：Xray 本地端口 10809；直连 Telegram 必然超时（国内方向被墙）
- **系统 python3 = 3.6**（不支持 `capture_output`/`text=` 等3.7+语法）；venv python = 3.11

### 1. 三步定位（别只看 systemctl）
```bash
# a) 服务状态（用 systemctl，不要信 hermes gateway status 的 user 服务部分）
systemctl is-active hermes-gateway.service
systemctl show hermes-gateway.service -p MainPID -p ActiveEnterTimestamp --no-pager

# b) 真凶在日志（关键！）
tail -30 /root/.hermes/logs/agent.log          # 看有没有 "Connected to Telegram (polling mode)"
tail -20 /root/.hermes/logs/errors.log         # 看 402 / Telegram network error

# c) 代理通道是否可用（预期：经代理返回302/200，直连返回000超时）
curl -s --max-time 12 -x http://127.0.0.1:10809 -o /dev/null -w "%{http_code} %{time_total}s\n" https://api.telegram.org/
```

### 2. 重启（正确姿势）
```bash
# 先杀掉卡在 gateway cgroup 里的子进程（常见：Playwright headless chrome 卡死）
ps --ppid <gateway_mainpid> -o pid,etime,rss,cmd --no-headers
kill -9 <卡死子进程PID...>
# 再重启 system 服务
systemctl restart hermes-gateway.service
sleep 12
grep "Connected to Telegram" /root/.hermes/logs/agent.log | tail -1   # 确认连上
```

### 3. 验证 bot 存活
用 `/root/.hermes/.env` 里的 bot token 调 Telegram 的 getMe，经本地代理：
预期返回 `{"ok":true,...,"username":"VOSSJOSHBOT"}`。
再调 getWebhookInfo 看 `pending_update_count`（=0 说明消息队列已清空）。
（token 只用于本地验证 bot 是否在线，不外传。）

---

## 已部署的自动告警
cron job `Gateway健康告警(余额/断连)`（job_id 0027299a6aed，每30分钟）
- 脚本：`/root/.hermes/scripts/gateway_health_alert.py`
- 扫 errors.log 最近35分钟，命中 `Insufficient Balance`/`HTTP 402` 或 `Telegram network error` 就直推 TG 给用户本人（chat_id <USER_CHAT_ID>）
- 30分钟冷却，纯脚本（不耗 LLM token），走本地代理
- 冷却状态：`/root/.hermes/data/health_alert_state.json`（测试时删它可重置）

---

## 坑（都踩过）

1. **双服务打架**：若 `hermes gateway status` 报 "Both user and system gateway services are installed"，
   清理僵尸用户服务：
   ```bash
   systemctl --user disable --now hermes-gateway.service
   rm -f /root/.config/systemd/user/hermes-gateway.service
   systemctl --user daemon-reload && systemctl --user reset-failed
   ```
   否则 status 永远显示用户服务的 failed，误导你以为服务挂了。

2. **Python 3.6 坑**：写脚本被 cron/系统调用时，`subprocess.run` 用 `capture_output=True, text=True`
   会抛 `TypeError: __init__() got an unexpected keyword argument 'capture_output'`。
   改成 `stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True`，
   或指定用 venv python（`/root/.hermes/hermes-agent/venv/bin/python`，3.11）。

3. **cron script 退出码**：cron 的 script 机制把退出码1当成 "Script Error" 标在输出里。
   告警类脚本**退出码必须恒为0**，状态用 stdout 文本表达。

4. **重启不是万能药**：如果真凶是 LLM 余额不足，重启 gateway 治标不治本（消息还会卡）。
   重启后必须看 errors.log 确认有没有 402。

5. **看日志别看 journalctl**：unit 是 Type=simple，应用日志不走 journald，
   都在 `/root/.hermes/logs/*.log`。

## 快速判断表
| 现象 | 真凶 | 处理 |
|---|---|---|
| response time 几百秒 + HTTP 402 | LLM余额不足 | 充值（P0） |
| Telegram network error 频繁 | 代理链路抖动 | 观察，gateway自愈 |
| Connected 日志无 / 进程退出 | gateway 挂了 | 重启 system 服务 |
| status 显示 failed 但功能正常 | 僵尸用户服务 | 删 user unit |
