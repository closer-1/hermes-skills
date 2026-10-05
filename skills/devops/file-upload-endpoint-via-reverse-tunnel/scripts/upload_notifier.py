#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
上传落盘通知器 —— 监控 /root/.hermes/uploads/，一有新文件稳定落盘就推 Telegram。

设计要点:
  * 轮询模式(默认 5s)，无第三方依赖
  * "稳定"判定: 连续 2 次轮询 size+mtime 不变 且 距上次变化 >=4s，避免传到一半就通知
  * 首次启动把已存在的文件记为"不通知"(防刷屏)；同名文件被覆盖(size/mtime 变化)会再通知
  * 跳过 uploads.log / 隐藏文件 / 目录
  * 发送失败重试 3 次，退避 2s/4s/8s，失败落入 notify_failed.log

凭证: /root/.hermes/.env 的 TELEGRAM_BOT_TOKEN；chat_id 见 CHAT_ID / TELEGRAM_CHAT_ID
"""
import html
import json
import os
import socket
import sys
import time
import urllib.parse
import urllib.request

# ── 本机 DNS 会把 api.telegram.org 污染成伪造的 IPv6(无路由→ENETUNREACH)。
#    强制 DNS 只返回 IPv4，避免 Python 先试死掉的 v6 地址。
_orig_getaddrinfo = socket.getaddrinfo


def _getaddrinfo_ipv4_first(host, port, family=0, type=0, proto=0, flags=0):
    infos = _orig_getaddrinfo(host, port, family, type, proto, flags)
    v4 = [i for i in infos if i[0] == socket.AF_INET]
    return v4 or infos


socket.getaddrinfo = _getaddrinfo_ipv4_first

HTTP_PROXY = os.environ.get("NOTIFY_HTTP_PROXY", "http://127.0.0.1:10809")


UPLOAD_DIR = os.environ.get("UPLOAD_DIR", "/root/.hermes/uploads")
STATE_FILE = os.environ.get("NOTIFY_STATE", "/root/.hermes/data/upload_notifier_state.json")
ENV_FILE = os.environ.get("HERMES_ENV", "/root/.hermes/.env")
LOG_FILE = os.environ.get("NOTIFY_LOG", "/root/.hermes/logs/upload_notifier.log")
FAIL_LOG = os.environ.get("NOTIFY_FAIL_LOG", "/root/.hermes/logs/notify_failed.log")

POLL = int(os.environ.get("NOTIFY_POLL", "5"))
STABLE_HITS = int(os.environ.get("NOTIFY_STABLE_HITS", "2"))
QUIET_SEC = float(os.environ.get("NOTIFY_QUIET_SEC", "4"))
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "7902153480")

SKIP_NAMES = {"uploads.log"}


def log(msg):
    # systemd 已把 stdout/stderr 追写到 LOG_FILE，这里只 print，避免重复行
    print("[%s] %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg), flush=True)


def read_token():
    tok = os.environ.get("TELEGRAM_BOT_TOKEN")
    if tok:
        return tok.strip()
    try:
        with open(ENV_FILE) as f:
            for ln in f:
                if ln.startswith("TELEGRAM_BOT_TOKEN="):
                    return ln.split("=", 1)[1].strip().strip('"').strip("'")
    except Exception as e:
        log("读 .env 失败: %r" % (e,))
    return None


def human(n):
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return "%.1f %s" % (n, u) if u != "B" else "%d B" % n
        n /= 1024.0


def send_tg(token, text):
    """直连优先，失败则走本机 Xray 代理(10809)。"""
    url = "https://api.telegram.org/bot%s/sendMessage" % token
    body = urllib.parse.urlencode({
        "chat_id": CHAT_ID,
        "text": text,
        "parse_mode": "HTML",
        "disable_web_page_preview": "true",
    }).encode()
    attempts = [("proxy", HTTP_PROXY), ("proxy", HTTP_PROXY), ("direct", None)]
    delays = [0, 3, 3]
    last = None
    for i, (mode, px) in enumerate(attempts):
        if delays[i]:
            time.sleep(delays[i])
        try:
            if px:
                opener = urllib.request.build_opener(
                    urllib.request.ProxyHandler({"http": px, "https": px})
                )
            else:
                opener = urllib.request.build_opener()
            req = urllib.request.Request(url, data=body)
            with opener.open(req, timeout=15) as r:
                res = json.loads(r.read().decode())
                if i:
                    log("发送成功(第%d次/%s)" % (i + 1, mode))
                return res
        except Exception as e:
            last = e
            log("发送失败(第%d次/%s): %r" % (i + 1, mode, e))
    try:
        os.makedirs(os.path.dirname(FAIL_LOG), exist_ok=True)
        with open(FAIL_LOG, "a") as f:
            f.write("[%s] %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), text.replace("\n", " | ")))
    except Exception:
        pass
    return {"ok": False, "error": repr(last)}


def snapshot():
    """返回 {fname: {"size":int,"mtime":float}}

    跳过规则（只跳"我们自己的产物"，不再误伤正常上传）：
      * 隐藏文件（服务端半成品 .xxx.part 就是隐藏名）
      * uploads.log
      * 仅当同名主文件真实存在时，才把它当作元数据边车跳过
        （否则用户上传的 x.meta.json 会被误判为边车而永不通知）
    """
    out = {}
    try:
        for name in os.listdir(UPLOAD_DIR):
            if name.startswith(".") or name == "uploads.log":
                continue
            if name.endswith(".meta.json"):
                main = os.path.join(UPLOAD_DIR, name[:-len(".meta.json")])
                if os.path.exists(main):
                    continue
            p = os.path.join(UPLOAD_DIR, name)
            if not os.path.isfile(p):
                continue
            st = os.stat(p)
            out[name] = {"size": st.st_size, "mtime": st.st_mtime}
    except Exception as e:
        log("扫描目录失败: %r" % (e,))
    return out


def load_state():
    try:
        with open(STATE_FILE) as f:
            d = json.load(f)
        if isinstance(d, dict) and "files" in d:
            return d
    except Exception:
        pass
    return {"files": {}, "bootstrapped": False}


def save_state(st):
    try:
        os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
        tmp = STATE_FILE + ".tmp"
        with open(tmp, "w") as f:
            json.dump(st, f, indent=1)
        os.replace(tmp, STATE_FILE)
    except Exception as e:
        log("写状态失败: %r" % (e,))


def main():
    token = read_token()
    if not token:
        log("致命: 找不到 TELEGRAM_BOT_TOKEN，退出")
        return 2
    os.makedirs(UPLOAD_DIR, exist_ok=True)

    st = load_state()
    known = st["files"]
    pending = {}  # fname -> [hits, size, mtime, last_change_ts]

    if not st.get("bootstrapped"):
        cur = snapshot()
        for k, v in cur.items():
            known[k] = v
        st["bootstrapped"] = True
        save_state(st)
        log("首次启动: 已登记 %d 个既有文件(不通知)" % len(cur))

    log("通知器启动 | 目录=%s | chat=%s | 轮询=%ss" % (UPLOAD_DIR, CHAT_ID, POLL))

    while True:
        try:
            cur = snapshot()
            for name, meta in cur.items():
                prev = known.get(name)
                if prev and prev.get("size") == meta["size"] and abs(prev.get("mtime", 0) - meta["mtime"]) < 0.001:
                    continue  # 已通知过且未变化
                # 候选新文件 / 被覆盖的文件 -> 等稳定
                p = pending.get(name)
                now = time.time()
                if not p or p[1] != meta["size"] or p[2] != meta["mtime"]:
                    pending[name] = [1, meta["size"], meta["mtime"], now]
                    continue
                p[0] += 1
                if p[0] >= STABLE_HITS and (now - p[3]) >= QUIET_SEC:
                    size = human(meta["size"])
                    txt = (
                        "📥 <b>文件已到 Hermes</b>\n\n"
                        "文件名: <code>%s</code>\n"
                        "大小: <b>%s</b>\n"
                        "落盘: <code>%s</code>\n\n"
                        "回一句「分析」我立刻开始（抽帧 → 逐帧解读 → 出文案）。"
                        % (html.escape(name), size, html.escape(UPLOAD_DIR + "/" + name))
                    )
                    res = send_tg(token, txt)
                    if res.get("ok"):
                        log("已通知: %s (%s)" % (name, size))
                    else:
                        log("通知失败(已记 fail log): %s" % name)
                    known[name] = meta
                    save_state(st)
                    pending.pop(name, None)
            # 清掉已消失文件的 pending
            for name in list(pending):
                if name not in cur:
                    pending.pop(name, None)
        except Exception as e:
            log("循环异常: %r" % (e,))
        time.sleep(POLL)


if __name__ == "__main__":
    sys.exit(main())
