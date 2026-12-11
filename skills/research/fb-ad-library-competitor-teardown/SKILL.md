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
# 拿到 scontent-*.fbcdn.net 的素材 URL 后下载（无需登录态）
# ⚠️ 2026-10-08 实测修正：这台机器的出口 IP 直连 fbcdn 会返回 000/超时（--noproxy 失败），
#    必须走 Xray 代理 http://127.0.0.1:10809（实测 200）。别照抄"直连"，先试直连再回退代理。
terminal(f'curl -sS --proxy http://127.0.0.1:10809 --max-time 25 -o /tmp/ad_imgs/{name}.jpg {shlex.quote(url)}')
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

### ⭐ 逐广告主数「图/视频比」的正确姿势（2026-10-14 实测，一次调用拿全页）

想给一批同行填「素材形态（几图几视频）」时，**不要逐个进主页视图**（那要 N×2 次调用）。
关键词结果页里一次就能拿全，关键是**「卡片列表容器 + 名字配对」**：

1. **定位卡片列表容器**：遍历 `div`，取「子元素中 ≥50% 含『赞助内容』」且 kids 数最多的那个 → 它的**直接子元素就是卡片**（实测 86 个 kids = innerText 里 86 个『赞助内容』，数量应相等）
2. **广告主名**：仍用 `body.innerText.split('赞助内容')`，第 i 张卡片的名字 = 第 i-1 块的**最后一行**（顺序与卡片 DOM 顺序一致）
3. **媒体类型**：每张卡片 `querySelectorAll('video').length ? 'V' : 'I'`

```js
(()=>{const t=document.body.innerText;const blocks=t.split('赞助内容');const names=[];
for(let i=1;i<blocks.length;i++){const p=blocks[i-1].split('\n').map(x=>x.trim()).filter(Boolean);names.push(p[p.length-1]||'?');}
let list=null;document.querySelectorAll('div').forEach(d=>{const kids=[...d.children];if(kids.length<5)return;
 const hit=kids.filter(k=>(k.innerText||'').includes('赞助内容')).length;
 if(hit>=kids.length*0.5){if(!list||kids.length>list.kids.length)list={el:d,kids:kids};}});
const n=Math.min(names.length,list.kids.length);const agg={};
for(let i=0;i<n;i++){const mt=list.kids[i].querySelectorAll('video').length?'V':'I';
 agg[names[i]]=agg[names[i]]||{V:0,I:0};agg[names[i]][mt]++;}
return JSON.stringify({n_cards:n,agg:agg});})()
```

实测产出（TW/AI變現）：頭家校院 14V/0I、E-com Iron Man 7V/0I、登島者學院 0V/3I …；
（MY/AI变现）：freedombusiness 系合计 17V/1I、Genesis Ai 0V/5I。

**主页 ID/链接**：同一张卡片里 `a[href*="facebook.com/"]` 就是广告主主页。实测两种形态——
新式主页给**数字 ID**（`facebook.com/61568743345964`），老主页给**vanity 短链**（`facebook.com/headhomeuni`）。
卡片里不一定带锚点（部分卡片没有），所以**能填多少填多少**，别为凑 ID 逐个进主页视图。

⚠️ **别用「卡片 innerText 最后一行」当广告主名** —— 实测那一行常是 CTA 按钮文字（「立即注册」「查看详情」）或视频时长（`0:00 / 0:38`）。
名字只能取自**上一块 `赞助内容` 的最后一行**。

### 抽素材图做视觉验证（批量版：拼图 + 一次 vision）

拿卡片里 `img` 的 `scontent/fbcdn` URL（**过滤掉 `s60x60`/`p60x60`/`s45x45` 的头像**，只留 `stp=dst-jpg_s600x600` 或视频 poster），
走代理 curl 下载 → PIL 拼成一张 contact sheet（每格左上角烧编号）→ **一次 `vision_analyze` 问全部格子**：
「逐格 (a) 有无真人出镜 (b) 画面类型 (c) 抄录最大主标题原文」。8 格一次跑完，比逐张问省 7 次调用。

## 步骤 6：写表 & 交付
- 先给**结论：谁是标杆 + 为什么**（用上表的硬信号）
- 再给**行业投放全景表**：广告主 | 落地页 | 投放特征（连投天数/CTA/多版本）
- 再给**可抄清单**：标杆做法 → 用户自己站的对应动作（**必须做这个映射**，用户要的是"怎么让我的站变好"）
- 最后列出**已知但没拿到的**（真实访问量等），别装作拿到了

## 广告落地域 vs 品牌主站：可能是两家不同主体（2026-10-14 实测 freedumx）

判"谁在运营这个盘"时，**必须查广告真正落地的那个域**，不能只看品牌主站：

| 域名 | 页脚「營運公司」 |
|---|---|
| `freedumx.io`（**广告 CTA 指向的落地域**） | **FLOW INNOVATIONS LIMITED** · 香港观塘伟业街 143 号 1/F 135 室 · 电话 +852 44059024 |
| `freedumx.ai`（品牌主站） | 厦门亦森出海科技有限公司 |

→ 华语盘典型**双层主体**：对外收款/条款/隐私挂**香港公司**（承接海外支付与合规），国内工商留**大陆公司**（国内业务/招聘）。
**做法**：落地域 + 主域各取一次页脚 / 服务条款 / 隐私政策 **三处**主体名，对比后才定性。只查主站会漏掉真正的收款主体。

**附带判据**：**币种 ≠ 投放地区**。实测该盘定价 **HKD**（早鸟 HK$367 / 原價 HK$2,317 ≈ US$47/297）但广告**只投台湾** → 别用币种反推投放国；币种可能只是默认币，或"准备扩港澳/东南亚华人"的信号。

### 主页视图 URL 失效时怎么拿主页 ID（2026-10-14 实测）

`view_all_page_id=<ID>&search_type=page` 会偶发返回「**没有符合搜索条件的广告**」，而**同一时刻**关键词搜索 `q=<品牌>` 仍能出几十张卡 → **不是主页停投了**，是这次页面视图没渲染出来。别据此下"主页被封/停投"的结论。两条补救：

