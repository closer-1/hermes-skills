---
name: google-ads-transparency-domain-check
description: 用 Google Ads 透明度中心(adstransparency.google.com)按域名核查某个站/一批站"到底有没有在投 Google 广告"，含必须带的反证对照组做法。核心：只有 domain= 参数路径可靠，关键词搜索框在自动化环境完全不响应(Dart SPA)；curl 直连必超时，必须走浏览器。适用于"同行在不在投Google/验证某站投放渠道"类需求。
tags: [research, competitor-analysis, google-ads, ad-transparency, verification, ecommerce]
---

# Google Ads 透明度中心 — 按域名核查投放

## 触发条件

用户问"某某站/这批同行有没有在投 Google 广告"、"谷歌上有人在跑这种吗"、
或需要**交叉验证**一个站在 Meta 之外的投放渠道（常与 `fb-ad-library-competitor-teardown` 配对使用）。

## 唯一可靠查询方式：`domain=` 参数路径

```
https://adstransparency.google.com/?region=JP&domain=<域名>
```

- `region=` 换目标市场（`JP` / `US` / `AU` ...）
- 页面文本会显示 **`X 個廣告`**；显示 **`0 個廣告`** = 该域名没有在投 Google 广告
- 中文界面下这句文案是 `X 個廣告`；英文界面是 `X ads`
- 广告多时还会列出已验证广告主名 + `已驗證` 标记 + 广告缩略图链接

### 读结果

```js
// browser_navigate 打开 domain= 页面后
(()=>{const t=document.body.innerText;
 const m=t.match(/~?([\d.]+[KM]?)\s*個廣告/);
 return JSON.stringify({count:m?m[1]:'0或未匹配',
   advertisers:[...document.querySelectorAll('a[href*="/advertiser/"]')].map(a=>a.href).slice(0,5),
   txt:t.slice(0,900)});})()
```

## ⚠️ 必须做反证对照组

**只看到一串 0 会有两种可能：真没投 / 查询方法错了。** 必须拿一个**已知铁定在投的大站**同工具同地区跑一遍：

```
https://adstransparency.google.com/?region=JP&domain=apple.com
```

实测 apple.com 返回 **`~20K 個廣告`** + 一堆已验证广告主。
**对照组出数 → 前面的 0 才是可信结论。** 这一步不能省，否则结论站不住。

## 死路清单（别重复踩）

2026-09-16 实测，以下全部失败：

| 尝试 | 结果 |
|---|---|
| `curl` 直连 adstransparency | **超时**（服务器无公网 IPv4 直连能力）→ 必须走浏览器 |
| URL 带 `&query=<关键词>` | **不生效**，页面回落首页（SPA 不响应 URL query） |
| 在搜索框 `browser_type` + `browser_press Enter` | **不触发**，内容区始终空 |
| 模拟 input/change/keydown/keypress/keyup 事件注入 | **不触发** |
| 拦截 `fetch` / `XMLHttpRequest` 观察请求 | **抓不到任何 RPC 请求** |
| 直接 POST `anji/_/rpc/SearchService/SearchAdvertisers` | 400 `BadRequestException: Trouble converting f.req to class ...SearchAdvertisersRequest`；少数参数形态返回 200 但**恒为 `{}` 空** |
| 抓前端 JS 找端点 | 是 **Dart 编译 SPA**（`main.dart.js` + 懒加载分片），主文件只 2KB，拿不到端点 |

**结论：关键词搜索在自动化环境不可用，`domain=` 路径是唯一可行方案。**
不要在上面这些死路上浪费时间——直接按域名逐个查。

## 批量核查 SOP

1. 列域名清单
2. 逐个 `browser_navigate` 到 `?region=<市场>&domain=<域名>`
3. 读文本里的 `X 個廣告`
4. **中途插入 apple.com 做一次反证**（一次即可，证明工具正常）
5. 结果写表：`域名 | Google广告数 | 状态 | 备注`

> 顺序执行，无法并行——所以域名多时优先查**最关键的几个**（主力投放站、有像素的站），
> 不必追求全量。

## 结论解读：0 意味着什么

**"没在投 Google" 往往是法规/平台政策决定的，不是投放能力问题。**
下结论时要区分：

| 情况 | 正确表述 |
|---|---|
| 品类被平台政策禁投 | "投不了，不是不想投" |
| 单纯没做这个渠道 | "该渠道未布局" |

实测案例（日本电子烟）：12 个站 Google 全 `0`；同一批站 Meta 侧也仅 1 站在投（nasty.co.jp）。
→ 判断为**双平台硬封杀**（薬機法 + Meta/Google 各自的烟草类政策），而非运营者疏忽。

### 高价值衍生发现：话术外壳可能只对一个平台有效

实测 `air-jpn.shop` 用「持ち運びシーシャ(便携水烟) + ノンニコチン」话术外壳，
**成功过 Meta 审核**（FB 广告在跑），但 **Google 侧依然是 0**。
→ 说明**两个平台的审核口径不一致**，某套规避话术可能只对 Meta 生效。
这是可用的平台差异信息，跨品类（任何受限品类）都值得这样对照一次。

## 常见陷阱

- ❌ 看到 0 就下结论 → **必须先跑 apple.com 反证**
- ❌ 试图用关键词搜索 → Dart SPA 对自动化输入无响应，白费力气
- ❌ 用 curl 请求 → 超时（无 IPv4 直连），必须浏览器
- ❌ 试图调内部 RPC → 参数结构猜不出，返回恒空
- ❌ 把"没投 Google"解读成运营失误 → 先查该品类是否被平台政策禁投
- ❌ 忘记带 `region=` → 结果地区不对，跨境品类会误判

## 相关技能

- `fb-ad-library-competitor-teardown` — Meta 侧同款核查（两平台配对使用才完整）
- `competitor-site-batch-audit` — 批量发现域名 + 像素指纹提取
- `jp-vape-ecig-ad-compliance-teardown` — 日本 vape 合规与投放拆解
