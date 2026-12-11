---
name: gateway-health-alert-cron
description: 部署一个「不消耗 LLM token」的轻量日志告警 cron —— 定期扫 Hermes 的 errors.log，命中 LLM余额不足(402)/Telegram断连 等关键词就经本机代理端口直推 Telegram 给用户。含 Python 3.6 兼容坑、cron script 退出码坑、冷却防刷屏设计。
tags: [cron, alert, monitoring, telegram, gateway, log-scan, no-llm-token]
version: 1.0
created: 2026-10-15
---

# Gateway Health Alert Cron（轻量日志告警）

用户说\"下次再卡死我希望自动收到提醒\"时用这个。目标：**让 Hermes 在 LLM 全挂时依然能主动报警** ——
所以告警链路必须**不依赖 LLM**（纯 Python 脚本 + 直调 Telegram Bot API），否则 LLM 挂了告警也发不出去，失去意义。

## 设计要点（为什么这么做）

| 决策 | 原因 |
|---|---|
| 纯脚本，不用 LLM 判定 | LLM 余额用尽时告警仍要能发出（核心场景） |
| 走 cron 的 `script` 字段，prompt 只做一句话判定 | script stdout 注入 prompt；脚本自己已推送，LLM 只负责复述 |
| 脚本退出码**恒为 0** | 见下方\"坑1\" |
| 30 分钟冷却状态文件 | 同一类告警不刷屏 |
| 经本机 Xray 代理端口(10809)发送 | 本机无公网 IPv4，直连 Telegram 必超时(HTTP 000) |

## 关键坑（都是实战踩出来的）

### 坑1：cron script 退出码 ≠ 状态码
Hermes 的 cron `script` 机制把**非 0 退出码当成\"脚本失败\"**，会在输出里插一段
`## Script Error / The data-collection script failed`，污染 LLM 读到的上下文，让它误判脚本挂了。

→ **脚本无论有无告警都 `return 0`**，告警状态只用 stdout 文本表达（如 `推送成功: 2 类告警`）。
  退出码只表示\"脚本自身是否崩溃\"。

### 坑2：系统 python3 是 3.6，不支持 3.7+ 语法
```bash
python3 --version          # 实测本机 = Python 3.6.8
```
`subprocess.run(..., capture_output=True, text=True)` 在 3.6 会抛
`TypeError: __init__() got an unexpected keyword argument 'capture_output'`。

→ 兼容写法（3.6 也能跑）：
```python
r = subprocess.run([...], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                   universal_newlines=True, timeout=30)
```
或用 venv python（3.11）：`/root/.hermes/hermes-agent/venv/bin/python`。
（另：`os.makedirs(..., exist_ok=True)` 3.6 支持；`datetime.strptime(...).replace(tzinfo=utc).timestamp()` 也 OK。）

### 坑3：cron 的 script 字段只接受相对路径
`cronjob(script="...")` 传绝对路径 `/root/.hermes/scripts/x.py` 会被拒：
`Script path must be relative to ~/.hermes/scripts/`。**只传文件名** `x.py`。

### 坑4：TG chat_id 别搞反
用户本人 = `$USER_CHAT_ID`；协作者 = `$CLOSER_CHAT_ID`。**告警要发给用户本人**。
（真实 chat_id 属敏感信息，不写进公开仓库，运行时从 `/root/.hermes/.env` 的 `TELEGRAM_CHAT_ID` 读。）

### 坑5：日志很大，只读尾部
`errors.log` 可到几 MB，全量读慢。只 `seek(size - 300*1024)` 读尾部 300KB，并按行首时间戳过滤最近 N 分钟。

## 部署步骤

### Step 1: 建脚本 `~/.hermes/scripts/gateway_health_alert.py`

核心逻辑（完整实现见本 skill 的 scripts/ 附件）：
1. 从 Hermes 环境配置文件读 bot 凭据（仅存内存变量，**绝不打印/写日志**）
2. 扫 `~/.hermes/logs/errors.log` 尾部，只保留最近 35 分钟的行
3. 命中关键词分类：
   - `insufficient balance` 或 `http 402` → `llm_balance`（🔴 P0，LLM 余额）
   - `telegram network error` + `scheduling reconnect` → `tg_disconnect`（🟡 P1）
4. 读冷却状态 `~/.hermes/data/health_alert_state.json`，同类 30 分钟内已推过则跳过
5. 有需推送的 → 经代理端口直发 TG，写回冷却状态
6. **恒 `return 0`**

### Step 2: 干跑验证
```bash
cd /root/.hermes && rm -f data/health_alert_state.json
python3 scripts/gateway_health_alert.py       # 期望: "推送成功: N 类告警" 且用户收到 TG
python3 scripts/gateway_health_alert.py       # 再跑: "OK: 有异常但在冷却期内，静默"（验冷却）
rm -f data/health_alert_state.json            # 重置，别占真实告警窗口
```

### Step 3: 建 cron
```
cronjob(action="create",
        name="Gateway健康告警(余额/断连)",
        schedule="*/30 * * * *",
        script="gateway_health_alert.py",     # 只传文件名！
        deliver="local",
        prompt="上面 script 输出是 gateway_health_alert.py 的结果。脚本自己已完成全部逻辑"
               "（扫 errors.log，命中 402/断连则直推 TG 给用户本人，带30分钟冷却）。"
               "只根据输出做一句话判定，不调用任何工具："
               "含 'OK:' → '正常，无需处理'；含 '推送成功' → '已推送告警: <摘要>'；"
               "含 '推送失败' → '⚠️ 告警推送失败，需人工检查代理'")
```

### Step 4: 手动触发验证端到端
```bash
rm -f /root/.hermes/data/health_alert_state.json
# cronjob(action="run", job_id=...)
sleep 40
cat /root/.hermes/cron/output/<job_id>/*.md | tail -20
```
**期望**：输出里是 `## Script Output`（**不是** `## Script Error`），Response 是\"已推送告警: ...\"。
若见 `## Script Error` → 脚本退出码非 0（坑1）。

### Step 5: 收尾
```bash
rm -f /root/.hermes/data/health_alert_state.json   # 清测试残留，让真实告警窗口干净
```

## 验证清单
- [ ] 干跑能真发 TG（用户收到）
- [ ] 第二次干跑走冷却静默
- [ ] cron 输出是 `## Script Output` 而非 `## Script Error`
- [ ] 冷却状态文件在测试后已重置

## 扩展方向
想加新监控项 → 在扫描函数里加关键词，在标签 dict 里加对应标题/描述即可。
可加的：`HTTP 401`(key失效)、`429`(限流)、连续 reconnect 次数超阈值、磁盘/内存阈值。

## 参考实现
本 skill 的 `scripts/gateway_health_alert.py` 是已在生产运行的完整脚本，可直接复制到 `~/.hermes/scripts/` 使用。
