---
name: js-rendered-page-dom-dump-extraction
description: 从 JS 渲染的课程/商品详情页批量抠「标价、售价、学员数、评分」等结构化字段 —— 当 curl 只拿到 5KB SPA 壳、内置 browser 工具崩溃/Target closed 时，改用本地 Playwright chromium 的 `--dump-dom` 就地渲染取完整 DOM。含 Hahow / Coursera 实测配方与取不到数据的踩坑清单。
tags: [research, scraping, headless-chromium, dump-dom, spa, hahow, coursera, price-extraction]
---

# JS 渲染页面的 DOM dump 批量取值

## 触发条件

- 要批量核实一批**课程页 / 商品详情页**的价格、学员数、销量、评分
- `curl` 打这些页只拿到几 KB 的 SPA 外壳（`<div id="root"></div>` + 一堆 `<script>`），正文全在 JS 里
- 或内置 `browser_navigate` / `browser_console` 报 **`browserContext.newPage: Target page, context or browser has been closed`**（会话崩溃且无法自愈）

## 核心判据：先分清三种"拿不到"

| 现象 | 真实原因 | 对策 |
|---|---|---|
| `curl` 返回 **~5KB / 200**，`grep 价格` 为空 | **SSR 未开启的纯 SPA**（Hahow 就是） | 本地 chromium `--dump-dom` |
| 返回 **~44KB / 403** 或 title 是 `Just a moment...` | **Cloudflare 挑战**（Udemy、多数站点） | `--dump-dom` 也过不去；换 Googlebot UA / Wayback / 直接标「CF 拦截」 |
| 内置 browser 工具连续报 `Target closed` | **浏览器工具会话崩了** | 不要重试工具本身；转本地 chromium |

**关键**：这三种是完全不同的问题。`curl` 拿不到不代表站点防爬（可能只是 SPA），`--dump-dom` 对 SPA 一击必杀，但**对 Cloudflare 无效**。

## 配方 A：本地 Playwright chromium 就地渲染（主力）

本机已有 Playwright 的 chromium 二进制，**不需要装 playwright Python 包**（本机也没装），直接调用二进制：

```bash
CHR=$(ls -d ~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome | tail -1)
echo "$CHR"   # 例：/root/.cache/ms-playwright/chromium-1228/chrome-linux64/chrome

"$CHR" --headless --disable-gpu --no-sandbox --virtual-time-budget=12000 \
  --dump-dom "https://example.com/courses/xxx" > /tmp/d_xxx.html
```

- **`--virtual-time-budget=10000~12000`** 是等 JS 跑完的关键；不加会 dump 到空壳。
- 输出 `480KB–930KB` 才算拿到真页面；`<10KB` 直接判失败。
- `--headless` 旧模式比 `--headless=new` 在这类站上更稳（不会因 GPU/沙箱报错退出）。

**批量循环必须加 timeout 且后台跑**（单页 8–15s，20 页会超过前台 60s 上限）：

```bash
# 前台会 timeout，用 background=true + timeout=400
for s in slug1 slug2 slug3; do
  timeout 45 "$CHR" --headless --disable-gpu --no-sandbox \
    --virtual-time-budget=10000 --dump-dom "https://site/courses/$s" > "/tmp/d_$s.html" 2>/dev/null
  echo "$s $(wc -c < /tmp/d_$s.html)"
done
```

> **踩坑**：串多个循环时，**前一个循环被 timeout 杀掉会留下 0 字节文件**。跑完必须 `wc -c` 逐个数，把 0 字节/小于 10KB 的单页补抓一次，否则解析时静默漏课。

## 配方 B：字段提取（Hahow 实测）

Hahow 课程页三类数据源，**互相交叉验证**：

