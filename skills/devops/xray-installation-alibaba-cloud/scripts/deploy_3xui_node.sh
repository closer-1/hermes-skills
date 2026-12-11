#!/bin/bash
# =============================================================
#  3x-ui v2.5.5 + VLESS+Reality + SOCKS5 一键部署（2026-09-27 重构版）
#
#  用法: ./deploy_3xui_node.sh <IP> <ROOT密码> [备注前缀]
#
#  流程:
#    0. 连通性 + OS/glibc 预检      （v2.5.5 需 glibc >= 2.28）
#    1. IP 归属地实测              （绝不猜、不看系统时区）
#    2. swap(1G) + BBR
#    2.5 禁用 IPv6                 （sysctl 立即 + GRUB 持久）
#    3. 装 3x-ui v2.5.5            （已有则跳过）
#    4. 读面板凭据 + base path 规范化
#    4.5 等面板就绪                （刚装完会重启，立刻打 API 会 503）
#    5. 建/复用 VLESS+Reality:443 + SOCKS5:19080   ← 远程执行，幂等
#    6. 服务端端口自检
#    7. 端到端实测（本机穿节点，出口IP必须==服务器IP 且 IG=200）
#    8. SOCKS5 实测（带认证通、无认证必须被拒）
#    9. 产出 ~/.hermes/data/sheetrow_<IP>.json（供写表脚本使用）
# =============================================================
set -uo pipefail

IP="${1:?用法: $0 <IP> <ROOT密码> [备注前缀]}"
RPW="${2:?缺少 root 密码}"
PREFIX="${3:-node}"
PANEL_PORT=49613
REALITY_PORT=443
SOCKS_PORT=19080
SOCKS_USER="ipxr"
DEST="www.apple.com:443"          # ⚠️ 别换 microsoft 系：REALITY 会 100% 认证失败
SNI="www.apple.com"
XRAY=/root/.hermes/bin/xray2536/xray   # 25.3.6 测试客户端（持久目录，别放 /tmp —— 重启会丢）
OUTDIR=/root/.hermes/data
mkdir -p "$OUTDIR"

# 目标机若从本机不可达（如 IP 被中国方向封锁），可经 socat 中转发：
#   socat TCP-LISTEN:22222,fork,reuseaddr SOCKS4A:127.0.0.1:<IP>:22,socksport=<跳板socks端口> &
#   SSH_VIA_HOST=127.0.0.1 SSH_VIA_PORT=22222 SKIP_LOCAL_TEST=1 ./deploy_3xui_node.sh <IP> <密码> <备注>
THOST="${SSH_VIA_HOST:-$IP}"
TPORT="${SSH_VIA_PORT:-22}"

SSH="sshpass -p $RPW ssh -p $TPORT -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=25 -o LogLevel=ERROR root@$THOST"
SCP="sshpass -p $RPW scp -P $TPORT -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR"
LOG="$OUTDIR/deploy_${IP}.log"
exec > >(tee -a "$LOG") 2>&1

say() { echo -e "\n\033[1;36m===== $* =====\033[0m"; }
die() { echo -e "\033[1;31m❌ $*\033[0m"; exit 1; }

say "0. 连通性 & 前置信息"
$SSH 'echo OK' >/dev/null 2>&1 || die "SSH 连不上 $IP（密码错？端口不通？）"
GLIBC=$($SSH "ldd --version | head -1 | grep -oE '[0-9]+\.[0-9]+$'")
$SSH 'grep -E "^(ID|VERSION_ID)=" /etc/os-release; uname -m; nproc; free -m | awk "/^Mem:/{print \$2\" MB RAM\"}"; df -h / | awk "NR==2{print \$4\" 可用\"}"'
echo "glibc: $GLIBC"
if [ "$(printf '%s\n2.28\n' "$GLIBC" | sort -V | head -1)" != "2.28" ]; then
  die "glibc $GLIBC < 2.28 —— 3x-ui v2.5.5 装不了（需 Ubuntu 20.04+/Debian 11+）"
fi

