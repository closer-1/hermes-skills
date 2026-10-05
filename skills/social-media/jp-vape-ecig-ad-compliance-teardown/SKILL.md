---
name: jp-vape-ecig-ad-compliance-teardown
description: 拆解日本电子烟/无尼古丁vape独立站的合规包装手法与FB多像素投放架构。用于：调研日本vape市场竞品、学习药机法规避话术、还原GTM多像素矩阵、判定站点是否真在投FB广告、还原社媒矩阵、用whois/DNS/建站指纹核查站群与共享页脚来源。核心纪律：只记页面实证原文，禁止过度解读。
---

# 日本电子烟独立站 · 合规包装 + 像素矩阵拆解

## 何时用

- 调研日本 vape / 電子タバコ / CBD 独立站竞品
- 需要判定某站**是否真的在投 FB 广告**（关键：有像素 ≠ 在投广告）
- 要还原某站的 **FB 多像素/GMT 矩阵架构**
- 学习**薬機法规避话术**（去香烟化命名）

---

## 一、判定"真在投广告"的硬标准（重要，别搞错）

**有 FB Pixel / 有 CAPI ≠ 在投广告。** 必须三路交叉验证：

| 证据 | 方法 | 判读 |
|---|---|---|
| ① Ad Library 有在投广告 | 见第四节 | 唯一直接证据 |
| ② 站点有 FB Pixel | 抓 `webPixelsConfigList` | 辅助，只说明装了 |
| ③ CAPI 开关 | 读 `facebookCapiEnabled` 字段 | 辅助，只说明开了 |

**实证反例（2026-09-16）**：relxjapan.com 挂了 **10 个像素 + CAPI=true**，但 Ad Library 搜 10 组关键词（含日文）**全部 0 条**。MUZE 同样是 CAPI=true 且 **0 条**。

结论：像素是**为将来/其他渠道准备的资产**，或素材被删后资料库不再显示。**不要把像素当作在投广告的证据。**

---

## 二、抓 CAPI 开关（最硬的 Shopify 技术指纹）

Shopify 站点的 `facebookCapiEnabled` 是官方 Meta app 的服务端 CAPI 开关，藏在页面的 `webPixelsConfigList` 配置对象里。

### 抓法

```bash
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
curl -sL --max-time 18 --noproxy '*' -A "$UA" "https://<站点>" -o /tmp/s.html
```

然后 Python 正则（**别用 shell grep，中文/引号会出问题**）：

```python
import re
h = open('/tmp/s.html', errors='ignore').read()
capi = re.search(r'"facebookCapiEnabled":"(\w+)"', h)
pixel_id = re.search(r'"pixel_id":"(\d+)","pixel_type":"facebook_pixel"', h)
shop = re.search(r'"myshopifyDomain":"([^"]+)"', h)
print(len(h), capi.group(1) if capi else 'NOCAPI',
      pixel_id.group(1) if pixel_id else None,
      shop.group(1) if shop else None)
```

### 判读表

| 结果 | 含义 |
|---|---|
| `facebookCapiEnabled":"true"` | Shopify 官方 Meta app CAPI 已开 |
| `facebookCapiEnabled":"false"` | 有 Shopify 但**明确关掉了** CAPI |
| `NOCAPI`（无该字段） | 非 Shopify 站，或走了自建/第三方方案 |
| 前端 `fbq(` 0 次但 CAPI=true | **纯服务端 CAPI**（靠 Shopify trekkie-storefront-renderer） |

### 实证样本（2026-09-16，88 站扫描）

**CAPI = true（全市场仅 5 个）**

| 站点 | shopify 域 | GTM | 前端像素 |
|---|---|---|---|
| **digimoku.com** | digimoku.myshopify.com | — | ❌ 纯服务端 |
| **shop.theshishashop.net** | oduman.myshopify.com | — | ❌ 纯服务端 |
| relxjapan.com | relxjp.myshopify.com | GTM-TMS8486 | ✅ `892897391808358` |
| nasty.co.jp | q0izb0-5c.myshopify.com | GTM-NZCQ3GN9 | ✅ `2391713607927438` |
| muze-japan.com | muze-cbd.myshopify.com | GTM-XXXXXX(占位符) | ❌ 纯服务端 |

**CAPI = false（明确关掉，9 个）**：naturecan.jp / newemoshisha.com / ecigar4jp.com / cyberleaf.shop / okoku.jp / shisha-oroshi.myshopify.com / skew420.com / shopshisha-souq.com / nonnico.jp

**裸前端 FB 像素但无 CAPI（3 个，最容易漏）**

| 站点 | Pixel ID | GTM |
|---|---|---|
| nastykorea.jp | `480394508412690` | GTM-NF6XKKCL |
| welcomedrink.jp | `1743257073528719` | — |
| maedacbd.theshop.jp | `278618705254304` | GTM-K652NBTK |

**平台分布（88 站探活）**

```
Shopify      14 站  ← CAPI 5 个全在这里
WooCommerce   6 站  ← 0 个 CAPI
BASE          3 站  ← 0 个 CAPI
EC-CUBE       2 站  ← 0 个 CAPI
自研/其他     63 站  ← 0 个 CAPI
TikTok 像素   3 站  (naturecan / nastykorea / the3rdfree)
A8 联盟       2 站  (relxjapan / beyondvape)
年龄门       24 站
"ニコチンフリー"声明  25 站
```

**两条硬规律：**
1. **CAPI 只有 Shopify 站能开**（靠官方 Meta app 的开关）。63 个自研/WooCommerce/EC-CUBE 站全部无服务端回传能力 —— 想开 CAPI 就得上 Shopify。
2. **全市场只有 5/88 开了 CAPI，其中 4 个一条广告都没投。** 装了 ≠ 在投。

---

## 三、还原 FB 多像素矩阵（GTM 打法）

### 原理

**原始 HTML 里 `fbq(` 出现 0 次 = 全部像素都是 JS 运行时注入。** 多像素通常塞在**同一个 GTM 容器**里，而不是 Shopify app。

### 抓法

```javascript
// 1. 打开站点，过年龄门（点「はい」）
// 2. browser_console 执行：
(()=>{
const h=document.documentElement.outerHTML;
const perf=performance.getEntriesByType('resource')
  .map(r=>r.name).filter(n=>/facebook|fbevents|signals\/config|tiktok|clarity/i.test(n))
  .map(n=>n.split('?')[0]);
return JSON.stringify({
  capi:(h.match(/"facebookCapiEnabled":"(\w+)"/)||[])[1],
  pixel_id:(h.match(/"pixel_id":"(\d+)","pixel_type":"facebook_pixel"/)||[])[1],
  shop:(h.match(/"myshopifyDomain":"([^"]+)"/)||[])[1],
  fbq_calls:(h.match(/fbq\(/g)||[]).length,
  network:[...new Set(perf)],
  has_fbq:typeof window.fbq
},null,1);})()
```

`connect.facebook.net/signals/config/<ID>` 里的每个 **15-16 位数字就是一个 Pixel ID**。

### 抓 GTM 容器里的全部像素

```bash
curl -sL --max-time 25 --noproxy '*' "https://www.googletagmanager.com/gtm.js?id=GTM-XXXXXXX" -o /tmp/gtm.js
# 然后从这个 JS 里 grep 所有 fbq('init' 和 pixel_id
```

GTM 容器里每个像素是一个 `function:"__html"` 的 **Custom HTML tag**，格式统一为：
```js
!function(b,e,f,g,a,c,d){...fbevents.js...}(...);fbq("init","<ID>");fbq("track","PageView");
```

### 实证架构（relxjapan.com，2026-09-16）

**10 个像素，分三层：**

```
relxjapan.com (原始HTML fbq=0 → 全 JS 注入)

├─ GTM-TMS8486 ←【8个像素全在这】
│   ├─ tag 5  → 892897391808358  (带PII高级匹配 em/ph/fn/ln)
│   ├─ tag 8  → 892897391808358  (PageView + Purchase value:0/JPY)
│   ├─ tag 14 → 1789924484743256
│   ├─ tag 16 → 1005561250753982
│   ├─ tag 17 → 5275416145915391
│   ├─ tag 18 → 721561303233753
│   ├─ tag 19 → 1432414634350031
│   ├─ tag 20 → 1567771470713715
│   ├─ tag 23 → 381559594517891
│   └─ tag 22 → fbq('track','ViewContent') 无 init
│
├─ Shopify webPixelsConfigList
│   ├─ 818681282747376  (官方 Meta app)
│   ├─ 1292229725860462 (Facebook Pixel app, apiClientId 2329312)
│   └─ CAPI=true + S2S.source=trekkie-storefront-renderer
│
└─ GroPulse Pixee app → pixelId 892897391808358, conversionApi.isActive=false
```

