---
name: fb-ad-library-competitor-teardown
description: 用 Meta 广告资料库(Ad Library)判定同行里"谁做得好"并拆解其落地页结构供抄作业。核心：Ad Library 必须走浏览器(浏览器可用，curl/fetch 403)，从页面文本按"赞助内容"切块提广告主/起始日期/落地域名/CTA，再逐个实测落地页模块顺序。适用于"找对标对象/想知道怎么让站变好受欢迎"类需求。
tags: [research, competitor-analysis, facebook-ads, ad-library, landing-page, ecommerce, teardown]
---

# Meta 广告资料库竞品拆解

## 触发条件

用户问"同行里谁做得好/值得抄"、"怎么让我的站变好、变受欢迎"、"找对标对象"，
且目标是**电商独立站**（可与 `competitor-site-batch-audit` 配合：那个负责批量发现域名和指纹，这个负责判优劣+拆结构）。

## 铁律：先问目的再动手

"好站"的定义取决于目的，**动手前必须让用户选**：

| 目的 | 要挖什么 |
|---|---|
| A. 找对标对象，抄结构和打法 | Ad Library 投放痕迹 + 落地页模块顺序 + 素材文案 |
| B. 找客户/线索 | 联系方式、经销商页 |
| C. 判定某个具体站 | 单站深挖 |
| D. 评估自家站 | 自家 vs 对标差距 |

不问清就埋头挖，出来的东西用户多半用不上。

## 核心突破：Ad Library 走浏览器可用

**重要纠正**：curl / fetch 拿 Ad Library 会 403，但 **`browser_navigate` 完全可用**。
不要再因为 403 就判定"拿不到投放数据"。

### 步骤 1：打开搜索页

```
https://www.facebook.com/ads/library/?active_status=active&ad_type=all&country=AU&q=<关键词>&search_type=keyword_unordered&media_type=all
```

- `country=AU` 换目标市场
- 参数会被 Meta 自动补成 `is_targeted_country=false` + `sort_data[mode]=total_impressions&sort_data[direction]=desc`（按曝光排序，正好是"谁投得猛"）
- `q=` 用**品牌名/爆款型号**比用品类词精准（实测 `q=vape` 630条噪声多，`q=alibarbar` 430条几乎全是对口同行）
- **`search_type=keyword_unordered` 必须带**：实测只有 `q=` 时页面空转/结果极少，加上这个参数才把全量结果刷出来（本条是 2026-09-16 复测确认的）

### 结果数不稳定的应急手段

Ad Library 同一次搜索有时返回几百条、有时只返回十几条（懒加载/风控抖动）。
若结果明显偏少：**换个更窄的关键词重搜**（品牌名 → 爆款型号），并从多条搜索里合并去重，
不要用一条搜索的结果就下\"只有这几家在投\"的结论。

### 步骤 2：等加载 + 滚动到底

```js
// browser_console：先等，再滚动触发懒加载
(async()=>{await new Promise(r=>setTimeout(r,7000));
 for(let i=0;i<6;i++){ window.scrollTo(0,document.body.scrollHeight); await new Promise(r=>setTimeout(r,2500)); }
 return document.body.innerText.length;})()
```

`browser_snapshot` 在 Ad Library 上返回空（全是动态容器），**必须用 `browser_console` 读 `document.body.innerText`**。
不用 browser_snapshot 数元素，直接拿 innerText 文本再解析。

### 步骤 3：按"赞助内容"切块提取结构化数据

广告卡片在 innerText 里以 `赞助内容` 为分隔，**前一块的最后一行 = 广告主名**：