1. 从广告卡片的**广告主名锚点 href** 直接读主页 ID（最可靠）：
```js
[...document.querySelectorAll('a')].map(a=>a.getAttribute('href')||'')
  .filter(h=>/facebook\.com\/\d+\/?$/.test(h))
// → ["https://www.facebook.com/61582855526986/", ...]  同一 ID 反复出现 = 单一主页
```
2. 点广告卡里的广告主名进主页视图，再读 URL 上的 `view_all_page_id`。

**顺带**：主页名会改（实测同一 ID 从「AI Agent Workflow Lab」改成「AI Agent 一人公司研究所」）→ **按 ID 归并，不按名字**。

### browser_console 里写长 async 循环会被 30s 工具超时掐断

`for(let i=0;i<14;i++){scroll; await 3s}` ≈ 42s → 直接 `Command timed out after 30 seconds`，白等一轮。
**拆成两次调用**：先跑"等待 + 滚动"（≤8 轮 × 2.5s ≈ 22s），再单独跑解析脚本读 `innerText`。
滚动不足时**宁可少抓卡片，也不要在结论里写"没有新增广告"**——本次 TW 抓到 38 张 vs 上次 81 张 = 懒加载/风控抖动，不是投放变少。**卡片数只能当"抓到了多少"，不能当"总共多少"。**

## 交付形态：同行池表必须带「相关性 + 判断依据」两列（2026-10-14 用户要求重做后定型）

首版只列了「广告主 / 落地域 / 投放期」→ 用户直接指出**「有一些不是 AI 课的吧」**，
整表返工。**教训：同行池表的第一版就要自带验真列，别等用户抽查。**

定型结构（14 列，可直接复用）：

```
盘口 | 相关性 | 广告主/主页名 | 主页ID | 落地域名 | 实测首投 | 实测最新投
| 投放地区 | 漏斗形态 | 价格(实测) | 素材形态 | 判断依据(广告原文) | 备注 | 抓取日
```

- **相关性列三值**：`✅AI课` / `⚠️邻近（AI只是工具，或平台/B2B/招商/认证IT课）` / `❌无关`
- **判断依据列 = 广告原文摘录 或 落地页实证 + AI 词命中次数**，必须能回溯到证据（用户明确禁止无证据结论）
- **❌无关的行移出数据区**，只在说明区留一份「已剔除清单（含剔除原因）」—— 数据区保持干净，剔除痕迹仍可审计
- **说明区（表尾）必写**：来源=Ad Library 浏览器实测（非第三方 spy）／「首投/最新投」只代表本次抓到的卡片／
  Ad Library 不给花费·曝光·ROAS 所以**没有金额列**／地区判据=命中即在投／「待抓」的含义

**必须主动做的 4 类噪声剔除**（本轮实测全踩过，剔了 16 项）：
1. 名字像但实为工具/App：Clarymind（手机使用管理 App）、Chatartpro（AI 绘图 App）
2. 挂了 AI 词但主业无关：AI Network 全智網（Cisco/CompTIA **IT 认证**）、Prominds（TikTok 运营）
3. 卖货/分润/招商，不是课：風霈學院（带货分润）、AIShareNow（招商）、Neftsoft（包网系统）
4. 完全无关的泛广告（泛词搜索的必然产物）：手游、医美、股票 App、打印机、补习班、房仲/保险/餐饮

**判「是不是课」的硬判据**（按下面顺序，比看名字靠谱）：
① 落地页 grep AI 词命中数（0 次 = 不是 AI 课；2 次 = 蹭词）→ ② 落地页首屏主张是「教/培训」还是「卖工具/卖货」
→ ③ 广告原文里的动词（「學會/教你/培訓」vs「下載/購買/加盟」）。

### dashboard 用法：JS 壳站用浏览器渲染，别用 curl 下结论

`curl` 只回 <600 字符（JS 壳）或 TLS 失败的站，**不代表拿不到** —— 走浏览器渲染即可。
本轮实测补充的失败清单：
- **浏览器报「证书无效」**：`headhomeuni.com`（TLS 链不完整，curl/浏览器都拦）
- **DNS 不解析 + 直连被拒**：`kolable.app` / `pcschool.com.tw` / `autopo.go` / `twp.wbcspace.top`
- **根域跳 Google 页 = 疑似域名已失效**：`c8tw.com`

这类站**宁可标「待抓」也不要瞎填**，并把拿不到的原因逐条写进说明区 —— 用户会自己打开截图回填。

## ⭐ 三档判定：必须把「不是纯 AI 课」单独标出来（2026-10-15 用户明确要求）

用户原话：**「不是纯 AI 课 标记在表格中记得」**。只写「✅相关/❌无关」两档**不够** ——
因为大量玩家**挂着 AI 词、实际主营是别的**，混进纯 AI 课池会污染后续的素材/对标分析。

**三档 + 两个排出档（用户抽查后定型的判据）**：

| 判定 | 含义 | 实测例子 |
|---|---|---|
| `✅纯AI课` | 主营就是 AI 课/AI 变现培训 | 六指淵 Huber（Python+AI 自动化，480条）、Daojie（Claude/ChatGPT 实战）、职场达人（剪映变现） |
| `⚠️混课(非纯AI)` | **主营是别的**，AI 只是模块或引流钩子 | 赫綵電腦設計學院（室內設計/UI-UX/編曲）、AI蜂潮（iPAS 职训證照，AI 是钩子）、資展國際（就业养成班，AI 一个模块）、Two Studio（29年平面设计院，AIGC 是增值包 RM2599/2999）、Blue Pillar（景观/建筑管理） |
| `❌非AI课` | 完全无 AI 卖点，误命中 → 剔除 | FanFan（儿童 STEAM 教具）、郝旭烈（財報/房产课）、享学（Excel 网课）、学达在线（补习班）、V IMAGE（美睫）、SK Go Tech（屏幕硬件） |
| `❌无在投` / `❌已停投` / `❌未确认` | Ad Library 查无本尊广告 | Academy of Business Malaysia（5万条泛命中中本尊未出现）、Elite Victory Group、Yesir 鄭凱名（"没有符合搜索条件的广告"） |