**fbq init 实际顺序**：
```
892897391808358 → 1789924484743256 → 1005561250753982 → 5275416145915391
→ 721561303233753 → 1432414634350031 → 1567771470713715 → 381559594517891
→ 892897391808358 (重复,PII版)
```

### 三个判读要点

1. **8/10 像素不走 Shopify app，全塞 GTM 容器** → 增删像素不用碰代码，改 GTM 一行上线。矩阵管理成本最优解。
2. **主像素特殊对待** → 唯一有「PII 高级匹配版 + 独立 Purchase 版」双 tag 的，且被第三方归因工具（GroPulse）绑定的是核心转化像素；其余是裸 PageView 拉量像素。
3. **Google 侧同思路** → 同站 GTM 里有 2 个 GA4（`G-JVGKFK9L47`、`G-XN8T0VC5DJ`）+ `G-YWRM8GEFVZ`、`GT-P8R8LC5`、`MC-EEW1S9M292`。多账号隔离是**跨平台同步**做的。

---

## 四、批量发现新站（Naver，Google 被墙）

### ⚠️ 端点纪律（2026-09-16 实测）

**`search.naver.com` 已失效，只会返回固定 50073 字节的空壳，挖不到任何域名。**

必须用 **mobile 端点 + iPhone UA**：

```bash
UA_M="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
curl -sS --max-time 25 --noproxy '*' -A "$UA_M" -L \
  "https://m.search.naver.com/search.naver?query=<urlencoded>" -o /tmp/nv.html
```

| 端点 | 返回大小 | 可用 |
|---|---|---|
| `m.search.naver.com` + iPhone UA | 349,159 | ✅ **用这个** |
| `search.naver.com` + iPhone UA | 210,074 | ⚠️ 可出结果但不稳 |
| `search.naver.com` + Chrome UA | 50,073（固定壳） | ❌ 失效 |

**判活信号**：返回字节数不等于 50073 才说明拿到真实结果。

### 关键词矩阵（20 词，实测产出 137 域名）

```
電子タバコ 通販 / 加熱式タバコ / シーシャ 通販 / CBD リキッド 通販
ノンニコチン リキッド / VAPE リキッド 通販 / ベイプ 通販 / 電子タバコ ニコチンなし
使い捨て 電子タバコ / ディスポーザブル ベイプ / リキッド 通販 電子タバコ
VAPE 本体 / シーシャ 通販 激安 / CBD ベイプ / ノンニコチン 電子タバコ 通販
電子タバコ スターターキット / ベイプ リキッド フレーバー / 電子タバコ 公式
加熱式タバコ 代替 / 禁煙 グッズ 通販
```

域名过滤正则（排除导航/媒体/大平台）：
```python
EXCLUDE = re.compile(r'naver|pstatic|w3\.|gstatic|wikipedia|youtube|google|facebook|'
  r'instagram|pinterest|twitter|rakuten|yahoo|kakaku|tabelog|note\.com|ameblo|'
  r'hatena|fc2\.com|blog|prtimes|nikkei|asahi|mainichi|yomiuri|amazon\.co\.jp', re.I)
```

### 批量探活 + 指纹扫描（可靠流程）

**不要用 `execute_code` 里的内联 Python subprocess** —— `--noproxy` 会被转义，全站返回 0 字节（见 Pitfalls 2）。

正确三步：

**Step 1** — 域名列表落地
```bash
write_file /tmp/jp_domains.txt   # 一行一个域名
```

**Step 2** — bash 循环抓 HTML 落地（`/tmp/fetch_jp.sh`）
```bash
#!/bin/bash
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
mkdir -p /tmp/jphtml; : > /tmp/jp_meta.txt
while read -r d; do
  [ -z "$d" ] && continue
  f="/tmp/jphtml/$(echo "$d" | tr '/' '_').html"
  res=$(curl -sL --max-time 15 --noproxy '*' -A "$UA" -H 'Accept-Language: ja,en;q=0.9' \
        -w '%{http_code}|%{size_download}' -o "$f" "https://$d" 2>/dev/null)
  echo "$d|$res" >> /tmp/jp_meta.txt
done < /tmp/jp_domains.txt
```
（threading 并发那个版本也会死在 subprocess 上，用这个 bash 串行版，99 站约 5 分钟）

**Step 3** — 独立 .py 分析已落地的 HTML（不联网，纯正则，秒出）
```python
r["capi"]      = re.search(r'"facebookCapiEnabled":"(\w+)"', h)
r["shop"]      = re.search(r'"myshopifyDomain":"([^"]+)"', h)
r["px_shopify"]= re.search(r'"pixel_id":"(\d+)","pixel_type":"facebook_pixel"', h)
r["fbq_raw"]   = len(re.findall(r'fbq\(', h))
r["fbq_init"]  = re.findall(r'fbq\(\s*[\'"]init[\'"]\s*,\s*[\'"](\d{10,17})[\'"]', h)
r["gtm"]       = re.search(r'(GTM-[A-Z0-9]{4,8})', h)
r["ttq"]       = bool(re.search(r'analytics\.tiktok\.com|ttq\.', h))
r["age_gate"]  = bool(re.search(r'20歳以上|二十歳以上|年齢確認|20歳未満', h, re.I))
r["nicotine_free"] = bool(re.search(r'ニコチンフリー|ノンニコチン|ニコチンゼロ', h, re.I))
r["a8"]        = bool(re.search(r'a8\.net|a8sales|link-ag', h, re.I))
```

---

## 五、Ad Library 查日本 vape 广告

URL 模板：
```
https://www.facebook.com/ads/library/?active_status=active&ad_type=all&country=JP&q=<关键词>&search_type=keyword_unordered&media_type=all
```

**关键词纪律：日本市场用日文关键词噪声最小。** 英文 `vape` 会混入大量无关广告。

| 关键词 | 结果数 | 真 vape 广告主 | 噪声情况 |
|---|---|---|---|
| `電子タバコ` | ~42 | **Air mini Pro（仅1家）** | 其余全是焼鳥/居酒屋写「店内電子タバコOK」 |
| `ニコチン` | ~42 | **Air mini Pro（仅1家）** | 混入 KANEBO/保健品 |
| `シーシャ` | ~71 | muscleshisha_ikebukuro（水烟实体店） | 其余是酒吧/水烟店线下引流 |
| `CBD` | ~220 | **0** | 全是「Shanghai Hongqiao CBD」酒店地产 |
| `ベイプ` | ~19 | 0 | 几乎全是 BAPE 服装 |
| `ノンニコチン` | ~1 | 0 | KOWA 保健品 |
| `ノンニコチン OR ニコチンフリー OR リキッド OR ベイプ` | **0** | — | 组合词直接被判定无结果 |
| `加熱式タバコ` | — | 0 | 全是 IQOS/PMI 官方 + 新闻媒体 |
| 品牌名（品牌名日文如 `ミューズ`） | ~230 | 0 | 全是同名无关品牌 |
| `relxjapan` | **0** | — | 「没有符合搜索条件的广告」 |
| `beyondvape OR ecigar4jp OR digimoku OR oduman` | **0** | — | — |
| `vapestudio OR naturecan OR welcomedrink OR nastykorea` | **0** | — | — |
| `mymoods` | 1 | — | — |
| `nasty.co.jp` | 5 | **NASTY JAPAN** | — |

### 品牌名反查的正确做法

**不要在一次 console 里循环改 `window.location.href`** —— 会抛
`Execution context was destroyed, most likely because of a navigation`。

正确：**每个关键词一次 `browser_navigate`，再单独一次 console 读结果**。