```js
(()=>{
const t=document.body.innerText;
const blocks=t.split('赞助内容');
const ads=[];
for(let i=1;i<blocks.length;i++){
  const prev=blocks[i-1].split('\n').filter(x=>x.trim());
  const name=prev[prev.length-1]||'?';          // 广告主名
  const raw=blocks[i];
  const body=raw.split('\n').filter(x=>x.trim()).join(' | ');
  // 起始投放日期（中文界面格式）
  const dm=body.match(/(20\d\d)年(\d+)月(\d+)日开始投放/);
  const date=dm?dm[1]+'-'+String(dm[2]).padStart(2,'0')+'-'+String(dm[3]).padStart(2,'0'):'?';
  // 落地域名（大写显示，无协议）— TLD 列表要含目标市场的本地后缀，否则 JP/DE 等市场全为空
  const dom=(raw.match(/([A-Z0-9-]+\.(COM|AU|CO|NET|STORE|JP|CO\.JP|DE|FR|IT|ES|KR|SHOP|TOKYO|WORKERS\.DEV)[A-Z0-9.-]*)/i)||[])[1]||'';
  // CTA 类型
  const cta=(raw.split('\n').find(l=>['Shop Now','查看详情','Order Now','发送 WhatsApp 消息','Learn More','立即购买'].includes(l.trim()))||'').trim();
  // 视频时长
  const vm=raw.match(/(\d+):(\d+) \/ (\d+):(\d+)/);
  const vsec=vm?parseInt(vm[3])*60+parseInt(vm[4]):0;
  ads.push({adv:name,date,dom,cta,video_sec:vsec});
}
const seen=new Set();const u=[];
for(const a of ads){const k=JSON.stringify(a);if(!seen.has(k)){seen.add(k);u.push(a);}}
return JSON.stringify(u,null,1);})()
```

**不要试图调 GraphQL/内部 API**——端点会变且返回空。页面文本解析最稳。

### 步骤 4：判"谁做得好"（用可验证信号，不猜访问量）

拿不到真实月访问量/转化率（SimilarWeb 被墙、Ad Library 本身不给），
**改用这些硬信号排序**：

| 信号 | 含义 | 怎么读 |
|---|---|---|
| **连续投放天数** | 最硬的"能跑正"信号（亏钱不会连投） | 同一广告主在多个日期出现 |
| **"这条广告有多种版本"** | 在做素材 A/B 测试 → 团队化运营 | innerText 里该文案 |
| **多渠道并行** | Shop Now(电商) + 发送WhatsApp消息(私域) 同时投 | CTA 字段 |
| **广告数量** | 铺量能力 | 广告主出现次数 |

## 步骤 5：拆落地页结构（这一步才是"能抄什么"）

锁定投放最猛的站后，**按顺序实测这几个页面**：

1. **首页** → 第一屏横幅（身份定位词）、SKU 数量、折扣锚定
2. **商品页** → 转化模块的**完整顺序**（最值钱）
3. **"为什么选我们"页** → 信任模块清单
4. **对比页**（如 `/pages/a-vs-b-vs-c`）→ SEO 吃自然流量的钩子
5. **广告实际落地页**（CTA 链接指向的页，不一定是首页）

### 拆商品页时逐项抄这些模块

```
① Details / How to choose <选择帮助>
② Why Choose <产品>（N条卖点）
③ Why You'll Love This Bundle
④ Fast Shipping（天数）
⑤ Buy with Confidence（保修+正品+本地客服）
⑥ Limited Stock – Selling Fast（紧迫感）
⑦ 倒计时器 + "N人正在浏览 / N人已购"（社会证明，注意：这些数字可能是插件造的，**记录文案但别当真实数据**）
⑧ 口味/规格多选 + 数量增减
⑨ Add To Cart / Buy It Now
⑩ GUARANTEED SAFE CHECKOUT
⑪ YOU MIGHT ALSO LIKE
```

### 阶梯折扣 = 提客单价的机制（高价值，必看）

实测标杆站首页底部挂：
```
BUY MORE SAVE MORE
Buy 5  → save 3%
Buy 10 → save 6%
Buy 20 → save 10%
```
这是**把客单价从"1件"拉到"N件"的机制**，跨品类通用（女包/任何电商都能套）。

### 广告文案模板 = 打对手的痛点（不是打自己的优点）

实测澳洲这一批同行的文案**高度趋同**，核心是**反打"国际慢运"这个行业痛点**，
而不是夸自己便宜。可原样迁移到任何"本地发货 vs 海外直邮"的赛道：