**归类要点**：
- 「⚠️混课」不是「不重要」——它证明 **AI 在中文/东南亚市场是强引流词**（连设计院、职训所都在用），
  但**不能算作 AI 课同行**。表里必须两种信息都在：主营是什么 + AI 扮演什么角色。
- **别用「有没有 AI 词」判档**：⚠️混课的广告原文里 AI 词出现次数可能比 ✅纯AI课还高（钩子属性）。
  真正的判据 = **落地页首屏主张是「教 AI」还是「教别的」**。
- 表尾必附判定标准说明块（`✅纯AI课` / `⚠️混课(非纯AI)` / `❌非AI课` / `待验证` 四行），
  否则下一轮读表的人（或未来的自己）会把混课当纯 AI 课用。

**本轮实测分布**（32 家逐个验证）：✅纯AI课 12 ／ ⚠️混课 6 ／ ❌非AI课 9 ／ ❌无在投·已停投·未确认 4 ／ ⚠️待精查 1。
两个规律：**新马华人盘纯 AI 课最密集**（线下低价体验课 RM49/RM59 包午餐 → 升单漏斗成熟）；
**台湾盘混杂最严重**（真纯 AI 课只有 5 家）。

## ⭐ 「找和我们差不多的同行」= 先确认盘口，别看业务惯性（2026-10-19 实测踩坑）

用户说「找一下我们比较适合的同行吧 和我们差不多的」时，**不要默认套最近做过的业务**。
本轮第一反应按「中东定制女包」跑了 4 组阿拉伯语关键词（AE/SA），
结果全是工厂 OEM 招商、站群铺货、短剧噪声 → 用户一句「不是中东女包」整轮作废。
第二猜「IG 英语市场」也被否；真实答案是 **「是我的 AI 课程付费的」**（即 freedumx.ai 那个盘）。

**纪律**：盘口不明的第一句就问「品类 + 国家 + 客单价 + 是 FB→WhatsApp 还是落地页卖课」，
确认后再动手。**问一句的成本 ≪ 白跑 4 组搜索 + 落地页拆解。**

### ⭐ 「用我的 ins 账号去找同行」= 走 Ad Library，不是 IG 搜索（2026-11-03 实测）

用户说「用我的 ins 账号去找一下同行」时，**实际意图是「以我/我的身份找同行」，不是「用 IG 的搜索接口」**。
本轮先按 IG 内部 topsearch 试了一轮，全部失败后才回到 Ad Library——白花 4 次调用。**直接上 Ad Library。**

**IG 搜索路线已全面失效（2026-11-03 实测，别再试）**：

| 路线 | 结果 |
|---|---|
| `~/.hermes/cookies/instagram_cookies.json` 里的登录态 | ❌ **彻底失效**：`current_user` 返回 `require_login:true`；warm session 后 cookie jar 显示 **`sessionid deleted`**（IG 服务端主动删除）→ warm/换 CSRF 都救不回来 |
| `web/search/topsearch/` | ❌ 无登录态直接返回 404 HTML「Page Not Found」 |
| DuckDuckGo html 版 `site:instagram.com` + 中文关键词 | ❌ 返回空（三个查询全空） |
| 无登录 OG meta 抓 `og:description` | ✅ **仍可用**：`bagexpert55` = 859 粉、`bagmaster6688` = 14K 粉（只给粉丝/关注/帖子数） |

**纪律**：cookie 失效时**不要试图修复/重登**（会触发风控且产品号禁区）。
同行调研直接走 Ad Library（`country=<目标国>&q=<关键词>`），它给的信息（广告主、落地域、首投日期、在投条数、广告原文）**比 IG 搜索有用一个量级**。

### ⭐ 台湾 AI 课关键词有效性实测（2026-11-03 更新，取代旧的「AI變現 有效」结论）

本轮 `country=TW` 逐个实测，**旧技能里「台湾用 AI變現 有效」的说法要修正**：

| 关键词 | 卡片数 | 命中质量 | 结论 |
|---|---|---|---|
| `AI自動化` | 101 | **高**（Ryan x Code Gym、六指淵、AI 先行者計畫、AI 普拉斯、雷蒙三十、AI Agent 一人公司研究所） | ✅ **最佳** |
| `AI Agent` | 108 | **高**（張修修、雷蒙三十、李佳達、黃昭瑛、劉佳怜 Nina） | ✅ **最佳** |
| `實戰營` | 86 | **中高**（電商人妻、酷炫老師、JKL Jemmy、ShiFu、張修修） | ✅ 有效 |
| `AI變現` | 86 | 中（混入 ECOVACS 扫地机、Furbo 宠物相机、MeepShop） | ⚠️ 可用但需过滤 |
| `AI 課程` | 110 | **低**（tutorJr、AmazingTalker、IELTS、赫綵、兒童 STEAM、健身、醫美） | ❌ 泛课噪声大 |
| `變現` | 93 | **极低**（Jewel Cafe 当铺、Relove 护肤、医美诊所、宠物公园） | ❌ 泛词不可用 |
| `Claude` | 89 | **低**（Advancing AI 15条、Perplexity 12、Marcus Levin 12 阿拉伯语、Iman Gadzhi 6 —— **全是海外广告主**） | ❌ 混入海外盘 |

**可复用的关键词组合**：`AI自動化` + `AI Agent` + `實戰營`（三个就能覆盖台湾盘绝大部分纯 AI 课）。
**通用规律**：中文 AI 课盘用「**技术动作词**」（自動化/Agent/實戰營/建站）比用「**变现词**」（變現/賺錢）精准得多——
变现词会被电商/医美/当铺/宠物等所有想赚钱的行业抢走。

### 2026-11-03 台湾盘最新排名（用于判断市场是否还有效）