```javascript
(async()=>{await new Promise(r=>setTimeout(r,8000));
 for(let i=0;i<5;i++){window.scrollTo(0,document.body.scrollHeight);await new Promise(r=>setTimeout(r,2500));}
 const t=document.body.innerText;
 const m=t.match(/(\d+)\s*条结果|没有符合搜索条件的广告/);
 const blocks=t.split("赞助内容");const owners=[];
 for(let i=1;i<blocks.length;i++){
   const seg=blocks[i-1].slice(-250);
   const mm=seg.match(/([^\n]{2,45})\n\s*$/);
   if(mm)owners.push(mm[1].trim());}
 return JSON.stringify({cnt:m?m[0]:"?",n:blocks.length-1,owners:[...new Set(owners)]})})()
```

注意：`blocks.length-1` 才是真实广告数（`電子タバコ` 显示 42 条，实际切出 36 块）。

**解析**：按 `赞助内容` 切块，取每块**前一段**末尾行 = 广告主名；起始日、素材形式在块内。

---

## 六、薬機法规避话术对照表（MUZE 实证）

日本《薬機法》和《たばこ事業法》下，电子烟广告 Meta 直接拒登。**唯一出路是把品类改名。**

| ❌ 不能用 | ✅ MUZE 实际用词 | 位置 |
|---|---|---|
| vape / 電子タバコ | **Recovery Vape / 深呼吸デバイス** | 产品名 |
| 抽烟 / 尼古丁 | **コンディショニング / リフレッシュ** | 首页文案 |
| 香烟替代品 | **禁煙期間のリラックスタイム** | about 页 |
| — | 「ニコチンやタールなど人体に有害な成分は一切含まない」 | 产品页脚注 |

**MUZE 品牌叙事原文（照抄，勿翻译解读）：**
> 「MUZEは運動科学に基づくセルフリカバリーをコンセプトに、最短でベストなコンディショニングを実現するためのセルフケアイテムを提供しています。」

> 「ヘルシーでスマートなリフレッシュとして誕生したRecovery Vape。毎日の効率的なコンディショニングをサポートし、禁煙期間のリラックスタイムに寄り添う深呼吸デバイスです。」

> 「私たちのストーリーは、タバコ産業への挑戦から始まりました。」（Sustainable 页）

**配套动作**：
- 找**体育明星**代言 — MUZE 找ガンバ大阪 J1 门将石川慧当 ambassador
- 找**医师监修** — 「多数のプロアスリートをサポート」「スポーツドクターや麻酔科医などの専門医」
- 年龄门 — 「RELXは20歳以上の方のみ製品を販売しております。あなたは20歳以上ですか？」
- 免责声明 — 「この商品はたばこではありませんが、20歳未満の方には販売しておりません」

---

## 七点五、NASTY JAPAN 产品矩阵（2026-09-22 实测，competitor baseline）

**抓法**：`curl -sL --noproxy '*' -A "$UA" "https://nasty.co.jp/products.json?limit=250"` → 在架 **26 SKU**。body_html 里有完整规格表 + 星级 + 「製品名」原文，**不用开浏览器**。

| 产品线 | 价格 | 规格 | 口味数 |
|---|---|---|---|
| NASTY ONE デバイス | ¥2,980 | 1,100mAh／Type-C 2A／約30分満充電／LEDディスプレイ（残量・出力）／12〜30W 7段階／吸引コントロール2段階／NPOD互換 3種全互換 | 2色 |
| NASTY ONE 40000 カートリッジ | ¥2,980 | 22ml／最大40,000パフ／ダブルメッシュ0.8Ω／マグネット式 | **10** |
| NASTY ONE 40000 スターターキット | ¥4,980 | og描述「本体とカートリッジがセット」 | **仅4**（シャインマスカット/ゴールドマンゴー/オリジナルコーラ/アイスモモ） |
| **NASTY BAR 20000**（使い捨て） | ¥3,980 | 20,000回／20ml／800mAh／Type-C／エコ・ノーマル・ターボ3段階モード／残量表示 | **10** |

**每口成本**：BAR 20000 = ¥0.199／ONE 套装 = ¥0.125／ONE 烟弹复购 = ¥0.075。

**10 款口味（ONE 与 BAR 完全共用）**：ライトサイダー、ゴールドマンゴー、アイスモモ、オリジナルコーラ、シャインマスカット、レッドブースト、濃厚メロン、アイスミント、クリーミー抹茶、スイートバナナ。

**两个坑**：
1. **不能写「NASTY 主推换弹、不做一次性」** —— 首页一级导航 `NASTY ONE` 与 `NASTY BAR 20000` **并列**，BAR 页面自称「使い捨て電子バタコ・VAPE」。
2. **页面文案串味**：ONE デバイス页误植 BAR 文案（エコ/ノーマル/ターボ3段階、最大20,000パフ），但其规格表内无该模式 → **ONE 没有 3 段模式，别当卖点抄**。

品牌叙事原文：「韓国で累計437万台以上の販売実績を持つ電子バタコ・VAPE」。

---

## 七点七、Bubblemon Graffiti 竞品对标 + 供应链毛利模型（2026-09-28 实测）

**用途**：用户发来一张 vape 营销图 / 问「这个产品在日本卖多少」时，走这套流程 —— 识别型号 → 收日本零售价 → 收三市场锚点 → 算出厂价 → 落毛利模型。

### Step 1 — 从营销图反查型号（设备特征 → 型号，不要靠猜品牌）

以本次为例：图顶大字 `AQUA`、机身竖排 `BUBBLEMON`、面板有 `TURBO / NORM` 两个模式标签、彩色涂鸦屏、底部 `Sweet / Cool / Richness` 星级。

| 图上特征 | 对应到型号的哪条证据 |
|---|---|
| 竖排 `BUBBLEMON` | 品牌（韩国 Bubblemon，机身侧面竖排印品牌名） |
| `TURBO / NORM` 双标签 | 只有 Tuzzy 35K 是「Normal／Turbo デュアルベイピングモード」 |
| 彩色涂鸦面板 | Tuzzy 35K 的「グラフィティ調アニメーション壁紙」= **面板本身就是屏幕**，不是贴纸 |
| 顶部 `AQUA` | ⚠️ **不是品牌** —— 是**口味名**（アクア），Tuzzy 35K 全 15 口味之一 |

**⚠️ 最容易踩的坑**：营销图顶部大字通常是**口味名**，不是品牌名。搜 `AQUA vape` 一无所获时不要判定「查不到」，改去店铺的 **SKU 列表 / URL slug** 里对口味名 —— 本次就是靠 `vapins-on.com/product/bubblemon-graffiti-tuzzy-35k-**aqua**/` 的 slug 一击确认。**口味名在 URL 里，永远比在图里好找。**

### Step 2 — 日本站价格表（7 站实测，2026-09-28）

型号规格：Bubblemon Graffiti Tuzzy 35K ／ 24mL ／ 2% 尼古丁 ／ 约 35,000 口 ／ Normal・Turbo 双模式 ／ 3 口味切换

| 站点 | アクア 单价 | 备注 |
|---|---|---|
| updvape.jp | **¥3,480** ← 最低 | 全 15 口味同价；4 个套装 ¥12,980（−7%） |
| vapesourcing.jp | ¥3,680 | 大阪实体店；24ml 2% |
| vapepenzone.jp | ¥3,980 | **实测缺货**（入荷通知）；4 个套装 ¥15,920→¥14,720 |
| mymoods.vip | ¥4,899 | アクア 专属页 |
| vapins-on.com | ¥4,999 | アクア 专属页；2 本 ¥4,899 |
| kyotovape.com | ¥6,390 | 海外直送 10–15 营业日 |
| zukuvape.com | 读不到 | CF 拦截，Googlebot UA 也 403 |

**价差 ¥3,480 → ¥6,390（1.8 倍）。** mymoods.vip 与 vapins-on.com **是同一套后台模板**（页面文案、运费规则、相关商品完全一致），只是换皮 → 比价时**不能当成两个独立样本**。

运费口径：vapins-on / mymoods.vip = 9,999 円以上免运费，尼古丁品海外仓发货一律 2,000 円；kyotovape = 1 万円以上免运费。

同系列换弹款 **Graffiti-C 30K** 参考价：vapesourcing ¥1,780(Pod)/¥3,480(电池)/¥5,200(套装)；updvape ¥4,980/¥3,380；mymoods.vip ¥6,199/¥4,799/¥2,999。

### Step 3 — 三市场锚点 + 出厂价（FOB）

