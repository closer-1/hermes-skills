---
name: course-landing-checkout-teardown
description: 拆解一门「卖课/知识付费」产品的落地页 + 结账页转化结构，产出可直接抄的元素清单。用户说「分析这个课页/落地页」「结账页有没有加购升单」「素材卖点怎么呈现」「对标这家的漏斗」时用。核心：结账页才是 upsell 主战场（加购/捆绑/阶梯折扣），落地页卖的永远是「时间/结果」不是「知识」。含 4 维度拆解框架、URL 探测法（结账页参数、slug 枚举）、原文抄录纪律。
tags: [research, landing-page, checkout, funnel, conversion, info-product, ad-library]
difficulty: intermediate
---

# 卖课产品「落地页 + 结账页」转化结构拆解

## 触发条件

- 用户丢来一个卖课/知识付费的域名或某个课程页，说「分析一下」「看看它怎么转化」
- 用户问「结账页有没有加购/升单/引导咨询」
- 用户要做「素材形式 / 落地页卖点 / 结账页营销 / 数据与私域」四维度对标
- 配合 `fb-ad-library-competitor-teardown`（先找同行）与 `info-product-fb-monetization-teardown`（看变现结构）

## 一、四维度拆解框架（用户最常要的口径）

逐条覆盖，每条**必须落到页面实测原文**，抓不到就写「未找到」，**禁止脑补**：

| 维度 | 要抓什么 |
|:---|:---|
| **1. 素材呈现形式** | 视频/图片/轮播比例；是「产品演示/终端录屏」还是「口播/炫技 demo」；时长；是否有学员评价卡、图标矩阵 |
| **2. 落地页卖点呈现** | 首屏钩子（价格锚？社会认证数字？）；结构顺序；痛点区块；**时间算术**；学习前❌/学习后✅；双向筛选（适合/不适合） |
| **3. 结账页营销** | **加购项清单 + 捆绑折扣机制**；FAQ 条数；「买完得到什么」；保障条款（退款天数/SSL/隐私）；是否导入私域 |
| **4. 数据与私域** | 像素/追踪 ID；报价与价格锚；页面上的学员数/学员成果；私域入口（WhatsApp/LINE/微信/表单） |

## 二、🔑 核心方法：结账页是 upsell 主战场，必须单独实测

**大多数人只分析落地页，漏掉结账页——而结账页才是加购/升单/阶梯折扣的所在。**

### URL 探测三步

```bash
# ① 常规结账页路径（试这几个）
/checkout
/checkout?course=<slug>&promo=<promo>&market=<market>
/cart
/order
```

```javascript
// ② 在落地页里挖出商品 slug / 结账链接 / products 路由
// 浏览器 console 里跑（比 snapshot 更全）：
(() => {
  const html = document.documentElement.outerHTML;
  return JSON.stringify({
    slugs:    [...new Set(html.match(/courses?\/[a-z0-9-]+/g)||[])],
    prods:    [...new Set(html.match(/products?\/[a-z0-9-]+/g)||[])],
    checkout: [...new Set(html.match(/checkout\?[a-z0-9=&%-]+/g)||[])]
  }, null, 1);
})()
```

从按钮的 `href` 里能直接读到带参数的结账 URL（如 `checkout?course=ai-business-coach-pro-yearly`），
**顺着这些 URL 逐个访问**，就把整个产品梯的结账页全摸出来了。

### 结账页要抄下来的（freedumx 实测样本）

- **加购模块**：每个加购项原价 → 加购价；「加购价一律 X 折」；「全选再优惠 Y%」
- **限制话术原文**：如「加購優惠僅限與主課程一起結帳時享有；單獨購買同一門課不享受加購優惠」
- **预售/早鸟**：「早鳥預售，X月X日正式上線」——常作为加购项预售主打品
- **信任件**：FAQ 条数（0基础/卡住/退款/付款后）、「買完後你會得到什麼」×N、「安心購買保障」×N、退款天数、SSL
- **私域**：登录/客服入口（`/go/consult?channel=whatsapp`）