| 广告主 | 在投量 | 定性 |
|---|---|---|
| **AI Agent 一人公司研究所**（亦森 freedumx，ID 61582855526986） | 20+，**10/20–10/28 连续上新** | ✅ 仍活跃，最新《LINE AI 超級助理實戰課》 |
| **AI蜂潮** | 15+（铺量最猛） | ⚠️ **混课**：主营 iPAS 证照 + 青年求职，AI 是钩子 |
| **張修修的不正常人類研究所** | 多条，限时 3 折倒计时 | ✅ 钩子最锐（「四小時打造五支 Agent」= 交付物具体化） |
| **赫綵電腦設計學院** | 多条 | ⚠️ 混课：室內設計/UI-UX/編曲 |
| **ShiFu｜讓大師成為你的師父** | 多条 | ✅ 平台化名师矩阵 |
| **雷蒙三十 / 六指淵 Huber / 林彥文 Vibe Coding / Summer's Lab / 劉佳怜 Nina** | 1-2 | ✅ 纯 AI 课，小盘 |

**判读**：台湾**纯 AI 课只有 5-6 家**，其余全是职训/设计院混课。
亦森自己已是该市场在投量最大的一家 → 市场被验证，但也在自己扛市场教育成本。

### 马来西亚盘 vs 台湾盘：漏斗形态根本不同（2026-11-03 实测）

同一批关键词换 `country=MY` + 简中 `AI变现`（78 卡）：

| 市场 | 头部 | 漏斗形态 |
|---|---|---|
| **台湾** | 一人公司研究所 20+ / AI蜂潮 15+ | **落地页卖课**，价 USD 47–297（HKD/NT$ 标价），一次性付款·终身观看·7天退款 |
| **马来西亚** | AI 网络自由创业 10 / Freedom Business 6 / Genesis Ai 6 / 策浪 StratWave 4 | **导 WhatsApp 私域**（大量 `whatsapp.com/send`），低价体验课 RM38–59 当钩子 |

→ **判断某个华语盘该怎么打，先看它的漏斗形态**：TW = 自有落地页+支付通道；MY = 私域+低价体验课升单。
两者素材策略、素材量级、客单价完全不同，**不能把 MY 的做法套到 TW**。

### 已确认盘口的速查（同用户多盘并行，别混淆）

| 盘 | 关键词 / 国家 | 状态 |
|---|---|---|
| 中东定制女包 $750 | 阿语 `حقيبة` 等 · AE/SA | ❌ 已排除，用户明确说过不是这个 |
| IG 英语内容盘（bagexpert55） | 英语 · US/UK/CA/AU | 内容盘，不是找广告同行 |
| **AI 课（freedumx.ai / 厦门亦森）** | **繁中 · TW**（HK/MY/SG/US 均 0 条） | ✅ 本次目标 |

## 台湾 AI 课盘实测排名（2026-10-19，可直接复用）

`country=TW`，关键词轮询 `AI變現` / `AI 課程` / `AI Agent` / `AI自動化` / `n8n` / `Claude` / `ChatGPT` / `實戰營` / `獲客營` / `副業` / `課程`，
用「广告主出现次数」当铺设量的代理指标：

| 排名 | 广告主 | 实测首投 | 在投条数 | 落地域 | 定性 |
|---|---|---|---|---|---|
| 1 | 頭家校院 Headhome University（赞助方=碳水堂有限公司） | 2026-01-15 | **80**（关键词下 250 条结果） | workshop.headhomeuni.com/acq/ | ✅ 最强对标（获客课，非纯 AI） |
| 2 | E-com Iron Man 電商鐵軍 | 2026-07-06 | **77**（96 条结果） | ecomironman.my1shop.com | ✅ 漏斗最像私域打法 |
| 3 | AI Agent 一人公司研究所 | 2026-08-27 | **32**（34 条几乎全量） | — | ✅ 最贴纯 AI 课定位 |
| 4 | 登島者學院 | 2026-05/07 | 16+4 | — | ⚠️ 混课（个人品牌/斜杠） |
| 5 | DNSchool 數位遊牧學院 | 2026-02起 | 3-4 | — | ⚠️ 小盘 |
| 6 | 短影片鍊金術｜安達老師 | 2025-03起 | 3 | — | ⚠️ 老盘量小 |
| 7 | 圭話行銷 / 四意教育學院 / 國煜ai實戰筆記 | 2026 | 1-2 | — | 测试期 |
| — | AI蜂潮 / ShiFu / AI普拉斯 / Ryan x Code Gym | 2026 | 1-3 | — | 测试期，不算对标 |

**判读结论**：freedumx.ai 在台湾**没有直接同量级对手**；头部 80 条在投 = 该市场正常竞争量级，
一个 offer 只跑几条说明测试量不足（至少 20-30 条不同素材才算进场）。

### 三个可直接抄的机制（本轮落地页实证，非推测）

1. **頭家校院 = 反向筛客 + 交付物具体化**
   - 落地页明文「月營收 30 萬以上」才适合、「還沒有產品或營收 → 先不要報名」→ 主动砍掉低质线索
   - 证明堆料：636 条评价 4.84 分 + 18 张学员战绩卡（直接變現 400 萬／非直播營收破 100 萬…），**每张带「看原始截圖」按钮**
   - Day-by-day 交付物：「Day1 上午 → 一個明確的定位」「Day2 傍晚 → 你的 30 天行動計劃」（不是"学会"，是"带走一样东西"）
   - 入口：免费 1 对 1 线上咨询（`#book` 锚点）
2. **電商鐵軍 = 低价门票课做中间层**
   - 漏斗：FB 广告 → 2 小时直播 webinar → **NT$299 门票课（划线 NT$5000）** → 后端「百萬電商鐵軍班」
   - 建站用 **1shop 一頁購物**（`my1shop.com`），单页 + 内嵌结账，无需自研
   - 文案全是「素人 + 具体数字 + 不囤货不投广告」：豆花店 60萬+／52 歲不會用電腦 30萬+／車禍休養仍維持收入
   - **一个落地页跑 77 条不同素人故事的广告** = 换人不换 offer 的素材量产法
3. **AI Agent 一人公司研究所 = 单品单钩子堆量**
   - 32 条在投几乎同一句文案「Chat、Cowork、Code、Agents 一次教会你」
   - 最省钱有效：一个 hook 反复投，不做多角度

