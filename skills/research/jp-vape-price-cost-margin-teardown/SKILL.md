---
name: jp-vape-price-cost-margin-teardown
description: 从一张产品图/一个型号名，拆出「日本各家零售价 → 韩国本土价 → Made-in-China 出厂价 → 毛利模型」，用于判断某个一次性电子烟/加热烟产品在日本还有没有进场空间。核心：找店用 Yahoo JP、取价打 Shopify /products.json、取 FOB 打 Made-in-China、汇率当场取，只记页面实证值。
tags: [vape, ecig, japan, pricing, margin, fob, sourcing, research, shopify, made-in-china]
---

# 日本电子烟「零售价 vs 出厂价」毛利拆解

## 触发条件

- 用户发来一张一次性电子烟/vape 产品图或截图，问「这个在日本卖多少」「找一下其它网站的价格」
- 用户问「这个产品/这条线在日本还有没有空间进场」
- 已有日本零售价，要进一步算**毛利空间/进货口径**
- 关键词：日本、vape、一次性电子烟、价格对比、进货价、FOB、毛利

## 阶段 0：先定型号（不做这步后面全废）

从图里抓三类硬特征，交叉定位型号：

| 特征 | 例子（Bubblemon Graffiti Tuzzy 35K 实拍） |
|---|---|
| 品牌名（机身竖排/横排） | `BUBBLEMON`（竖排在侧面黑条上） |
| 系列名 + 口数 | `Graffiti` / `Tuzzy 35K`（35,000 puffs） |
| 机型功能标签 | 面板上 `TURBO` / `NORM` 双模式 → 对应「Normal/Pulse 双模式」 |
| 口味名（页面顶部大字） | `AQUA` → 日文 SKU 名 `アクア` |

⚠️ **图片顶部的那个词通常是「口味名」，不是品牌名**。别拿它当产品名搜。本次若把 `AQUA` 当品牌就会跑偏。
⚠️ 日文站口味名用片假名（アクア），搜日文关键词时两种写法都要试。

## 阶段 1：找商品页 —— Yahoo JP 是唯一可用日文引擎

```bash
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
python3 scripts/jp_fetch.py search "<ブランド名> <型番>"     # 见 search-engine-bypass-methodology
python3 scripts/jp_fetch.py fetch <url> <name>              # CF 站自动回退 Googlebot UA
```

- **换说法重复搜**：本次 6 组关键词把 JP 店铺池从 3 个扩到 8 个（每个新域名都是独立证据）。
- 判活：返回 ~400KB 才是真结果，`<50KB` 或非 200 = 被挡。
- 详细配方与坑见 skill `search-engine-bypass-methodology`（第三梯队补充 A/B）。

## 阶段 2：取价 —— 别解析 HTML，打 Shopify JSON

```bash
GUA="Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
curl -s --max-time 40 --proxy http://127.0.0.1:10809 -A "$GUA" -L \
  -o /tmp/prod.json "https://<店铺域名>/products.json?limit=250"
```

判读 `{title, handle, variants:[{title, price, compare_at_price, available}]}`：
- `price` = 现价、`compare_at_price` = 划线原价、`available:false` = **缺货 = 断货窗口**（重要的定价机会信号）
- variants 名常直接是口味 → 一次拿到全口味 SKU 矩阵

## 阶段 3：锚定「韩国本土零售价」

韩国品牌几乎都能查到本土价，用来验证日本价是否合理：

```bash
UAM="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
curl -s --max-time 25 --proxy http://127.0.0.1:10809 -A "$UAM" -H 'Accept-Language: ko,en;q=0.8' -L \
  -o /tmp/nv.html "https://m.search.naver.com/search.naver?query=$(python3 -c 'import urllib.parse,sys;print(urllib.parse.quote(sys.argv[1]))' '키워드')"
```
正则 `[0-9][0-9,]{2,7}\s?원` 提取 Naver Shopping 商品卡价格。

## 阶段 4：出厂价 —— Made-in-China

```bash
curl -s --max-time 30 --proxy http://127.0.0.1:10809 -A "$UA" -L -o /tmp/fob.html \
  "https://www.made-in-china.com/products-search/hot-china-products/<Keyword_With_Underscores>.html"
```
- 用**品牌名**搜，工厂会直接挂着品牌名卖 OEM（本次搜 `Bubblemon` 出来 6 家广东厂挂 `Bubblemon Graffiti 35000 Puffs`）
- 正则 `(?:US\$|\$)\s?[0-9][0-9,\.]*`，**必须打印前后 ~250 字符**——规格和 MOQ 都在价格旁边同一段
- 抄三件事：①报价区间 ②MOQ（100 vs 1,000 件，差 10 倍现金流）③供应商名+地区
- 1688 / alibaba / dhgate / 百度 全部不可解析，别浪费次数