```
🇦🇺 本地仓发货 → 2-5天送达 → 100%正品 → 售后保障
反打话术："Skip slow international shipping"
         "No overseas detours"
         "No endless weeks waiting for overseas sea freight"
```

**跨品类迁移**：用户做中东定制女包，同理可打\"不是海外代购等3周\"，而是\"自有工坊直发\"。
**投放全景里 CTA 会分化**：一半 `Shop Now`（电商站），一半 `发送WhatsApp消息`（私域）
——私域那半正好对应用户自己的打法，值得单独拎出来看他们素材怎么做。

### 意外收获：域名\"待确认\"项常能在 Ad Library 顺手解决

用户表里标注\"待确认\"的域名，直接在 Ad Library 搜该域名/其标题关键词，
命中广告卡片后能拿到**广告主主体名 + 落地页 + CTA + 投放日期**，
比单独去爬站快得多（实测 `vapingzones.com` 就是这样确认下来的）。

## 埋点/像素栈全量枚举（用户问"这个链接里埋了什么"时用）

比拆页面模块更快见效的一步：**枚举落地页挂的所有追踪端点**。
一个页面的埋点栈能反推对手的**投放渠道组合、联盟矩阵、归因架构**——这是抄不走的硬件投入。

### 提取 SOP（浏览器，curl 会被 Cloudflare 403）

> ⚠️ **先判断是不是 SPA**：如果下面这段返回 `fbq:0, gtm:[], ga4:[]` 但站点明明是电商，
> **不要下"没埋点"的结论** —— 极可能是 Vue/React SPA，证据全在 JS bundle 里。
> 见下方「SPA 站点：必须下 JS bundle 挖」一节。

```js
(()=>{
const h=document.documentElement.outerHTML;
const inline=[...document.querySelectorAll('script:not([src])')].map(s=>s.textContent).join('\n');
const r={scripts:[...document.querySelectorAll('script[src]')].map(s=>s.src)};
r.px={fbq:(inline.match(/fbq\(/g)||[]).length,
  fbPixelIds:[...new Set((h.match(/connect\.facebook\.net\/signals\/config\/(\d{15,16})/g)||[])
    .map(x=>x.match(/(\d{15,16})/)[1]))],
  tiktok:[...new Set((h.match(/sdkid=([A-Z0-9]+)/g)||[]))],
  gtm:[...new Set((h.match(/GTM-[A-Z0-9]+/g)||[]))],
  ga4:[...new Set((h.match(/G-[A-Z0-9]{8,}/g)||[]))]};
// 事件名
r.events=[...new Set((inline.match(/["'](ViewContent|AddToCart|InitiateCheckout|Purchase|Lead|CompleteRegistration|Subscribe|AddPaymentInfo)["']/g)||[]))];
r.iframes=[...document.querySelectorAll('iframe')].map(f=>f.src);
return JSON.stringify(r,null,1)})()
```

### 解读要点

| 发现 | 含义 |
|---|---|
| **多个 FB Pixel 并行** | 分账号/分渠道归因，或测试期并跑。实测 air-jpn.shop 挂了 **3 个** FB Pixel |
| **客户端只有 PageView/AddToCart，没有 Purchase** | 下单转化**不在客户端上报** → 走服务端 CAPI 或支付通道回传 |
| **一堆当地联盟平台域名** | 该市场靠联盟铺量，不是 Meta 单点（日本：LADSP / sitest / Dynamon / conel / scadnet / EC-Force / bstyle） |
| **`sua` 类浏览器指纹参数** | 反作弊（实测 LADSP 上报 CPU架构/位数/是否 headless） |
| **Web Push 服务（如 pushone）** | 回流再营销在做 |
| **后付通道（日本 Atone/Paidy）** | 当地支付文化必需项，不是可选项 |

### SPA 站点（Vue/React）：必须下 JS bundle 挖，grep HTML 全是空