## ⭐ 逐家验证的正确做法（省调用、能落表）

**不要逐个进主页视图**（实测 `view_all_page_id` 拿不到数字 ID 时，只有 vanity 短链；
FB 主页访问撞登录墙；`search_type=page` 会被强制转成 `keyword_unordered`）。
**改用「搜主页名 → TreeWalker 切块 → 对齐广告原文」**，实测可行且快。

```js
// 一次调用拿全页广告（关键字搜索页），返回纯字符串数组避免转义炸掉
(()=>{const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);const a=[];let n;
 while(n=w.nextNode()){const s=n.textContent.trim();if(s)a.push(s)}
 const parts=a.join('\n').split(/资料库编号：|資料庫編號：/);  // 简繁两种都要切
 let res=[];let c=0;
 for(let i=1;i<parts.length&&c<6;i++){const p=parts[i].split('\n').map(x=>x.trim()).filter(x=>x);let b='';
  for(const x of p.slice(1)){if(x.length>18&&!/平台|开放|赞助|查看|下拉|条广告|开始投放|使用这个|这条广告/.test(x)&&!/^[0-9]+$/.test(x)){b=x;break}}
  if(b){res.push(p[0]+' >> '+b.slice(0,170));c++}}
 return res.join('\n')})()
```

**⚠️ `browser_console` 转义雷区（本轮踩了 3 次，全部返回
`Invalid response: unexpected end of hex escape at line 1 column N`）**：
- 返回**含 emoji 的字符串**（`🤖` 等 surrogate pair）→ 炸
- 返回**含正则 `^` 字面量或复杂嵌套对象的 JSON.stringify** → 炸
- 修法：**只返回简单字符串数组**，用 `array.join('\n')` 而不是 `JSON.stringify(obj)`；
  正则里避免 `^`，或改用 `.test()` 分步执行；emoji 用 `[\u4e00-\u9fa5A-Za-z0-9]` 白名单过滤掉。

**总结果数（`总数=N`）只做参考，不做结论** —— 关键词泛命中常见几万条
（实测 `SK Go Tech` 76条、`Academy of Business Malaysia` 5万条、`Blue Pillar`
3900条，**本尊广告只是其中几张**）。判「有没有在投」= **本尊卡片是否出现在结果里**，
不是看总数大小。

## 批量补主页ID：26/32 一跑拿到的做法（2026-10-15 实测）

给整张同行池表补齐缺失主页ID时，**逐家开浏览器太慢**（N×2 调用）。实测一次脚本批抓拿到 26/32。
落盘文件：`/root/.hermes/data/adlib_pageids.json`（建池表时优先复用，别再重抓）。

- **跑法**：`python3.11`（默认 `python3` 无 playwright）+ 后台跑（前台 60s 超时会掐断，
  实测整套 ~30 家要几分钟）→ `nohup ... &` 后轮询输出文件。
- **每家的抓法**：搜 `q=<主页名>` 或 `q=<落地域名>`（域名比中文名精准，见上文「中文名搜索失效」节），
  再在卡片 DOM 里取 `a[href*="facebook.com/"]` 的 slug/数字ID。
- **抓不到的 6 家**（Korean trends / 訓練通 / Yesir 鄭凱名 / Elite Victory / 兔兒毛毛姊妹花 / 打造人间天堂重复项）
  有个共性：**名字是泛词或已停投** → 泛词搜会被海量无关卡淹掉，停投的搜不到卡。
  **判定：抓不到 ≠ 不存在**，表里标「未查到」并留原因，别硬凑。
- ⚠️ 与上文「Playwright 直连 Ad Library 不可用」不矛盾：**关键词结果页** playwright 拿不到
  （headless 被拦，0 结果）；**这一批是走内置 browser 工具驱动 + 落盘**，不是裸 playwright 抓搜索页。
  裸 playwright 只能当模板骨架，真正抓取仍要 browser 工具的 stealth 会话。

## ❌ Playwright 直连 Ad Library 不可用（本轮实测）

自己写 `python3.11 + playwright` 脚本直连 `facebook.com/ads/library`，
**返回 `总数=? 抓到=0`**（headless 无 stealth、无登录态，被 FB 拦）。
→ **必须用内置 `browser_navigate` 工具**（带 stealth 会话），不要试图用本地 playwright 替代。
脚本 `/root/.hermes/scripts/adlib_batch_verify.py` 保留作模板，但要替换为 browser 工具驱动。

## 🚨 铁律：浏览器「全部查不到 / 页面空白 / Target crashed」时，先查磁盘和内存，不是 Meta 的问题

**2026-10-30 实测事故**：一整轮 Ad Library 抓取全部异常，表现极易被误判成「同行都停投了」：

| 表象 | 真实原因 |
|---|---|
| `browser_navigate` 返回 200/1.6KB，但 `document.body.innerText.length === 0`（htmlLen 却有 696KB） | Chromium 渲染进程起不来 |
| `browser_console` 报 `page.evaluate: Target crashed` | 同上（进程被 OOM / 无磁盘可写） |
| `browser_vision` 截图空白 | 同上 |
| 所有 `view_all_page_id` 主页视图都返回「没有符合搜索条件的广告」 | 同上 —— **不是主页停投** |

**根因**：根分区 **40G 用满 100%**（Chromium 无法创建 profile/临时文件），
以及 `.git` 里堆积 **13.7G 的 `tmp_pack_*` 垃圾临时文件**。

**排查顺序（30 秒内定位）**：
```bash
df -h / /dev/shm /tmp          # 先看磁盘！100% 一切皆假失败
free -m                        # 再看内存（本机 1.9G，Chromium 很吃紧）
ls -la <repo>/.git/objects/pack/ | head   # tmp_pack_* 是 git gc 中断留下的垃圾
```

**修复**：
```bash
# 停掉正在跑的 git gc/pack-objects（gc 本身会继续吃磁盘、越跑越满）
pkill -9 -f "git gc"; pkill -9 -f "git pack-objects"
rm -f <repo>/.git/objects/pack/tmp_pack_*
pkill -9 -f agent-browser; pkill -9 -f chrome-headless-shell   # 再重启浏览器
```
实测清理后 **100% → 56%，空出 17G**，Ad Library 立刻恢复正常（一次返回 61K 字符）。