say "1. IP 归属地实测（表格「服务器国别」用这个）"
GEO=$(curl -s --max-time 20 "http://ip-api.com/json/${IP}?fields=status,country,countryCode,city,isp,org,as,timezone")
echo "$GEO"
COUNTRY=$(echo "$GEO" | python3 -c "import sys,json;print(json.load(sys.stdin).get('country','?'))" 2>/dev/null)
CITY=$(echo "$GEO" | python3 -c "import sys,json;print(json.load(sys.stdin).get('city',''))" 2>/dev/null)
COUNTRY_CN=$(printf '%s · %s' "$COUNTRY" "$CITY" | sed -e 's/United States/美国/' -e 's/United Kingdom/英国/' \
  -e 's/Japan/日本/' -e 's/Germany/德国/' -e 's/Netherlands/荷兰/' -e 's/Singapore/新加坡/' \
  -e 's/Hong Kong/香港/' -e 's/Canada/加拿大/' -e 's/Australia/澳大利亚/' -e 's/France/法国/' -e 's/Korea/韩国/' \
  -e 's/Los Angeles/洛杉矶/' -e 's/London/伦敦/' -e 's/New York/纽约/' -e 's/San Jose/圣何塞/' \
  -e 's/Seattle/西雅图/' -e 's/Dallas/达拉斯/' -e 's/Chicago/芝加哥/' -e 's/Miami/迈阿密/' \
  -e 's/Ashburn/阿什本/' -e 's/Frankfurt/法兰克福/' -e 's/Amsterdam/阿姆斯特丹/' -e 's/Paris/巴黎/' \
  -e 's/Tokyo/东京/' -e 's/Osaka/大阪/' -e 's/Seoul/首尔/' -e 's/Singapore City/新加坡/' \
  -e 's/Sydney/悉尼/' -e 's/Toronto/多伦多/' -e 's/Dubai/迪拜/' -e 's/Mumbai/孟买/' \
  -e 's/ · $//')

if $SSH 'systemctl is-active x-ui' 2>/dev/null | grep -q '^active'; then
  echo "ℹ️ 该机器上已有 x-ui 在跑，跳过安装"
  SKIP_INSTALL=1
else
  SKIP_INSTALL=0
fi

say "2. swap + BBR"
$SSH 'set -e
if ! swapon --show | grep -q swapfile; then
  fallocate -l 1G /swapfile 2>/dev/null || dd if=/dev/zero of=/swapfile bs=1M count=1024 status=none
  chmod 600 /swapfile; mkswap /swapfile >/dev/null; swapon /swapfile
  grep -q "^/swapfile" /etc/fstab || echo "/swapfile none swap sw 0 0" >> /etc/fstab
fi
modprobe tcp_bbr 2>/dev/null || true
echo tcp_bbr > /etc/modules-load.d/bbr.conf
grep -q default_qdisc /etc/sysctl.conf || printf "net.core.default_qdisc=fq\nnet.ipv4.tcp_congestion_control=bbr\n" >> /etc/sysctl.conf
sysctl -p >/dev/null 2>&1 || true
echo "swap: $(swapon --show=SIZE --noheadings | tr -d " ")"
echo "cc:   $(sysctl -n net.ipv4.tcp_congestion_control)"'

say "2.5 禁用 IPv6（sysctl 立即生效 + GRUB 内核级持久）"
$SCP /root/.hermes/scripts/disable_ipv6.sh "root@$THOST:/root/disable_ipv6.sh" >/dev/null 2>&1 \
  || die "上传 disable_ipv6.sh 失败"
$SSH 'bash /root/disable_ipv6.sh' | grep -E '✅|⚠️|sysctl:|ipv6 出网|暂无' || true
[ "$($SSH 'sysctl -n net.ipv6.conf.all.disable_ipv6')" = "1" ] || die "IPv6 没关掉"

if [ "$SKIP_INSTALL" = "0" ]; then
  say "3. 安装 3x-ui v2.5.5（官方脚本，非交互）"
  $SSH "cd /root && curl -sLO https://raw.githubusercontent.com/MHSanaei/3x-ui/v2.5.5/install.sh && printf 'y\\n${PANEL_PORT}\\n' | bash install.sh v2.5.5 > /root/install.log 2>&1; echo EXIT=\$?; grep -aE 'Username:|Password:|Port:|WebBasePath:|installation finished' /root/install.log | tail -6"
  $SSH 'systemctl is-active x-ui' | grep -q '^active' || die "x-ui 服务没起来，看 $LOG"
  $SSH '/usr/local/x-ui/x-ui -v' >/dev/null 2>&1 || die "x-ui 二进制跑不起来（glibc？）"
fi

