---
name: youtube-competitor-channel-recon
description: 用 yt-dlp 反查一批品牌/卖课方/竞品在 YouTube 上的存在与体量（粉丝/更新频率/播放），并顺着视频描述扒出「YouTube → 落地页 → 高价课/订阅」的完整变现漏斗。适用于：验证某品牌有没有 YouTube 矩阵、横向对比多个频道数据、拆竞品 funnel 定价。当用户说"找一下 YouTube 有没有这家的号""扒一下 YouTube→落地页的漏斗"时用。
tags: [research, youtube, competitor, yt-dlp, funnel, info-product, osint]
---

# YouTube 竞品频道反查 + 变现漏斗拆解

## 触发条件
- 用户给了一批**品牌名 / 广告主名 / 落地域名**，问"YouTube 上有没有他们的号"
- 用户要"扒 YouTube → 落地页 → 高价课/订阅"的完整漏斗
- 要横向对比多个 YouTube 频道的粉丝/更新频率/播放表现
- 反查某竞品的 YouTube 矩阵是否存在（判断其获客是否依赖 YouTube）

## 0. 环境准备（本机 = 无公网直连，必须走代理）
```bash
export https_proxy=http://127.0.0.1:10809 http_proxy=http://127.0.0.1:10809
# yt-dlp 未装则装进 venv（系统 python3 是 3.6，不要用）
/root/.hermes/hermes-agent/venv/bin/pip install -q yt-dlp
YT=/root/.hermes/hermes-agent/venv/bin/yt-dlp
```

## 1. 反查品牌有没有 YouTube 号（发现层）
```bash
$YT --no-warnings --flat-playlist --socket-timeout 20 \
  --print "%(channel)s || %(title)s || views=%(view_count)s || %(webpage_url)s" \
  "ytsearch8:<品牌名或关键词>"
```
- **判断法**：搜出来的是**同名官方号 + 大量第三方 Review**（如 `XXX Review 2026 / Is XXX a Scam?`）→ 说明该品牌有联盟分销生态；只搜到噪声 → YouTube 零踪迹。
- 品牌名的精确域名不知道时，先从这个品牌的 review 视频描述里反查（见第 3 步）。

## 2. 拉频道核心数据（粉丝 / 更新频率 / 播放）
```bash
# 粉丝数 + 视频数：只有 -J(JSON) 里有 channel_follower_count
$YT --no-warnings --flat-playlist --playlist-end 1 -J --socket-timeout 25 \
  "https://www.youtube.com/channel/<ID>/videos" \
  | venv/python -c "import sys,json;d=json.load(sys.stdin);print(d.get('channel'),d.get('channel_follower_count'),d.get('playlist_count'))"

# 最新视频列表（flat，快，但 upload_date=NA）
$YT --no-warnings --flat-playlist --playlist-end 6 --socket-timeout 25 \
  --print "%(upload_date)s | %(view_count)s | %(title)s | %(webpage_url)s" \
  "https://www.youtube.com/channel/<ID>/videos"

# 更新频率：必须去掉 --flat-playlist 才会解析出 upload_date（慢，每条约 3-5s）
$YT --no-warnings --playlist-end 4 --socket-timeout 25 --extractor-retries 1 \
  --print "%(upload_date)s | %(view_count)s | %(title).70s" \
  "https://www.youtube.com/channel/<ID>/videos"
```
- 频道 ID 怎么拿：先用第 1 步搜该频道名，结果里的 `%(channel_url)s` 即 ID。
- `?sort=p`（按播放排序）在 yt-dlp 里**常常不生效**，返回的还是最新列表 → 别依赖它，用"最新 N 条 + 播放"自己判。
- 批量拉到 `/tmp` 文件里再读，避免逐条污染上下文。