**2026-09-16 实测事故**：`akvapou-fb.vipshopbuy.com` 用上面的 HTML-grep 脚本，
`fbq` / `gtm` / `ga4` / `ttq` **全部返回 0**，看起来像"这站没埋点"。
实际它埋了 **5 个 FB 像素 + 完整服务端 CAPI**——只是**证据全在 JS bundle 里，不在 HTML 里**。

**识别信号**（出现任一即按 SPA 处理）：
- `document.documentElement.innerHTML` 长度正常（几十万字符）但 `fbq`/`gtag` 全为 0
- 有 `#app` 挂载点 / `data-v-app` / `window.Vue` / `__NEXT_DATA__` / `__NUXT__`
- 前端资源是哈希命名的 chunk（`chunk-common.7a8cd860.js`、`home.b5d28549.js`）
- 断言 `platform` 时 `cdn.shopify.com` 不存在，但页面明显是电商 → 自研 SPA

**正确做法：把 bundle 下下来，在本地全文搜。**

```bash
# 1) 先从浏览器拿到所有 js（browser_console）
[...document.querySelectorAll('script[src]')].map(s=>s.src).filter(s=>/\.js/.test(s))
# → 静态资源常在一个共用 CDN 域，如 https://static.staticassethub.com/static/js/xxx.hash.js

# 2) 全部下载（--noproxy 直连；这个 CDN 域通常不设 WAF，curl 可用）
cd /tmp && curl -s --noproxy '*' -o b1.js 'https://static.staticassethub.com/static/js/chunk-common.7a8cd860.js'
# 注意：主域被 WAF 403，但**静态资源 CDN 域一般可直连**，别因为主域 403 就放弃。

# 3) 本地全文搜（关键：搜脚本内容，不搜 HTML）
```

```python
blob = ''.join(open(f,encoding='utf-8',errors='ignore').read() for f in bundles)
# 事件名
for e in ['PageView','ViewContent','AddToCart','InitiateCheckout','Purchase',
          'AddPaymentInfo','Search','Lead','CompleteRegistration','Subscribe']:
    print(e, blob.count(e))
# 服务端 CAPI 特征
for pat in ['action_source','event_source_url','user_data','client_user_agent',
            'test_event_code','external_id','click_id','fbclid','_fbp','_fbc','graph.facebook.com']:
    print(pat, blob.count(pat))
```

**本次挖到的 CAPI payload（自研 SPA 的典型形态，可直接照此判读）**：

```js
{event_name:<事件>, action_source:"web", event_time:..., event_id:s,
 event_source_url: window.location.href,
 user_data:{client_user_agent:navigator.userAgent,
   em:[<邮箱>], ph:[<电话>], ln:[<姓>], fn:[<名>],
   ct:[<城市>], st:[<州>], zp:[<邮编>], country:[<国>],
   external_id:[<client_id>], click_id:[<_epik>]},
 custom_data:{currency,value,content_ids,content_name,content_category,
   contents:[{id,item_price,quantity,item_name,item_category}],num_items,order_id},
 device_info:{screen_width,screen_height,locale,languages,timezone}}
```

**判读要点**：
| 发现 | 含义 |
|---|---|
| `user_data` 里 `em/ph/fn/ln/ct/st/zp/country` **按字段拆分成数组** | 标准 CAPI 高级匹配，**浏览器像素做不到** → 服务端链路已通 |
| `action_source:"web"` + `event_source_url` | 服务端回传格式（不是前端 fbq 格式） |
| `click_id` 取到**非 `fbc` 的第三方 ID**（本次是 `_epik`） | 上面还叠了一层第三方归因工具 |
| bundle 里有 `delete(i[2]).event_id; i.push({eventID:d})` | **前端与服务端用同一 eventID 去重**，`d=hash(eventID+时间戳)` |

**动实验证去重链路（比读代码更硬）**——钩住 fbq 再点按钮：