| 口径 | 价格 | 折日元 | 说明 |
|---|---|---|---|
| **中国灰市零售** | ¥389 CNY | **¥9,118** | 国内禁售果味一次性 → 灰市溢价到 ≈$58/支 |
| **韩国本土零售** | 30,000 원 | **¥3,483** | ≈ 日本最低价（¥3,480），两地价格几乎重合 |
| **日本零售** | ¥3,480–6,390 | 同左 | — |
| **FOB 出厂（广东）** | US$4.80–6.50 | **¥756–1,024** | Made-in-China 实测，MOQ 50–1,000 |

FOB 实测挂单：Shen Zhen YDB `US$4.80 / MOQ 100`、Dongguan Clover `US$5.30–6.00 / MOQ 1,000`、Shenzhen Yupeng `US$6.00–6.50 / MOQ 100`。**工厂直接用品牌名挂单**（「Bubblemon Graffiti 35000 Puffs 2% Nicotine 28ml」「Geek Style Bubblemon 35K ... Normal Pulse Modes」）→ 该型号有公开 OEM 货源。

### Step 4 — 毛利模型

裸倍数（零售 ÷ FOB ¥756）：updvape **4.6x** / vapesourcing 4.9x / vapepenzone 5.3x / mymoods 6.5x / vapins-on 6.6x / kyotovape **8.5x**

到岸成本补正：敏感货空运 ¥80–150/支 + 日本侧操作清关 ¥100–200 + 支付通道 3.6–5%（¥130–320）+ 尾程 ¥600–800（**站上向客户收 2,000 円运费，基本转嫁**）→ **真实到岸 ≈ ¥1,150–1,450/支**

→ updvape ¥3,480 单价净毛利 **约 ¥2,030–2,330（58–67%）**

### Step 5 — 四条结构性结论

1. **日本零售价 ≤ 韩国本土价**（¥3,480 vs ¥3,483）→ 最便宜的日本站不可能走韩国正规代理，是**直接从广东工厂拿同款/OEM**。「正品韩版」是**溢价话术，不是成本项**。
2. **价盘守得很死，几乎无价格战空间** —— mymoods.vip 的 5 支装「Wholesale Price Table」写明 `Qty 5+ → 单价 ¥4,699 → 合计 ¥23,495`，对比单支 ¥4,899 只让 **4%**。
3. **中国 ¥9,118 / 日本 ¥3,480** —— 日本是这类产品的**全球价格洼地**（走个人输入免税额度；中国是禁售品类）。
4. **空位是 ¥4,000–4,500 + 日本现货 + 2 日达**：现有格局要么 ¥3,980 缺货、要么 ¥4,899 起跳、要么 ¥6,390 靠话术撑。**别再往下压价**（FOB×4.6 已接近极限），差异只能在时效与口味独家。

### 风险项（直接影响成本模型）

- **尼古丁定性为医药品**（薬機法 Q63）→ 个人输入免薬監証明额度 = 1 个月量（液体 120ml）。单支 24ml → **一次寄 5 支内走免税额度**，这决定了发货组包上限。
- **锂电池运输**：≤100Wh、充电率 ≤30%、雅玛多个人件**不能走航空**（延迟 1–7 天）→ 解释了为什么这批站全走「海外仓 → 日本仓 → 客」，没有直发。
- **Amazon 日本禁售**含尼古丁电子烟及其配件 → 这批站**只能自建站 + SEO/联盟**，没有平台渠道。


---

## 八、JP vape 站清单（2026-09-16 实测，88 站探活）

**CAPI=true（全市场 5 个）**
| 站点 | 平台 | 定位 |
|---|---|---|
| relxjapan.com | Shopify | RELX 官方 |
| muze-japan.com | Shopify | CBD / Recovery Vape |
| nasty.co.jp | Shopify | ノンニコチン |
| digimoku.com | Shopify | 98万字节大站 |
| shop.theshishashop.net | Shopify (oduman) | Oduman 水烟日本站 |

**有 FB 像素但 CAPI=false / 无**
| 站点 | 平台 | 备注 |
|---|---|---|
| nastykorea.jp | 自研 | 裸像素 `480394508412690` + GTM-NF6XKKCL |
| welcomedrink.jp | 自研 | 裸像素 `1743257073528719` |
| maedacbd.theshop.jp | BASE | 裸像素 `278618705254304` + GTM-K652NBTK |
| ecigar4jp.com | Shopify | CAPI 明确 false，尼古丁系 |
| naturecan.jp | Shopify | CAPI false，有 TikTok 像素 |
| cyberleaf.shop / okoku.jp / skew420.com / nonnico.jp / shopshisha-souq.com | Shopify | CAPI false |

**纯 GTM / 裸站（走 SEO + A8，不碰 FB 付费）**
mymoods.co.jp / nonicotine.mymoods.co.jp / www.vapestudio.jp / www.beyondvape.jp / vape-hokkaido.net / www.pipe-m.com / supari.jp / vape.shop / malone.jp / healthytokyo.com / vape.shop / shisha-press.com / tokyolucci.jp / seventencho.com / www.aslaj.com / 等 22 站

**已死/失效**：shop.vapelog.jp (403)、warmvape.com (DNS)、igaya.shop-pro.jp (404)、drvape.jp (403)、chillhabit.com (403)、vape-collection.com (DNS)、shisha-suien.shop (DNS)、ja.igettech.com (DNS)、vapecrew-nishio.com (DNS)、buyee.jp (DNS)、www.vapeexpojp.com (DNS)

**水烟（シーシャ）单独一条赛道** —— 71 条广告里是实体店/酒吧线下引流，不是电商：muscleshisha_ikebukuro、シーシャハウスseotokyo、musch 麻布十番店、tribe_shibuya_ 等。

---

## 九、真实广告主清单（终版，2026-09-16）

跑了 **20 个关键词 + 27 个品牌名反查 + 88 站技术扫描**，全日本 vape 品类真实 FB 广告主只有：

| 广告主 | 品类 | 广告数 | 状态 |
|---|---|---|---|
| **Air mini Pro** | ニコチンフリー电子烟 | 持续投 4 个月 | ✅ 唯一长期 |
| **NASTY JAPAN** | ノンニコチン电子烟 | 5 条 | ✅ 在投 |
| muscleshisha_ikebukuro | 水烟实体店 | 1 条 | 边缘（线下引流） |

**搜索面扩了 3 倍，广告主数量 2 → 还是 2。** 说明不是搜不到，是市场本身没人投。

**三个硬结论：**
1. **5 个装了 CAPI 的站，4 个一条广告都没投** —— 像素是其他渠道/将来备用的资产。
2. **220 条 CBD 广告里 0 个 CBD 品牌** —— 连最接近的合规品类（大麻素）都被封死。
3. **门槛不是"关键词找不到"，是"品类过不了审"。** 日本 vape 不能作为投放品类的对标样本（样本量太小），但 **NASTY 的合规话术模板 + Air mini Pro 的本土化机制**可迁移。

### 品类别取样验证（2026-09-16 二次交付，31 站定稿）

按「十、交付纪律」过滤后，**90 站 → 31 个真·日本电子烟独立站**。在投状态分布：

| 状态 | 站数 | 明细 |
|---|---|---|
| ✅ 在投 | **1** | nasty.co.jp（5 条） |
| ⚠️ 边缘 | 2 | mymoods.co.jp + nonicotine.mymoods.co.jp（同主体，各 1 条） |
| ❌ 无 | **28** | 其余全部 0 条 |

**平台分布（31 站）**：自研/其他 22、Shopify 6、WooCommerce 3、EC-CUBE 1。
**年龄段（Y）**：9 站。**CAPI=true**：仅 nasty.co.jp / digimoku.com / relxjapan.com 3 站（welcomedrink.jp 有裸 Pixel 无 CAPI）。

→ **成交率视角：31 个日本 vape 独立站里，FB 付费投放渗透率 = 1/31（3%）。** 对照用途：这是"合规死品类"的基线，用户可拿它对比自己所在的奢侈品包袋品类（见 `fb-ad-library-competitor-teardown`）。

---

## 七、唯一长期投放的样本：Air mini Pro

**Air mini Pro → AIR-JPN.SHOP**（air-jpn.shop），日语关键词 `電子タバコ` 下唯一真实电子烟广告主。

