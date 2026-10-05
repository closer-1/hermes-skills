# Shoplus 商家后台 · 内部 API 实测地图（2026-09-22）

## 本用户实例（2026-09-23）

| 项 | 值 |
|---|---|
| 用户后台 | `https://jp-fb.vipshopbuy.com`（`jp-fb` 前缀区分站点） |
| 装修编辑器 | `https://jp-fb.vipshopbuy.com/admin/editor/205357`（themeId = 205357） |
| 同 SaaS 其他租户站 | `akvapou-fb.vipshopbuy.com`、`al.vipshopbuy.com`（同集团多站） |
| 状态 | 用户**已同意给 token 做装修自动化**，token 待提供 |

**已与用户约定的五步安全闸门**：① 只读 dump `theme/detail/205357` 全量 JSON 落备份 → ② 原样回写验证 → ③ 用户给改动清单 → ④ 改后**存草稿不 publish** + 截图给用户 → ⑤ 用户确认后 publish。

**用户要做的第一件事**（原话需求）：把 `al.vipshopbuy.com` 首页那种「pill 标签 + 双按钮弹窗 + 配送说明弹窗」自定义 HTML 模块，搬到 `jp-fb` 站的装修里。

⚠️ 该 HTML 模块含 `<script>` 和 `position:fixed` 弹窗 —— **商品描述富文本会被消毒过滤掉 script**，正解是走 `/api/v1/custom/codes` 注入全局脚本，而不是塞进商品描述。

## 基础信息

| 项 | 值 |
|---|---|
| 后台前端 | `https://<租户域名>/admin/<模块>/<id>`，如 `jp-fb.vipshopbuy.com/admin/editor/205357` |
| 前端资源 | `//rscdn.zhizh.com/saas-shoplus-portal-h5/js/*`（`saas-shoplus-portal-h5` = 后台项目名） |
| 登录页 | `https://login.shoplus.net`（未登录会整页跳转） |
| 控制台 | `https://console.shoplus.net?token=...`（前端会塞隐藏 iframe） |
| **内部 API 基址** | **`https://api-portal.shoplus.net/api/v1/*`** ← 与对外 OpenAPI **同一台机器** |
| 对外 OpenAPI | `https://api-portal.shoplus.net/open-api`（只有 36 个接口，商品/订单/物流/客户/优惠码/UTM/商品系列/店铺只读/webhook） |
| 版本 | `axios.defaults.withCredentials = true` |

## 认证

```js
// app.js 拦截器原文
e.url = "//api-portal.shoplus.net" + e.url
t.headers["user-name"] = encodeURIComponent(userName)   // 或 cookie 里的 userName
if (token) t.headers.Authorization = token
const uid = localStorage.getItem("__userId")
if (uid) t.headers["user-id"] = uid
```

- token 取值：`localStorage.getItem("token")` 或 cookie `token`（domain = `shoplus.net`）
- 取 token 的位置：F12 → Application → Local Storage / Cookies（登录后台后）
- **无设备指纹校验**：不带 token 只返回 401，可纯脚本调用

## 存活性探测（无 token 实测）

| 接口 | 方法 | 无 token 响应 | 判读 |
|---|---|---|---|
| `/api/v1/merchant/config` | POST | 401 | 存在，要登录 |
| `/api/v1/sys/templates/save` | POST | 401 | 存在，要登录 |
| `/api/v1/templates/publishTheme/1` | POST | 401 | 存在，要登录 |
| `/api/v1/custom/codes` | POST | 401 | 存在，要登录 |
| `/api/v1/products/manage/save` | POST | 401 | 存在，要登录 |
| `/api/v1/collect/product/collect` | POST | 401 | 存在，要登录 |
| `/api/v1/shop/attributes` | POST | 401 | 存在，要登录 |
| `/api/v1/cloak/cloakConfig` | POST | 401 | 存在，要登录 |
| `/api/v1/sys/templates/list` | GET | 405 `请求类型异常!` | 存在（方法是 GET） |
| `/api/v1/merchant/i18n/vocabularies/update` | GET | 405 | 存在（方法是 POST） |

## 一、装修 / 页面编辑器（`/admin/editor/{id}`）

抓法：`POST/GET` 全在 `site-editor.*.js` 里。

