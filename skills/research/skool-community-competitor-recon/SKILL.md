---
name: skool-community-competitor-recon
description: 批量调研 Skool 平台上的付费社群竞品（AI课/知识付费/agency/自动化类），拿到「社区名-价格-成员数-素材Hook-offer结构原文」并落表。用于用户说「按这个格式去找和分析」「找 Skool 对标」——尤其给华语/英文 AI 课盘做竞品池。核心：discovery 搜索页 + /about 页 curl 双通道，about 正文藏在 RSC payload 的富文本字段里。
tags: [research, competitor-analysis, skool, knowledge-business, info-product, ai-course, landing-page, teardown]
---

# Skool 社群竞品批量调研

## 触发条件

用户发来一份「XX调研」截图/文档（Skool 社区格式：社区名-价格/成员数 → 主打素材Hook → 广告投放链接 → 落地页 → 社区介绍原文 → 数据卡片），
并说「**按照这样去找一下和分析**」。

→ 意思是：**以同样的字段结构，产出更多同类社区的调研**。不是让他自己找，也不是只要结论。

## 先定「对标什么」再动手

Skool 上的盘按方向分池，先问清或从截图推断方向：
- AI 课 / AI 变现（Claude Code / Codex / AI Agent / AI 建站 / Grok Bot / LINE AI）
- AI Agency / 自动化接单（"land your first client in 90 days" 系）
- 知识付费通用（X/Twitter 变现、faceless YouTube 等）

**一个关键判读**：截图里若出现 `freedomx.jou.co` / `freedumx` 之类的链接，那是**用户自己的盘**（把课程嵌在 Skool 里），
所以这个格式的本质是「**Skool 平台社区竞品**」——去找的就是同平台、同方向的其它社区。

## 步骤 1：discovery 搜索页批量捞（一次拿 20-40 个）

直接开搜索页，**关键词要多跑几组再合并去重**：

```
https://www.skool.com/discovery?q=ai%20automation
https://www.skool.com/discovery?q=claude%20code
https://www.skool.com/discovery?q=ai%20agency
https://www.skool.com/discovery?q=grok%20bot
```

⚠️ **不要用 snapshot** —— discovery 结果页 snapshot 会截断（`[... N more lines truncated]`）。
用 `browser_console` 一次拿走全部卡片：

```js
(async()=>{await new Promise(r=>setTimeout(r,4000));
const a=[...document.querySelectorAll('a[href*="/about?"]')];const out=[];const seen=new Set();
for(const x of a){const h=x.getAttribute('href').split('/about')[0];if(seen.has(h))continue;seen.add(h);
 const t=(x.innerText||'').split('\n').map(s=>s.trim()).filter(Boolean);
 out.push(h+' || '+t.join(' | ').slice(0,220));}
return out.join('\n')})()
```

返回形如（**slug || 社区名 | 一句话定位 | 成员数 | 评分 | 价格**）：
```
/claudecodeclub || Claude Code Club | Master Claude and the exact systems we use to grow income... | 8k | 4.9 (126) | $9/month
```
一次 40+ 条。**必须返回 `array.join('\n')` 的纯字符串**，不要 `JSON.stringify(obj)`（emoji/正则会炸成 hex escape 错误）。

## 步骤 2：curl 批量抓 /about 页（拿 tagline + owner + 定价）

Skool 的 `/about` 页 **curl 直取可用**（~300KB，无需登录、无需代理）：

```bash
curl -s --max-time 20 -A 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36' \
  'https://www.skool.com/<slug>/about' -o /tmp/sk_<slug>.html -w '%{http_code} %{size_download}'
```

- `200 / ~300KB` = 成功
- `404 / ~2500字节` = slug 错的（discovery 里偶尔给的是别名链接，实测 `ai-automationsbyjack` 在 discovery 有、但 /about 404 → 别慌，改用社区主页链接搜）

⚠️ **/about 的 curl HTML 里拿不到价格**（价格是 JS 渲染的，raw HTML 只有 `og:description` tagline + owner 对象）。
→ 价格/成员数**从步骤 1 的 discovery console 输出里取**（卡片上就带 `$9/month`、`8k`）；
→ 若必须核某个社区的实时价格，用 `browser_navigate` 打开 `/about` 后 `document.body.innerText` 或 console 提按钮文本（`JOIN $87/month`）。
curl 通道只信 tagline / owner / 社交矩阵，别指望价格。

从 HTML 里正则提字段：

```python
title = re.search(r'<title[^>]*>([^<]+)</title>', raw)
ogdesc = re.search(r'<meta property="og:description" content="([^"]*)"', raw)   # = 社区一句话定位
members = re.findall(r'"totalMembers?":\s*(\d+)', raw)                          # 成员数
prices  = set(re.findall(r'\$[\d,]+(?:\.\d+)?\s*(?:/\s*(?:month|mo|year|yr))?', raw))  # 价格
```

## ⭐ 核心坑：about 正文（🔵/✅ 那堆 bullets）藏在哪里

**tagline 在 `<meta og:description>`，但长篇 offer 正文（"Inside you'll get:" 那一大段）不在标准字段里。**
它是 Next.js **RSC payload 里的富文本字段**，且是**转义过**的。

**正确提取法**：在整份 HTML 里找出**含特征 emoji / 关键词的最长转义字符串**：