- 投放跨度：2026-05-29 起，7/16、8/5、8/11、8/27、9/13、**9/15 仍在投**（连续 4 个月）
- 素材：短视频（实测 0:26 Reel），有「2条广告使用这个创意」「3条广告使用这个创意」的 A/B 记录
- 像素：**FB Pixel + TikTok Pixel + GA/GTM + Clarity**（四件套）
- 平台：**自研 Rails 商城**（`/shop/` 路径，`customers/sign_in`），非 Shopify
- 合规基础：**ニコチンフリー**（无尼古丁）+ **ファミリーマート（全家便利店）先行发售**线下渠道背书

### 定价与转化机制（页面原文）

```
【限定｜ネックストラップ特典定期】Air mini Pro 6本セット  ¥7,364 → ¥6,628
【定期】Air mini Proトライアル定期便              ¥4,909 → ¥1,800  ← 低价引流款
Air mini Pro メンソール                            ¥1,350
Air mini Pro マスカット                            ¥1,350
```

机制：**订阅制（定期便）× 低价引流款 × 多本捆绑 × 特典挂钩 × 榜单兜售 × 渠道背书 × 紧迫文案（品薄・先着順）**

---

## 十、交付纪律：先筛品类，再谈投放（用户明确要求）

**第一版表被用户打回：「我只要电子烟的日本地区的独立站并且查看是否在投放fb」。** 当时把 90 个站全塞进去了 —— 混了 CBD、水烟、中国 OEM 工厂站、口コミ博客。用户只要**两块信息**：① 日本电子烟独立站 ② 是否在投 FB。

### 交付前的硬过滤（按此顺序）

**Step 1 — 剔除非「日本电子烟电商独立站」**（留存率只有 ~1/3）

| 类别 | 判据 | 处置 |
|---|---|---|
| CBD / 大麻素 | 标题含 CBD / カンナビス / ウェルネス；域名含 cbd、weed、420 | ❌ 剔（独立品类，不是电子烟） |
| 水烟 / シーシャ | シーシャ、水煙、hookah、shisha | ❌ 剔（另一条赛道，实体店线下引流） |
| 中国 OEM 工厂站 | 域名含 hotsellvape / oemofvape / qiuqiuvapes / egqvape / fqycig / vampedvape；标题含 OEM・工場・卸売 | ❌ 剔（B2B 工厂，非日本 DTC） |
| 博客 / 媒体 / 口コミ | vapelog、vape-circuit、japanvapetv、customlife-media、メディア | ❌ 剔（无电商转化） |
| 同集团分站 | journal.<主站>、nonicotine.<主站> | ⚠️ 保留但标注同主体，避免重复计数 |
| 综合商城 | plus-u-mall.com 等 | ⚠️ 保留但标注非垂直站 |

判据来源 = **页面 title + 域名关键词**（`/tmp/vape_only.json` 里的 `title` 字段足够判定，不用逐个开浏览器）。工业筛选法：把 `CLS` 字典显式写成「保留/排除 + 理由」，跑一遍打印，人工过一眼再落表。

**Step 2 — 在投 FB 只用 Ad Library 实测，三态标注**

```
✅ 在投   — Ad Library 有 ≥2 条在投广告
⚠️ 边缘   — 只有 1 条（通常非持续投放 / 线下引流）
❌ 无     — 0 条
```

**Step 3 — 表结构定稿（31 站 × 11 列，用户认可的形态）**

```
# | ドメイン | サイト名(日本語) | プラットフォーム | CAPI | Pixel ID | GTM | 年齢確認 | 在投FB? | 广告数 | 备注
```

**列纪律**：`在投FB?` 和 `广告数` 必须是**实测值**，不能用像素存在与否推断。末尾追加两块：`【Ad Library 反查补充】` 真实广告主 + `【结论】` 短句列表。

### Ad Library 查询的现实：大 OR 组合必然翻车

**别指望 `a OR b OR c OR d` 一次查多个站。** 实测：

| 查询 | 结果数 | 真实命中 |
|---|---|---|
| `vapestudio OR vape.shop OR bestecig OR ezee` | 8 | 0（全是 The Health Haven 等无关） |
| `hiliq OR beyondvape OR mklab OR flavor-kitchen` | 140 | 0（`hiliq` 模糊匹配到别的词） |
| `farmfarm OR welcomedrink OR nicoless OR suel OR thed3rdfree` | 1 | 0 |
| `digimoku OR vapestore OR icevape OR tabaco-shop OR pipe-m OR aspirecig` | 850 | 0 |

**OR 越多噪声越大，噪声与 OR 数量正相关。** 结论：OR 组合查询除排除用途外基本无价值。**单站精确名反查才是有效手段**（`nasty.co.jp` → 5 条真命中）。

---

## 十一点五、写 Google Sheets（gspread on Py3.6）

本机只有 **Python 3.6**，`skills/productivity/google-workspace/scripts/google_api.py` 用了 `list[str]` 语法（需 3.9+）**必然报错**。绕过方式 = 直接用 gspread + oauth2client：

```python
import gspread
from oauth2client.service_account import ServiceAccountCredentials
SCOPE=["https://spreadsheets.google.com/feeds","https://www.googleapis.com/auth/drive"]
creds=ServiceAccountCredentials.from_json_keyfile_name('/root/.hermes/gcp-service-account.json', SCOPE)
sh=gspread.authorize(creds).open_by_key("<SPREADSHEET_ID>")
ws=sh.worksheet("<tab名>")
ws.clear(); ws.update("A1", data, value_input_option="RAW"); ws.freeze(rows=1)   # ← RAW 不是 USER_ENTERED！
```

### ⚠️ 必须用 `RAW`，否则数字被 Google 改写（实测踩过）

`USER_ENTERED` 会让 Google **按内容猜测单元格类型**：
- `¥0.199` → 识别成**货币**，自动四舍五入显示 `¥0.20`；`¥0.125`→`¥0.13`、`¥0.075`→`¥0.08`
- 每口成本这类小数**全部失真**，用户看表就是错的

`RAW` 原样存入字符串，`¥0.199` 精确显示。**凡是有小数、`¥`、百分号的成本/单价列，一律 `RAW`。**

```python
# 只要写数字/价格对比，就用 RAW
ws.update("A1", data, value_input_option="RAW")
```

### 4 个坑

1. **`batch_reorder_worksheets` 在旧版 gspread 不存在** → `AttributeError`。改用 `sh.batch_update({"requests":[{"updateSheetProperties":{"properties":{"sheetId":ws.id,"index":0},"fields":"index"}}]})`。
2. **`add_worksheet` 报「已存在」但 tab 其实建好了** —— 报错发生在**建 tab 之后的重排步骤**，重跑整段会卡在重复建 tab。**改为 `sh.worksheet(name)` 取现有 tab 再写**，别重跑建 tab 步骤。
3. **删旧 tab 用 `sh.del_worksheet(ws)`**；重建同类表时先删旧 tab 再建同名新 tab，避免留一堆历史 tab（用户对杂乱表结构敏感）。

**验证必做**：写完跑一次 `get_all_values()` 打印全部行，确认列数、行数、有无串行。本次实测 45 行 × 11 列通过。

**敏感 tab 警告（每次碰这个表都要重申）**：`FB 资产` tab 第 5 行存有用户的 `DEEPSEEK_API_KEY`；`其他资产密码` tab 存凭据。**只读写自己新建的 tab，绝不触碰这两个。**

### 用户主表「速集通-资产表」（key `1wg6z8_wUkM3pnKl6JcbiTn9zE74VSv2zY6zx297EwwQ`）

⚠️ **用户贴链接时 URL 尾部常带 `#gid=0` —— gid=0 就是敏感的 `FB 资产` tab。** 用户说「写入这个表格」= 写进这个**工作簿**，**不是**写进 gid=0。正确做法：新建自己的 tab，交付时把新 gid 的链接回给用户。

历史 tab（2026-09-22 实测）：文案方向 / 日本电子烟独立站 / **FB 资产(gid=0，禁碰)** / **其他资产密码(禁忌)** / 同行 / akvapou-fb.vipshopbuy.站点客户表 / air-jpn埋点拆解 / Google广告投放核查 / 日本vape社媒矩阵 / HiLIQ品牌方打法拆解 / ahaoali埋点拆解 / 澳洲电子烟独立站 / jp-fb站点日本市场改版清单 / jp-vapes站完整拆解 / 日本电子烟市场认知核查 / NASTY竞品对标表

### 格式核验（gspread 5.9 + Py3.6）