```python
import re, html
def parse_hahow(path):
    s = open(path, encoding='utf-8', errors='ignore').read()
    if len(s) < 10000: return None                      # 空壳，判失败
    # 1) 剥脚本/样式/标签 → 纯文本（学员数在正文里）
    txt = re.sub(r'<script[\s\S]*?</script>', ' ', s)
    txt = re.sub(r'<style[\s\S]*?</style>', ' ', txt)
    txt = re.sub(r'<[^>]+>', ' ', txt)
    txt = re.sub(r'[ \t\u00a0]+', ' ', html.unescape(txt))
    # 2) JSON-LD 在 script 标签里，必须单独取（不能先剥掉）
    #    ⚠️ script 标签带属性：<script type="application/ld+json" data-react-helmet="true">
    ld = "".join(re.findall(r'application/ld\+json"[^>]*>([\s\S]*?)</script>', s))

    def f(pat, src=ld):
        m = re.search(pat, src)
        return m.group(1) if m else None                # ← 必须判空，见"坑"
    def g(pat, src=txt):
        m = re.search(pat, src)
        return m.group(1) if m else None

    return dict(
        title      = f(r'"name":\s*"([^"]{4,90})"'),      # 课程名
        list_price = f(r'"price":\s*(\d+)'),              # ← 页面标价（JSON-LD offers）
        rating     = f(r'"ratingValue":\s*([\d.]+)'),
        reviews    = f(r'"reviewCount":\s*(\d+)'),
        students   = g(r'課程總人數\s*([\d,]+)\s*位同學')      # 已开课
                  or g(r'當前購買數\s*([\d,]+)\s*位同學')      # 募资中
                  or g(r'([\d,]+)\s*人已購買'),              # 顶部横幅
        fund_price = g(r'募資價\s*NT\$\s*([\d,]+)'),          # 募资期售价
        promo      = g(r'(?:限時優惠|優惠價)\s*NT\$\s*([\d,]+)'),
        progress   = g(r'進度\s*([\d,]+%)'),                 # 募资达成率
        # ⚠️ 三种状态，不是两种（见下）
        funding    = ('募資中'   if '募資至' in txt
                      else '募資成功' if '募資成功' in txt
                      else '已開課'),
        start_date = g(r'預計於\s*([\d/年月日\s:]+?)\s*開課'),   # 未开课时才有
    )
```

### ⚠️ Hahow 课程状态是**三态**，不是"募资/已开课"两态（实测纠正）

只判 `'募資至' in txt` 会把 **`募資成功`（募资已达标、但课程尚未正式开课）** 误标成「已開課」。实测三个样本：

| 页面原文 | 正确状态 | 我的错标 |
|---|---|---|
| `募資至 2026-11-26 … 預計於 2027-01-05 開課` | **募資中** | 募資 ✅ |
| `募資成功 進度 970% 預計於 2026-11-04 中午 12:00 開課` | **募資成功（未开课）** | 已開課 ❌ |
| 无 `募資至`/`募資成功`/`預計於…開課` | **已開課** | 已開課 ✅ |

**判据**：`預計於 <日期> 開課` 这个字段存在 = **课程还没开**，无论募资是否达标。三态判定顺序：
`募資至` → 募資中；否则 `募資成功` → 募資成功；否则 `預計於…開課` → 已募资待开课；全无 → 已開課。

> 另有坑：`進度 N%` 在**已募资成功的未开课课程**上也会出现（`the-weekly-blend-ai` 進度 970%、`vibe-marketing` 進度 810%），所以**不能用「有進度 = 募资中」**做判断，必须依赖 `募資至/募資成功/預計於` 三个文字标签。

**Hahow 的字段位置（实测）**：
| 字段 | 位置 | 备注 |
|---|---|---|
| 标价 | JSON-LD `offers.price` | 是**标价/原价**，不一定等于当前实付 |
| 实付价 | 正文 `募資價 NT$X` / `限時優惠 NT$X` | 只在募资中/促销期出现 |
| 学员数 | 正文 `課程總人數 N 位同學`（已开课）/ `當前購買數 N 位同學`（募资中） | 两个标签互斥 |
| 顶部横幅 | `N 人已購買` | 有时不渲染（懒加载），不能只靠它 |
| 评分 | JSON-LD `aggregateRating` | 新开课程可能整段缺失 |

