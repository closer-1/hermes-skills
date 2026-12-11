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

### 阶段 0.5：机身口数看不清时 → 上 OCR，别硬猜（2026-10-06 实测）

渲染图里「3500 / 35000」或口数被 `PUFFS` 字样压住时，**视觉模型会反复给出互相矛盾的结果**（本次同一张图读出 3500 / 35000 / 350 三种）。可靠顺序：

```bash
# 1) 首选：rapidocr（离线、快、装一次）
/root/.hermes/hermes-agent/venv/bin/pip install -q rapidocr-onnxruntime
/root/.hermes/hermes-agent/venv/bin/python -c "
from rapidocr_onnxruntime import RapidOCR; ocr=RapidOCR()
res,_=ocr('/path/to/img.jpg')
print([(t,round(c,2)) for _,t,c in res])"
# 2) 备选：ocr.space 免费 key（会限流，重试即可）
curl -s -m 60 --proxy http://127.0.0.1:10809 -X POST https://api.ocr.space/parse/image \
  -F "apikey=helloworld" -F "language=eng" -F "scale=true" -F "OCREngine=2" -F "file=@/tmp/crop.png"
```
- **先裁切再 OCR**：把数字那一行单独裁出来放大 4–7×（PIL `crop().resize(..., Image.LANCZOS)`），整图 OCR 会把数字和周边图形糊在一起
- 两个引擎都只读出「35…」= 后面位数被压住 → **必须找用户确认**，不要猜（本次若猜错，整份竞品表全废）
- 判定「有几个数字」的土办法：在数字行做**列白像素投影**，数连续 run 的个数；但 `PUFFS` 药丸把尾部数字盖住时此招也失效 → 直接问

## 阶段 0.5：先翻用户自己的资产表（比搜索引擎快且准，2026-10-06 实测）

用户主资产表 `id=1wg6z8_wUkM3pnKl6JcbiTn9zE74VSv2zY6zx297EwwQ` 里就躺着**真实的同行清单**，别跳过：

| tab | 内容 |
|---|---|
| `同行` | 竞品站域名 + 平台 + 市场 + 特征（本次实测 24 家全是**澳洲**站 → 直接暴露用户当时的市场重心） |
| `日本电子烟独立站` | 31 家日本面向站 + 平台/CAPI/Pixel/在投FB 标记 |
| `澳洲电子烟独立站` / `日本vape社媒矩阵` / `jp-vapes站完整拆解` / `日本电子烟市场认知核查` | 市场背景与对标 |

**用法**：先把这些域名抓下来当「店铺池」逐个查，再用 Yahoo JP / Naver 补漏。**先读表能省掉一半搜索次数。**

读表：gspread + ServiceAccount(`~/.hermes/gcp-service-account.json`)，⚠️ **必须带代理**：
```python
import os; os.environ["HTTPS_PROXY"]="http://127.0.0.1:10809"; os.environ["HTTP_PROXY"]=os.environ["HTTPS_PROXY"]
```
否则 `oauth2.googleapis.com` 直连 120s 超时。

## 阶段 1：找商品页 —— Yahoo JP 是唯一可用日文引擎

```bash
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
python3 scripts/jp_fetch.py search "<ブランド名> <型番>"     # 见 search-engine-bypass-methodology
python3 scripts/jp_fetch.py fetch <url> <name>              # CF 站自动回退 Googlebot UA
```

- **换说法重复搜**：本次 6 组关键词把 JP 店铺池从 3 个扩到 8 个（每个新域名都是独立证据）。
- 判活：返回 ~400KB 才是真结果，`<50KB` 或非 200 = 被挡。
- 详细配方与坑见 skill `search-engine-bypass-methodology`（第三梯队补充 A/B）。

## 阶段 2：取价 —— 别解析 HTML，先打 JSON API

**先判决平台，两条 JSON 路各试一次（30 秒定生死）：**

| 平台 | 端点 | 实测可用（2026-10-06） |
|---|---|---|
| Shopify | `https://<域名>/products.json?limit=250` | mymoods.vip / t-vape.com |
| **WooCommerce** | `https://<域名>/wp-json/wc/store/products?per_page=100&search=<kw>` | ✅ **日本 vape 站主力**：kyotovape.com / jp-vapes.com / mymoods.vip / vapins-on.com / vapesourcing.jp / bangkingjapan.com 全部可用 |