```js
(async()=>{
 window.__calls=[]; const o=window.fbq;
 window.fbq=function(){window.__calls.push([...arguments].map(a=>typeof a==='object'?JSON.stringify(a):String(a)));return o.apply(this,arguments)};
 const b=[...document.querySelectorAll('button,a')].find(x=>/ADD TO CART/i.test(x.textContent));
 b&&b.click(); await new Promise(r=>setTimeout(r,5000));
 return JSON.stringify(window.__calls)})()
```
实测输出带 `{eventID:"39fd536c0665acbca60d71c59f17eba2"}` → **证明 eventID 真实生成，去重链路是活的**。

**枚举像素的兜底方法**：SPA 里 `window.facebookPixelConfig` 常直接暴露全部 ID，
比数网络请求更直接：
```js
JSON.stringify(window.facebookPixelConfig)        // → ["1844...","1761...",...]
JSON.stringify(window.facebookPixelDomainMap)     // → {"<id>":"",...}
```
本次靠这个拿到 5 个 ID，且与 `connect.facebook.net/signals/config/<id>` 实际请求数互相印证。

### 建站 SaaS 的识别与"测试域名"陷阱（重要，避免误判竞品）

实测 `akvapou-fb.vipshopbuy.com` 页脚原文：
> 您访问的是临时域名（akvapou-fb.vipshopbuy.com），此域名方便测试体验软件，**请勿用于线上正式网站或者进行推广运营**。

**识别建站 SaaS 的方法**：
1. 域名是 `xxx.<SaaS主域>` 形式 → DNS CNAME 查证：`socket.gethostbyname_ex()` 返回
   `('shops.vipshopbuy.com', ['akvapou-fb.vipshopbuy.com'], ['35.244.245.121'])`
   → **CNAME 指向 SaaS 统一店铺入口**
2. 静态资源全在 SaaS 共用池（`static.staticassethub.com` / `img.staticassethub.com`）
3. 页脚/`/fulfillment` 页有 SaaS 版权 + 测试域提示
4. SaaS 主域根路径 **403 + body 为空**（浏览器打开是空壳 `<head></head><body></body>`）
   → 这类 SaaS 常**无公开注册入口**，走邀约招商

**关键纪律：埋点完备 ≠ 在投广告。** 本次该站 5 像素 + 全字段 CAPI，
但 4 组 Ad Library 核查（`q=akvapou` / `q=vipshopbuy` / `q=akalibarbara` /
`view_all_page_id=61550225068279`）**全部"没有符合搜索条件的广告"**。
对照组 `q=ALIBARBAR` 同地区返回约 400 条 → 工具正常。

**结论**：埋点是 SaaS 的商品演示（要卖"CAPI 全打通"这个卖点给客户），
不代表这个域名在真投。**必须 Ad Library 反查域名/主页 ID 才能定性**，
否则会把一个演示站当成标杆竞品去分析。

### URL 参数也是情报

```
/lp?u=AirminiPro_cmp&utm_source=meta&utm_medium=cpc&utm_campaign=interest&utm_term=4950&utm_content=003
```
- `u=` **自研渠道码**（非标准 UTM）→ 站内有自己一套追踪，与平台 UTM 双轨并行
- `utm_term=` 放**价格**而非关键词 → 用价格当素材标识，说明在跑多价位测试
- `utm_content=003` 素材版本号 → 在做 A/B 测试
- 落地形式是 `/lp` 单页 + 表单 `#amForm` 锚点 + `utm_medium=cpc` → **低客单冲动消费品打法**（区别于高客单私域）

## 素材形态拆解（用户问"他们的素材长啥样/都是图片吗"时用）

2026-09-17 实测补充。用户问"某品类素材是不是以图片为主"时，**不要靠落地页产品图下结论**——
落地页产品图 ≠ 广告素材。必须回到 Ad Library 实测在投广告的媒体类型。

### 铁律：文本解析拿不到图片/视频标记，必须读 DOM

步骤 3 的文本解析脚本里，任何靠 `raw` 文本猜 `hasImg/hasVid` 的写法**都会全返回 false**（实测踩坑）。
innerText 里没有"图片/视频"字面标记，`视频时长 N:NN / N:NN` 也只出现在视频卡上。

**两个必须在 `browser_console` 里分开跑的探针**（合在一起写容易互相污染，实测多次返回空）：

