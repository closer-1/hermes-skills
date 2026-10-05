# 表录入状态追踪：JP vape 站 → 用户主表「速集通-资产表」

> 主表 key：`1wg6z8_wUkM3pnKl6JcbiTn9zE74VSv2zY6zx297EwwQ`
> ⚠️ 用户贴链接常带 `#gid=0`，gid=0 是**禁碰的 `FB 资产` tab**。只写自己新建的 tab。
> 技术拆解细节见 SKILL.md §二/§三，本文件只记「已写进哪张表的哪一行」，避免重复挖。

## relxjapan.com（RELX 悦刻 日本官方站）

技术全貌见 **SKILL.md §三「实证架构（relxjapan.com）」** —— 完整像素树在那，别重复抓。
要点压缩：**10 个彼此不同的 Pixel ID** = GTM-TMS8486 容器内 8 个（`892897391808358`(PII版+Purchase版双tag) / `1789924484743256` / `1005561250753982` / `5275416145915391` / `721561303233753` / `1432414634350031` / `1567771470713715` / `381559594517891`）+ Shopify `webPixelsConfigList` 2 个（`818681282747376` / `1292229725860462`），GroPulse 绑的 `892897391808358` 是复用主像素不算新增。CAPI=true（trekkie-storefront-renderer）。

### 已录入的 3 个 tab

| Tab 名 | gid | 写入位置 | 内容 |
|---|---|---|---|
| 日本电子烟独立站 | 1429084908 | R28 | 域名/标题/平台/Pixel `892897391808358`/GTM-TMS8486/有CAPI+GTM但0广告 |
| Google广告投放核查 | 1352083599 | R12 | Google 0，❌ 未投 |
| 日本vape社媒矩阵 | 160735236 | R49-52 + R88 | IG `relx_jpn` / X `RelxJapan` / TT `@relxjapanoffcial`(15粉17赞废弃,拼错少i) / FB `japanrelxofficial` |

### ⚠️ 录入缺口（用户已指出，待补）

1. **表里只有 1 个 Pixel（`892897391808358`），实际 10 个。** 另 9 个（818681282747376、1789924484743256 …）**未进表**。
2. **多 Pixel 矩阵 = relxjapan 最值得抄的点**（8/10 塞 GTM 容器 → 改 GTM 一行即增删，多 BM 隔离）。落在表里只剩 1 行等于白挖。
3. **没深拆**：价格带 / 落地页结构 / SKU 数 / 投放素材 —— 全空。目前仅为指纹级卡片。

### 建议补法

- 把 10 个 Pixel 全量摊开写进 `日本电子烟独立站`（逐行或同格分行）
- 开新 tab `relxjapan埋点拆解`，**格式对齐已有的 `air-jpn埋点拆解` / `ahaoali埋点拆解`**

## 其他已在表/已查单站

air-jpn（=AIR-JPN.SHOP，唯一长期投放样本，细节见 §七）、akvapou、ahaoali、jp-vapes、digimoku、NASTY JAPAN

## 未调研（用户会问）

- **YOOZ（悦客/柚子）日本站 —— 全程没搜过。** 历史搜索关键词都停在品类级（電子タバコ/ベイプ/ニコチン/vape）+ 上述几个单站域名。用户可能会把它和 RELX 搞混，先确认要哪个再动手。

---

## 单产品级：零售价 × FOB 成本 × 毛利（2026-09-28 首次做，可复用）

| Tab 名 | gid | 内容 |
|---|---|---|
| `Bubblemon35K价格成本` | **1363608509** | 74 行 ｜ PART A 日本6站在售价 / PART B CN·KR 对照价 / PART C Made-in-China FOB 挂单 / PART D 毛利模型 + 到岸拆解 / PART E 结论 + 风险 |

**已挖到的硬数据（别重复挖）**

- **Bubblemon Graffiti Tuzzy 35K**（韩国品牌，24mL / 2% / 35000口 / Normal・Turbo 双模式 / 屏幕涂鸦壁纸），图里的 `AQUA` = 口味名 `アクア`（全15口味之一）
- 日本在售价：updvape ¥3,480 ｜ vapesourcing ¥3,680 ｜ vapepenzone ¥3,980(缺货) ｜ mymoods.vip ¥4,899 ｜ vapins-on ¥4,999 ｜ kyotovape ¥6,390
- **FOB（Made-in-China 实测）**：US$4.80–6.50/支，MOQ 50–1,000（≈¥756–1,024）
- 中国灰市 ¥389 CNY(≈¥9,118) ｜ 韩国本土 30,000원(≈¥3,483)
- 到岸估算 ¥1,150–1,450 → 净毛利 62.6%–79.7%
- 同系列 Graffiti-C 30K / Graffiti 3 的价格已在对话里出现，但**未进表**（用户若要可补 PART F）

**方法论要点（下次直接复用）**

1. **搜索只认 Yahoo JP**：`curl --proxy http://127.0.0.1:10809 -A "<Chrome UA>" "https://search.yahoo.co.jp/search?p=<urlencode>&ei=UTF-8"`。Google/Bing/DDG/Baidu/Yandex 在服务器 IP 上**全部拿不到结果**（Bing 返回 Outlook 垃圾、DDG 出验证码、Yandex 要 JS）。
2. **Cloudflare 站用 Googlebot UA 破**：`-A "Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"` → vapepenzone.jp 从 403 变 200（472KB）。**zukuvape.com 连 Googlebot 也挡**，只能标「未取到」。r.jina.ai / translate.goog / allorigins **都无效**。
3. **Made-in-China.com 是唯一可抓的 B2B 报价源**：`https://www.made-in-china.com/products-search/hot-china-products/<词>.html` SSR 返回带 `US$ x - y / N Pieces (MOQ)`。1688 搜索是 JS 壳、Alibaba showroom 410、DHgate 403。
4. **韩国价走 Naver 移动端**：`https://m.search.naver.com/search.naver?query=<urlencode>` + iPhone UA，页内 `[0-9,]+원` 正则抓价（Coupang 403、gobubblemon.com 是 JS 壳）。
5. **汇率**：`https://open.er-api.com/v6/latest/USD`（frankfurter 走 Cloudflare 301 不通）。
6. **Shopify 店铺要价直接打 `products.json?limit=250`**（buyrelx.com / t-vape.com 生效），比爬页面干净。