> **"标价 ≠ 售价"是常态，别混。** 实测 `ai-on-duty`：JSON-LD 标价 `11800`，但课程公告原文写「11/25 起以新價格 $11,800 販售…11/3 起限時優惠首波 NT$ 4,400 起」。即**标价已预先切到新价，当前实付 4,400 起**，两者差 2.7 倍。只报标价会得出完全错误的结论。

## 配方 C：Coursera（curl 可直接取）

Coursera **不是 SPA、也没有 Cloudflare**，`curl` + 桌面 UA 即 200 / ~950KB：

```bash
curl -s -m 40 -A "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36" \
  -H "Accept-Language: zh-TW,zh;q=0.9,en;q=0.8" -o /tmp/co.html \
  "https://www.coursera.org/learn/machine-learning"
```

- 学员数在正文：`1,267,500 人已註冊`（中文语言头）/ `Already enrolled`（英文）
- 评分：`4.9` + `33,003 條評論`
- **页面不显示具体金额**，只有「免費註冊 / 訂閱即可解鎖超過 10,000 課程」→ Coursera 是订阅制，**没有单价可抓**，如实写「页面无标价」。
- 传 `Accept-Language: zh-TW` 会把正文切成中文，正则要两套（`人已註冊` / `learners`）。

## 避坑清单

1. **`re.search(...).group(1)` 不判空 → `IndexError: no such group`**
   写 `g=lambda pat: re.search(pat,src).group(1) if re.search(pat,src) else None` 然后传**无捕获组**的 pattern（如 `r'募資至'`）会直接炸掉整批解析。
   **正解**：分开两个函数 —— 取值的（必须判 `m` 再 `m.group(1)`），判存在的（用 `in` 字符串判断，不要用正则）。

2. **`fetch()` 拿不到 SSR，但 `--dump-dom` 能**
   在页面里跑 `fetch('/courses/xxx')` 拿回的是 5.4KB 的 SPA 壳（站点对 XHR 不做 SSR），**但 chromium 实际导航后 DOM 里有完整数据**。别用 fetch 做批量，要用导航。

3. **`.html` 文件被上一个循环覆盖**
   多轮 UA / 多轮 curl 写到同一路径，后一轮失败的文件覆盖了前面成功的大文件 → 误判站点不可读。**每个 URL / 每个 UA 写不同文件名。**

4. **Playwright 包没装不代表 chromium 没有**
   本机 `import playwright` → ModuleNotFoundError，但 `~/.cache/ms-playwright/chromium-*/` 里有多个版本二进制。`ls -d ~/.cache/ms-playwright/chromium-*/chrome-linux*/chrome` 先探再用。

5. **图片交给 vision 工具会 400**
   `browser_vision` / `vision_analyze` 对本机截图 PNG 报 `unsupported image`（即使文件存在且 800KB+）。**别靠截图 OCR 兜底**，直接抓 DOM / JSON-LD 更可靠。

6. **`r.jina.ai` 对这类站只能取正文，取不到价格**
   jina 拿 Hahow 课程页 → 25KB markdown，**课程介绍正文齐全，但价格区块和 sticky 购买栏完全缺失**（JS 渲染）。jina 适合读文章，不适合读详情页的侧栏数据。

## 输出纪律

- 表格列：`课程名 | 平台 | 标价 | 实测价 | 学员数 | 数据来源URL | 核实状态`
- 拿不到就写 **「未取到」+ 卡在哪一步**（如「CF 拦截」「页面无标价」「DOM 已抓待解析」），**不要留空、不要推断**
- 不同时间点的快照会不一致（API vs 页面）：本次 API 学员 874 → 页面 890、2,649 → 2,697。**两个都记，标明是哪个时间点的快照**，不要二选一。

## 相关技能

- `search-engine-bypass-methodology` — 站点被 CF/Akamai 挡时的换源策略（本技能处理的是 SPA，不是反爬）
- `course-landing-checkout-teardown` — 拿到价格后的下游分析