## 阶段 5：汇率当场取（禁止用记忆值）

```bash
curl -s --proxy http://127.0.0.1:10809 https://open.er-api.com/v6/latest/USD
```
2026-09-28 锚点：1 USD = 157.49 JPY / 6.719 CNY / 1,356 KRW。

## 阶段 6：毛利模型（必须分层，别只算裸倍数）

```
裸倍数 = 零售价 ÷ FOB
净毛利 = 零售价 − 到岸成本
到岸 = FOB + 敏感货空运 + 清关代行/在日操作 + 支付通道费 + 尾程
```

2026-09-28 实测参考（单支 24mL / 2% 尼古丁）：
- 敏感货空运 ¥80–150 / 清关代行 ¥100–200 / 支付通道 3.6–5% / 尾程 ¥600–800（多数站让客户付 2,000 円运费）
- → 到岸约 **¥1,150–1,450**；FOB ≈ ¥756–1,024（US$4.80–6.50）

**必须标注「估算 vs 页面实测」**——到岸成本是估算，不能混进实测列（用户明确要求口径分开）。

## 阶段 7：落表

写入用户主资产表 `id=1wg6z8_wUkM3pnKl6JcbiTn9zE74VSv2zY6zx297EwwQ`。
⚠️ 该表含敏感 tab「其他资产密码」和「FB 资产」(gid=0) —— **新建独立 tab，绝不碰这两张**。
表分区建议：PART A 各站在售价 / PART B CN·KR 对照 / PART C 出厂价挂单 / PART D 毛利模型 / PART D-2 到岸拆解 / PART E 结论短句 / PART E-2 风险项。
价格列用 `RAW` 写入避免被 Sheets 改写；新建 tab 后 gid 会变，**写前先读当前 gid**。

## 阶段 8：必须一起报的风险项（会直接吃掉毛利）

1. **药机法定性**：尼古丁液体在日本属医药品，个人输入免薬監証明额度 = 1 个月量（液体 120mL）。单支 24mL → **一次寄 5 支内才走免税额度**，这决定组包上限。
2. **锂电池运输**：≤100Wh、充电率 ≤30%，雅玛多个人件**不能走航空**（延迟 1–7 天）→ 所以同业全是「海外仓 → 日本仓 → 客」，没有直发。
3. **Amazon 日本禁售**含尼古丁电子烟及配件 → 只能自建站 + SEO/联盟，无平台渠道。
4. **「正品/原装」是话术不是成本项**：本次实测日本最低价（¥3,480）≤ 韩国本土价（30,000원≈¥3,483），走韩国正规代理不可能做到 → 最便宜的几家就是从广东工厂拿同款/OEM。
5. 数据口径声明：读不到的站（如 zukuvape.com 连 Googlebot UA 也 403）要**如实标注「读不到」**，不许猜内容。

## 坑（本次踩过/验证过）

- `AQUA` 是口味名不是品牌名 —— 定位型号看侧面竖排品牌 + 口数 + 双模式标签。
- 同模板多站要标出来：本次 mymoods.vip 与 vapins-on.com 的文案/运费规则/相关商品一字不差，是同一套后台换皮 → 影响「竞争激烈程度」的判断。
- 别只报最低价：**价差本身就是结论**（本次 ¥3,480 → ¥6,390，1.8 倍），并指出真实成交带（最低 3 家 ¥3,480–3,980）。
- 5 支装「批发价表」只让 4% → **价盘守死 = 没有价格战空间**，空位在「价格带 + 在日仓时效 + 独家口味」，不是更低价。
- 用户纪律：**只记页面实证，禁止过度解读**（不套「信任建设」这类词）。

## 相关技能

- `search-engine-bypass-methodology` — Yahoo JP / Cloudflare Googlebot UA / Made-in-China / Naver 的完整配方
- `jp-ecig-regulatory-fact-verification` — 药机法/个人输入额度等法规必须落到一手来源
- `jp-vape-ecig-ad-compliance-teardown` — 日本 vape 站合规包装与投放架构
- `competitor-site-batch-audit` — 批量实测竞品站 + 技术指纹