| 动作 | 接口 |
|---|---|
| 主题列表 | `GET /api/v1/sys/templates/list` |
| 主题详情（**装修 JSON 全量**） | `GET /api/v1/sys/templates/theme/detail/{themeId}` |
| **保存装修** | `POST /api/v1/sys/templates/save` |
| 编辑 | `POST /api/v1/sys/templates/edit` |
| 主题排序 | `/api/v1/sys/templates/theme/seq` |
| 启用/停用 | `/api/v1/sys/templates/theme/open/`、`/close/` |
| 设为默认 | `/api/v1/sys/templates/theme/default/` |
| 板块库 | `/api/v1/sys/templates/theme/sections/`、`/api/v1/templates/sections` |
| 新建/删除/发布主题 | `/api/v1/templates/addTheme/`、`/deleteTheme/`、**`/publishTheme/{themeId}`** |
| 主题列表（系统） | `/api/v1/templates/sysThemes`、`/templates/themes`、`/themes/editName`、`/updateTemplateName` |
| 自定义商品页 | `/api/v1/templates/list/customProductPage`、`/templates/save` |
| 图片历史 | `/api/v1/templates/historyImages`、`/insertHistoryImage`、`/deleteHistoryImage` |
| 字体 | `/api/v1/templates/fonts` |

→ **首页里那些「自定义 HTML/JS 模块」就是 theme detail JSON 里的 section**。拿到 JSON 即可跨店铺复制模块、批量改文案/配色/链接，无需点鼠标。

## 二、自定义代码注入（让 `<script>` 真能跑）

| 接口 | 说明 |
|---|---|
| `/api/v1/custom/codes` | 自定义代码（店铺级） |
| `/api/v1/custom/codes/app` | 自定义代码（应用级） |
| `/api/v1/custom-page/list`、`/detail`、`/update`、`/delete/` | 自定义页面 |
| `/api/v1/articles/*`（`batch/get`、`batch/update`、`replace`、`component`） | 文章/富文本批量替换 |
| `/api/v1/articles-collection/*` | 文章集合 |

## 三、店铺设置

| 项目 | 接口 |
|---|---|
| 店铺配置 | `/api/v1/merchant/config`、`/merchant/config/list`、`/merchant/config/timezone`、`/merchant/config/i18n` |
| 店铺属性 | `/api/v1/shop/attributes` |
| 店铺邮件 | `/api/v1/shop/email`、`/api/v1/store/email/`、`/store/email/update` |
| 店铺复制 | `/api/v1/shop/copy`、`/shop/copy/`（名称推断，未验证） |
| 我的店铺 | `/api/v1/account/shops`、`/api/v1/manager/shop` |
| 域名 | `/api/v1/merchant/domain`、`/domain/set/`、`/domain/check`、`/domainList`、`/domain/dns/config`、`/domain/recommend`、`/domain/black/region`、`/pub-domains`、`/doamin/redirect/status`、`/api/v1/domain/batch/del` |
| 店铺状态/交易 | `/api/v1/merchant/status`、`/merchant/transaction`、`/merchant/transaction/extra` |
| 引导 | `/api/v1/merchant/guide`、`/guide/finish/` |
| 图片 SEO | `/api/v1/merchant/img/seo`、`/img/seo/status/get`、`/update` |
| 店铺信任/信任条 | `/api/v1/shop/trust/get`、`/trust/save`、`/trust/status/get`、`/update` |

### 像素 / 埋点

| 项目 | 接口 |
|---|---|
| FB 像素 | `/api/v1/merchant/facebook_pixel`、`/facebook_pixel/edit`、`/api/v1/pixel/list/`、`/pixel/save` |
| TikTok | `/api/v1/tiktok/list`、`/tiktok/save`、`/tiktok/save/token` |
| Google Merchant | `/api/v1/google/merchant/base/save`、`/detail/save`、`/bind`、`/pre/check` 等 38 个 |
| Pinterest | `/api/v2/pinterest/list`、`/save` |
| 广告账户 | `/api/v1/ads/adaccount/list`、`/saveOrUpdate`、`/token/saveOrUpdate`、`/updateStatus` |
| 广告数据 | `/api/v1/merchant/ad_data`、`/ad_data/v2` |
| Web Push | `/api/v1/webpush/add`、`/update`、`/step`、`/event/`、`/status/` |

## 四、店铺文案（多语言词库）

| 动作 | 接口 |
|---|---|
| 读词条 | `GET /api/v1/merchant/i18n/vocabularies`、`/vocabularies/names-messages` |
| **批量改文案** | `POST /api/v1/merchant/i18n/vocabularies/update` |
| 语言管理 | `/merchant/i18n/language`、`/languages`、`/languages/change`、`/config/i18n/language` |