**纪律**：
- **不要在磁盘 100% 时跑 `git gc`** —— 它会写新的临时 pack，让磁盘更满，最后超时白跑。
- 抓取类任务开工前 **先 `df -h /`**，比事后逐个怀疑关键词靠谱得多。
- ⚠️ **看到「全部同行都没在投广告」这种异常整齐的结论，第一反应必须是怀疑自己的环境**，而不是写进报告。本轮差点把「頭家校院/數位槓桿/亦森全部停投」当成市场结论交付（其中亦森后来证实是在投的，只是不投 TW）。

## ⭐ gspread 写表的两个坑（2026-10-15 实测，各踩一次）

**坑 1：`ws.resize()` 静默失败。** 想把表从 14 列扩到 18 列，
`ws.resize(rows=80, cols=18)` 执行后**没报错但列数没变**，后续写入继续报列越界。
**正确做法：用底层 `batch_update` 改 `updateSheetProperties`**：

```python
sh = gc.open_by_key(SHEET_ID)
body={"requests":[{"updateSheetProperties":{"properties":{
    "sheetId": TAB_GID,                       # 用 gid，不是名字
    "gridProperties":{"rowCount":80,"columnCount":18}},
    "fields":"gridProperties.rowCount,gridProperties.columnCount"}}]}
sh.batch_update(body)
```

**坑 2：报错 `Requested writing within range ['<tab>'!F4:N4], but tried writing to column [O]`。**
这不是格式问题 —— **是我给的行数据元素个数（10）多于目标区间列数（F:N = 9）**。
修复方式：**写入前 `assert len(vals) == N`**，一跑就定位到是哪条数据长度不对，
比反复数列名快得多。**列范围与值长度必须严格相等**，多一个空字符串也会越界。

**配套纪律**：写表前先 `ws.get_all_values()` 读当前表头和行号 ——
用户会自己加列/改表头/插行（实测本表 22 行清单在 2-23 行，新追加的行在 33-41 行，
`ws.find(name)` 找不到时要改用**行号直写**）。**绝不假设结构没变。**

### ⭐ `country=TW` 查到 0 条 ≠ 停投：必须立刻改 `country=ALL` 反查投放地区（2026-10-30 实测）

这是本轮最有价值的修正。**Ad Library 的 `country` 参数是「投放到该国」的筛选，不是「广告主所在国」**。
一个盘可能整体迁走了市场，导致 `country=TW` 全 0 —— 但广告还在跑，只是投别处。

**实测过程（亦森 FreedumX / 主页 ID 61582855526986）**：
- `country=TW&active_status=active` → **0 条**，`active_status=all` 也是「未在选定的国家/地区投放」→ 差点写「已停投」
- `country=ALL&q=freedumx` → **90 张卡片**，全部在投，标题就是 10 月的
- 结论：**在投，但不投 TW**（上一轮 10-08 判定的「只投台湾」已过期）

**固定 SOP：查任何一个盘是否还活着，三步不能省**
1. `country=TW`（或原目标国）`active_status=active` → 记条数
2. 如果 0 → **立刻** `country=ALL&q=<品牌词>`，看还有没有卡片
3. 有卡片 → 逐条读卡片里的地区/落地域，反推**现在投哪里**；这一步才是「这个盘还在不在做」的答案

> ⚠️ 用 `q=<品牌词>&country=ALL`（不要用 `view_all_page_id`）——实测主页视图换国家仍可能空，
> 关键词搜索一次就出 90 条。品牌词用**域名主体**（`freedumx`）比中文名（`亦森`）精准得多。

**配套判断**：市场是否值得进，`目标国有多少在投` 和 `盘方自己还投不投这里` 是两个独立问题。
后者更硬 —— **招商方自己把投放迁出这个市场，说明这个市场他们已经验证不动了**，
这比「同行数量少」重要的多，必须写进结论。

### 广告原文 = 直接可抄的定位/钩子（连读 6 条卡片的 raw text 即可）

同一次 `country=ALL` 搜索里把每张卡片的正文抓出来，就能拿到该盘完整的素材策略，不需要拆落地页：

```js
(()=>{const t=document.body.innerText;const blocks=t.split('赞助内容');const out=[];
for(let i=1;i<blocks.length&&out.length<10;i++){
 const p=blocks[i-1].split('\n').map(x=>x.trim()).filter(Boolean);
 const nm=p[p.length-1]||'?';
 const dm=blocks[i].match(/20\d\d年\d+月\d+日/);
 const raw=blocks[i].split('\n').map(x=>x.trim())
   .filter(x=>x.length>15&&!/平台|开放|赞助|查看|下拉|条广告|开始投放|使用这个|这条广告|资料库编号/.test(x)&&!/^[0-9]+$/.test(x));
 out.push(nm+' | '+(dm?dm[0]:'?')+' | '+(raw[0]||'').slice(0,130));}
return 'CARDS='+(blocks.length-1)+'\n'+out.join('\n');})()
```

实测亦森在投的 4 个 offer（可直接当竞品文案样本）：
`《OpenAI Codex 實戰課》` / `《Claude Code 完整實戰課》` / `《LINE AI 超級助理實戰課》` / 「不會寫程式，用 AI 只要 1 天也能做出自己的網站」；
主钩子「其實，現在你根本不需要會寫程式」在 10/12、10/20、10/21 反复出现 → **一招反复投，不做多角度**。
落地 `FREEDUMX.IO`，卖点「一次性付款·終身觀看·7天退款」。
→ `LINE AI 超級助理` 这类**带本地生态钩子**的课，是 TW 市场唯一还能打的垂直方向（通用 AI 入门课已被投烂）。

## 核实「课程平台活动机制表」（Hahow 双11 等）时：页面原文可直接抓，课程 API 不通

用户给出「某平台活动的折扣/满减/回馈规则表」要求逐条核实时（2026-11-03 Hahow 双11 实测）：