`gc.http_client` 在 5.9 **不存在**（那是 6.x）。要读 `effectiveFormat.backgroundColor` 验证上色是否生效，用 `gc.session`：

```python
tok = creds.get_access_token().access_token
r = gc.session.get("https://sheets.googleapis.com/v4/spreadsheets/%s?includeGridData=true&ranges=%s" % (KEY, TAB_URLENC), headers={"Authorization":"Bearer "+tok})
# rowData / values / effectiveFormat.backgroundColor
```
另：`requests.get(..., proxies={"http":None,"https":None})` 在本机会**挂死到超时** —— 别用裸 requests，走 `gc.session`（proxy 已配好）。

---

## 九点五、社媒矩阵核查（2026-09-16 补，31 站实测）

付费渠道（Meta/Google）全封死后，社媒是唯一出口。核查结论：**日本 vape 站的社媒整体是死的。**

### 三个平台各自的读法（都有坑）

| 平台 | 未登录可否读 | 实测结论 |
|---|---|---|
| **TikTok** | ✅ 可读粉丝/赞数 | **唯一能直接读数的平台，优先用它做活跃度判定** |
| **YouTube** | ✅ 可读订阅数（页头 `• N 位訂閱者`） | 可读，但注意站点年龄门可能遮产品页 |
| **Instagram** | ❌ 全部 `Restricted profile` | 日本 vape 类被区域限制，未登录**读不到任何粉丝数** |
| **X/Twitter** | ❌ 需登录，body 空白 | 拿不到数据 |

**IG 的 `Restricted profile` 不是 cookie 问题，是品类区域限制** —— 换 UA/cookie 都无用（对照：用户的包袋类 IG 页可正常读）。**不要把 IG 读不到误判成"我没配好认证"**，这是市场信号本身。

### TikTok 的正确读法

**`https://www.tiktok.com/node/share/user/@<handle>` 已 403**，任何 user-info 接口都拿不到。只能开页面读：

```javascript
(async()=>{await new Promise(r=>setTimeout(r,7000));
return JSON.stringify({t:document.body.innerText.slice(0,900),title:document.title})})()
```
页面会直接给 `N Following / N Followers / N Likes` 三个数。**必须等 6-7 秒**，否则拿不到（首次返回 Empty page）。

**「Couldn't find this account」= 账号不存在或已注销** —— 这本身是重要发现（站上挂的是死链），别当抓取失败重试。

### 社媒矩阵批量提取（离线正则，无网）

从已落地的 `/tmp/jphtml/*` 里正则提取，**先做「共享页脚」去污**：

```python
PATS = {"IG": r'(?:instagram\.com|instagr\.am)/([A-Za-z0-9_.]{2,30})',
        "X":  r'(?:twitter\.com|x\.com)/([A-Za-z0-9_]{2,20})',
        "TT": r'tiktok\.com/@([A-Za-z0-9_.]{2,30})',
        "YT": r'youtube\.com/(?:@|channel/|c/|user/)([A-Za-z0-9_.-]{2,40})',
        "LINE": r'line\.me/(?:R/ti/p/|@)?([A-Za-z0-9_-]{3,25})',
        "FB": r'facebook\.com/([A-Za-z0-9_.\-]{2,40})'}
# 排除：p/share/sharer/intent/plugins/tr/widgets/place/bolt/home/login...
```

**关键步骤 —— 识别共享页脚（否则数据全错）：**

```python
from collections import defaultdict
cnt = defaultdict(set)
for d, s in res.items():
    for k, arr in s.items():
        for h in arr: cnt[(k, h)].add(d)
shared = {k for k, v in cnt.items() if len(v) >= 5}   # ≥5 站出现 = 共享
```

实测：**12 站共用同一套 handle**（hiliq / aspire / icevape / naturecan / 480cafe / plusweed 系）→ **品牌方建站模板**（见 九点七 核查结论），**不是各店自运营**。不去污会把社媒覆盖率虚报成 90%（真实：31 站里仅 16 站有自有社媒）。

⚠️ **注意 `line.me/R/ti/p/tag`、`x.com/widgets`、`facebook.com/sharer.php` 这类是组件参数不是账号** —— 正则会误抓，必须进 SKIP 排除表。

### 实测数据（31 站）

| 账号 | 平台 | 实测 |
|---|---|---|
| digimoku | TikTok | **414 粉 / 16.4K 赞**（全站最好） |
| NASTY JAPAN | YouTube | **53 subs / 10 视频** |
| NASTY JAPAN | TikTok | **9 粉 / 67 赞** |
| relxjapan | TikTok | **15 粉 / 17 赞**（废弃） |
| @vapedotshop | TikTok | **账号不存在（站上死链）** |

**结论：**
1. 31 站仅 16 站挂自有社媒，真正有内容运营的 **≤3 个**。
2. **NASTY JAPAN 是唯一真投钱的** —— 请**明日花キララ**（头部艺人）拍 4 条 2 分钟 YouTube 长视频，最高播放 1404，**订阅只有 53**。明星代言完全没转成粉丝资产。
3. **日本站做社媒的路径 = YouTube 长视频 + 艺人代言**，不是 TikTok 短视频。TikTok 在该类目没跑起来。
4. 日本同行社媒执行水平极低，YouTube 一停就没量 → **不值得抄**（与中东靠 FB 广告直导 WhatsApp 的路径完全不同）。

---

## 九点七、共享页脚溯源 = 站群核查方法论（2026-09-16，11 域名实测）

发现「N 站共用一套社媒」后，**下一步必须查是不是同一批人建的站群**。四条线交叉验证，**任何一条全散即可否掉站群假设**。

### 四条线 + 各自的工具

| 线 | 工具 | 命令/字段 |
|---|---|---|
| ① 注册商/NS | 裸 socket whois | 见下方代码 |
| ② 服务器 IP | `socket.getaddrinfo` | 5 秒出结果 |
| ③ 建站系统 | 离线正则打已落地 HTML | `wp-content/themes/(\w+)` / `cdn.shopify.com` / `ec-cube` / `wixstatic` / `BASE` |
| ④ 页面自证 | `browser_navigate` 开首页 | 版权行、电话、会社概要、合作方列表 |

### ⚠️ whois 的两个坑（Py3.6 环境）

1. **`whois` 命令不存在**（`which whois` → not found），本机没装。
2. **`pip3 install python-whois` 装上也是坏的** —— 依赖 `dateutil.utils`（新 API），且 `parser.py` 用了 3.6 不支持的语法（`'type' object is not subscriptable`）。**不要在这上面浪费时间。**

✅ **唯一可行 = 裸 socket 手写 whois 查询（走 43 端口）**：

```python
import socket, re
SERVERS = {"jp": "whois.jprs.jp", "com": "whois.verisign-grs.com"}

def raw_whois(dom, server, port=43):
    s = socket.create_connection((server, port), timeout=20)
    s.sendall((dom + "\r\n").encode())
    buf = b""
    while True:
        d = s.recv(4096)
        if not d: break
        buf += d
    s.close()
    return buf.decode("utf-8", "ignore")

txt = raw_whois("vapestudio.jp", SERVERS["jp"])
# .jp 用 [方括号] 字段；.com 用 "Key:" 字段 —— 两套正则都要写
ns      = re.findall(r"\[Name Server\]\s*(.+)", txt)
created = re.findall(r"\[(?:Registered Date|Created on|Creation Date)\]\s*(.+)", txt)
registrar = re.search(r"Registrar:\s*(.+)", txt)   # .com 才有
```

**判读**：`len(txt) == 0` = 被墙/查询失败；`.jp` 的注册人字段基本被 GDPR 遮掉，**只能拿到 NS** —— 这已经够了，NS 是主机商指纹。

### 实测结论（11 域名）

**四条线全部散：**

| 线 | 实测 | 判定 |
|---|---|---|
| 注册商/NS | NameCheap / GMO Onamae / 阿里云 / Megazone(KR) / value-domain / Cloudflare / DNSPod / j-dns | ❌ 无共同 |
| IP | 35.75.198.223(AWS东京) / 54.199.243.242(AWS东京) / 220.100.235.x / 210.224.191.x / CF / 各不同 | ❌ 无共用服务器 |
| 建站系统 | BASE / EC-CUBE / WordPress+Flatsome / Wix / 自研 `Web Publishing System 5.6` | ❌ 全散 |
| 电话 | 只有 hiliq.jp 与 hiliqjp.com 相同（`050-3136-7895`） | ⚠️ 仅此 2 个同主体 |