say "4. 读取面板凭据"
CREDS=$($SSH '/usr/local/x-ui/x-ui setting -show true 2>/dev/null | grep -iE "username|password|port|webBasePath"')
PANEL_USER=$(echo "$CREDS" | grep -iE '^username' | awk '{print $2}')
PANEL_PASS=$(echo "$CREDS" | grep -iE '^password' | awk '{print $2}')
PANEL_PORT=$(echo "$CREDS" | grep -iE '^port' | awk '{print $2}')
BASE=$(echo "$CREDS" | grep -iE 'webBasePath' | awk '{print $2}')
if [ -z "${PANEL_USER:-}" ] || [ -z "${PANEL_PASS:-}" ] || [ -z "${BASE:-}" ]; then
  echo "settings 读不全，回退解析 /root/install.log"
  FB=$($SSH 'grep -aE "Username:|Password:|Port:|WebBasePath:" /root/install.log | tail -8')
  PANEL_USER=$(echo "$FB" | grep -a 'Username:' | tail -1 | awk '{print $2}')
  PANEL_PASS=$(echo "$FB" | grep -a 'Password:' | tail -1 | awk '{print $2}')
  PANEL_PORT=$(echo "$FB" | grep -a 'Port:' | tail -1 | awk '{print $2}')
  BASE=$(echo "$FB" | grep -a 'WebBasePath:' | tail -1 | awk '{print $2}')
fi
[ -n "${PANEL_USER:-}" ] || die "读不到面板凭据"
[ -n "${BASE:-}" ] || die "读不到 webBasePath"
BASE=$(echo "$BASE" | tr -d '/')          # v2.5.5 输出带首尾斜杠，双斜杠会 404
[ -n "$BASE" ] || die "webBasePath 规范化后为空"
echo "面板: http://$IP:$PANEL_PORT/$BASE  用户=$PANEL_USER"

say "4.5 等待面板就绪"
READY=0
for i in $(seq 1 30); do
  CODE=$($SSH "curl -s -o /dev/null -w '%{http_code}' --max-time 5 'http://127.0.0.1:${PANEL_PORT}/${BASE}/'")
  if [ "$CODE" = "200" ]; then echo "面板就绪（${i} 次探测 ≈ $((i*2))s）"; READY=1; break; fi
  sleep 2
done
[ "$READY" = "1" ] || die "面板探测 60s 仍不可达（最后 $CODE）"

say "5. 建/复用 VLESS+Reality :$REALITY_PORT + SOCKS5 :$SOCKS_PORT"
# ⚠️ 必须在【远程】执行：跑本机会去连本机 49613（无服务）并被本地代理接管 → 莫名 503
$SCP /root/.hermes/scripts/create_reality_inbounds.py "root@$THOST:/root/create_reality_inbounds.py" >/dev/null 2>&1 \
  || die "上传建站脚本失败"
$SSH "python3 /root/create_reality_inbounds.py '$IP' '$PANEL_PORT' '$BASE' '$PANEL_USER' '$PANEL_PASS' '$REALITY_PORT' '$DEST' '$SOCKS_PORT' '$SOCKS_USER'" \
  || die "远程建站脚本执行失败"
$SCP "root@$THOST:/tmp/node_out_${IP}.json" "/tmp/node_out_${IP}.json" >/dev/null 2>&1 \
  || die "从服务器取回节点参数失败"
cp "/tmp/node_out_${IP}.json" "$OUTDIR/node_${IP}.json"
echo "节点参数已取回 ✅"

say "6. 服务端端口自检"
$SSH "ss -tlnp | grep -E ':$REALITY_PORT |:$SOCKS_PORT |:$PANEL_PORT ' || echo '⚠️ 端口缺失'"

if [ "${SKIP_LOCAL_TEST:-0}" = "1" ]; then
  say "7+8. 端到端实测 —— 已跳过（本机到 $IP 不可达，改由跳板机单独验证）"
  REALITY_OK=skip