```js
// 探针 A：数视频 + 读时长（这是判定媒体类型的硬证据）
(()=>{
const vids=document.querySelectorAll('video').length;
const durs=(document.body.innerText.match(/\d+:\d+ \/ \d+:\d+/g)||[]);
const bigImgs=[...document.querySelectorAll('img')].filter(i=>i.naturalWidth>80&&i.naturalHeight>80).length;
return JSON.stringify({videos:vids, n_durations:durs.length, durations:durs.slice(0,20), big_imgs:bigImgs});
})()
```

```js
// 探针 B：拿每个 video 的真实时长 + 它所在卡片的文案（验证视频素材在讲什么）
(()=>{const res=[];
document.querySelectorAll('video').forEach(v=>{let p=v,ctx='';
 for(let i=0;i<12&&p;i++){p=p.parentElement;
  if(p&&(p.innerText||'').includes('赞助内容')){ctx=(p.innerText||'').split('\n').filter(x=>x.trim()).slice(-4).join(' / ');break;}}
 res.push({dur:v.duration||null,ctx:ctx.slice(0,140)});});
return JSON.stringify(res,null,1)})()
```

**比例算法**：`图片数 = 赞助内容块数 − 视频数`。
实测澳洲 `q=alibarbar`：75 个卡片 / 8 个视频 → **图片 67 条，占 89%**。

> ⚠️ 别用 `document.querySelectorAll('div')` 逐卡片找容器——实测返回 `n:0` 或空数组。
> 直接全局数 `video` 和 `img` 最简单可靠，卡片级文案用探针 B 的向上遍历拿。

### 下载素材图做视觉验证（关键，别只看文字）

`browser_get_images` 返回的 `img` 里，**宽高 338–600 的那些是广告素材缩略图**，
宽高 45–60 的是广告主头像 —— 用尺寸区分，千万别把头像当素材分析。
`src` 带 `?stp=dst-jpg_s600x600_tt6` 的就是素材本体。

```python
# 拿到 scontent-*.fbcdn.net 的素材 URL 后，直接 curl 下载（--noproxy 直连，无需登录态）
terminal(f'curl -sS --max-time 20 -o /tmp/ad_imgs/{name}.jpg "{url}"')
```
然后逐个 `vision_analyze`，问这几个固定问题：
**有无真人/手/使用场景？是纯产品图还是带场景？请抄录画面上所有文字原文。**

### 本轮实测结论（澳洲电子烟，可直接复用为"图片素材怎么写"的模板）

| 广告主 | 画面构成 | 文字叠加 |
|---|---|---|
| Kian / alibarbarvaoeu | **双手举 5 盒产品** | LOCAL WAREHOUSE / AUSTRALIA / FAST SHIPPING |
| Alibarbar Outlet / vapeking-au | 产品堆叠陈列 | NEW ARRIVAL、FRESH STOCK、"SEPT 7 JUST LANDED!"、Fast Dispatch - 3-Day Delivery |
| Goodpuffs | **仓库周转箱in堆满货** | 明码标价：FITECH AURA12000 $280/box、Alibarbar Ingot 9000 $300/box（10盒起）|
| Alibaibai / vapingzones | 打开纸箱、产品平铺 | **无文案**，纯产品照 |
| Auvaper-AU | ⚠️ **美妆礼盒花束**（不是电子烟！）| afterpay / ZIP PAY logo、Up to 49% off |

**三个可迁移的结论**：
1. **"仓库实拍"是主视觉** —— 拍周转箱/纸箱/手举货，传递"我这儿有现货"。核心不是产品拍得多好看，
   而是**拍库存有多少**。跨品类通用：自有工坊/自有仓库的把产能拍出来就是最强素材。
2. **文字只打一个痛点：本地发货** —— 反复出现 `LOCAL WAREHOUSE` / `Fast Dispatch` /
   `2-5 Business Days` / `Stock in Sydney`，**没有一条讲口味/参数**。