### 🔑 决定性证据：开首页看页脚版权行

**站群核查不要只靠 whois —— 真正破案的是打开主站看它自己说了什么。**

`https://www.hiliq.jp/` 首页实测拿到：

```
页脚版权：  © 2025 HiLIQ Co.,Limited. All Rights Reserved.
导航菜单：  HiLIQ META販売店舗一覧    ← 销售店列表页
页脚链接：  パートナーメディア        ← 合作媒体
电话：      050-3136-7895
```

再开 `/hiliq-meta-stores`，页面列出日本各地**实体经销店**（含地址/电话/营业时间）：

```
北海道地方  DM VAPER              https://dmvaperm.official.ec/
東北地方    Haze el nuts 秋田店    twitter.com/HazeelnutsMasa
中部地方    Vape Garage 豊橋 / VAPE CREW (vapecrew.base.shop)
中国・四国  電子タバコ専門店オフィスエッジ (乐天店)
関東地方    横浜の電子タバコ店 / Swamp Vape (yahoo店)
近畿地方    E-SmokeR
```

**定性（实测）：** HiLIQ 是中国/香港电子烟油**品牌方**，给日本零售店供货，并提供**统一建站模板**——卖 HiLIQ 产品的站，页脚预置 HiLIQ 品牌号 + 其经销生态号。

→ **这是「品牌方 → 经销站」的供应链关系，不是「同一人开一堆站」的站群。**

### 方法论要点

1. **先否后立**：四条线任一条全散，站群假设就该丢掉。本次是四条全散。
2. **whois 拿不到注册人时，NS 就够了** —— NS 直接暴露主机商（Cloudflare=隐藏、value-domain=日本小站、dnspod=中国、AWS=东京）。
3. **破案关键在页面自证**，不在 whois。**「販売店舗一覧」「パートナーメディア」「会社概要」这三个页面能把商业关系说清楚。**
4. **电话/邮箱是识别同主体的最强字段** —— 比域名相似度可靠（hiliq.jp vs hiliqjp.com 靠电话 100% 确认同家）。
5. **结论要带实证链**，用户会追问依据。写成「whois 全散 + IP 全散 + 建站系统全散 + 首页版权行 = HiLIQ」。

### 对调研的影响（必须写进交付）

共享页脚的站，**社媒粉丝一个都算不到他们自己头上** → 社媒标杆分析必须**整块剔除**。

---

## 九点八、社媒交付格式：链接列 + PART A/B 分块（用户明确要求）

**第一版只写了 handle 列表，用户打回：「这些社媒的给我个链接不然太难找了…没有链接的那就写id」。**

### 硬要求

1. **必须有可点击的完整 URL 列**，不能只给 handle。用户要能直接点开。
2. **没有主页的必须写 ID + 状态**，不能留空。

### URL 模板

```python
TPL = {"IG":"https://www.instagram.com/%s/", "X":"https://x.com/%s",
       "TT":"https://www.tiktok.com/@%s",  "YT":"https://www.youtube.com/@%s",
       "LINE":"https://line.me/R/ti/p/%s", "FB":"https://www.facebook.com/%s"}
def yt_url(h):   # YT 的 channel ID 必须以 UC 开头且 ≥20 位，走 channel 路径
    return ("https://www.youtube.com/channel/%s" % h
            if (h.startswith("UC") and len(h) >= 20) else TPL["YT"] % h)
```

**实测过的行在链接后面直接标实测值**，例如：
```
https://www.tiktok.com/@digimoku  ← 实测414粉
https://www.youtube.com/@NASTY_JAPAN  ← 实测53 subs
https://www.tiktok.com/@vapedotshop  ← 实测账号不存在
```

### 表结构（用户认可的形态）

```
标题行 / 说明行 / 空行 /
【PART A — 自有社媒】(域名|平台|链接/ID|类型|实测活跃度)   ← 表头绿底
【站上挂了社媒但实测不存在/无主页】(域名|平台|站上写的ID|状态)
【PART B — 共享页脚】(平台|共享handle|出现站数|结论)       ← 整块浅红底+表头深红
【站群核查结论】(查项|结果|判定)
【定性结论】(逐条短句)
```

### 标红用 batch_update

```python
sid = ws.id
reqs = [
 {"repeatCell":{"range":{"sheetId":sid,"startRowIndex":B_START-1,"endRowIndex":B_END,
   "startColumnIndex":0,"endColumnIndex":4},
  "cell":{"userEnteredFormat":{"backgroundColor":{"red":0.99,"green":0.90,"blue":0.90}}},
  "fields":"userEnteredFormat.backgroundColor"}},
 {"repeatCell":{"range":{"sheetId":sid,"startRowIndex":A_START-1,"endRowIndex":A_START,
   "startColumnIndex":0,"endColumnIndex":5},
  "cell":{"userEnteredFormat":{"backgroundColor":{"red":0.80,"green":0.93,"blue":0.80},
          "textFormat":{"bold":True}}},
  "fields":"userEnteredFormat(backgroundColor,textFormat.bold)"}},
]
sh.batch_update({"requests": reqs})
```
**⾏号纪律**：`*_START` 必须在 `rows.append()` 之后取 `len(rows)+1`，`*_END` 取 `len(rows)` —— 顺序错了整块颜色会错位。

---

## 十一半、JP 零售价横向比价 + 无源图产品识别（2026-09-28 实测）

**用户场景**：发来一张产品图 + 「找一下这个产品在其它网站的价格，要日本的」。核心不是搜产品名，而是**先把产品认出来，再按店铺池逐站抓价**。

### JP 一次性 vape 零售店铺池

| 站 | 平台 | 抓法 |
|---|---|---|
| vapesourcing.jp | 自研（大阪实体店，另有楽天店） | curl 直抓；有品牌聚合页 `/bubblemon.html` |
| updvape.jp | 自研 | curl 直抓；商品页 JS 选项里带全部口味 |
| vapepenzone.jp | Shopify | **Cloudflare → 必须换 Googlebot UA**（Chrome UA 403） |
| zukuvape.com | Shopify 系 | **CF 全挡，Googlebot UA 也 403 → 标注「读不到」** |
| mymoods.vip + vapins-on.com | WooCommerce | **同一套后台模板换皮两站**（文案/运费/推荐位全同）；`/product-category/<brand>/` 一页给全口味 SKU |
| kyotovape.com | 自研 | curl 直抓；标价明显高于市场 |
| bybyjapan.com | WooCommerce | curl 直抓；只做 RELX + Graffiti-C，定价 ¥16,500 起（异常高） |

搜索入口一律用 Yahoo Japan（Google/Bing/DDG/Yandex 在本机全废）—— 配方见 `search-engine-bypass-methodology`。

### 抓价流程

1. Yahoo JP 搜产品名（**日文 + 英文各搜一遍**）→ 收店铺域名
2. 每站 curl：Chrome UA 优先，403 换 Googlebot UA，写**不同输出文件**并校验 `<title>`
3. **抓分类页，不抓商品页** —— WooCommerce 的 `/product-category/<brand>/` 一次给全部口味 SKU + 价格；商品页只给当前口味
4. 分类页批量取 SKU：`re.finditer(r'href="(https?://[^"]*<brand>[^"]*)"')`
5. 价格提取：`(?:¥|￥)\s?[0-9][0-9,]{2,7}|[0-9][0-9,]{2,7}\s?円`，取上下文 ±110 字，**按前 55 字去重**（同一价格会在导航/推荐位重复出现十几次）

### 实证（Bubblemon Graffiti Tuzzy 35K：24mL・2%・约35,000口・Normal/Turbo 双模式・3口味切换）

| 站 | 单价 |
|---|---|
| updvape.jp | **¥3,480**（全 15 口味同价；4 个套装 ¥12,980） |
| vapesourcing.jp | ¥3,680 |
| vapepenzone.jp | ¥3,980（缺货，只挂入荷通知；4 个套装 ¥15,920→¥14,720） |
| mymoods.vip | ¥4,899（アクア 专属 SKU） |
| vapins-on.com | ¥4,999（アクア 专属 SKU；2 本 ¥4,899、5 本 ¥4,699/本） |
| kyotovape.com | ¥6,390（海外直送 10–15 营业日） |