else
say "7. 端到端实测（本机穿节点）"
UUID=$(python3 -c "import json;print(json.load(open('/tmp/node_out_${IP}.json'))['uuid'])")
PUB=$(python3 -c "import json;print(json.load(open('/tmp/node_out_${IP}.json'))['pubkey'])")
SID=$(python3 -c "import json;print(json.load(open('/tmp/node_out_${IP}.json'))['shortid'])")
[ -x "$XRAY" ] || die "测试客户端 $XRAY 不存在（需下载 Xray v25.3.6 到 /tmp/xray2536/）"
VPORT=$(( 20000 + RANDOM % 20000 ))      # 随机本地端口：多台并行部署时避免互相抢占
cat > /tmp/vtest_${IP}.json <<EOF
{ "log": { "loglevel": "warning" },
  "inbounds": [ { "listen": "127.0.0.1", "port": $VPORT, "protocol": "socks", "settings": { "udp": false } } ],
  "outbounds": [ { "protocol": "vless",
    "settings": { "vnext": [ { "address": "$IP", "port": $REALITY_PORT,
      "users": [ { "id": "$UUID", "encryption": "none", "flow": "" } ] } ] },
    "streamSettings": { "network": "tcp", "security": "reality",
      "realitySettings": { "serverName": "$SNI", "fingerprint": "chrome",
        "publicKey": "$PUB", "shortId": "$SID", "spiderX": "/" } } } ]
}
EOF
$XRAY run -c /tmp/vtest_${IP}.json > /tmp/vtest_${IP}.log 2>&1 &
VP=$!
sleep 4
EIP=$(env -u HTTP_PROXY -u HTTPS_PROXY -u http_proxy -u https_proxy curl -s --max-time 25 -x socks5h://127.0.0.1:$VPORT https://ipinfo.io/ip)
IG=$(env -u HTTP_PROXY -u HTTPS_PROXY -u http_proxy -u https_proxy curl -s -o /dev/null -w '%{http_code}' --max-time 30 -x socks5h://127.0.0.1:$VPORT https://www.instagram.com/)
kill -9 $VP 2>/dev/null; wait $VP 2>/dev/null
echo "出口IP=[$EIP]  期望=[$IP]  Instagram=[$IG]"
if [ "$EIP" = "$IP" ] && [ "$IG" = "200" ]; then
  echo -e "\033[1;32m✅ REALITY 节点验证通过\033[0m"; REALITY_OK=1
else
  echo -e "\033[1;31m⚠️ REALITY 未通过（检查 dest 是否被换成 microsoft 系）\033[0m"
  grep -aiE 'error|reality|failed' /tmp/vtest_${IP}.log | tail -3
  REALITY_OK=0
fi

say "8. SOCKS5 实测"
SPASS=$(python3 -c "import json;print(json.load(open('/tmp/node_out_${IP}.json'))['socks_pass'])")
SIP=$(env -u HTTP_PROXY -u HTTPS_PROXY -u http_proxy -u https_proxy curl -s --max-time 25 --socks5-hostname "$SOCKS_USER:$SPASS@$IP:$SOCKS_PORT" https://ipinfo.io/ip)
SIP_NOAUTH=$(env -u HTTP_PROXY -u HTTPS_PROXY -u http_proxy -u https_proxy curl -s -o /dev/null -w '%{http_code}' --max-time 12 --socks5-hostname "$IP:$SOCKS_PORT" https://ipinfo.io/ip)
echo "带认证出口IP=[$SIP]   无认证=[$SIP_NOAUTH]（应 000=已拒绝）"
fi

say "9. 汇总 -> 待写入 Google 表"
python3 - "$IP" "$COUNTRY_CN" "$PREFIX" "$REALITY_OK" "$RPW" <<'PYEOF'
import json, sys
ip, country, prefix, realok, root_pw = sys.argv[1:6]
d = json.load(open("/tmp/node_out_%s.json" % ip))
link = d["vless_link"].replace("#iphonexr", "#" + prefix)
row = {
    "国别": country,
    "备注": "%s｜VLESS+Reality :443（dest=%s，Xray 25.3.6）｜%s" %
            (prefix, d.get("dest", "?"),
             {"1": "✅实测通", "skip": "⏳待跳板验证"}.get(realok, "⚠️待排查")),
    "ip": ip, "root": "root", "root_pass": root_pw,
    "vless_link": link,
    "socks_ip": d["socks_ip"], "socks_port": str(d["socks_port"]),
    "socks_user": d["socks_user"], "socks_pass": d["socks_pass"],
    "panel": "http://%s:%s/%s" % (ip, d["panel_port"], d["panel_base"]),
    "panel_user": d["panel_user"], "panel_pass": d["panel_pass"],
}
open("/root/.hermes/data/sheetrow_%s.json" % ip, "w").write(json.dumps(row, ensure_ascii=False))
print(json.dumps(row, ensure_ascii=False, indent=2))
PYEOF

echo -e "\n\033[1;32m✅ $IP 部署流程结束。日志: $LOG\033[0m"
if [ "$REALITY_OK" != "1" ]; then exit 2; fi