| 目标 | 可行路线 | 结果 |
|---|---|---|
| 活动页规则（折扣/阶梯满减/加码/支付回馈） | `curl` 活动页如 `hahow.in/campaigns/pfg-202611` 直接读原文 | ✅ **完整可读**，规则是静态文案 |
| 课程列表（价格/学员数） | hahow 站内搜索接口 | ❌ 服务端不渲染，返回 **0 条** |
| 课程列表 | 猜 `api.hahow.in` REST 端点 | ❌ 试 6 个全 **404**（无公开 API） |
| 课程列表 | `site:hahow.in` Google/DDG 找课程 URL → 逐页读 | ✅ 推荐（唯一稳的路子） |

**纪律**：活动机制类核查**先抓活动页原文**（一次成功），别一上来就攻课程数据。
用户给的表常常「机制对、细节不全」——实测 Hahow 表里「HP 加码 11/10–12」实际是 **7 段**、
「LINE Pay 17%」实际是 **8%/13%/17% 三档（满 2800 上限 480 点）**，页面顶部另有「$888」「热销快闪 75 折」未入表。
→ 核实输出必须区分「✅吻合 / ⚠️不完整 / ❌无法核实」三态，不能只回「对/不对」。

## 常见陷阱

- ❌ **用户说「找同行」就套最近做过的业务** → 2026-10-19 实测：默认按中东女包跑了 4 组阿语搜索，被「不是中东女包」全盘否决；先问「品类+国家+客单价+卖课还是 WhatsApp」再动手
- ❌ **同行池表第一版不带「是不是这个品类」的验真列** → 用户会抽查并整表返工；见上「交付形态」节
- ❌ **只分「✅相关/❌无关」两档** → 用户明确要求必须把 **「不是纯 AI 课」单独标出来**；见上「三档判定」节
- ❌ **在 `browser_console` 返回带 emoji / 正则 `^` / 复杂 JSON.stringify 的结果** → `unexpected end of hex escape`；只返回简单字符串数组
- ❌ **用本地 playwright 直连 Ad Library** → headless 被拦返回 0 条；必须用内置 browser 工具
- ❌ **相信 `ws.resize()` 能扩列** → 静默失败；必须 `batch_update` + `updateSheetProperties`
- ❌ **写入报 `tried writing to column [O]` 时去查格式** → 是值个数多于区间列数；加 `assert len(vals)==N`
- ❌ **把关键词语义命中的总结果数当「有多少在投」** → 泛命中几万条里可能只有几张本尊卡；看本尊卡片是否出现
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
- ❌ **用 `view_all_page_id` 页面视图返回空就判"主页停投/被封"** → 同一时刻关键词搜索仍有几十条；用广告主锚点 href 拿 ID 复核（见上「主页视图 URL 失效」节）
- ❌ **只看品牌主站定运营主体** → 广告落地域可能挂**另一家公司**（实测 freedumx.io = 香港 FLOW INNOVATIONS LIMITED，品牌主站 freedumx.ai = 厦门亦森）；落地域/主域各查页脚+服务条款+隐私政策三处
- ❌ **用定价币种反推投放国家** → 实测该盘定价 HKD 却只投 TW
- ❌ **主页改过名就当成"两个号在铺量"** → 按 `view_all_page_id` / 锚点 href 的 ID 归并，不按显示名
- ❌ **在 `browser_console` 里写 30s+ 的 async 滚动循环** → tool 超时截断；拆成"滚动"与"解析"两次调用，且**抓到多少卡 ≠ 共有多少卡**
- ❌ **页面全空白 / `Target crashed` / 所有主页都显示"没有符合搜索条件的广告" 时去调关键词** → 先 `df -h /`：磁盘 100% 会让 Chromium 直接起不来，表现为"全都停投"的假象（实测踩过一整轮）
- ❌ **磁盘满的时候跑 `git gc`** → 它会写新的 `tmp_pack_*`，越跑越满、最后超时；先杀掉并删 `tmp_pack_*`
- ❌ **`country=TW` 查到 0 条就写"已停投"** → 必须补 `country=ALL&q=<品牌域名词>`；实测亦森 TW 0 条、ALL 90 条在投
- ❌ **把"目标是这个国家"当成"盘方的投放重心"** → 盘方自己迁出该市场，是比同行数量更硬的市场否决信号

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

### 中文关键词搜索（2026-10 实测）

- **品类词有效**：`AI变现`（`country=ALL`）一次返回 ~48 条，几乎全是**马来西亚/新加坡华人**的 AI课/AI营销课广告；落地页大量 `whatsapp.com/send`（**直接导私域**），低价课（RM38 级）当钩子。→ **华语 AI知识付费的主战场是东南亚（新马），不是美加。** 搜华语盘就用**品类词 + country=ALL/东南亚**。
- **生僻词/品牌名失效**：`亦森` 这种两字生僻词返回 **5万+条完全无关结果**（Meta 中文匹配失效，混进 Notino/SHEIN 等泛广告）。判据：**结果数与内容明显不匹配 → 判该词无效，别继续翻**。
- **查「某商家有没有在投」**：先用其**品牌/域名**搜；返回海量无关 = 该品牌基本没投（或未被索引）→ 换角度（查其官网/落地页域名/招聘信息里的渠道线索），别死磕一个词。
- **品牌词命中后要「逐国筛」定位投放地区**（2026-10-08 实测 freedumx）：同一品牌词分别换 `country=TW/HK/MY/SG/US` 各搜一次——命中的就是投放国，报"无符合结果"的就没投。实测 freedumx 台湾 85 条、HK/MY/SG/US 全 0 → 定性「只投台湾」。`country=ALL` 的总数≈命中地区之和（ALL 92 ≈ TW 85 + 其它未测国），别把 ALL 当成"全球都投"。

### 华语 AI课/知识付费同行扫描（2026-10-14 实测，可复用）

**关键词**：台湾繁中盘用 `AI變現`（有效）；新马华人盘用 `AI变现`（简中，有效）；`AI課程`/`AI自動化`/`Claude`/`短影音` 在 TW 都是噪声（补教/B2B/英文App/房仲保险餐饮）。