## 五、商品 / 铺货

| 动作 | 接口 |
|---|---|
| 商品列表/详情 | `/api/v1/products/manage/list`、`/manage/detail/` |
| 保存商品 | `/api/v1/products/manage/save` |
| **批量改 SPU** | `/api/v1/products/manage/updateSpuBatch` |
| 导出 | `/api/v1/products/manage/exports` |
| SKU 组合 | `/api/v1/products/sku/comb/`、`/sku/comb/list` |
| 尺码表 | `/api/v1/products/size/save`、`/pages`、`/copy`、`/delete/` |
| 标签 | `/api/v1/products/tags`、`/tags/batch`、`/tags/page` |
| 商品类型/条件 | `/api/v1/products/types`、`/conditions`、`/option-name/list` |
| SEO URL 查重 | `/api/v1/products/isExistSeoUrl` |
| 水印 | `/api/v1/product/watermark/get`、`/save`、`/status/update` |
| 商品组合/搭配 | `/api/v1/product/combination/saveOrUpdate`、`/query/product`、`/swt` |
| 商品推荐 | `/api/v1/product/recommend/save`、`/list`、`/order`、`/status/update` |
| 角标 | `/api/v1/product/corner/config/save`、`/activity/list`、`/update/status` |
| **采集竞品商品** | `/api/v1/collect/product/collect`、`/collect/product/push`、`/collect/product/list`、`/collect/product/task`、`/collect/product/delete` |
| 采集评论 | `/api/v1/collect/comments`、`/comments/spiders`、`/comments/task/` |
| 批量任务 | `/api/v1/batch-update/task/product/add`、`/product/update`、`/product/all/update` |
| 导入 | `/api/v1/import/task/add` |
| 商品系列（分类） | `/api/v1/collections/save`、`/getCollectionDetail`、`/delete/ids`、`/component` |
| 关键词搜索 | `/api/v1/smart-search/addOrUpdate`、`/list`、`/sort`、`/delete/` |
| 搜索过滤器 | `/api/v1/app/product/search/filter/save`、`/enable/` |
| 商品裁剪 | `/api/v1/app/product_tailor/save`、`/template/save`、`/select/batch` |
| Alibaba 选品 | `/api/v1/alibaba/product/search`、`/product/category/children` |

## 六、订单 / 履约 / 支付

| 动作 | 接口 |
|---|---|
| 订单列表/视图 | `/api/v1/order/orders`、`/order/views`、`/order/exports` |
| 发货 | `/api/v1/order/delivery`、`/deliveryUpdate`、`/preDelivery`、`/confirm/delivery`、`/cancel/delivery` |
| 取消/召回 | `/api/v1/order/cancel`、`/order/recall/`、`/recallBatch` |
| 退款 | `/api/v1/order/refund/` |
| 邮件/发票 | `/api/v1/order/email/send`、`/resend`、`/preview/invoice/`、`/export/invoice/`、`/batch/invoice/email` |
| UTM 链路 | `/api/v1/order/utm/chain` |
| 备注 | `/api/v1/order/remarkModify` |
| 手动单 | `/api/v1/manual/order/save`、`/orders`、`/batchDelete`、`/views` |
| 预售单 | `/api/v1/presale/order/add`、`/edit`、`/close`、`/list` |
| 物流 | `/api/v1/shippings/names`、`/regions`、`/regions/`、`/shipping/area`、`/shipping/insurance/save`、`/shipping/hot_countries/query` |
| 争议/拒付 | `/api/v1/dispute/list`、`/refund`、`/refund/batch`、`/evidence`、`/shipment`、`/escalate`、`/track` |
| 支付账户 | `/api/v1/payments/account/*`（Airwallex、deltapay、renhao、xunze、flexitranspaydirect…35 个） |
| PayPal | `/api/v1/paypal/multiple/saveOrUpdate`、`/single/saveOrUpdate`、`/track`、`/account/auth/token/` |
| 本地支付 | `/api/v1/local/payments/*`（betcatpay、lepay、pacypay、pagsmile 等） |
| 卡路由 | `/api/v1/payment/card/router`、`/sort`、`/swt` |
| 风控 | `/api/v1/risk/forter/configs`、`/enable/`、`/close/` |

## 七、营销 / 转化率工具（后台存在但对外 API 完全没有）