```python
import re, json
hits = re.findall(r'"((?:[^"\\]|\\.){150,}?)"', raw)
best = ''
for h in hits:
    if len(h) > len(best) and any(k in h for k in ['✅','🔹','🔵','🎁','Join','Inside','Why','members','get:']):
        best = h
try: best = json.loads('"'+best+'"')   # 反转义 → 得到带换行的正文
except: pass
print(best[:1800])
```

实测一击命中 Maker School / AI Topia / Webprofits Academy 等的完整 offer 正文。

**兜底**：若正则拿不到，`browser_navigate` 打开 `/about`，小社区正文会直接进 snapshot 的 text 节点
（实测 `claudecodeclub` 的 1135 字正文就完整出现在 snapshot 里）。大社区可能被截断，再不行读 `document.body.innerText`。

**owner / 社交矩阵也能顺带挖到** —— RSC payload 里有 owner 对象：
```python
re.findall(r'"bio":"([^"]*)"', raw)          # owner 简介
re.findall(r'"link_(youtube|instagram|twitter|linkedin|website)":"([^"]*)"', raw)
re.findall(r'"mrr_status":"([^"]*)"', raw)   # "crown"/"hardcore" = Skool 官方等级徽章（可当"排名靠前"的硬信号）
```

## 步骤 3：能直接抄的字段（offer 结构解剖）

对标要抄的是**这几样**，逐社区抄原文：

| 字段 | 为什么值钱 |
|---|---|
| **价格锚话术** | 「$0.30/day」化小、「for life」锁价、`Price increasing to $XX soon`、`21% off through Sep 31` |
| **价值堆砌公式** | 每个模块后标单卖价 → 加总 `$11,500+` / `worth +$40K` 虚高锚 vs 实际 $97/月 |
| **风险逆转** | `Get your first client in 90 days or your money back`（本赛道标准话术）、`7-day refund` |
| **信任背书3类** | ①企业履历（Ex-Apple/PlayStation）②平台数据（600,000+ Udemy学员 / 8k成员 / 5.0评分）③学员实盘金额 |
| **反痛点话术** | `not more content to consume` / `No toy programs` / `Tutorials that go nowhere`（反打"囤课不落地"） |
| **三连否定** | `No coding. No employees. No previous AI experience required.` |
| **分层定价** | Standard / Premium 双层（Premium 卖"8个Agent"这类独家交付物） |
| **免费池→站外升单** | Free Skool 当流量池，导到站外高价 OS/课程 |

## 步骤 4：竞争度结论（用户最想要的判断）

按方向数头部玩家规模，直接下结论：

| 方向 | 实测竞争度 |
|---|---|
| **AI 建站 / Vibe Coding** | 🔴 红海 —— 几十家，头部 8k |
| **Claude Code / AI Agent** | 🔴 血战 —— 8k 头部已成型（Claude Code Club $9/8k） |
| **Grok Bot** | 🟢 **蓝海** —— 关键词搜出的全部是 6-70 人微型盘，无头部 |

→ 给用户「哪个方向还能进」的判断，这是调研的真正交付物，不是列表本身。

## 步骤 5：写表

- 写入**用户指定的资产表**（AI 方向调研默认写亦森表；⚠️ 不动 ins监控表）
- **新建独立 tab**，别覆盖原表（用户说"做一个新的表"= 新 tab，不是新 spreadsheet，因为 SA 无 Drive 建表权限）
- 表格结构 = 一社区一「块」：`◆◆◆ #N 社区名 — 价格·成员数` → 各字段行 → 空行
- 表尾必附**横向规律总结**（价格带分布 / 话术Top榜 / 竞争度）
- ⚠️ 用户口径红线：**不做「AI帮你赚钱」直白金额承诺** —— 抄结构和话术模板可以，
  但 `$300-500/月`、`90天拿到客户` 这类**金额承诺话术不能照抄**，要在表里显式标注

## 常见陷阱

- ❌ 用 `browser_snapshot` 读 discovery 结果页 → 截断，必须 `browser_console` 提 `a[href*="/about?"]`
- ❌ 在 console 返回 `JSON.stringify(含emoji的对象)` → `unexpected end of hex escape`；只返回纯字符串数组
- ❌ 以为 about 正文在 `<meta>` 里 → 只有 tagline 在；长正文在 RSC payload 的转义富文本字段，用「最长含emoji字符串」提取
- ❌ 只用一组关键词搜 → 覆盖不全；`ai automation` + `claude code` + `ai agency` + `grok bot` 至少四组合并去重
- ❌ 相信社区自我介绍里的数字（`Currently 1k businesses featured` 但成员仅14）→ 记录原文，但标注「可能夸大」
- ❌ discovery 给的 slug 直接 curl → 偶尔 404（别名链接），换社区主页链接或搜品牌名拿真 slug
- ❌ 只给社区清单不给竞争度判断 → 用户要的是「哪个方向还能进」

## 相关技能

- `fb-ad-library-competitor-teardown` — 同赛道但走 Meta 广告库；Skool 是**落地页侧**，两者互补
- `course-landing-checkout-teardown` — 单课落地页+结账页结构拆解
- `info-product-fb-monetization-teardown` — FB/IG 上知识付费 offer 的变现结构