3. **视频素材极短** —— 实测 8 条视频全是 **10/15/20 秒**，无一条超 20 秒；图片占比 89%。
   → 结论：这个品类**图片是主力，视频是补充且越短越好**，不是"视频为王的品类"。

### 素材层也能撞上"同名不同业主"

本轮 `Auvaper-AU` 广告账户下跑的是**美妆礼盒**，落地页 AUVAPER.COM 还挂杂货。
跟 air-jpn/宠物空运是**同一个陷阱的第二个实例**。
→ **素材拆解阶段必须抽查实际画面**，不能只按广告主名归类；否则会把美妆素材当成电子烟素材写进策略。

## 步骤 6：写表 & 交付
- 先给**结论：谁是标杆 + 为什么**（用上表的硬信号）
- 再给**行业投放全景表**：广告主 | 落地页 | 投放特征（连投天数/CTA/多版本）
- 再给**可抄清单**：标杆做法 → 用户自己站的对应动作（**必须做这个映射**，用户要的是"怎么让我的站变好"）
- 最后列出**已知但没拿到的**（真实访问量等），别装作拿到了

## 常见陷阱

- ❌ 认为 Ad Library 403 拿不到 → **浏览器可用，curl 不可用**
- ❌ 用 `browser_snapshot` 抓 Ad Library → 返回空，要用 `browser_console` 读 innerText
- ❌ 试图调 Ad Library GraphQL/内部 API → 端点错、返回空，白费力气
- ❌ 用宽泛品类词搜索（`vape`）→ 630条噪声；用品牌名/爆款型号
- ❌ 把落地页上的"N人正在浏览"当真实数据 → 多为营销插件造数，只记录文案
- ❌ 只给同行清单不给映射 → 用户要的是"我该抄什么到自己站上"
- ❌ 通过代理 curl 这些站 → 实测 **proxy 会挂住导致命令超时被 BLOCKED**；用浏览器或 `--noproxy '*'` 直连
- ❌ 漏掉 `search_type=keyword_unordered` → 结果刷不出来，误判\"没人在投广告\"
- ❌ 拿一条搜索的结果数下结论 → 结果数会抖动，多关键词重搜并合并去重
- ❌ **默认广告主名 = 业务类型** → 同名不同业主，必须看落地域名才能定身份（见下）
- ❌ **非英语市场用英文品类词搜** → 整套结果跑偏，必须换当地语言（见下）
- ❌ **SPA 站 grep HTML 得 0 就判"没埋点"** → Vue/React 站证据全在 JS bundle，必须下载后本地搜（本次差点漏掉 5 个像素 + 完整 CAPI）
- ❌ **把"埋点完备"当成"在投广告"** → 埋点可能是建站 SaaS 的演示/卖点；必须 Ad Library 反查域名与主页 ID 定性
- ❌ **因为主域 403 就放弃该站** → 静态资源 CDN 域（`static.*.com`）通常不设 WAF 可直连，bundle 照样拿得到
- ❌ **用落地页产品图回答"他们素材是图片还是视频"** → 落地页产品图 ≠ 广告素材；必须 Ad Library 数 `<video>`
- ❌ **靠文本解析猜 hasImg/hasVid** → innerText 无媒体类型标记，会全部返回 false；必须读 DOM
- ❌ **把 `browser_get_images` 里 60x60 的广告主头像当素材分析** → 按尺寸区分，338–600 的才是素材缩略图
- ❌ **素材拆解只看广告主名** → 实测 Auvaper-AU 账户下跑的是美妆礼盒，必须抽查实际画面
- ❌ **在关键词搜索结果页用 `browser_get_images` 抓「某个广告主」的素材** → 关键词搜返回的是**所有广告主的混合结果**，抓到的图是混的。2026-10-05 实测：想抓 Maker School 的图，实际下到的是 Ezducate 等其他广告主的 UI 图，白跑一轮 vision。**要某个广告主自己的素材/全部广告，必须进它的主页视图：`/ads/library/?view_all_page_id=<ID>&search_type=page&media_type=all`**（从广告卡点广告主名进入）。
- ℹ️ **Skool 社群落地页 curl 直取可用**（`skool.com/<社区>/about`，~340KB）—— 英文盘 AI课/知识付费的标配落地页形态，一条 curl 就能拿到完整 offer 结构（会员数/价格/价值堆叠/评价/CTA）。

