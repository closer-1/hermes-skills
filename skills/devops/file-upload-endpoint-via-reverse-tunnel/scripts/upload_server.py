#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Hermes 文件上传入口 v2.2 —— 账号密码 + HTTPS。

安全设计（逐条对应一次独立安全审计的结论）：
  1) 双门禁：URL 路径里的 UPLOAD_TOKEN + 账号密码会话 Cookie。路径不对一律 404。
  2) 口令只存 PBKDF2-SHA256(20万次) 加盐哈希，比对用 hmac.compare_digest；用户名与口令
     **无条件都校验**（不短路），消除用户枚举与时序差异。
  3) 会话 Cookie = 过期时间戳 + HMAC-SHA256 签名；HttpOnly + SameSite=Strict + Secure(TLS)；
     改口令时由 set_upload_password.py 轮换 SESSION_SECRET → 所有旧会话立即失效。
  4) 爆破对抗改为"不可被 DoS 的"设计：不再全局上锁（否则任何人都能把你永久锁在门外），
     而是 ① PBKDF2 的 CPU 成本 ② 失败次数越多响应延迟越长 ③ 完整审计日志。
     **正确口令永远可以登录**，不受失败计数影响。
  5) 上传走"原始 body 流式写盘"：不 import cgi、不解析 multipart → 无解析器漏洞面。
  6) 严格 HTTP 语义：拒绝 Transfer-Encoding、拒绝重复/非数字 Content-Length。
  7) 防任意写：basename → 折叠 .. → 白名单 → 拼 DEST → realpath 复核（纵深防御）。
  8) 先写隐藏 .part 再原子 rename；同名同秒冲突自动加随机后缀，不覆盖。
  9) 资源约束：超限 413、缺长度 411、磁盘余量失败即失败(fail-closed)、总量配额、
     BoundedSemaphore 限并发且不会泄漏许可、请求头有绝对截止时间(抗 slowloris)。
 10) fail-closed：证书缺失时**拒绝启动**（除非显式 UPLOAD_ALLOW_PLAINTEXT=1），绝不静默明文。
 11) 只写不读：无浏览/下载/列表接口；nosniff / X-Frame-Options / Permissions-Policy / CSP。
 12) 无 eval / exec / os.system / shell / 反序列化 / 模板渲染；输入只当字符串处理。
 13) 默认只监听 127.0.0.1（隧道回连用），避免绕过门面机直连。
 14) 审计日志记录失败登录/拒绝/异常码，但**绝不记录口令、Cookie、token**。
