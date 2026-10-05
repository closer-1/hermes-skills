---
name: saas-admin-internal-api-reverse-engineering
description: 从 SaaS 商家后台（Vue/React SPA）的前端 JS 反推出完整内部 REST API 地图，用于突破受限的对外 OpenAPI 做全自动化（装修/设置/文案/铺货这类官方 API 不开放的写操作）。含接口存活性三态探测法（401/405/404 判读）。实测案例：Shoplus 商家后台 599 个 /api/v1/* 接口。
tags: [reverse-engineering, api, automation, spa, shoplus, internal-api]
---

# SaaS 后台内部 API 逆向

## 何时用

- 用户问「某个后台/平台能不能自动化做 XX」，而**官方 OpenAPI 覆盖面很窄**（只能管商品/订单）
- 需要 SaaS 后台**装修、店铺设置、文案词库、代码注入**这类官方 API 不开放的写接口
- 要判断某个 SPA 后台的 **API 基址**和**认证方式**
- 手上有 `xxx.com/admin/xxx` 这种后台 URL，想确认它是自研还是套的某个 SaaS

## 核心前提认知（先想清楚这个）

**对外 OpenAPI ≠ 后台真实能力。** 官方文档只开放少数接口，不代表后台没有能力 —— 后台前端自己调的是**另一套路径前缀**，那套接口照样是 HTTP，能直接打。

实测：Shoplus 对外 OpenAPI `/open-api` 只有 36 个接口；后台前端调的是同一台机器的 `/api/v1/*`，**599 个接口**，装修/设置/文案/采集铺货全覆盖。

---

## 步骤 1：确认后台是哪个 SaaS（指纹）

```bash
curl -sL --max-time 25 --noproxy '*' -A "$UA" "https://<后台域名>/admin/xxx/123" -o /tmp/admin.html
```

看 `<title>` + 静态资源域名：

| 指纹 | 判读 |
|---|---|
| `<title>xxx商家后台</title>` + 资源域名 `rscdn.<厂商>.com/saas-xxx-portal-h5/` | 是某 SaaS 的**租户后台**（换域名不换系统） |
| 资源引用了 `//另一个域名/static/js/*` | **自建站群**（一套源码多域名），不是 SaaS，直接改模板即可 |
| 无任何 SaaS 特征 | 自研后台，看它自己的 `/api/` |

**这一步决定打法**：租户后台 → 逆向内部 API；自建站群 → 直接改代码，不用逆向。

## 步骤 2：抓 chunk 列表（这里有 95% 的坑）

⚠️ **HTML 里常见无引号属性** `href=//cdn/x.js`。只匹配引号的正则**只会拿到 4 个文件**（实测），正确的：

```python
import re
h = open('/tmp/admin.html', errors='ignore').read()
js = sorted(set(x.strip('"\'') for x in re.findall(r'(?:href|src)=([^\s>]+\.js)', h)))
js = [j for j in js if j.startswith('//')]      # 只留 CDN 上的业务 chunk
print(len(js))                                   # 实测：错误正则 4 → 正确 75
open('/tmp/list.txt','w').write('\n'.join('https:'+j for j in js)+'\n')
```

关注**命名 chunk**（webpack 按路由命名），能直接读出后台功能地图：
`site-editor`、`setting`、`shopPattern`、`cloakSetting`、`product`、`order`、`tiktokCapi`、`googlefeed`、`salesmartly`、`tongdun`(风控)、`uuspy`(竞品) …

## 步骤 3：批量落地到本地

**写 `.sh` 用 bash 循环，不要在 Python 里 subprocess curl** —— `--noproxy '*'` 在 Python subprocess 里会被转义成字面量，全站返回 0 字节（这个坑在 `jp-vape-ecig-ad-compliance-teardown` Pitfall 2 有详述）。

```bash
#!/bin/bash
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
mkdir -p /tmp/js; : > /tmp/meta.txt
while read -r u; do
  [ -z "$u" ] && continue
  f="/tmp/js/$(basename "$u")"
  res=$(curl -sL --max-time 20 --noproxy '*' -A "$UA" "$u" -o "$f" -w '%{http_code}|%{size_download}')
  echo "$(basename "$u" | cut -c1-30)|$res" >> /tmp/meta.txt
done < /tmp/list.txt
du -sh /tmp/js     # 实测 75 chunk ≈ 12MB
```

## 步骤 4：离线正则挖端点（秒出，不联网）

```python
import re, glob, os, collections
paths = collections.defaultdict(set)
for f in glob.glob('/tmp/js/*.js'):
    h = open(f, errors='ignore').read()
    for m in re.findall(r'["\'`](/api/v[0-9]/[a-zA-Z0-9_\-/\.\{\}:]{2,90})["\'`]', h):
        paths[m].add(os.path.basename(f).split('.')[0][:30])

def grp(p):                      # 按前 3 段分组
    s = p.strip('/').split('/')
    return '/'.join(s[:3]) if len(s) > 3 else p
g = collections.defaultdict(list)
for p in sorted(paths): g[grp(p)].append(p)
for k in sorted(g):
    print("\n## %s (%d)" % (k, len(g[k])))
    for p in g[k]: print("   ", p)
```

实测 **75 chunk → 599 个端点**。宽松匹配 `api/v` 兜底（压缩后可能变成变量拼接，漏了就往上一级放宽再人工过滤）。

## 步骤 5：找基址 + 认证（扒业务 app.js 的拦截器）

```bash
grep -o -E '.{200}interceptors\.request.{300}' /tmp/js/app.*.js
```

**别在 `chunk-vendors.js` 里找 baseURL** —— 那是 axios 库自带的默认值（`http://localhost`），不是真实基址。真实基址在**业务 app.js 的拦截器**里。

实测 Shoplus 的原文：

```js
axios.defaults.withCredentials = true
interceptors.request.use(function (e) {
  e.isBi ? e.url = "//newapi.shoplus.net/api" + e.url
         : e.url = "//api-portal.shoplus.net"    + e.url
})
// 另有：
t.headers["user-name"] = encodeURIComponent(...)
t.headers.Authorization = i
t.headers["user-id"] = o
```

token 来源（同文件里找）：
```js
var e = getLocalStorage("token") || $cookies.get("token", {domain: "shoplus.net"}) || ""
```
→ **localStorage 的 `token` 或该 SaaS 主域的 cookie**。未登录会跳 `https://login.<厂商>.net`。

## 步骤 6：接口存活性三态探测（关键技巧）

**不带 token 直接 POST `{}`，用状态码把"存在"和"不存在"筛开：**

```bash
for p in /api/v1/xxx /api/v1/yyy; do
  code=$(curl -s -o /tmp/r.txt --max-time 12 --noproxy '*' -A "$UA" \
    -X POST -H 'Content-Type: application/json' -d '{}' \
    "https://api-portal.example.com$p" -w '%{http_code}')
  printf "%-46s HTTP:%s  %s\n" "$p" "$code" "$(head -c 100 /tmp/r.txt | tr -d '\n')"
done
```

| 响应 | 判读 |
|---|---|
| **401** | ✅ 接口存在，需要登录态 |
| **405** + `请求类型异常` | ✅ 接口存在，**HTTP 方法不对**（多为 GET） |
| 404（返回 HTML） | ❌ 路径不存在 |
| 200 + 业务 code | ⚠️ 免登录接口 |

**401 和 405 都证明路由是真的**（假路径是 404）。实测 Shoplus 十个关键接口里，写接口全 401、查询接口报 405，**没有设备指纹/风控拦截** → 纯脚本可直接打。

## 步骤 7：拿 token + 安全闸门（用户给凭据时的标准流程）

### 让用户一键取 token（给这一行，别让用户自己翻 F12）

```js
copy(localStorage.getItem('token')||(document.cookie.match(/(?:^|;\s*)token=([^;]+)/)||[])[1]||'NOT_FOUND')
```

粘到 Console 回车 → token 直接进剪贴板。**覆盖 localStorage 和 cookie 两条路径**（后台 JS 的读取顺序就是这两条）。

### 三种交付方式（按安全性排，让用户选）

| 方式 | 安全性 | 说明 |
|---|---|---|
| **A. 直接发** | ⚠️ 中 | 最快。**唯一止损 = 事后在后台「退出登录」，token 立即失效** —— 这句必须告诉用户 |
| **B. 受限子账号**（推荐） | ✅ 高 | 用后台员工管理建只勾目标权限（如「店铺装修」）的子号，取其 token → 炸不了支付/cloak |
| **C. 用户自己执行** | ✅ 最高 | 只给脚本，用户贴 Console 跑 |

**永远不要索要账号密码** —— 密码 = 永久权限无法撤销，token 至少能登出作废。

### 五步安全闸门（改装修/设置类写操作必走，不许跳步）

| 步 | 动作 | 风险 |
|---|---|---|
| 1 | **只读** dump 目标资源（如 `theme/detail/{id}`）→ **落本地备份** | 零 |
| 2 | **无改动回写**：原 JSON 原样 save 一遍，看返回是否 200 / 是否生成草稿 | 低 |
| 3 | 用户给改动清单 | 零 |
| 4 | 脚本改 → **存草稿，不 publish** → headless 浏览器注入 token 打开后台**截图**给用户看 | 低 |
| 5 | 用户确认 → publish | 上线 |

**第 1 步的原始 JSON 必须是完整备份** —— 出事直接回灌。所以严格 1→5。

### 承诺清单（必须主动说，用户对凭据敏感）

❌ 不写入长期 memory / skill ｜ ❌ 不碰支付/风控/订单/客户接口 ｜ ✅ 用完删临时文件 ｜ ✅ 用完主动提示用户登出

**验证闭环**：服务器跑 headless 浏览器注入 token 打开后台截图；店铺前台是公开的，可直接抓页面截图对比 —— **改完能让用户看到实际效果，不用用户点鼠标**。

## 步骤 9：交付

- 按**模块 / 接口 / 作用**出表，别甩 599 行原始清单
- **显式区分写接口和只读接口**（用户关心"能改什么"）
- 告知 **token = 后台全部权限**，建议**先只读验证**（拉一个具体资源看 JSON 结构），再写批量脚本
- token 用完即弃，不落盘（用户对凭据敏感）

---

## Pitfalls（都是实测踩过的）

1. **无引号 `href=//cdn/x.js`** —— 只匹配引号的正则漏 95% 文件。用 `(?:href|src)=([^\s>]+\.js)` 再 strip 引号。
2. **别用 `sed` 改脚本** —— 多层引号/变量转义会把脚本改坏（实测把 `while read` 的变量名和 `[ -z "$p" ]` 改错，导致循环静默跳过所有文件）。**改脚本一律用 `write_file` 整份重写。**
3. **`chunk-vendors.js` 的 baseURL 是假的** —— axios 库默认值。真实基址只存在于业务 `app.js` 的 `interceptors.request` 里。
4. **admin 路径前缀和对外 API 不同** —— Shoplus 对外是 `/open-api`（36 个），内部是 `/api/v1/*`（599 个），**同一台机器**。别因为对外 API 功能少就断言"平台做不到"。
5. **spa 的 HTML 只有 17KB 空壳** —— 内容是 JS 渲染的，抓 HTML 看不到功能。必须走 JS chunk。
6. **API 存活探测不要用 GET 试所有** —— 大量接口是 POST-only，GET 会返回 405 让你误判"不存在"。写接口用 POST 探测，查询接口用 GET。

## 相关技能

- `jp-vape-ecig-ad-compliance-teardown` — Shoplus 是日本 vape 站群常用建站 SaaS；该技能有共享页脚/站群核查方法论
- `competitor-site-batch-audit` — 竞品站技术指纹批量扫描
- `flattened-paste-table-recovery` — 结果落 Google Sheets 的写入纪律
- `references/shoplus-api-map.md` — **Shoplus 商家后台实测接口地图**（599 端点分类 + 装修/设置/文案/采集铺货关键接口）
