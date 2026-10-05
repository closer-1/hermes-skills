#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
设置/修改上传入口的登录账号密码。

用法:
  ./set_upload_password.py                      # 随机生成强口令并写入
  ./set_upload_password.py --user apple --password 'MyPass123'
  ./set_upload_password.py --show               # 只看当前用户名(不显示口令)

写入 /root/.hermes/upload.env:
  UPLOAD_USER         用户名
  UPLOAD_PASS_HASH    pbkdf2_sha256$<迭代数>$<salt_b64>$<hash_b64>   ← 只存哈希，不存明文
  SESSION_SECRET      会话 Cookie 的 HMAC 签名密钥(随机)
  SESSION_TTL         会话有效期秒(默认 7 天)
文件权限强制 0600。
"""
import argparse
import base64
import hashlib
import os
import re
import secrets
import sys

ENV_FILE = os.environ.get("UPLOAD_ENV", "/root/.hermes/upload.env")
ITERATIONS = 200_000
WORDS = [
    "copper", "lantern", "harbor", "velvet", "cobalt", "meadow", "quartz", "saffron",
    "nimbus", "orchid", "pepper", "rabbit", "timber", "walnut", "willow", "zephyr",
    "anchor", "bamboo", "cedar", "dune", "ember", "falcon", "ginger", "hazel",
    "ivory", "jasmine", "kettle", "linen", "maple", "nectar", "olive", "pebble",
    "quince", "raven", "silk", "thistle", "umber", "violet", "wagon", "yarrow",
    "zinc", "almond", "basil", "clover", "damson", "elmwood", "fennel", "granite",
    "hollow", "indigo", "juniper", "kelp", "lupine", "mallow", "nutmeg", "opal",
    "petal", "quarry", "reed", "sorrel", "tundra", "urchin", "verbena", "wren",
]
DEFAULT_WORDS = 4      # 64^4 ≈ 1.7e7；再叠 3 位数字 → 约 34 bit（在离线爆破场景才有意义）


def hash_password(pw, iterations=ITERATIONS):
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), salt, iterations)
    return "pbkdf2_sha256$%d$%s$%s" % (
        iterations,
        base64.b64encode(salt).decode(),
        base64.b64encode(dk).decode(),
    )


def gen_password(words=DEFAULT_WORDS):
    """生成好念也好在手机上敲的口令: word-word-word-word-###"""
    picked = [secrets.choice(WORDS) for _ in range(words)]
    return "-".join(picked) + "-%03d" % secrets.randbelow(1000)


def entropy_bits(words=DEFAULT_WORDS):
    import math
    return int(math.log2(len(WORDS) ** words * 1000))


def load_env():
    d, order = {}, []
    if os.path.exists(ENV_FILE):
        with open(ENV_FILE) as f:
            for ln in f:
                ln = ln.rstrip("\n")
                if not ln or ln.lstrip().startswith("#") or "=" not in ln:
                    continue
                k, v = ln.split("=", 1)
                k = k.strip()
                if k not in d:
                    order.append(k)
                d[k] = v
    return d, order


def save_env(d, order):
    keys = list(order) + [k for k in d if k not in order]
    lines = ["# Hermes 上传入口配置 —— 口令只存哈希，勿把此文件外传", ""]
    for k in keys:
        if k in d:
            lines.append("%s=%s" % (k, d[k]))
    tmp = ENV_FILE + ".tmp"
    # 安全创建：一开始就用 0600 打开，避免"默认 umask 建文件 → 再 chmod"的可读窗口
    # （文件里有 SESSION_SECRET 与口令哈希，不能有任何瞬间是别人可读的）
    old_umask = os.umask(0o077)
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write("\n".join(lines) + "\n")
        os.replace(tmp, ENV_FILE)
        os.chmod(ENV_FILE, 0o600)
    finally:
        os.umask(old_umask)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--user", default=None)
    ap.add_argument("--password", default=None)
    ap.add_argument("--show", action="store_true")
    ap.add_argument("--ttl", type=int, default=7 * 86400)
    ap.add_argument("--keep-sessions", action="store_true",
                    help="改口令后**保留**已签发的登录会话（默认会全部踢掉）")
    a = ap.parse_args()

    d, order = load_env()

    if a.show:
        print("用户名: %s" % d.get("UPLOAD_USER", "(未设置)"))
        print("口令哈希: %s" % ("已设置" if d.get("UPLOAD_PASS_HASH") else "(未设置)"))
        print("会话密钥: %s" % ("已设置" if d.get("SESSION_SECRET") else "(未设置)"))
        print("会话有效期: %s 秒" % d.get("SESSION_TTL", "(默认)"))
        return 0

    d["UPLOAD_USER"] = a.user or d.get("UPLOAD_USER") or "hermes"
    pw = a.password or gen_password()
    if not re.fullmatch(r"[\x20-\x7e\u4e00-\u9fff]{8,64}", pw):
        print("口令需 8~64 位、不含换行/特殊空白", file=sys.stderr)
        return 2
    d["UPLOAD_PASS_HASH"] = hash_password(pw)
    # 改口令 → 默认轮换会话密钥：否则旧 Cookie 在 7 天有效期内依然能用，
    # 等于"改了密码却踢不掉已经进来的人"（审计指出）。
    if (not d.get("SESSION_SECRET")) or (not a.keep_sessions):
        d["SESSION_SECRET"] = secrets.token_hex(32)
    d["SESSION_TTL"] = str(a.ttl)

    save_env(d, order)
    print("已写入 %s (权限 600)" % ENV_FILE)
    print("USER: %s" % d["UPLOAD_USER"])
    print("PASS: %s   (强度约 %d bit)" % (pw, entropy_bits()))
    if a.keep_sessions:
        print("会话密钥: 保持原样（已登录的会话继续有效）")
    else:
        print("会话密钥: 已轮换 → 所有旧的已登录会话立即失效")
    return 0


if __name__ == "__main__":
    sys.exit(main())
