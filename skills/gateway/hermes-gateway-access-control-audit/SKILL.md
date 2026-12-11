---
name: hermes-gateway-access-control-audit
description: 审计 Hermes Gateway 的「谁能用这个机器人」—— 查 GATEWAY_ALLOW_ALL_USERS/白名单配置、判定陌生人是否被自动授权、修复后如何正确验证、改 .env 后如何安全重启（含延迟重启不能用 nohup 的坑）、以及多人共用时会话与通知串号的问题。用户问「现在几个人在用我的 bot」「是不是谁都能用」或做安全审计时用。
tags: [gateway, telegram, security, access-control, allowlist, audit, pairing]
difficulty: beginner
---

# Hermes Gateway 门禁审计

## 何时用

- 用户问「**现在几个人在用我的 bot**」「是不是**谁都能用**」
- 刚把 gateway 暴露到公网后的自检
- 例行安全审计 —— **一条命令就能查出高危配置**，成本极低，值得常查

## 为什么这件事很严重

Gateway 授权 ≠ 只有聊天权限。**被授权 = 拿到一个完整 agent 会话 = 等价于这台机器的 shell**。
而这台机器上通常躺着：IG/浏览器 cookie、云服务账号私钥（Google SA / SSH key）、各平台 bot token、业务数据。
所以"允许所有人"= 把你的服务器 root 终端挂在公网上发号。

## 第一步：查门禁（一条命令）

```bash
grep -nE '^(GATEWAY_ALLOW_ALL_USERS|TELEGRAM_ALLOWED_USERS|DISCORD_ALLOWED_USERS|SLACK_ALLOWED_USERS|WHATSAPP_ALLOWED_USERS|SIGNAL_ALLOWED_USERS)=' ~/.hermes/.env
```

**判定逻辑**（`gateway/run.py` 里的权限检查 + pairing 分支）：

| 配置 | 结果 |
|:---|:---|
| `GATEWAY_ALLOW_ALL_USERS=true` | **任何陌生人发一句话就被判定为已授权** —— 白名单和配对码机制被整体架空（实测 2026-09-28） |
| 白名单为空 | 走**配对码**流程：新人会收到一个码，需你 `hermes pairing approve telegram <码>` 才放行（**这才是正确姿势**） |
| 白名单非空 | 只有名单里的 ID 可用，其他人一律走配对 |

⚠️ 这两个键**可能被注释掉或留空** —— 空值不等于安全，要确认到底是"没配"还是"配了个空"。

## 修复（双保险）

```bash
cp ~/.hermes/.env ~/.hermes/.env.bak_allowlist_$(date +%Y%m%d_%H%M)   # 先备份，可回滚
# 写入白名单（chat_id 用逗号分隔）
#   TELEGRAM_ALLOWED_USERS=<本人id>,<同事id>
# 同时关掉总开关（纵深防御：即使白名单被清空也不会全开）
#   GATEWAY_ALLOW_ALL_USERS=false
```

**重启前先照着网关的解析逻辑在本机模拟一遍**（别等重启完才发现格式错）：

```bash
python3 - <<'PY'
allowed = {x.strip() for x in os.environ["ALLOWED_USER_IDS"].split(",") if x.strip()}  # 真值放 .env
allow_all = False
for uid in [*allowed, "999999999999"]:
    print(uid, "ALLOW" if (allow_all or uid in allowed) else "REJECT -> pairing code")
PY
```

## ⚠️ 验证（这里有个反直觉的坑）

**改完 `.env` 后去 `grep /proc/<pid>/environ` 是读不到的** ——
Hermes 用 **dotenv 在运行时注入** `os.environ`，不会出现在进程的初始环境里，看起来像"没生效"，容易误判成改失败。

**正确的验证方式（三件套）**：

```bash
grep -nE '^(TELEGRAM_ALLOWED_USERS|GATEWAY_ALLOW_ALL_USERS)=' ~/.hermes/.env   # ① 源文件即真相
stat -c %y ~/.hermes/.env                                                      # ② 改动时间
ps -o lstart= -p $(systemctl show -p MainPID --value hermes-gateway)           # ③ 必须晚于 ②
```

**网关启动时间晚于 .env 修改时间 = 配置已加载。** 用这条替代 /proc 检查。

## 改 .env 后要重启网关 —— 但延迟重启不能用 nohup

自己重启会掐断正在回复的那条消息。想"回完再重启"时的坑：

| 做法 | 结果 |
|:---|:---|
| `nohup bash -c 'sleep 45; systemctl restart ...' &` | ❌ **实测失效** —— 进程被会话回收，定时器根本没跑 |
| `systemd-run --on-active=60 --unit=xxx /bin/systemctl restart hermes-gateway` | ✅ **推荐** —— systemd 托管，完全脱离会话，可查状态 |

```bash
systemd-run --on-active=60 --unit=hermes-gw-allowlist-restart \
  --description="60s 后重启网关使白名单生效" /bin/systemctl restart hermes-gateway
systemctl list-units 'hermes-gw-allowlist-restart*' --no-pager   # active/waiting = 已排程
```

重启期间 bot 会**十几秒无响应** —— 提前告诉用户"这是正常的"。

## 顺带必查：硬编码 chat_id 有没有串号

多人共用时，**"用户本人"和"同事"的 chat_id 极易记反**。
实测事故：落盘通知器把 `TELEGRAM_CHAT_ID` 指向了同事，于是"文件已到"的推送全发给同事，用户那边一条都没收到（他会以为功能坏了）。

- 所有硬编码 chat_id 的地方都要核对：cron 的 `deliver=`、通知脚本的 `TELEGRAM_CHAT_ID`、`.env` 的 `TELEGRAM_HOME_CHANNEL`
- 排查手段：读脚本启动日志里打印的 chat_id；或从 TG 里"到底谁收到了"反查

## 交付话术（用户问"几个人在用"时）

别只回答人数 —— **顺手把门禁状态一起汇报**：
① 白名单里是谁 ② allow-all 是否开着 ③ 改了什么、怎么验证的 ④ 以后加人的正确流程（配对码）。

并提醒用户判断：**是否该给同事完整 agent 权限** —— 他能读你的 cookie/私钥、也能在这台机器上执行命令。
只想让他聊单的话，给他受限入口（比如只给上传页账号），别给整个 agent。