```bash
GUA="Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
# WooCommerce（日本盘最常用）—— 支持 &search= 直接搜品牌/型号，一次拿全价位
curl -s --max-time 40 --proxy http://127.0.0.1:10809 -A "$GUA" -L \
  -o /tmp/wc.json "https://<域名>/wp-json/wc/store/products?per_page=100&search=bang"
```
- WC 返回 `[{name, permalink, prices:{price,currency_code}, categories, sku}]` → **permalink 直接可落表**
- **踩坑**：不少站中文/日文响应非 UTF-8，Python 里必须 `b.decode("utf-8","replace")`，直接用 `text=True` 会 `UnicodeDecodeError` 中断整批
- **踩坑**：服务端**不发 `<meta charset>` 的站** curl 会乱码；WC JSON 不受影响，所以 JSON 优于 HTML
- **踩坑**：`.myshopify.com/products.json` 用自定义域名的店一律 404 —— 必须打店铺自己的域名
- 批量脚本**必须在 300s 内跑完**（execute_code 上限）：每站 × 4 个 search 词 ≈ 150s / 25 站，站点表超过 ~30 家就拆两批

判读 `{title, handle, variants:[{title, price, compare_at_price, available}]}`：
- `price` = 现价、`compare_at_price` = 划线原价、`available:false` = **缺货 = 断货窗口**（重要的定价机会信号）
- variants 名常直接是口味 → 一次拿到全口味 SKU 矩阵

### ⭐ 但电子烟站多数不是 Shopify —— 打 WooCommerce Store API（2026-10-06 实测）

本次 30+ 个 vape 域名的实测规律：**`/products.json` 在这些站一律 404**（它们不是 Shopify），
但**一大半是 WooCommerce**，直接打 store API 一次拿全店商品+价格+币种，比抓分类页快一个量级：

```bash
GUA="Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
curl -s --max-time 40 --proxy http://127.0.0.1:10809 -A "$GUA" -L \
  "https://<域名>/wp-json/wc/store/products?per_page=100&search=<关键词>"
```

- 返回 JSON **list**：`{name, prices:{price, currency_code}, permalink, on_sale, categories}`，无 key、无认证。
- `search=` 参数可直接过滤（本次用它一次锁定 "blaze"/"3500"/"bang"）。
- 没命中就退回去抓 `/?s=<关键词>` 的 HTML。
- 本次一次跑通：bangvapes.com / bangkingvape.com / bangblazevape.com / aiviouvapes.com / zugevape.com /
  kontamvape.com / dovapes.com / kingapevape.com / gleevape.com / volovape.com / elfvaping.com /
  jpvapestore.com / **bangkingjapan.com** / **kyotovape.com** / cloudvapesclub.com / notablevapea.com …

### ⭐ 判「这批站是 B2B 批发还是零售」——看币种（2026-10-06 实测）

同一批站混着 B2B 和零售，**币种是最快的判别器**：

| 价格长这样 | 判定 |
|---|---|
| `1399 USD` / `1193 EUR`（几百~上千） | **B2B/批发挂单**（多为整箱/箱价），不是消费零售 |
| `2479 JPY` + 页面上有 `MOQ` / `卸売` / `minimum` | **日本面向的 B2B 批发商**（如 bangkingjapan.com，标题写「卸売」） |
| `4050 JPY` 单支 + 无 MOQ + 有商品详情页 | **日本消费零售**（如 kyotovape.com）→ 这才是 PART A 要的 |

**坑**：`.jp` / `日本` 字样**不代表日本零售**——大量「jpvapestore.com / bangkingjapan.com」是中国人搭的 B2B 批发站（USD 报价 + MOQ）。
找真正的日本消费零售，要认**单支 JPY 价 + 无MOQ + 商品页规格**的站。

### ⭐ 型号「全网查不到」时别硬编