## 三、落地页结构模板（卖课页的通用骨架）

按顺序抓，这套顺序在多家卖课盘几乎一致：

```
顶部价格锚（🔥限時早鳥 HK$X / 原價 Y，划掉原价）
→ 产品演示视频/录屏（真实流程 > 炫技 demo）
→ 90 秒说明视频
→ 双向筛选（「这套课适合谁 / 不适合谁」）
→ N 个痛点区块（每块 emoji + 一句用户原话式痛点）
→ 时间算术（每天 X 小时 × 365 = Y 小时 = Z 个工作日）
→ 学习前 ❌ / 学习后 ✅ 对照
→ 模块拆解（3 大模块，标时长）
→ 学员评价卡（署名+行业+可量化成果）
→ 累计学员数（社会认证数字）
→ 导师背书
→ 定价（原价/现价/分期）
→ 退款保障 → 私域/1v1 入口 → FAQ → 底部免责
```

**可复用的高频句式**：
- 时间算术：`每天 X 小时 × 365 = Y 小时 = Z 个工作日`
- 身份转换：「不是學 AI，是**雇用** AI」／「你不是要學它，是要雇用它、訓練它、指揮它」
- 反炫技：「不是炫技 demo，是真實流程」
- 单日成本换算：「每天 HK$1，比珍奶還低，換回 730 小時」

## 四、数据/追踪指纹怎么抓

```javascript
// 浏览器 console：抓像素与广告 ID
(() => {
  const html = document.documentElement.outerHTML;
  const long = [...new Set((html.match(/\b\d{15,16}\b/g)||[]))];   // Meta Pixel ID
  const gtag = [...new Set((html.match(/AW-\d+/g)||[]))];          // Google Ads
  const fdx  = [...new Set((html.match(/fdx[A-Za-z]+/g)||[]))];     // 自建变量名
  return JSON.stringify({pixelIds: long, gtagIds: gtag, customVars: fdx}, null, 1);
})()
```

**多像素矩阵**是自建投放系统的信号：一个盘里出现 4+ 个 Meta Pixel ID + `fdxPixelId`/`fdxCampaignProfile` 这类自定义变量
→ 说明后端**按 campaign/owner 动态分配像素注入**，且可能有 `fdxMetaClickWithinWindow`（CAPI 级归因窗口）。

## 五、纪律

| 纪律 | 说明 |
|:---|:---|
| **原文抄录，不套结论词** | 只记页面实证（原文），不要写「这是信任建设」「这是心理定价」这类解读——用户明确纠正过过度解读 |
| **抓不到写「未找到」** | 绝不编造价格/学员数/机制 |
| **贴原文时保留原字** | 繁体就繁体、英文就英文，不要转写 |
| **价格必须记原价 + 现价** | 价格锚是落地页的核心结构，只记现价等于没拆 |
| **历史区/预告品单独标注** | 早鸟预售、暂停开放的商品要注明状态 |

## 六、交付形态

- 宽表：**字段为列、记录为行**（用户偏好）
- 每条竞品一行：品牌 / 落地域 / 核心主张(原文) / 地区 / 价格 / 首屏钩子 / 结账加购升单 / 相关性 / 备注
- 单家深拆时可加一张「4 维度 → 实测做法 → 可复用到我方」三列表
- 写入 Google Sheets → 见技能 `google-sheets-service-account-delivery`

## 相关技能

- `fb-ad-library-competitor-teardown` — 先找到同行广告主与其落地页
- `info-product-fb-monetization-teardown` — 看变现结构与后端（联盟/订阅/DFY）
- `google-sheets-service-account-delivery` — 把结果写成交付表
- `ad-operator-offer-evaluation` — 评估「要不要接这个盘的投放岗」