| 能力 | 接口 |
|---|---|
| **氛围营销** | `/api/v1/marketing/atmosphere/save`、`/list`、`/sorting`、`/status`、`/style/save` |
| 弹窗 | `/api/v1/marketing/popup/save`、`/popups`、`/api/v1/normal-popup/list` |
| 首单优惠 | `/api/v1/marketing/first-order`、`/enabled` |
| 默认折扣 | `/api/v1/marketing/getDefaultDiscount`、`/setDefaultDiscount` |
| **购买弹幕/虚拟客户** | `/api/v1/purchase/barrage/*`（`configuration/save`、`/virtual/customer/generate`、`/edit`、`/list`） |
| **最近购买弹窗** | `/api/v1/recently/purchase/popup/*`（同上全套：config / 虚拟客户 generate / edit / list） |
| **评论管理** | `/api/v1/comments/commentList`、`/batch-update`、`/push`、`/config`、`/links`、`/exports`、`/products` |
| 邮件集成 | `/api/v1/emailConfigs/global`、`/theme/`、`/collections/`、`/promotions/`、`/mailchimp/*`、`/mailgun/*`、`/omnisend/*` |
| 优惠码 | `/api/v1/marketing/*` + 对外 `discount.add/update/list/detail/close` |
| 客户 | `/api/v1/customers/exports` + 对外 `customer.list/detail/update` |
| 黑名单 | `/api/v1/order-blacklist/save`、`/list`、`/export`、`/api/v1/blackList.*` |

## 八、Cloak（站群对审稿/风控分流）

| 接口 | 说明 |
|---|---|
| `/api/v1/cloak/cloakConfig` | cloak 总配置 |
| `/api/v1/cloak/domain`、`/cloak/entity` | 域名 / 实体 |
| `/api/v1/cloak/scloakStatus` | 状态 |
| `/api/v1/cloak/ip-record`、`/cloak/exports` | IP 记录 / 导出 |
| `/api/v1/cloak/component/query`、`/cloak/third/global/config` | 组件 |
| `/api/v1/url/redirect/add`、`/edit`、`/page` | URL 跳转 |
| `/api/v1/merchant/domain/black/region` | 地区屏蔽 |

## 九、其他

| 能力 | 接口 |
|---|---|
| 权限/员工 | `/api/v1/permission/roles`、`/permission/actions`、`/employee.*` |
| 审计日志 | `/api/v1/audit-log/module` |
| 通知 | `/api/v1/notices/user/list`、`/userUnread`、`/user/updateRead`、`/notifications` |
| 数据迁移 | `/api/v1/data-migration/create` |
| 报表偏好 | `/api/v1/report/preferences/save` |
| Sitemap | `/api/v1/sitemap/domain`、`/enabled`、`/info`、`/update` |
| 商店属性/行业 | `/api/v1/shop/attributes`、`/sys/currency/list`、`/sys/country/tree`、`/sys/all_timezone` |

## 十、webhook（对外 OpenAPI 部分）

事件：`order_create` / `order_update` / `product_create` / `product_update` / `product_delete` / `customer_create` / `customer_update` / `shop_update`

签名（**WEBHOOK 用 SHA256，和 OpenAPI 的签名算法不同**）：

```
1. 报文中所有非空参数按参数名 ASCII 排序
2. 拼接所有 value（跳过 sign 字段）
3. 末尾再拼上 api_secret
4. SHA256
```

OpenAPI 签名（MD5）：
```
sign = MD5(secret + 按参数名ASCII排序拼接的"名+值" + secret).upper()
```
端点：`POST https://api-portal.shoplus.net/open-api`
系统参数：`name` / `version` / `app_key` / `data`（业务参数 **URLEncode 后的 JSON**）/ `timestamp`（`yyyy-MM-dd HH:mm:ss`）/ `sign`

## 复现方法

```bash
# 1. 抓后台 HTML
curl -sL --max-time 25 --noproxy '*' -A "$UA" "https://<租户域名>/admin/editor/<id>" -o /tmp/admin.html
# 2. 提 chunk 列表（注意无引号属性）
python3 -c "
import re
h=open('/tmp/admin.html',errors='ignore').read()
js=sorted(set(x.strip('\"\'') for x in re.findall(r'(?:href|src)=([^\s>]+\.js)',h)))
open('/tmp/list.txt','w').write('\n'.join('https:'+j for j in js if j.startswith('//'))+'\n')
print(len(js))"
# 3. 批量落地（见 SKILL.md 步骤 3 的 .sh）
# 4. 离线挖端点（见 SKILL.md 步骤 4）
```