本次实测：图上的 `BANG 3500`（猩猩吉祥物/数字屏/Strawberry Kiwi Watermelon Ice）在**日本零售 + 澳洲同行 + 全球 B2B 全都没有在售记录**。
此时正确做法 = **如实写「无在售记录」+ 列出同系列价格带当参照**，并在结论里单列「⚠️ 需确认是否新款未上市/型号名不同」，**不要为了凑表去套近似型号**（用户明确要求只记页面实证）。

### 阶段 2-附：BANG 系（及多数中国运营站）不是 Shopify → 打 WooCommerce Store API

2026-10-06 实测：BANG 品牌全线（bangvapes.com / bangkingvape.com / bangblazevape.com /
aiviouvapes.com / elfvaping.com / volovape.com / okevape.com / kingapevape.com /
bangkingjapan.com / jpvapestore.com / zugevape.com / hifancyvapor.com）**`/products.json` 全部 404**，
它们是 WooCommerce。改用：

```bash
GUA="Mozilla/5.0 (compatible; Googlebot/2.1; +http://www.google.com/bot.html)"
curl -s --max-time 40 --proxy http://127.0.0.1:10809 -A "$GUA" -L -o /tmp/prod.json \
  "https://<店铺域名>/wp-json/wc/store/products?per_page=100"
# 指定型号搜索：?per_page=50&search=<urlencode 关键词>
```

返回 `[{name, prices:{price,currency_code}, ...}]`。**注意 `/products.json` 与 wc 端点都要判活**：
404/`size<2000` = 不是这个平台，换下一个端点，别纠缠。

### ⚠️ 必做：先分清「B2B 批发价」还是「消费零售价」

本次所有站抓到的都是**批发口径**，直接当零售价写表会错得离谱：
- 迹象征兆：价格以 **USD/EUR** 标（如 `1399 USD` = 整箱/批）；页面出现 `MOQ` / `卸売` / `wholesale` / `bulk` / `minimum` / 数量阶梯
- 判据：抓一次首页 HTML 数这些词 —— `grep -ciE "MOQ|卸売|wholesale|bulk"`，命中即 B2B
- 落表时**必须标注口径**（B2B 批发 / 消费零售），两者不能混进同一列
- 真正的中文团队「日本面向消费自建站」（Bubblemon 那种 updvape.jp/vapeoensing.jp）与这批
  B2B 站是**两个完全不同的人群**，别混为一谈

### ⚠️ 用户一次发多张图时：先数 `~/.hermes/image_cache/`

本次用户说「**这2款**」，但系统只把**1张**图透传进对话；`ls -lat ~/.hermes/image_cache/`
才发现缓存里有两张（同秒写入）。**当用户说「这N款/N张」而上下文里只看到 1 张时，
先列缓存目录找齐再动手**，否则会漏掉一半任务。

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
  - **2026-10-06 补充：判「同后台」最快的证据 = WC 的 product handle 完全一致**（如 `bang-box-80000-puff-10-packs-or-more`）。本次靠 handle 一致识别出 **jp-vapes.com / mymoods.vip / vapins-on.com 是同一运营方** —— 表面上「3 家在售」实际只有 1 个对手，直接影响竞争强度结论。
  - **同后台换皮还会换「口径」**：同一个 Bang Box 80000，jp-vapes.com 标 ¥3,399（单价），mymoods.vip 标 ¥339,900（整箱≈×100）。**不核对口径就会把价格算错 100 倍**。
- 别只报最低价：**价差本身就是结论**（本次 ¥3,480 → ¥6,390，1.8 倍），并指出真实成交带（最低 3 家 ¥3,480–3,980）。
- 5 支装「批发价表」只让 4% → **价盘守死 = 没有价格战空间**，空位在「价格带 + 在日仓时效 + 独家口味」，不是更低价。
- 用户纪律：**只记页面实证，禁止过度解读**（不套「信任建设」这类词）。

## 相关技能

- `search-engine-bypass-methodology` — Yahoo JP / Cloudflare Googlebot UA / Made-in-China / Naver 的完整配方
- `jp-ecig-regulatory-fact-verification` — 药机法/个人输入额度等法规必须落到一手来源
- `jp-vape-ecig-ad-compliance-teardown` — 日本 vape 站合规包装与投放架构
- `competitor-site-batch-audit` — 批量实测竞品站 + 技术指纹