**⚠️ 中文名搜索失效**：搜「登島者」返回 47 条无关号（Sulin舒琳/亞昕一邸/各种 NS-xxx 站群）→ **不要靠搜广告主名拿主页ID**。
**主页链接/ID 的正确拿法**：广告卡上的广告主名是 `<a href="https://www.facebook.com/<页面标识>/">`，**页面标识有两种形态 —— 数字ID（`/61582855526986/`）或用户名（`/ifreeacademy/`、`/headhomeuni/`、`/reeveyew/`）**。两种都要接：
```js
// ⚠️ 只锚 \d{10,}$ 会漏掉用户名主页（实测漏掉 登島者/頭家校院/freedombusiness 系全部）
const m=(a.getAttribute('href')||'').match(/facebook\.com\/(?:profile\.php\?id=)?([A-Za-z0-9._-]{4,})\/?$/);
if(!m) return; const slug=m[1]; if(['ads','l.php','help','policies','privacy'].includes(slug)) return;
```
⚠️ 反过来，**不加长度约束**会把落地域首字当 ID（实测把 `3inlab.com` 抓成 ID=`3`）→ 所以是「用户名白名单式匹配 + 排除导航词」的组合，不是简单 `\d{10,}`。
**中文名搜索失效时的补刀：用「落地域名」反查**。`q=ifreeacademy` / `q=headhomeuni` / `q=genesisaiacademy` / `q=freedombusiness` / `q=shifuclass` / `q=ainetwork-training` / `q=stratwave` 都能精准命中该广告主，再从其卡片取主页链接。这一招把一整批「待抓」ID 一次补齐。

**卡片容器定位**（文本解析拿不到媒体类型）：向上遍历祖先，取**第一个** `innerText` 含「赞助内容」且 **长度 > 150** 的容器 —— 只判「含赞助内容」会抓到只有 `广告主名 赞助内容` 的wrapper（媒体类型全误判为图）。

**逐条验真：落地页 grep AI 词**（判断"是不是 AI 课"比看名字靠谱）：
```python
AI=["ChatGPT","GPT","Claude","AI ","AI課","人工智慧","人工智慧","自動化","AI Agent","生成式","提示詞","n8b"]
```
实测踩坑：Clarymind＝手机使用管理App（不是课）、Chalette＝小红书变现（**0 个 AI 词**）、AI Network 全智網＝Cisco/CompTIA 认证课（AI 只是配角）、登島者學院＝斜槓/一人事業（AI 词仅 2 次）。
**JS 壳站**（curl 只回 <600 字符，价格/文案抓不到，要浏览器）：`headhomeuni.com`、`twp.wbcspace.top`、`c8tw.com`；**SSL 不通**：`kolable.app`、`pcschool.com.tw`、`autopo.go`。

### ⭐ 广告卡片里的「封号标注」= 赛道合规风险的硬证据（2026-10 实测）

广告卡片出现原文 **"投放这条广告的账户或公共主页之后被我们禁用，因为它违反了我们的广告发布守则"**（状态：已停止）时，代表**该广告主因违规被 Meta 封号**。实测抓到 **Iman Gadzhi（AI/赚钱课头部）** 被这样标注。
→ 这是判断「某赛道能不能投」的**平台官方证据**（等同于之前确认的「日本含尼古丁电子烟被拒登」）。做"该不该投某品类"判断时，**专门找带这条标注的卡片**，比任何推测都硬。

## ⚠️ 反向陷阱：不同名 = 同一主页（主页改过名）

2026-10-09 实测 freedumx：Ad Library 里显示两个不同广告主名
「AI Agent Workflow Lab」与「AI Agent 一人公司研究所」，**点进去 `view_all_page_id` 完全相同（61582855526986）**
→ 根本不是两家在跑，是**同一个主页改过名**（Meta 卡片显示的是"投放当时"的页面名）。
判据：**按 `view_all_page_id` 去重，不要按广告主显示名去重**。否则会误报"多主页铺量/两个号在竞争"。
（营销上确实能制造"多个号"的错觉，但技术上是同一主体。）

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

## 能找广告的工具清单（用户问\"用什么能找某赛道的广告\"时先给这个）

| 工具 | 能查什么 | 免费 | 备注 |
|---|---|---|---|
| **Meta 广告资料库** | FB/IG 在投广告（关键词/国家/广告主） | ✅ | 本技能主用 |
| **TikTok 创意中心** | TikTok 热门广告/素材 | ✅ | 跨平台补充 |
| **Google Ads 透明度中心**（adstransparency.google.com） | Google/YouTube 上的广告 | ✅ | |
| AdSpy / BigSpy / Minea / Anstrex | 第三方 spy，素材库更大、可按电商筛 | 💰 | 付费 |

⚠️ **`muse.ai` 不是广告工具**（2026-10 实测）：`muse.ai` = **Meta 刚上线的「Muse」个人 AI Agent**
（云端安全 Linux VM + 完整浏览器，让 AI 自动完成任务；直连会被弹到 `auth.muse.ai`，页脚 `Meta © 2026`，需登录）。
它**不含任何广告数据/素材库** —— 问它\"找某赛道广告\"只能像人一样开浏览器去搜，跟本 agent 干的事没区别。
→ 遇到\"XXX 能不能帮我找广告\"，先把工具分三类说清楚：**广告数据库**（上表，直接给数据）／
**通用 Agent**（Muse、本 agent，只能替你执行）／**爬虫-spy 工具**（付费素材库）。别默认某个新工具就是广告库。

## 相关技能

- `youtube-competitor-channel-recon` — 反查品牌有没有 YouTube 矩阵 + 扒 YouTube→落地页→高价课漏斗（广告库之外的另一个获客面）
- `competitor-site-batch-audit` — 批量发现域名 + 提取平台/像素/联系指纹（本技能的发现阶段）
- `facebook-ad-whatsapp-funnel-analysis` — 拿到广告数据后的漏斗建模
- `search-engine-bypass-methodology` — 搜索引擎全封时的替代数据源