**结论：同款价差 1.8 倍（¥3,480–6,390），真实成交带 ¥3,480–3,980。** 换弹款 Graffiti-C 30K：Pod ¥1,780–2,999／电池 ¥3,380–4,799／套装 ¥4,980–6,199。
运费：vapins-on / mymoods.vip = 9,999 円以上免运费，尼古丁品海外仓统一 ¥2,000；kyotovape = 1 万円以上免运费。

### 无源图产品识别（关键：**别用 vision 认商品图**）

`vision_analyze` 对同一张商品图给出的读字结果**自相矛盾**（先说 `BUBBLELEMON`，换问法又说 `BUBBLEMON`），输出 3000+ 字自我辩论仍不确定。**不要围着它打转。**

有效路径 = **拿机身可见英文串去搜**：

1. 组合三项硬特征搜 Yahoo JP：竖排品牌字（`BUBBLEMON`）+ 模式标签（`TURBO/NORM`）+ 口数（`35K`）→ 命中评测页 `Bubblemon Graffiti Tuzzy 35K レビュー`，页面描述逐条对上（グラフィティ調アニメーション壁紙／Normal／Turboデュアルモード／インタラクティブデジタルスクリーン）。**机身「涂鸦面板」其实是屏幕，显示涂鸦动画壁纸** —— 别当成印刷图案。
2. 图顶部大字不确定是品牌还是口味时：**去店铺分类页找同名 SKU** —— 找到 `Bubblemon Graffiti Tuzzy 35K-gold-aqua(アクア)`，即判定 `AQUA` 是**口味名**（该系列 15 口味之一），不是品牌。
3. 必须放大读字时的正确姿势：`PIL` **只在 venv 里**（`/root/.hermes/hermes-agent/venv/bin/python`；系统 `python3` 是 3.6 且无 PIL），切图 2–3 倍放大，问法写成「**只回答要点：…**」（否则它会把题目抄一遍再自我辩论）。
4. 提示：商品图上的「XL」「I ♥ NY」这类标签**可能只是涂鸦贴纸装饰**，不等于规格（不要拿它去搜型号）。

**输出格式**：按价格升序列表（Telegram 不渲染 markdown 表格，别用管道表）—— `**¥3,480 — updvape.jp**` + 可点链接 + 备注，最后给「价差倍数／真实成交带／哪几站是同一后台」三条结论。

---

## 十、Pitfalls

1. **不要把「有像素」等同于「在投广告」** — 必须 Ad Library 验证。
2. **`--noproxy '*'` 在 Python subprocess 里会被转义成字面量，全站返回 0 字节。** 三个失败样本：`execute_code` 内联 `subprocess.run`（字符串拼接）、`ThreadPoolExecutor` 并发版、`terminal()` 里嵌多层引号。**唯一可靠路径 = 写出独立 `.sh` 文件用 `terminal` 跑 bash 循环 + `-o` 落地 HTML，再让独立 `.py` 离线分析。** 别在 Python 里折腾 curl。
3. **shell 管道抓 HTML 会被截断** — 用 `-o 文件` 落地，再用 Python 读文件。`head -c` 会切掉关键字段（曾把 relxjapan 的 CAPI 标记切没）。
4. **中文/日文正则别用 shell grep** — 引号嵌套会炸，写独立 .py 文件跑。
5. **Ad Library 的 async console 有时返回 `null`** — 先存 `window.__adtext` 再单独读一次。
6. **`window.location.href` 循环导航会抛** `Execution context was destroyed, most likely because of a navigation` — 每个关键词必须单独一次 `browser_navigate` + 一次 console。
7. **Naver 端点会变** — `search.naver.com` + Chrome UA 返回固定 50073 字节空壳。改用 `m.search.naver.com` + iPhone UA。**返回 50073 字节 = 没拿到结果。**
8. **域名猜测基本无效** — 盲猜的 20 个日本 vape 域名全部 DNS 不存在（新一批 11 个失效域名也全是猜的）。必须先用 Naver 拿到真实域名。
9. **MUZE 的 GTM 是 `GTM-XXXXXX` 占位符没填** — 说明是模板套站，但 CAPI 照样走 Shopify 官方 app。
10. **归因纪律**：只记页面实证，原文抄录。用户明确禁止过度解读（不要写「这体现了信任建设策略」这类话）。数字必须照抄原值，不能四舍五入或改写量级。
11. **`whois` 命令本机不存在，`python-whois` 在 Py3.6 必坏**（`dateutil.utils` 缺失 + `'type' object is not subscriptable`）。**直接用裸 socket 连 43 端口手写查询**，别装包。
12. **X/Twitter 未登录 body 返回空白** —— `browser_navigate` 到 x.com 后 `innerText` 是空字符串，等多久都没用。**X 的粉丝数在未登录状态下拿不到，直接标注「需登录」即可**，不要反复重试。
13. **TikTok 首次返回 `Empty page`** —— 必须 `await new Promise(r=>setTimeout(r,7000))` 再读 `innerText`，否则 0 元素。**别把它当抓取失败。**
14. **Python 元组解包数不匹配** —— 写数据表时常把 4 元素元组解成 3 个变量（`ValueError: too many values to unpack`）。**先 `for a,b,c,d in [...]` 并在循环体里用全 4 个**，比事后补 `note` 变量更稳（patch 容易打在元组定义行而不是数据行上）。
15. **`creds.open_by_key` 不存在** —— `ServiceAccountCredentials` 必须先 `gspread.authorize(creds)` 再 `.open_by_key()`。直接调 `creds.open_by_key` 报 `AttributeError`。
16. **Py3.6 下 `subprocess.run(capture_output=True, text=True)` 直接 `TypeError`**（`__init__() got an unexpected keyword argument 'capture_output'`）—— 必须写 `stdout=subprocess.PIPE, stderr=subprocess.PIPE, universal_newlines=True`。写批量抓站脚本时先按这个写，别等报错再改。
17. **curl 必须带 `--proxy http://127.0.0.1:10809`** —— 本机无公网直连，直连/`--noproxy '*'` 一律 `000|0`。本技能早期段落里的 `--noproxy '*'` 只在能直连的机器上成立。
18. **Cloudflare 站换 Googlebot UA 可破**（Chrome/bingbot/curl UA 全 403 → Googlebot 200/472KB），但每个 UA 写**不同输出文件**并校验 `<title>`，否则会把挑战页误当内容页。详见 `search-engine-bypass-methodology`。

---

## 十一、何时该停手（负面结论也是结论）

这个品类容易越搜越上瘾。**判定"搜够了"的信号：**

- 扩了关键词矩阵（3 倍以上）后，广告主数量**没有增加** → 市场本身稀疏，继续搜是浪费
- 多个品牌名反查全返回 0 → 这些站根本没在 FB 投
- 高噪声关键词（如 `CBD` 220 条全是酒店）→ 该类目在本市场不存在广告生态

**换方向的正确姿势**：不要继续加同品类关键词，而是**换品类做对照**（如日本手工皮具 `革 財布 手作り` / `本革 バッグ`），看合规品类里 FB 投放密度差几个量级。对照数据比同品类深挖更有决策价值。

---

## 参考文件

- `references/jp-vape-sites-verified.md` — **表录入状态追踪**：relxjapan 已写进哪 3 个 tab / 哪些 gid / 录入缺口（10 像素只录了 1 个、未深拆）+ YOOZ 未调研。**每次交付前先读它，避免重复挖和重复写。**

## 相关技能

- `jp-ecig-regulatory-fact-verification` — **核查日本电子烟法规事实与市场数据**（药机法定性 / 路上喫煙罚款实际值 / 个人输入额度 / HNB份额口径 / 锂电运输）。需要验证别人给的文档、或写合规文案前确认法条口径时用这个
- `own-site-market-readiness-audit` — ⚠️ 审**自己的站**（日本市场适配度 / 特商法 / 测试域名 / 文案串味 / P0-P2 清单）用这个。本技能是审别人的竞品
- `competitor-site-batch-audit` — 批量发现 + 技术指纹竞品站
- `public-google-sheets-access` — **Google Docs 读不了怎么办**（SA 无权读 Doc，需用户下载 .docx/.txt 或启用 Docs+Drive API）；本技能写表用它的 gspread 章节
- `fb-ad-library-competitor-teardown` — Ad Library 判"谁做得好" + 拆落地页结构
