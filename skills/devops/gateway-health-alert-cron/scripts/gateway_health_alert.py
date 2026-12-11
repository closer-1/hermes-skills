#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Gateway 健康告警 —— 轻量日志扫描器（不消耗 LLM token）
监控两类事故：
  P0 LLM 余额不足      -> errors.log 出现 "Insufficient Balance" / "HTTP 402"
  P1 Telegram 断连     -> errors.log 出现 "Telegram network error, scheduling reconnect"
命中则直接经 Xray 代理调用 Telegram Bot API 推送提醒给用户本人。
带冷却：同一类告警 30 分钟内只推一次，避免刷屏。

退出码：恒为 0（脚本崩溃除外）。告警状态由 stdout 文本表达，
        避免 cron 的 script 机制把"有告警"误判为"脚本失败"。
"""
import os
import re
import json
import time
import subprocess
from datetime import datetime, timezone

HERMES = "/root/.hermes"
ERRORS_LOG = f"{HERMES}/logs/errors.log"
ENV_FILE = f"{HERMES}/.env"
STATE_FILE = f"{HERMES}/data/health_alert_state.json"

# 目标 chat_id 一律从环境变量取（真实值放 /root/.hermes/.env，不进仓库）
TARGET_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")
PROXY = "http://127.0.0.1:10809"
COOLDOWN_SEC = 1800  # 30 分钟

# 只回看最近这么久的日志（避免开机扫到几天前的老告警）
LOOKBACK_SEC = 35 * 60


def load_env_token():
    try:
        with open(ENV_FILE, "r", errors="ignore") as f:
            for line in f:
                m = re.match(r'^\s*TELEGRAM_BOT_TOKEN\s*=\s*(.+?)\s*$', line)
                if m:
                    return m.group(1).strip().strip('"').strip("'")
    except Exception:
        pass
    return None


def load_state():
    try:
        with open(STATE_FILE, "r") as f:
            return json.load(f)
    except Exception:
        return {}


def save_state(st):
    os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
    with open(STATE_FILE, "w") as f:
        json.dump(st, f, ensure_ascii=False, indent=2)


def scan_recent_errors():
    """返回最近 LOOKBACK_SEC 内命中的告警类型集合。"""
    hits = {}
    cutoff = time.time() - LOOKBACK_SEC
    if not os.path.exists(ERRORS_LOG):
        return hits
    try:
        # 只读文件尾部（日志很大），避免全量读取
        size = os.path.getsize(ERRORS_LOG)
        read_bytes = 300 * 1024
        with open(ERRORS_LOG, "r", errors="ignore") as f:
            if size > read_bytes:
                f.seek(size - read_bytes)
                f.readline()  # 丢掉可能截断的首行
            for line in f:
                m = re.match(r'^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2})', line)
                if not m:
                    continue
                try:
                    ts = datetime.strptime(m.group(1), "%Y-%m-%d %H:%M:%S").replace(
                        tzinfo=timezone.utc
                    ).timestamp()
                except Exception:
                    continue
                if ts < cutoff:
                    continue
                low = line.lower()
                if "insufficient balance" in low or "http 402" in low:
                    hits.setdefault("llm_balance", []).append(line.strip())
                if "telegram network error" in low and "scheduling reconnect" in low:
                    hits.setdefault("tg_disconnect", []).append(line.strip())
    except Exception as e:
        hits.setdefault("scanner_error", []).append(str(e))
    return hits


def send_telegram(token, text):
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    try:
        r = subprocess.run(
            [
                "curl", "-s", "--max-time", "20", "-x", PROXY,
                "-X", "POST", url,
                "-d", f"chat_id={TARGET_CHAT_ID}",
                "--data-urlencode", f"text={text}",
            ],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            universal_newlines=True, timeout=30,
        )
        out = r.stdout or ""
        return '"ok":true' in out.replace(" ", "")
    except Exception as e:
        print(f"send_telegram 异常: {e}")
        return False


def main():
    token = load_env_token()
    if not token:
        print("ERROR: 找不到 TELEGRAM_BOT_TOKEN")
        return 1

    hits = scan_recent_errors()
    if not hits:
        print("OK: 最近35分钟无异常")
        return 0

    state = load_state()
    now = time.time()
    alerts_to_send = []

    labels = {
        "llm_balance": ("🔴 P0 DeepSeek余额不足", "LLM API 返回 Insufficient Balance，消息会卡住/不回复。请尽快充值。"),
        "tg_disconnect": ("🟡 P1 Telegram断连", "检测到 Telegram 代理链路抖动（自动重连中）。"),
        "scanner_error": ("⚠️ 告警脚本自身异常", "扫描 errors.log 时出错。"),
    }

    for kind, lines in hits.items():
        last = state.get(kind, 0)
        if now - last < COOLDOWN_SEC:
            continue  # 冷却中，静默
        state[kind] = now
        title, desc = labels.get(kind, ("⚠️ 未知告警", ""))
        sample = lines[-1][:220] if lines else ""
        alerts_to_send.append(
            f"{title}\n命中 {len(lines)} 次\n{desc}\n\n最近一条:\n{sample}"
        )

    if not alerts_to_send:
        print("OK: 有异常但在冷却期内，静默")
        return 0

    save_state(state)

    header = f"⚠️ Hermes Gateway 健康告警\n{datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
    msg = header + "\n\n———\n\n".join(alerts_to_send) + \
          "\n\n———\n（本告警 30 分钟内同类只推一次）"

    ok = send_telegram(token, msg)
    print(f"推送{'成功' if ok else '失败'}: {len(alerts_to_send)} 类告警")
    # 注意：无论有无告警都返回 0。退出码仅表示"脚本本身是否崩溃"，
    # 告警状态由 stdout 文本表达（否则 cron 的 script 机制会把退出码1误标为 Script Error）。
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