## 非英语市场（JP 实测）：必须用当地语言搜，且噪声类型不同

2026-09-16 实测 `country=JP`：

| 搜索词 | 结果数 | 命中率 |
|---|---|---|
| `q=vape`（英文） | 68 | **≈0%** — 全跑偏成电子书/Kindle/护肤/短剧/游戏 |
| `q=air-jpn`（域名） | 29 | 高（但混入同名不同业主） |
| `q=電子タバコ` | 42 | 中 — 混入烤肉店/Tabelog/餐饮（Meta 用正文语义匹配，不看行业） |
| `q=ベイプ` / `q=ニコチン` | 19 / 41 | 中 |

**规律**：非英语市场用**英文品类词 = 直接跑偏**（`vape` 在 JP 返回的是 `Vape Pod Simulator & Gun Sound` 这类无关App、以及大量英文电子书广告）。
改用**当地语言的品类词 + 品牌名 + 落地域名**三种混搜，再合并去重。

**JP 的噪声类型**（跟澳洲完全不同，别套澳洲经验）：餐饮/居酒屋/Tabelog 店铺推广、短剧推广、Kindle 电子书、护肤/保健品。
JP 市场还有大量 `get rich` 类站群广告（落地页是 `REELSHORT.COM` / `BVHWYSGNGSHOP.COM` / `DMMBPNYY.COM` 这类随机字母域名），**一律忽略**。

## ⚠️ 同名不同业主陷阱（必查落地域名）

实测：广告主名 `Air mini Pro` 名下同时挂着
- `AIR-JPN.SHOP`（电子烟，目标）
- `PETAIR.JP/LP/RETURN-TO-JAPAN/`（**宠物国际空运**，完全无关行业）

两者共用同一个广告账户名。**只看广告主名会把宠物空运的数据当成电子烟投放来分析**，结论直接错。
→ 提取时**必须把落地域名一起提出来**，按 `广告主名 + 落地域名` 组合去重定性，不要按名字单独归类。

## 市场结构要先判断：能不能投广告是法规决定的

日本电子烟实测结论：**能投 FB 广告的只有「ニコチンフリー（无尼古丁）」产品**。
含尼古丁产品受薬機法管制，Meta 直接拒登 → 这些站（mymoods / ecigar4jp）**一个 FB Pixel 都没装**，全走 **SEO + A8.net 联盟**。

**推论方法（跨市场通用）**：如果某市场的同行样本里**绝大多数没装 FB Pixel**，先别下\"他们不重视投放\"的结论——
去查**该品类在当地是否受投放法规限制**。受限品类的正确对标动作是看 SEO/联盟，不是看广告。

反向验证：本次 JP 只有一个玩家连投 4 个月（2026-05-29 → 09-15 仍在投），且像素四件套全装
（FB Pixel + TikTok Pixel + GA/GTM + Clarity）→ 这种\"唯一玩家 + 全像素\"的组合 = 合规赛道的早期红利位。

## curl 403 ≠ 拿不到 → 浏览器回落（通用模式）

实测 `air-jpn.shop`：curl 返回 **403 / size 520**（Cloudflare），但 `browser_navigate` 完全可用，直接拿到完整商品结构+价格+像素。

这跟 Ad Library 是**同一个模式**：`curl 403` 不代表站点不可达。
**指纹提取阶段用 curl 快速筛活（省时间），但 curl 失败的目标不要直接判死，用浏览器复查一遍。**
Cloudflare 保护站 + 电商独立站是高发组合。

## 相关技能

- `competitor-site-batch-audit` — 批量发现域名 + 提取平台/像素/联系指纹（本技能的发现阶段）
- `facebook-ad-whatsapp-funnel-analysis` — 拿到广告数据后的漏斗建模
- `search-engine-bypass-methodology` — 搜索引擎全封时的替代数据源