## 3. 从视频描述扒落地页 / 漏斗链接（关键）
```bash
$YT --no-warnings --skip-download --socket-timeout 25 \
  --print "%(channel)s | %(title).60s" --print "%(description)s" \
  "https://www.youtube.com/watch?v=<ID>" 2>&1 \
  | python -c "import sys,re;t=sys.stdin.read();print(t.split(chr(10))[0]);[print(u) for u in dict.fromkeys(re.findall(r'https?://[^\s\)\]\"<>]+',t)) if not re.search(r'(youtube|youtu\.be|google|gstatic|fbcdn|/redirect)',u)][:18]"
```
- 描述区就是漏斗入口：免费钩子（webinar/workbook/quiz）、成交页（order/checkout）、社群（skool.com）、预约（calendly.com）。
- **短链要解开**：`curl -sIL --max-time 30 -A "<桌面UA>" https://bit.ly/xxx | grep -i ^location`（联盟常用 bit.ly → 最终域名，如 bit.ly → masterly.ai）。

## 4. 抓落地页并拆结构
```bash
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
curl -sL --compressed --max-time 45 -A "$UA" -o /tmp/landing/<n>.html "<url>"
```
拆解脚本要提取：
- **平台指纹**：ClickFunnels / Skool / Kajabi / Kartra / Teachable / Webflow(website-files) / Wix(parastorage) / SamCart / ThriveCart / Shopify(cdn.shopify)
- **像素/追踪**：connect.facebook.net(FB Pixel) / googletagmanager / clarity / hotjar
- **价格**：正则 `\$\s?\d[\d,]*(?:\.\d\d)?`，再抓前后 70 字上下文（拿"价值堆/分期"）
- **漏斗信号词**：webinar / masterclass / free training / quiz / challenge / membership / book a call / spots left
- **页面里的关键 href**：checkout / order / apply / workshop / mentorship / pricing / skool / calendly

## 踩坑（实测）
1. **flap-playlist 拿不到 upload_date**（全是 NA）→ 算更新频率必须去掉 `--flat-playlist`。
2. **粉丝数只有 `-J` JSON 里有**（`channel_follower_count`），`--print` 拿不到。
3. **有些页面是 gzip**：不加 `--compressed` 会拿到乱码二进制（表现为价格上下文全是乱码字符）→ 一律加 `--compressed`。
4. **`?sort=p` 不可靠**，别据此报"最热视频"。
5. **Teachable / 部分 checkout 走 Cloudflare** → 403 "Just a moment"，拿不到价格；改用浏览器或从 review 视频反查。
6. **多词组合的 session_search 常返回 0**（FTS 默认 AND），回忆历史任务时用**单个关键词**分别搜。
7. 新增/停更判断：一条都不更（最新视频停在一年前）≠ 号死，可能是**产品化教程常青树**（如 FacelessReels 单条 12 万播放、粉丝仅 656）。

## 实测结论模板（2026-10，AI课赛道）
- **英文盘 = YouTube 双轨制**：官方号发干货立信任 + 联盟号做《XXX Review / Is XXX a Scam?》吃搜索流量。**自建/官方号往往很小**（MasterlyAI 无官方号、FacelessReels 仅 656 粉），量在联盟号。
- **中文盘（新马华人）FB 广告主 = YouTube 零踪迹**（aigoal / freedombusiness.io / 策浪 / Chalette 全无），彻底 FB→WhatsApp 私域。
- 中文 AI 搞钱内容在 YouTube 上其实是**台湾/海外华人**另一拨人（小船 734K、澳洲Henry 630K、七七行銷筆記 243K、盈夏AI轻创业 45.5K），与 FB 广告主非同一批。
- **英文盘标准漏斗**：`YouTube/FB广告 → 免费钩子(masterclass/workbook/quiz) → 邮件序列/预约电话(Calendly) → 高价课 $297~$2,997(ClickFunnels/申请制)`。
- **工具类**：`联盟 review 视频 → 订阅 $19.99~$39.99/mo`（MasterlyAI：7天$5.99/4周$19.99/12周$39.99）。

## 相关技能
- `info-product-fb-monetization-teardown` — 知识付费变现结构与受众（本技能是其 YouTube 侧的补充）
- `competitor-site-batch-audit` — 批量调研竞品独立站
- `youtube-content` — 只要转写/摘要单个视频时用它