"""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import signal
import socket
import ssl
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

VERSION = "upload/2.2"

# ────────────────────────── 配置（全部来自环境变量） ──────────────────────────
TOKEN = os.environ.get("UPLOAD_TOKEN", "")
PORT = int(os.environ.get("UPLOAD_PORT", "8099"))
DEST = os.environ.get("UPLOAD_DIR", os.path.expanduser("~/.hermes/uploads"))
MAX = int(os.environ.get("UPLOAD_MAX_MB", "4096")) * 1024 * 1024
USER = os.environ.get("UPLOAD_USER", "hermes")
PASS_HASH = os.environ.get("UPLOAD_PASS_HASH", "")
SESSION_SECRET = os.environ.get("SESSION_SECRET", "")
SESSION_TTL = int(os.environ.get("SESSION_TTL", str(7 * 86400)))

# 监听地址：默认只听回环（反向隧道从本机回连），避免绕过门面机直连
BIND = os.environ.get("UPLOAD_BIND", "127.0.0.1")
# 证书缺失时是否允许明文降级（**默认不允许** = fail-closed）
ALLOW_PLAINTEXT = os.environ.get("UPLOAD_ALLOW_PLAINTEXT") == "1"

# TLS
TLS_PORT = int(os.environ.get("UPLOAD_TLS_PORT", "8443"))
CERT_FILE = os.environ.get("UPLOAD_CERT", "/root/.hermes/certs/server.crt")
KEY_FILE = os.environ.get("UPLOAD_KEY", "/root/.hermes/certs/server.key")
PUBLIC_HOST = os.environ.get("UPLOAD_PUBLIC_HOST", "23.27.47.58")
PUBLIC_TLS_PORT = int(os.environ.get("UPLOAD_PUBLIC_TLS_PORT", "8443"))
TLS_ON = os.path.exists(CERT_FILE) and os.path.exists(KEY_FILE)

# 资源与超时
MAX_FAILS = 5                 # 失败达到这个数进入"慢速模式"（只影响错误口令）
FAIL_DELAY_BASE = 0.4         # 失败延迟基数(秒)
FAIL_DELAY_MAX = 1.5          # 失败延迟上限(秒)
FAIL_DECAY = 1800             # 30 分钟无失败则计数清零
MAX_CONN = 8                  # 同时处理的连接数上限
HEADER_DEADLINE = 15          # 秒：连接建立 → 读完请求头 的绝对上限(抗 slowloris)
PER_REQ_IDLE = 60             # 秒：非上传阶段的 socket 空闲超时
BODY_IDLE = float(os.environ.get("UPLOAD_BODY_IDLE", "300"))   # 上传阶段空闲超时
FREE_RESERVE = 512 * 1024 * 1024          # 磁盘至少留 512MB
QUOTA = int(os.environ.get("UPLOAD_QUOTA_GB", "20")) * 1024 * 1024 * 1024   # 上传目录总量上限
COOKIE_NAME = "hs"
MAX_FORM_LEN = 4096           # 登录表单最大字节
LOG_DIR = os.environ.get("UPLOAD_LOG_DIR", "/root/.hermes/logs")
AUDIT_MAX = 5 * 1024 * 1024   # 审计日志超过 5MB 就轮转


# ────────────────────────── 启动自检（配置安全） ──────────────────────────
def _die(msg):
    print("致命: %s" % msg, file=sys.stderr, flush=True)
    sys.exit(2)


if not re.fullmatch(r"[A-Za-z0-9._-]{8,64}", TOKEN or ""):
    _die("UPLOAD_TOKEN 必须是 8~64 位 [A-Za-z0-9._-]（该值会被拼进 URL 与页面，必须受限）")
if not PASS_HASH.startswith("pbkdf2_sha256$"):
    _die("缺少合法 UPLOAD_PASS_HASH，先跑 set_upload_password.py")
if len(SESSION_SECRET) < 32:
    _die("SESSION_SECRET 太短，先跑 set_upload_password.py 生成")
if not TLS_ON and not ALLOW_PLAINTEXT:
    _die("未找到证书(%s / %s)，已按 fail-closed 拒绝启动。"
         "确需明文请显式设 UPLOAD_ALLOW_PLAINTEXT=1" % (CERT_FILE, KEY_FILE))

os.makedirs(DEST, exist_ok=True)
try:
    os.chmod(DEST, 0o700)
except Exception:
    pass
os.makedirs(LOG_DIR, exist_ok=True)

LOGF = os.path.join(DEST, "uploads.log")
AUDIT_LOG = os.path.join(LOG_DIR, "upload_audit.log")
BASE = "/%s" % TOKEN
LOGIN_PATH = BASE + "/login"
UPLOAD_PATH = BASE + "/upload"
LOGOUT_PATH = BASE + "/logout"
# 日志里只用 token 的指纹，绝不写 token 本身
TOKEN_TAG = hashlib.sha256(TOKEN.encode()).hexdigest()[:8]

SEC_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "geolocation=(), microphone=(), camera=(), interest-cohort=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cache-Control": "no-store, no-cache, must-revalidate, private",
}
CSP_LOGIN = ("default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; "
             "base-uri 'none'; frame-ancestors 'none'")
CSP_APP = ("default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
           "connect-src 'self'; img-src 'self' data:; form-action 'none'; "
           "base-uri 'none'; frame-ancestors 'none'")
CSP_BARE = "default-src 'none'; base-uri 'none'; frame-ancestors 'none'"


# ────────────────────────── 审计日志 ──────────────────────────
_audit_lock = threading.Lock()


def audit(event, **kv):
    """审计落盘：只记事件与元数据，绝不记口令/Cookie/token。"""
    try:
        kv["ts"] = time.strftime("%Y-%m-%d %H:%M:%S")
        kv["ev"] = event
        line = json.dumps(kv, ensure_ascii=False, sort_keys=True)
        with _audit_lock:
            try:
                if os.path.exists(AUDIT_LOG) and os.path.getsize(AUDIT_LOG) > AUDIT_MAX:
                    os.replace(AUDIT_LOG, AUDIT_LOG + ".1")
            except Exception:
                pass
            with open(AUDIT_LOG, "a") as f:
                f.write(line + "\n")
    except Exception:
        pass


def human(n):
    for u in ("B", "KB", "MB", "GB"):
        if n < 1024 or u == "GB":
            return "%.1f %s" % (n, u) if u != "B" else "%d B" % n
        n /= 1024.0


NAME_BAD = re.compile(r"[^0-9A-Za-z_.\u4e00-\u9fff\u3000-\u303f\uFF00-\uFFEF-]+")


def safe_name(raw):
    """只信 basename，去首尾点，折叠 .. 串，白名单过滤。
    绝不会产生 . / .. / 带路径分隔符 / 含 .. 片段的名字。"""
    name = urllib.parse.unquote(raw or "")
    name = name.replace("\\", "/").split("/")[-1]
    name = name.replace("\x00", "").strip().strip(".")
    name = re.sub(r"\.{2,}", "_", name)
    name = NAME_BAD.sub("_", name)
    name = name.strip().strip(".")
    if not name or name in (".", ".."):
        name = "upload.bin"
    return name[:120]


def hash_password(pw, iterations, salt):
    return hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), salt, iterations)


def verify_password(pw):
    """严格解析 pbkdf2_sha256$iter$salt$hash，任何异常都返回 False。"""
    try:
        algo, iters, salt_b64, hash_b64 = PASS_HASH.split("$")
        if algo != "pbkdf2_sha256":
            return False
        salt = base64.b64decode(salt_b64)
        want = base64.b64decode(hash_b64)
        got = hash_password(pw, int(iters), salt)
        return hmac.compare_digest(got, want)
    except Exception:
        return False


def sign(data):
    return hmac.new(SESSION_SECRET.encode("utf-8"), data.encode("utf-8"), hashlib.sha256).hexdigest()


def make_cookie():
    exp = str(int(time.time()) + SESSION_TTL)
    return "%s.%s" % (exp, sign(exp))


def cookie_ok(val):
    """验签。任何非 ASCII / 格式异常一律当作未登录（compare_digest 遇非 ASCII 会抛错）。"""
    try:
        if not val or val.count(".") != 1:
            return False
        exp, sig = val.split(".", 1)
        if not exp.isdigit():
            return False
        if int(exp) < time.time():
            return False
        return hmac.compare_digest(sig.encode("utf-8", "ignore"), sign(exp).encode("ascii"))
    except Exception:
        return False


def free_bytes():
    """磁盘余量。出错时返回 0（fail-closed：宁可拒收，不要写满盘）。"""
    try:
        st = os.statvfs(DEST)
        return st.f_bavail * st.f_frsize
    except Exception:
        return 0


def dir_bytes():
    total = 0
    try:
        for n in os.listdir(DEST):
            p = os.path.join(DEST, n)
            try:
                if os.path.isfile(p):
                    total += os.path.getsize(p)
            except OSError:
                pass
    except Exception:
        return QUOTA + 1          # 列不出来就当作已满（fail-closed）
    return total


class LoginGuard(object):
    """失败计数（原子）。**不用全局锁定**——那会让任何人把你永久锁在门外。
    只用于：① 统计 ② 递增失败延迟 ③ 审计告警。正确口令永远放行。"""

    def __init__(self):
        self.lock = threading.Lock()
        self.fails = 0
        self.last = 0.0

    def _decay_locked(self):
        if self.fails and (time.time() - self.last) > FAIL_DECAY:
            self.fails = 0

    def fail(self):
        with self.lock:
            self._decay_locked()
            self.fails += 1
            self.last = time.time()
            return self.fails

    def penalized(self):
        with self.lock:
            self._decay_locked()
            return self.fails >= MAX_FAILS

    def success(self):
        with self.lock:
            self.fails = 0
            self.last = 0.0


GUARD = LoginGuard()


# ────────────────────────── 页面 ──────────────────────────
LOGIN_PAGE = """<!doctype html><html lang="zh"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>登录 · Hermes 上传</title><style>
body{font-family:-apple-system,"PingFang SC",sans-serif;margin:0;padding:20px;background:#f5f6f8;color:#111}
.card{max-width:420px;margin:48px auto;background:#fff;border-radius:14px;padding:24px;box-shadow:0 2px 14px rgba(0,0,0,.07)}
h1{font-size:19px;margin:0 0 6px}
p.sub{font-size:13px;color:#6b7280;margin:0 0 18px}
label{display:block;font-size:13px;color:#374151;margin:14px 0 6px}
input{width:100%;padding:13px;border:1.5px solid #d7dbe3;border-radius:10px;font-size:16px;box-sizing:border-box;-webkit-appearance:none}
input:focus{outline:none;border-color:#2563eb}
button{width:100%;margin-top:20px;padding:15px;border:0;border-radius:11px;background:#2563eb;color:#fff;font-size:16px;font-weight:600}
.err{background:#fef2f2;border:1px solid #fecaca;color:#b91c1c;border-radius:10px;padding:11px 12px;font-size:13.5px;margin-bottom:4px}
.tip{font-size:12px;color:#9aa1ac;margin-top:16px;line-height:1.6;border-top:1px solid #eef1f5;padding-top:12px}
</style></head><body><div class="card">
<h1>🔒 Hermes 上传入口</h1>
<p class="sub">请先登录，登录后可上传文件。</p>
__ERROR__
<form method="post" action="__LOGIN__" autocomplete="off">
  <label>账号</label>
  <input type="text" name="u" required autocapitalize="off" autocorrect="off" spellcheck="false">
  <label>密码</label>
  <input type="password" name="p" required>
  <button type="submit">登录</button>
</form>
<p class="tip">全站 <b>HTTPS 加密传输</b>，口令不明文上路。连续输错会让响应变慢（防爆破），
但<b>正确密码任何时候都能登录</b>，不会把你锁在门外。<br>
若浏览器提示证书不受信任，安装提供的 CA 证书即可消除警告。</p>
</div></body></html>"""

PAGE = """<!doctype html><html lang="zh"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>文件上传</title><style>
body{font-family:-apple-system,"PingFang SC",sans-serif;margin:0;padding:20px;background:#f5f6f8;color:#111}
.card{max-width:560px;margin:32px auto;background:#fff;border-radius:14px;padding:22px;box-shadow:0 2px 14px rgba(0,0,0,.07)}
h1{font-size:19px;margin:0 0 8px}p{font-size:14px;color:#555;line-height:1.65;margin:8px 0}
input[type=file]{display:none}
.drop{border:2.5px dashed #c3ccd9;border-radius:14px;background:#fafbfc;padding:26px 16px;text-align:center;cursor:pointer;transition:.15s;-webkit-tap-highlight-color:transparent}
.drop.over{border-color:#2563eb;background:#eef4ff;transform:scale(1.01)}
.drop .ico{font-size:30px;line-height:1}
.drop .t1{font-size:15.5px;font-weight:600;margin-top:8px;color:#111}
.drop .t2{font-size:13px;color:#8a8f98;margin-top:5px}
.list{margin-top:6px}
.row{border:1px solid #e6e9ef;border-radius:11px;padding:11px 12px;margin-top:10px;background:#fff}
.row .nm{font-size:13.5px;font-weight:600;word-break:break-all;color:#111}
.row .bar{height:7px;background:#eef1f5;border-radius:99px;overflow:hidden;margin:9px 0 7px}
.row .bar i{display:block;height:100%;width:0;background:#2563eb;border-radius:99px;transition:width .2s}
.row .st{font-size:12px;color:#6b7280}
.row.ok{border-color:#a7f3d0;background:#f6fdfa}
.row.ok .bar i{background:#10b981}
.row.bad{border-color:#fecaca;background:#fff7f7}
.row.bad .bar i{background:#ef4444}
.tip{font-size:12.5px;color:#8a8f98;margin-top:16px;line-height:1.6;border-top:1px solid #eef1f5;padding-top:12px}
.out{float:right;font-size:12.5px;color:#2563eb;text-decoration:none}
</style></head><body><div class="card">
<h1>📤 传到 Hermes <a class="out" href="__LOGOUT__">退出登录</a></h1>
<p>把文件<b>拖进来</b>，或点下面的框选择（手机只能点选）。<b>支持多选</b>，单个最大 <b>__MAX__ MB</b>。</p>
<div class="drop" id="drop">
  <div class="ico">⬆️</div>
  <div class="t1">拖文件到这里</div>
  <div class="t2">或点击此处选择文件</div>
  <input type="file" id="picker" multiple>
</div>
<div class="list" id="list"></div>
<noscript><p class="tip">此页面需要 JavaScript 才能上传。</p></noscript>
<p class="tip">传完<b>不用跟我说</b>，我这边会自动收到通知（Telegram 会弹消息）。<br>
本入口只写入、不提供任何浏览/下载功能；传输已由 <b>HTTPS 加密</b>，仍别传证件/密码/财务。</p>
</div>
<script>
var UP="__UPLOAD__", drop=document.getElementById("drop"), picker=document.getElementById("picker"),
    list=document.getElementById("list"), pending=[], busy=false, done=0, total=0;
function human(n){var u=["B","KB","MB","GB"],i=0;while(n>=1024&&i<3){n/=1024;i++;}return (i?n.toFixed(1):n)+" "+u[i];}
function prevent(e){e.preventDefault();e.stopPropagation();}
["dragenter","dragover"].forEach(function(t){drop.addEventListener(t,function(e){prevent(e);drop.classList.add("over");});});
["dragleave","drop"].forEach(function(t){drop.addEventListener(t,function(e){prevent(e);drop.classList.remove("over");});});
window.addEventListener("dragover",prevent); window.addEventListener("drop",prevent);
drop.addEventListener("click",function(){picker.click();});
picker.addEventListener("change",function(){add(picker.files);picker.value="";});
drop.addEventListener("drop",function(e){add(e.dataTransfer.files);});
function add(files){
  if(!files||!files.length) return;
  for(var i=0;i<files.length;i++){
    var f=files[i], row=document.createElement("div");
    row.className="row";
    row.innerHTML='<div class="nm"></div><div class="bar"><i></i></div><div class="st">排队中…</div>';
    row.querySelector(".nm").textContent=f.name;
    list.appendChild(row);
    pending.push({f:f,row:row});
    total++;
  }
  pump();
}
function pump(){
  if(busy) return;
  var job=pending.shift();
  if(!job){
    if(total&&done===total) document.querySelector(".tip").innerHTML="✅ <b>全部传完（"+done+" 个）</b>，我这边会自动收到通知，不用再跟我说。<br>本入口只写入、不提供任何浏览/下载功能。";
    return;
  }
  busy=true;
  var st=job.row.querySelector(".st"), bar=job.row.querySelector(".bar i"), t0=Date.now();
  var xhr=new XMLHttpRequest();
  xhr.open("POST",UP,true);
  xhr.setRequestHeader("X-File-Name",encodeURIComponent(job.f.name));
  xhr.upload.onprogress=function(e){
    if(!e.lengthComputable) return;
    var p=e.loaded/e.total*100, s=e.loaded/(((Date.now()-t0)/1000)||1);
    bar.style.width=p.toFixed(1)+"%";
    st.textContent=p.toFixed(0)+"% · "+human(e.loaded)+" / "+human(e.total)+" · "+human(s)+"/s";
  };
  xhr.onload=function(){
    if(xhr.status===200){
      bar.style.width="100%"; job.row.classList.add("ok");
      st.textContent="✅ 上传完成 · "+human(job.f.size);
      done++;
    }else if(xhr.status===401){
      job.row.classList.add("bad"); st.textContent="❌ 登录已失效，请刷新页面重新登录";
    }else{
      job.row.classList.add("bad");
      st.textContent="❌ 失败 "+xhr.status+" "+(xhr.responseText||"").slice(0,90);
    }
    busy=false; pump();
  };
  xhr.onerror=function(){ job.row.classList.add("bad"); st.textContent="❌ 网络中断（链路慢/断），可重新拖进来再传一次"; busy=false; pump(); };
  xhr.send(job.f);
}
</script>
</body></html>"""


# ────────────────────────── HTTP 层 ──────────────────────────
class Rejected(Exception):
    def __init__(self, code, msg):
        Exception.__init__(self, msg)
        self.code = code
        self.msg = msg


class HeaderGuard(object):
    """给"读请求头"阶段加**绝对截止时间**，根治 slowloris：
    timeout 只限制单次 recv 空闲，攻击者每 N 秒发一个字节就能永久占住连接槽。
    这里改成：连接建立后 HEADER_DEADLINE 秒内必须读完头，到点直接掐掉连接。"""

    HEADER_DEADLINE = HEADER_DEADLINE
    PER_REQ_IDLE = PER_REQ_IDLE

    def setup(self):
        BaseHTTPRequestHandler.setup(self)
        self._hdr_timer = None
        self._slain = False

    def _slay(self):
        self._slain = True
        try:
            self.connection.shutdown(socket.SHUT_RDWR)
        except Exception:
            pass
        try:
            self.connection.close()
        except Exception:
            pass

    def handle_one_request(self):
        try:
            self.connection.settimeout(self.HEADER_DEADLINE)
        except Exception:
            pass
        t = threading.Timer(self.HEADER_DEADLINE, self._slay)
        t.daemon = True
        t.start()
        self._hdr_timer = t
        try:
            BaseHTTPRequestHandler.handle_one_request(self)
        finally:
            try:
                t.cancel()
            except Exception:
                pass
            self._hdr_timer = None

    def headers_done(self):
        """请求头已读完 → 撤掉绝对截止，切成宽一些的空闲超时。"""
        if self._hdr_timer is not None:
            try:
                self._hdr_timer.cancel()
            except Exception:
                pass
            self._hdr_timer = None
        try:
            self.connection.settimeout(self.PER_REQ_IDLE)
        except Exception:
            pass


# 业务 handler 见下方 AppBase（明文/HTTPS 共用）


class H_REDIRECT(HeaderGuard, BaseHTTPRequestHandler):
    """明文端口只做两件事：308 跳到 HTTPS；提供公开的 CA 证书下载。
    绝不解析表单、绝不看口令。"""

    server_version = "upload-redirect/1.1"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = 10
    HEADER_DEADLINE = 8
    PER_REQ_IDLE = 10

    # —— 基础设施 ——
    def log_message(self, fmt, *args):
        pass

    def _send_raw(self, code, extra, body=b"", ctype="text/plain; charset=utf-8"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Connection", "close")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in extra:
            self.send_header(k, v)
        self.end_headers()
        if body:
            try:
                self.wfile.write(body)
            except Exception:
                pass

    def _ca(self):
        """CA 证书是公开信息（只有公钥），明文提供没有机密性问题。
        用户装上它才能在手机上获得无警告的绿色锁。"""
        try:
            with open("/root/.hermes/certs/ca.crt", "rb") as f:
                body = f.read()
        except Exception:
            return self._go()
        try:
            self._send_raw(200, [("Content-Disposition", 'attachment; filename="hermes-upload-ca.crt"')],
                           body, "application/x-x509-ca-cert")
        except Exception:
            pass

    def do_GET(self):
        if urllib.parse.urlsplit(self.path).path == "/ca.crt":
            return self._ca()
        return self._go()

    def do_HEAD(self):
        if urllib.parse.urlsplit(self.path).path == "/ca.crt":
            return self._ca()
        return self._go()

    def _go(self):
        path = self.path if self.path.startswith("/") else "/"
        loc = "https://%s:%d%s" % (PUBLIC_HOST, PUBLIC_TLS_PORT, path)
        try:
            self.headers_done()
            self._send_raw(308, [("Location", loc)])
        except Exception:
            pass

    do_POST = _go
    do_PUT = _go
    do_DELETE = _go
    do_OPTIONS = _go
    do_PATCH = _go


class AppBase(HeaderGuard, BaseHTTPRequestHandler):
    """业务 handler 公共部分（明文 / HTTPS 共用，靠 TLS 属性区分）。"""

    server_version = VERSION
    sys_version = ""                  # 不在 Server 头里暴露 Python 版本
    protocol_version = "HTTP/1.1"
    timeout = PER_REQ_IDLE
    TLS = False

    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body, ctype="text/html; charset=utf-8", extra=None, csp=None):
        b = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Connection", "close")
        for k, v in SEC_HEADERS.items():
            self.send_header(k, v)
        self.send_header("Content-Security-Policy", csp or CSP_BARE)
        for k, v in (extra or []):
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(b)
        except Exception:
            pass

    def _json(self, code, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False), "application/json; charset=utf-8")

    def _404(self):
        self._send(404, "<h1>404 Not Found</h1>")

    def _session(self):
        raw = self.headers.get("Cookie") or ""
        for part in raw.split(";"):
            if "=" in part:
                k, v = part.strip().split("=", 1)
                if k == COOKIE_NAME:
                    return cookie_ok(v)
        return False

    def _set_cookie(self, val, max_age):
        return ("Set-Cookie", "%s=%s; Path=%s/; Max-Age=%d; HttpOnly; SameSite=Strict%s"
                % (COOKIE_NAME, val, BASE, max_age, "; Secure" if self.TLS else ""))

    def _redirect(self, loc, extra=None):
        self.send_response(303)
        self.send_header("Location", loc)
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "close")
        for k, v in SEC_HEADERS.items():
            self.send_header(k, v)
        self.send_header("Content-Security-Policy", CSP_BARE)
        for k, v in (extra or []):
            self.send_header(k, v)
        self.end_headers()

    def _read_body(self, limit):
        """按 Content-Length 精确读，超限即拒（绝不无界读）。"""
        n = self._content_length()
        if n == 0:
            raise Rejected(411, "缺少 Content-Length")
        if n > limit:
            raise Rejected(413, "请求体过大")
        buf = b""
        while len(buf) < n:
            chunk = self.rfile.read(min(65536, n - len(buf)))
            if not chunk:
                break
            buf += chunk
        if len(buf) != n:
            raise Rejected(400, "请求体不完整")
        return buf

    def _content_length(self):
        """严格校验 Content-Length：拒绝重复头、拒绝非纯数字。
        重复头/歧义长度是请求走私的经典入口（将来门面机加 nginx 就危险了）。"""
        if self.headers.get_all("Transfer-Encoding"):
            raise Rejected(400, "不支持 Transfer-Encoding")
        vals = self.headers.get_all("Content-Length") or []
        if len(vals) > 1:
            raise Rejected(400, "重复的 Content-Length")
        if not vals:
            return 0
        v = vals[0].strip()
        if not v.isdigit():          # isdigit 排除负数、下划线数字、空串
            raise Rejected(400, "Content-Length 非法")
        n = int(v)
        if n < 0:
            raise Rejected(400, "Content-Length 非法")
        return n

    # —— 路由 ——
    def do_GET(self):
        self.headers_done()
        path = urllib.parse.urlsplit(self.path).path
        if path == LOGOUT_PATH:
            audit("logout")
            return self._redirect(BASE + "/", [self._set_cookie("x", 0)])
        if path not in (BASE, BASE + "/"):
            audit("404", p=path[:120], m="GET")
            return self._404()
        if not self._session():
            err = ""
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            code = (q.get("e") or [""])[0]
            if code == "1":
                err = '<div class="err">账号或密码错误</div>'
            elif code == "2":
                err = '<div class="err">失败次数过多，已进入慢速模式（正确密码仍可正常登录）</div>'
            elif code == "3":
                err = '<div class="err">会话已过期，请重新登录</div>'
            return self._send(200, LOGIN_PAGE.replace("__ERROR__", err).replace("__LOGIN__", LOGIN_PATH),
                              csp=CSP_LOGIN)
        body = (PAGE.replace("__MAX__", str(MAX // 1048576))
                    .replace("__UPLOAD__", UPLOAD_PATH)
                    .replace("__LOGOUT__", LOGOUT_PATH))
        return self._send(200, body, csp=CSP_APP)

    def do_POST(self):
        self.headers_done()
        path = urllib.parse.urlsplit(self.path).path
        if path == LOGIN_PATH:
            return self._login()
        if path == LOGOUT_PATH:
            audit("logout")
            return self._redirect(BASE + "/", [self._set_cookie("x", 0)])
        if path == UPLOAD_PATH:
            return self._upload()
        audit("404", p=path[:120], m="POST")
        return self._404()

    # —— 登录 ——
    def _login(self):
        try:
            raw = self._read_body(MAX_FORM_LEN)
        except Rejected as r:
            audit("login_badreq", code=r.code)
            return self._send(r.code, r.msg, "text/plain; charset=utf-8")
        try:
            form = urllib.parse.parse_qs(raw.decode("utf-8", "replace"), keep_blank_values=True)
        except Exception:
            form = {}
        u = (form.get("u") or [""])[0][:128]
        p = (form.get("p") or [""])[0][:256]

        # 无条件同时校验用户名与口令（不短路）→ 无用户枚举、无时序差异
        user_ok = hmac.compare_digest(u.encode("utf-8"), USER.encode("utf-8"))
        pass_ok = verify_password(p)
        if user_ok and pass_ok:
            GUARD.success()
            audit("login_ok")
            return self._redirect(BASE + "/", [self._set_cookie(make_cookie(), SESSION_TTL)])

        n = GUARD.fail()
        pen = GUARD.penalized()
        audit("login_fail", n=n, penalized=pen)
        # 递增延迟拖慢爆破；**正确口令不受影响**（上面的分支已放行），
        # 所以不存在"被陌生人用错误密码锁死"的问题。
        time.sleep(min(FAIL_DELAY_BASE * (1 + n * 0.6), FAIL_DELAY_MAX))
        return self._redirect(BASE + "/?e=%d" % (2 if pen else 1))

    # —— 上传（原始 body 流式写盘） ——
    def _upload(self):
        # 先鉴别长度语义（拒绝走私歧义），再鉴权，最后才读 body
        try:
            n = self._content_length()
        except Rejected as r:
            audit("upload_badreq", code=r.code)
            return self._json(r.code, {"ok": False, "error": r.msg})
        if not self._session():
            audit("upload_unauth", n=n)
            return self._json(401, {"ok": False, "error": "未登录或会话已过期"})
        if n <= 0:
            return self._json(411, {"ok": False, "error": "缺少 Content-Length"})
        if n > MAX:
            audit("upload_toobig", n=n)
            return self._json(413, {"ok": False, "error": "超过单文件上限 %d MB" % (MAX // 1048576)})
        if free_bytes() - n < FREE_RESERVE or dir_bytes() + n > QUOTA:
            audit("upload_nospace", n=n, free=free_bytes(), used=dir_bytes())
            return self._json(507, {"ok": False, "error": "服务器存储余量不足"})

        raw_name = self.headers.get("X-File-Name") or ""
        if not raw_name:
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            raw_name = (q.get("name") or [""])[0]
        fname = safe_name(raw_name)

        stamp = time.strftime("%Y%m%d-%H%M%S")
        final = os.path.join(DEST, "%s__%s" % (stamp, fname))
        # 同秒同名不覆盖：撞名就加随机后缀
        if os.path.exists(final) or os.path.exists(final + ".meta.json"):
            stem, dot, ext = fname.rpartition(".")
            fname = "%s-%s%s" % (stem or fname, secrets.token_hex(2), ("." + ext) if dot else "")
            final = os.path.join(DEST, "%s__%s" % (stamp, fname))
        # 纵深防御：解析后的父目录必须就是 DEST
        if os.path.realpath(os.path.dirname(os.path.abspath(final))) != os.path.realpath(DEST):
            audit("upload_blocked", name=fname)
            return self._json(400, {"ok": False, "error": "文件名不合法"})
        tmp = os.path.join(DEST, ".%s.%s.part" % (stamp, secrets.token_hex(4)))

        # 上传阶段放宽为空闲超时（大文件慢但持续有数据不会被打断）
        try:
            self.connection.settimeout(BODY_IDLE)
        except Exception:
            pass

        got = 0
        dig = hashlib.sha256()
        try:
            with open(tmp, "wb") as out:
                while got < n:
                    chunk = self.rfile.read(min(262144, n - got))
                    if not chunk:
                        break
                    got += len(chunk)
                    dig.update(chunk)
                    out.write(chunk)
            if got != n:
                raise Rejected(400, "接收不完整（%d/%d）" % (got, n))
            os.replace(tmp, final)
            try:
                os.chmod(final, 0o600)
            except Exception:
                pass
        except Rejected as r:
            try:
                os.path.exists(tmp) and os.remove(tmp)
            except Exception:
                pass
            audit("upload_incomplete", got=got, want=n)
            return self._json(r.code, {"ok": False, "error": r.msg})
        except Exception as e:
            try:
                os.path.exists(tmp) and os.remove(tmp)
            except Exception:
                pass
            audit("upload_error", err=type(e).__name__)     # 细节进日志，不回给客户端
            return self._json(500, {"ok": False, "error": "服务器内部错误"})

        meta = {"file": os.path.basename(final), "orig": fname, "bytes": got,
                "when": time.strftime("%Y-%m-%d %H:%M:%S"), "sha256": dig.hexdigest(),
                "ua": self.headers.get("User-Agent", "")[:200]}
        try:
            with open(final + ".meta.json", "w") as f:
                json.dump(meta, f, ensure_ascii=False)
            with open(LOGF, "a") as f:
                f.write(json.dumps(meta, ensure_ascii=False) + "\n")
        except Exception:
            pass
        audit("upload_ok", file=os.path.basename(final), bytes=got)
        return self._json(200, {"ok": True, "file": os.path.basename(final), "bytes": got,
                                "size": human(got)})


class H(AppBase):
    """明文业务 handler —— 只在显式 UPLOAD_ALLOW_PLAINTEXT=1 的降级模式下使用。"""


class H_TLS(AppBase):
    """HTTPS 业务 handler：会话 Cookie 带 Secure。"""
    TLS = True


class Server(ThreadingHTTPServer):
    """限制并发连接数防线程/FD 耗尽。
    ⚠️ 用 BoundedSemaphore：普通 Semaphore 没有上界，一旦某条路径过释放许可，
    上限就会被"越拒越高"，并发限制形同虚设（曾被审计实测复现）。"""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, addr, handler):
        self._sem = threading.BoundedSemaphore(MAX_CONN)
        ThreadingHTTPServer.__init__(self, addr, handler)

    def process_request(self, request, client_address):
        if not self._sem.acquire(blocking=False):
            # 拒绝路径**绝不能**调用会 release 的 shutdown_request（否则许可泄漏）
            try:
                request.settimeout(5)
                request.sendall(b"HTTP/1.1 503 Service Unavailable\r\n"
                                b"Content-Length: 0\r\nConnection: close\r\n\r\n")
            except Exception:
                pass
            try:
                request.close()
            except Exception:
                pass
            audit("conn_rejected", why="busy")
            return
        try:
            request.settimeout(self.RequestHandlerClass.HEADER_DEADLINE)
        except Exception:
            pass
        try:
            ThreadingHTTPServer.process_request(self, request, client_address)
        except Exception:
            self._release()
            raise

    def _release(self):
        try:
            self._sem.release()
        except Exception:
            pass

    def shutdown_request(self, request):
        try:
            ThreadingHTTPServer.shutdown_request(self, request)
        finally:
            self._release()


def main():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    print("token指纹=%s 落盘=%s 上限=%dMB 配额=%dGB 并发=%d 绑定=%s"
          % (TOKEN_TAG, DEST, MAX // 1048576, QUOTA // (1024 ** 3), MAX_CONN, BIND), flush=True)

    if TLS_ON and TLS_PORT != PORT:
        # 明文侧：只做 308 跳转（+ CA 下载）
        redir = Server((BIND, PORT), H_REDIRECT)
        threading.Thread(target=redir.serve_forever, kwargs={"poll_interval": 0.5},
                         daemon=True).start()
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(CERT_FILE, KEY_FILE)
        try:
            ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        except Exception:
            pass
        ctx.options |= getattr(ssl, "OP_NO_COMPRESSION", 0)
        ctx.options |= getattr(ssl, "OP_NO_RENEGOTIATION", 0)
        srv = Server((BIND, TLS_PORT), H_TLS)
        srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
        print("已启动(HTTPS+登录): https://%s:%d/<token>/  (监听 %s:%d)"
              % (PUBLIC_HOST, TLS_PORT, BIND, TLS_PORT), flush=True)
        print("明文 %s:%d 仅 308 跳转 + /ca.crt（不接受任何口令）" % (BIND, PORT), flush=True)
        audit("start", mode="tls", port=TLS_PORT)
        srv.serve_forever()
        return

    print("⚠️ 明文模式（UPLOAD_ALLOW_PLAINTEXT=1 显式开启）", flush=True)
    audit("start", mode="plaintext", port=PORT)
    Server((BIND, PORT), H).serve_forever()


if __name__ == "__main__":
    main()
