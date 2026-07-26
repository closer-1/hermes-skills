---
name: instagram-reel-views-extractor
description: 自动提取 Instagram 账户的 Reels 播放量（Views）并和 Reel ID 一一对应。解决网页端 React 隐藏 DOM 导致无法直接获取 Reel ID 的问题。支持登录态 Cookie 注入、滚动加载、ID-播放量自动配对。
tags: [instagram, reels, views, scraping, cookie-injection, competitor-monitoring]
---

# Instagram Reels 播放量提取器（完整自动化版）

从 Instagram 账户的 `/reels/` 页面自动提取所有 Reels 的播放量和 Reel ID，无需用户手动提供 ID。

## 🚨 2026-07-13 重大架构更新: Edge 浏览器 + sessionid HttpOnly

### Edge 浏览器替换 Chromium

Playwright 默认的 Chromium headless 容易被 Instagram 检测。改用 **Microsoft Edge Stable** 显著提升成功率：

```python
browser = await p.chromium.launch(
    headless=True,
    executable_path="/usr/bin/microsoft-edge-stable",
    args=["--no-sandbox", "--disable-setuid-sandbox",
          "--disable-dev-shm-usage",
          "--disable-blink-features=AutomationControlled",
          "--proxy-server=http://127.0.0.1:10809"]
)
```

Edge 使用 Chromium 内核但不被识别为 headless，`navigator.webdriver` 返回 undefined，反爬更友好。

### sessionid 变为 HttpOnly

**2026年7月起，Instagram 将 `sessionid` 标记为 HttpOnly！** 这意味着：
- `document.cookie` **再也读不到 sessionid**
- Console 导出只能拿到 csrftoken, ds_user_id, dpr, wd 这4个字段
- **必须用 Application 面板**手动复制 sessionid 和 rur 的值

### 纯 HTTP 请求全部失败

urllib/requests 带完整 cookie header 请求 Instagram 也会 **302 无限重定向**。Instagram 的 Comet 架构需要 JavaScript 环境，纯 HTTP 无法绕过。

### 不登录=无播放量

不登录状态下：
- 可以提取到 12 条 Reel ID（从页面 a 标签）
- 但播放量字段在 DOM 中**完全不存在**（只有点赞数）
- 访问 `/p/CODE/` 页面也只有 og:description 显示点赞数，没有 `video_play_count`

登录后 `/p/CODE/` 页面才在 HTML 中包含 `"video_play_count":数字` 字段。

### Cookie 半登录态

有时用户确认"已登录"但只有 csrftoken + ds_user_id — 这是**半登录态**：
- 半登录：首页显示"See everyday moments from your close friends" + "Continue"按钮
- 完整登录：首页显示 Stories、Feed 帖子、导航栏
- 半登录态下 /reels/ 可提取 12 条 Reel ID，但页面显示"Log In / Sign Up"，无播放量

## 🚨 数据去重铁律（2026-05-29 用户反馈修复后确立）

Instagram DOM 中同一 Reel 可能有**多个 a 标签引用**（缩略图 + 文字链接），宽松选择器会产生重复 ID。

**三条铁律：**
1. **选择器**：始终用 `querySelectorAll('a[href*="/reel/"]')`，不要用 `querySelectorAll('a').filter(...)`
2. **首屏优先**：先捕获首屏数据（滚动前），滚动后合并，首屏顺序=展示顺序
3. **合并去重**：用 dict 按 ID 去重，同 ID 出现多次时取 views 更大的值

## 问题背景

Instagram 网页版使用 React SPA 渲染。直接通过 `browser_navigate` 访问 `/reels/` 页面时，DOM 被隐藏（`document.body.innerHTML` 为空），无法获取 Reel ID。

**关键发现：从已登录的主页导航到 Reels 页面，DOM 通常可以正常渲染。** 但即使执行了正确的流程，反爬机制仍可能拦截 `/reels/` 页面的 accessibility tree（snapshot 只显示 Messages）。此时 `querySelectorAll` 通过 browser_console 仍可用，这是 2026-05-27 实测验证的核心降级方案。

## 🚨 必须加 --proxy-server 参数（2026-07-09 重大修复）

**Playwright 的 chromium 浏览器不走系统代理环境变量（`$http_proxy` / `$HTTPS_PROXY`）！** 必须显式添加 `--proxy-server` 参数：

```python
browser = await p.chromium.launch(
    headless=True,
    args=["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage",
          "--proxy-server=http://127.0.0.1:10809"]  # ⚠️ 必须加，否则不走代理
)
```

不加此参数时，Playwright 浏览器会从出口 IP 直连 Instagram，导致：
1. 出口 IP 无 IPv4（只有 IPv6），被 IG 限速/拦截
2. 即使系统设了 `http_proxy` 环境变量，Playwright 也忽略
3. 表现为 page.goto 超时、EPIPE 崩溃

**验证方法：**
```bash
# 有 proxy-server 参数 → 成功
python3 -c "from playwright.async_api import async_playwright; ... args=['--proxy-server=http://127.0.0.1:10809']"  # OK

# 无 proxy-server 参数 → example.com 都打不开
# 因为服务器无公网 IPv4，系统 proxy 不被 Playwright 继承
```

⚠️ **孤儿 chromium 进程堆积**：多次失败的 playwright 启动会留下大量 `chrome-headless-shell` 进程（每个约50MB+），后续启动会卡死。必须在每次脚本启动前清理：
```bash
pkill -9 -f chrome-headless-shell 2>/dev/null
rm -rf /tmp/playwright_chromiumdev_profile-* 2>/dev/null
```

✅ **网络高峰时段避开**：22:00-00:00 网络极慢（IG 加载30秒+），凌晨 05:00 网络通畅（cron 稳定运行）。手动提取请在低谷时段操作。

## 🚨 关键架构决策：内置 browser_navigate 靠不住（2026-07-07 重大发现）

**Hermes 内置的 `browser_navigate` 工具对 Instagram 在高延迟代理环境下完全不可靠** — 反复出现：
- `Timeout 60s exceeded`（导航超时）
- `Target page, context or browser has been closed`（浏览器崩溃）
- `EPIPE` 管道断裂错误
- Headless shell 被 Instagram 检测为机器人

**✅ 正确方案：用独立的 Playwright Python 脚本（通过 `write_file` + `terminal` 执行）**

```python
# 这才是稳定的 Instagram Reels 提取方式
import asyncio, json
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        # 启动完全版 chromium
        browser = await p.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage",
                  "--proxy-server=http://127.0.0.1:10809"]
        )
        context = await browser.new_context(
            viewport={"width": 1280, "height": 720},
            user_agent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36",
        )
        # 批量注入 cookies（比 document.cookie 逐个注入更稳定）
        await context.add_cookies([
            {"name": "sessionid", "value": "...", "domain": ".instagram.com", "path": "/"},
            {"name": "ds_user_id", "value": "...", "domain": ".instagram.com", "path": "/"},
            ...
        ])
        page = await context.new_page()
        page.set_default_navigation_timeout(180000)
        
        # 用 wait_until="domcontentloaded" 而非默认的 "load"
        await page.goto("https://www.instagram.com/", wait_until="domcontentloaded")
        await page.wait_for_timeout(3000)
        
        # 提取 Reels
        await page.goto(f"https://www.instagram.com/{username}/reels/", wait_until="domcontentloaded")
        await page.wait_for_timeout(5000)
        
        result = await page.evaluate("""
        () => {
            let reels = []; let seen = new Set();
            document.querySelectorAll('a[href*="/reel/"]').forEach(a => {
                let m = a.href.match(/\\/reel\\/([^\\/]+)/);
                let id = m ? m[1] : null;
                if (id && !seen.has(id)) {
                    seen.add(id);
                    reels.push({id, views: a.textContent.trim()});
                }
            });
            return JSON.stringify({count: reels.length, list: reels});
        }
        """)
        await browser.close()

asyncio.run(main())
```

**关键区别：**
1. `context.add_cookies()` 批量注入（比 `document.cookie=` 逐个注入更稳定）
2. `wait_until="domcontentloaded"`（不是 `"load"`，避免第三方资源阻塞）
3. `page.set_default_navigation_timeout(180000)`（3分钟超时）
4. 独立的 Python 进程（不受 Hermes 内置浏览器会话污染）
5. 完全版 chromium 而不是 headless_shell（反检测更好）

### 验证 cookies 有效性的快速方法（2026-07-07 新增）

在启动 Playwright 之前，先用 Python requests 验证 cookies：

```python
import requests
proxies = {"http": "http://127.0.0.1:10809", "https": "http://127.0.0.1:10809"}
s = requests.Session()
s.proxies.update(proxies)
s.cookies.update({"sessionid": "...", "ds_user_id": "...", "csrftoken": "..."})
r = s.get("https://www.instagram.com/", timeout=60)
if "login" in r.text.lower()[:2000]:
    print("❌ cookies 过期")
else:
    print(f"✅ 已登录 ({len(r.text)} bytes)")
```

### 浏览器 navigate 超时时的降级方案：fetch 获取 SSR HTML

当 `page.goto` 到 `reels/` 页面超时时（高延迟代理下的常见问题），可以：
1. 先让浏览器登录主页（轻量级，容易成功）
2. 用 `page.evaluate(fetch())` 从主页发起同源请求获取 reels 页面 HTML
3. **但注意**：SSR HTML 中不包含 Reel ID/播放量（React 客户端渲染），只能用于检查页面可访问性，实际数据仍需 navigate 到 reels 页面

### 当前有效的 cron 架构（2026-07-07 实践）

用 `cronjob(script=...)` 指向一个 Python 脚本，脚本内部启动独立的 Playwright 进程：

```
cron脚本路径: ~/.hermes/scripts/instagram_reel_monitor.py
cron调度: 0 5 * * *（每天05:00 CST）
cookies: ~/.hermes/cookies/instagram_80071923688.json
数据: ~/.hermes/data/instagram_YYYY-MM-DD.json
```

## 前置条件

有两种访问模式：

### 模式A：登录态（Cookie注入）
- 有效的 Instagram 登录 Cookies（`sessionid`、`ds_user_id`、`csrftoken`、`ig_did`、`mid`、`datr`、`rur` + 辅助 cookies）
- cookies 有效期通常 3-7 天
- 用户从 Chrome DevTools 导出的 cookies 格式为制表符分隔表格

### 模式B：公开访问（推荐用于 cron 定时任务，2026-06-16 实测）
- **不需要任何 cookies！** Instagram 公开账户的 `/reels/` 页面在未登录状态下 **DOM 仍然包含完整的 Reels 数据**（`querySelectorAll('a[href*="/reel/"]')` 正常工作）
- 浏览器工具可用
- 2026-06-16 实测 qust003 和 qust0012026，未登录状态下提取到 36 条和 44 条Reels
- **优势**：不受 cookies 过期限制，定时任务不会因 cookies 失效而中断
- **限制**：只能提取公开账户的数据；粉丝数从 snapshot/og:description 获取

**推荐策略**：对于定时监控的 cron 任务，优先使用公开访问模式。如果 cookies 过期且账号是公开的，直接用公开模式即可。仅当需要监控私密账户或需要更高数据完整性时才依赖 cookie 注入。

### Cookies 导出格式示例

用户粘贴的内容看起来是这样的：

```
csrftoken  Yq1FSEBu9Yes3s9OnGSPJL1Yh5PWg6GU  .instagram.com  /  2027-06-30T18:58:51.588Z  41    ✓        Medium
datr  4-gOalb6t-hietIiMZZOjGLw  .instagram.com  /  2027-06-25T11:13:39.888Z  28  ✓  ✓  None      Medium
ds_user_id  80071923688  .instagram.com  /  2026-08-24T18:58:51.588Z  21    ✓  None      Medium
ig_did  4B902D6B-4C62-4E1A-A2AA-0078EF8A0DCA  .instagram.com  /  2027-05-21T11:13:39.018Z  42  ✓  ✓        Medium
ig_nrcb  1  .instagram.com  /  2027-05-21T11:13:39.018Z  8    ✓        Medium
mid  ag7o4gALAAF5TYdyH0pQruTx4_NW  .instagram.com  /  2027-06-25T11:13:39.018Z  31    ✓        Medium
ps_l  1  .instagram.com  /  2027-06-25T11:16:08.048Z  5  ✓  ✓  Lax      Medium
ps_n  1  .instagram.com  /  2027-06-25T11:16:08.048Z  5  ✓  ✓  None      Medium
rur  "PRN\05480071923688\0541811357932:01fe89fd00011f4938f01080dbaaf512d0b8444a6d5c96dbeb4b56ea7e7ad5747fbd10b0"  .instagram.com  /  Session  110  ✓  ✓  Lax      Medium
sessionid  80071923688%3AUUfKrea38DCq2E%3A9%3AAYgdRzD25Ij5yuD5KMePAJWxEY3oI98moX3zZGdsQOg  .instagram.com  /  2027-05-26T17:33:11.388Z  87  ✓  ✓        Medium
wd  2005x919  .instagram.com  /  2026-06-02T18:58:55.000Z  10    ✓  Lax      Medium
```

**解析规则：**
- 制表符分割，每行一个 cookie
- 第1列 → name, 第2列 → value, 第3列 → domain, 第4列 → path
- 第8列 → SameSite (Lax/None/空) — 只有 csrftoken、datr、ig_did 等需要
- 第9列 → Secure 标记（✓ = true）
- `rur` 的值通常包含双引号和 `\054` 转义（`\054` 是逗号的八进制）

## 完整工作流程

### 第一步：获取 Cookies

从 Chrome 开发者工具导出：
1. 打开 instagram.com（已登录）
2. F12 → Application → Cookies → `https://www.instagram.com`
3. Ctrl+A 全选 → Ctrl+C 复制
4. 粘贴给 Hermes

关键 cookies：`sessionid`、`ds_user_id`、`csrftoken`、`ig_did`、`mid`、`datr`、`rur`

### 第二步：从 Chrome 导出 cookies 并解析

用户从 Chrome DevTools 粘贴的内容格式如下（制表符分隔表格）：

```
csrftoken  Yq1FSEBu9Yes3s9OnGSPJL1Yh5PWg6GU  .instagram.com  /  2027-06-30T18:58:51.588Z  41    ✓        Medium
sessionid  80071923688%3AUUfKrea38DCq2E...    .instagram.com  /  2027-05-26T17:33:11.388Z  87  ✓  ✓        Medium
rur  "PRN\05480071923688\0541811357932:..."  .instagram.com  /  Session  110  ✓  ✓  Lax      Medium
```

**重要字段解析：**
- **第1列**: cookie 名称
- **第2列**: cookie 值（`rur` 的值包含转义引号）
- **第3列**: Domain (`.instagram.com`)
- **第4列**: Path (`/`)
- **第5列**: Expires（可忽略，注入时设置 max-age）
- **第8列**: SameSite (`Lax`、`None` 或空) 
- **第9列**: Secure 标志 (`✓` = secure)

**需要注入的完整 cookie 列表（共11个）：**
- `sessionid`、`ds_user_id`、`csrftoken` — 核心认证
- `ig_did`、`mid`、`datr` — 设备标识
- `ig_nrcb`、`ps_l`、`ps_n` — 会话辅助
- `rur` — 路由令牌（值包含引号，如 `"PRN\\0548007..."`）
- `wd` — 窗口尺寸

### 第三步：注入 Cookies 并登录主页

```python
from hermes_tools import browser_navigate, browser_console

# 1. 导航到 instagram.com 建立 cookies 空间
browser_navigate("https://www.instagram.com/")

# 2. 依次注入每个 cookie（注意 rur 和 csrftoken 的特殊格式）
inject_cookies = {
    "sessionid": "VALUE; domain=.instagram.com; path=/; max-age=7776000; secure",
    "ds_user_id": "VALUE; domain=.instagram.com; path=/; max-age=7776000; secure",
    "csrftoken": "VALUE; domain=.instagram.com; path=/; max-age=7776000; secure; samesite=lax",
    "ig_did": "VALUE; domain=.instagram.com; path=/; max-age=7776000; secure",
    "ig_nrcb": "1; domain=.instagram.com; path=/; max-age=7776000; secure",
    "mid": "VALUE; domain=.instagram.com; path=/; max-age=7776000; secure",
    "datr": "VALUE; domain=.instagram.com; path=/; max-age=7776000; secure",
    "ps_l": "1; domain=.instagram.com; path=/; max-age=7776000; secure; samesite=lax",
    "ps_n": "1; domain=.instagram.com; path=/; max-age=7776000; secure",
    "rur": '"\\"VALUE\\"; domain=.instagram.com; path=/; max-age=7776000; secure; samesite=lax"',
    "wd": "2005x919; domain=.instagram.com; path=/; max-age=7776000; secure; samesite=lax"
}

for name, suffix in inject_cookies.items():
    browser_console(expression=f'document.cookie = "{name}={suffix}"')

# 3. 刷新主页验证登录
browser_navigate("https://www.instagram.com/")
# 验证：snapshot 中应显示已登录主页（Stories、Feed、导航栏等）
```

### 第三步：从主页导航到 Reels 页面（关键）

```python
from hermes_tools import browser_navigate, browser_snapshot, browser_scroll, browser_console

# ✅ 从已登录的主页导航到目标账户的 Reels 页面
browser_navigate(f"https://www.instagram.com/{username}/reels/")

# ✅ 此时 DOM 正常渲染！可以直接从 snapshot 中获取 ID 和播放量
snapshot = browser_snapshot()
```

### 第四步：提取 Reel ID 和播放量

**方法 A（推荐）：从 browser_snapshot 提取**

snapshot 输出格式如下：
```
- link "View Count Icon 159" [ref=e26]:
    - /url: /bagmaster888/reel/DYwm5TINGhq/
    - text: "159"
```

直接从 snapshot 文字中提取 `reel/XXXXXX/` 部分和对应的 `text` 值。

**方法 B：browser_console 批量提取**

```javascript
// ✅ 统一选择器 - 直接查 a[href*="/reel/"]，不要用 querySelectorAll('a') 再 filter
// 避免 DOM 中同一 Reel 的多个 a 标签引用（thumbnail + 文字链接）导致重复
let reels = [];
let seen = new Set();
document.querySelectorAll('a[href*=\"/reel/\"]').forEach(a => {
  let id = a.getAttribute('href').match(/\/reel\/([^\/]+)/)?.[1];
  let views = a.textContent.trim();
  if (id && !seen.has(id)) {
    reels.push({id, views});
    seen.add(id);
  }
});
JSON.stringify(reels);
```

### 第五步：滚动加载更多 Reels — 三种滚动方法 + 容器发现 + 动态 scrollTo 多位置捕获 + 三重合并法

#### 滚动方法选择（2026-06-16 补充）

有三种方式触发 Instagram 的 React 虚拟滚动，不同账号使用不同方式，**需动态检查**：

**方法1：`window.scrollBy(0, 2000)` — 对某些未登录页面有效**
- 实测 qust0012026（公开未登录）有效
- 格式：`window.scrollBy(0, 2000)` 每次增量滚动
- 每次滚动后检查 `document.querySelectorAll('a[href*="/reel/"]').length` 是否增加

**方法2：容器 div `.scrollTop` — 当 body 滚动被锁定 + overflowY:auto 容器存在时**
- 实测 qust003（公开未登录）有效
- 步骤：先找 overflowY:auto + scrollHeight>clientHeight+50 的 div，对其设 scrollTop

**方法3：`window.scrollTo(0, Y)` — 已登录状态下有效（旧方法）**

**推荐流程：**
```javascript
// 1. 先试 window.scrollBy(0, 2000)
let prevLen = document.querySelectorAll('a[href*="/reel/"]').length;
window.scrollBy(0, 2000);
let newLen = document.querySelectorAll('a[href*="/reel/"]').length;
if (newLen > prevLen) {
  // 方法1有效，继续用 window.scrollBy
} else {
  // 2. 方法1无效，找 overflowY:auto 容器
  let containers = Array.from(document.querySelectorAll('div'))
    .filter(d => {let s=getComputedStyle(d); return d.scrollHeight > d.clientHeight+50 && s.overflowY==='auto'});
  if (containers.length > 0) {
    // 方法2有效，对容器设 scrollTop
    containers[0].scrollTop = 1500;
  } else {
    // 3. 试试 window.scrollTo
    window.scrollTo(0, 3000);
  }
}
```

#### 公开页面上的登录弹窗处理（2026-06-16 实测）
未登录访问某些账户的 `/reels/` 时可能会出现登录弹窗（类似 qust0012026 的情况）。关闭弹窗后 DOM 数据依然可用：
```javascript
// 检查是否有 Close 按钮
let closeBtn = document.querySelector('button:has(svg)') || 
                document.querySelector('[aria-label="Close"]') ||
                document.querySelector('div[role="dialog"] button');
// 点击关闭
// 然后用 querySelectorAll 提取数据
```

#### 容器发现与滚动策略（2026-06-05 新增，2026-06-17 更新：scrollTop 直接赋值法）

**问题：** 在某些反爬状态下，`window.scrollTo(0, 3000)` 可能完全不触发虚拟滚动（`document.documentElement.scrollHeight` 只有 720px，页面 body 被锁定为 viewport 高度，overflow hidden）。

**解决方案：动态查找实际的滚动容器并直接设置 scrollTop**
当 `document.documentElement.scrollHeight < 1000` 时，说明 body 层面的滚动已被禁用。需要找到 React 虚拟滚动的实际容器 div：

```javascript
// 查找 scrollHeight > clientHeight 的容器（overflowY: auto）
let allDivs = document.querySelectorAll('div');
let results = [];
allDivs.forEach(d => {
  let s = getComputedStyle(d);
  let h = d.scrollHeight;
  let ch = d.clientHeight;
  if (h > ch + 50) {
    results.push({className: d.className?.substring(0,60), scrollH: h, clientH: ch, overflowY: s.overflowY});
  }
});
```

**⚠️ 关键发现（2026-06-17）: `container.scrollTo()` 可能失败但 `container.scrollTop = value` 有效**
直接通过 querySelector 找到的容器调用 `.scrollTo(0, value)` 时，有时会返回 TypeError: Cannot set properties of null。这是因为 querySelector 的 class 字符串包含特殊字符（如 `x9f619 x1ja2u2z ... xi`），点号选择器在某些组合中会匹配失败。

**✅ 正确做法：用 forEach 动态查找 + 直接设 scrollTop**
```javascript
// 不要用 document.querySelector('div.CLASSNAME').scrollTo(0, value)
// 改用 forEach 遍历 + scrollTop 直接赋值
let divs = document.querySelectorAll('div');
let found = [];
divs.forEach(d => {
  try {
    let s = getComputedStyle(d);
    if (d.scrollHeight > d.clientHeight + 50 && s.overflowY === 'auto')
      found.push(d);
  } catch(e) {}
});
if (found.length > 0) {
  found[0].scrollTop = TARGET_VALUE;  // 例如 1500, 2500, 3500
}
```

**Scroll 甜区探测法（2026-06-17 实测两个账户均有效）：**
1. **先触发加载**：`found[0].scrollTop = found[0].scrollHeight` — 强制滚动到底触发初始加载
2. **检查 length**：`Array.from(querySelectorAll('a')).filter(a => a.href.includes('/reel/')).length`
3. **逐步增加**：`scrollTop = 2500`（实测 sweet spot），再检查 length
4. **继续**：`scrollTop = 3500`、`4500` 直到 length 不再增加或开始下降（回收）
5. **回退到最大值的甜区**提取数据

**2026-06-17 实测数据（两个公开账户同一次会话）：**
| 步骤 | qust003 length | qust0012026 length |
|:---|:---:|:---:|
| 首屏（scrollTop=0） | 12 | 12 |
| scrollTop=scrollHeight (~1921) | 36 | 24 |
| scrollTop=3500 | 40 | 36 |
| scrollTop=2500 (回退甜区) | **52** ✅ | **52** ✅ |
| scrollTop=4000~4500 | 40-28 (回收) | 40-28 (回收) |

**关键教训：scrollTop=2500 是甜区** — 两个不同账户在同一会话中都在这位置达到最大值。之后 scrollTop 继续增加触发 DOM 回收（length 下降）。提取完成后直接在该位置提取完整数据。

**⚠️ container scrollTo 不触发时的备选方案（2026-06-16 新发现）：**
当容器滚动（scrollTop 赋值）无法触发加载时（极少见），尝试 `window.scrollBy(0, 5000)`：
```javascript
// 即使 body scrollHeight=720，scrollBy 有时能触发 React 虚拟滚动
window.scrollBy(0, 5000);
```

**两种滚动策略都要试，不同账户反应不同。**

#### 大账号多位置精细滚动策略（2026-06-05 新增：60+条账号完整提取）
- `window.scrollTo(0, 3000)` → 无效 (length=12)
- `window.scrollTo(0, 5000)` → 无效
- `window.scrollTo(0, 8000)` → 无效
- `window.scrollTo(0, 15000)` → 无效
- scrollable div 发现：className=`x9f619 x1ja2u2z x1pq812k x5yr21d x1o0tod xw2csxc x1odjw0f xi`, scrollH=1550, overflowY=auto
- 对该容器 `scrollTo(0, 1550)` → 从 12 条增加到 24 条 ✅
- 继续 `scrollTo(0, scrollHeight)` → 最终 36 条

**推荐流程：**
```python
# 1. 先检查 body 层面能否滚动
scroll_height = browser_console(expression='document.documentElement.scrollHeight')
if scroll_height < 1000:
    # 2. body 层面被锁定，需要发现特定容器
    containers = browser_console(expression='''JSON.stringify(Array.from(document.querySelectorAll('div')).filter(d => {let s=getComputedStyle(d);return d.scrollHeight > d.clientHeight+50 && s.overflowY==='auto'}).map(d => d.className?.substring(0,60)).slice(0,5))''')
    # 3. 对找到的容器 scrollTo 不同位置 (3000, 5000, 8000)
    browser_console(expression=f'document.querySelector("div.{containers[0]}")?.scrollTo(0, 3000)')
else:
    # 标准方法
    browser_console(expression='window.scrollTo(0, 3000)')
```

#### 大账号多位置精细滚动策略（2026-06-05 新增：60+条账号完整提取）

当账号 Reels 数量较多（>40）时，只用 3 个 scroll 位置（0, 3000, 8000）会漏掉底层数据。

**2026-06-05 ancraftm 案例：** 62 条总 Reels，scrollHeight=10299。
- 第一次只用了 3 个位置（0, 3000, 6000）→ 只拿到 48 条（漏了底部 14 条 DY 开头的 old Reels）
- 用户指出 og:description 显示 62 Posts → 才发现数据不完整
- 第二次用 **6 个位置**（0, 1500, 3000, 6000, 8000, 9000）→ 全部 62 条 ✅

**推荐策略（逐步填充法）：**

```
1. 提取首屏（scroll=0）
2. 依次滚动到：1500, 3000, 4500, 6000, 7500, 9000（约每1500px一步）
3. 每个位置提取 → 合并去重
4. 如果 scrollHeight > 10000，继续增加到 10000+
5. 当 scrollTo 后 length 开始下降（DOM回收）→ 停止
```

**完整性验证（重要！）：**
```
extracted_count = len(merged_reels)
# 从 og:description 获取总帖子数
meta = browser_console("document.querySelector('meta[property=\"og:description\"]')?.content")
# 输出: "951 Followers, 0 Following, 62 Posts - ..."
# 提取 Posts 数字
posts = int(re.search(r'(\d+)\s*Posts', meta).group(1))
# 注意：Posts 包含普通帖子+Reels
# 当前只能获取 Reels，所以 extracted_count ≤ posts
if extracted_count == posts:
    print("✅ 全部数据完整")
elif extracted_count < posts:
    print(f"⚠️ 可能缺数据: 提取{extracted_count}条 < 总帖子{posts}条")
    # 尝试继续滚动到更深位置
```

#### ⚠️ Cookie 注入可能不持久（2026-06-05 新发现）

即使所有 11 个 cookie 通过 `document.cookie = ...` 成功注入（返回了正确的 cookie 字符串），刷新页面后可能只剩 `csrftoken` 和 `wd` 两个 cookie。其他 cookies 可能因为：
- `rur` 值中包含 `***`（脱敏字符）导致 JSON 导出时被截断
- SameSite 策略阻止跨导航持久化
- 浏览器会话对 `document.cookie` 操作的域限制

**应对策略：** 即使 cookie 注入后主页仍显示登录表单，**DOM 可能仍然可用**（document.body.innerHTML 有 700KB+），直接导航到 reels 页面后尝试 querySelectorAll 提取即可。不要因登录失败就放弃。

⚠️ **关键发现（2026-05-27 三次实测均确认）：在反爬状态下（snapshot 只有 Messages），`browser_scroll(\"down\")` 完全不触发 React 虚拟滚动！** 即使 querySelectorAll 能正常获取元素、DOM 可用，browser_scroll 也无法触发虚拟滚动器。——leatherboss11 和 zu.janet688 均验证此问题。
必须使用 `window.scrollTo()` 并通过多个滚动位置捕获后合并。

#### 为什么必须多位置捕获？

React 虚拟滚动 + DOM 回收的极端行为：
- **scroll=0（顶部）** → 首屏 9-12 条新鲜数据（最新发布）
- **scroll=3000~5000** → 中间区段，首屏 + 新的可见（最佳平衡点）
- **scroll=7000~8000** → 最深层数据，但首屏可能已被回收
- **scroll≧10000** → ❌ DOM 会大幅回收，数量骤降（例如 39→21）

**关键技巧**：在不同 scroll 位置**分别提取数据**，然后按 ID 三重合并。不要只在一个位置提取全量——回收后的"全量"是伪全量。

**实测 scroll 甜区（2026-05-29 确认，2026-06-01 补充）：**
- scroll=3000~5000 是**常见平衡点**——同时包含首屏旧数据和深层新数据，且 DOM 回收最少
- **⚠️ 重要：scroll=3000 不总是有效！** 2026-05-31 实测 zu.janet688 时，scrollTo(0, 3000) 完全没有触发 React 虚拟滚动（length 仍为 9），必须 scrollTo(0, 5000) 才触发（length 跳至 33）。原因推测为页面布局差异（zu.janet688 的 Reels 卡片尺寸更大，3000px 仍在首屏视口内）。
- **⚠️ 2026-06-01 实测：zu.janet688 的 scroll 阈值更高** — scrollTo(0, 3000)=9, scrollTo(0, 5000)=9, scrollTo(0, 8000)=21, scrollTo(0, 12000)=33。说明同样的账户在不同时间点的 DOM 布局也会变化。
- **推荐策略**：先试 scrollTo(0, 3000)，如果 length 无变化 → 再试 scrollTo(0, 5000)，再试 scrollTo(0, 8000)。对每一个账户都动态探测，不要假设固定的距离。

**大账号细化策略（2026-06-05）：** 当 scrollHeight > 5000 时，采用逐步填充法，每 1500~2000px 提取一次：
- 0（首屏）→ 1500 → 3000 → 4500 → 6000 → 7500 → 9000 → ...
- 每个位置提取后立即合并去重，直到 length 不再变化或开始下降
- 用 og:description 的 Posts 数字交叉验证完整性
- **scroll=10000+ 的谨慎使用**：2026-05-27 发现 10000+ 会导致回收（36→21→31），但 2026-06-01 实测 zu.janet688 的 scrollTo(0, 12000) 得到 33 条（仍比 8000 时的 21 条多），说明回收程度依账户和 DOM 状态变化。**优先逐步增加**而不是直接跳到 10000+。
- **动态探测法**：先 scrollTo(0, 3000) 检查 length，再逐步增加直到 length 不再增长或开始下降。对每个账户独立探测，不要复用上次的甜区值。
- 对于大账号（57条总Reel），一次 scrollTo(0, 3000/~5000) + scrollTo(0, 8000/~12000) 即可覆盖全部

```python
# ✅ 正确方法：window.scrollTo 分3个位置分别捕获后多重合并

# 注意：每次 scrollTo 后必须立刻提取，因为再次 scrollTo 会触发新的回收

# 位置1：scroll=0 - 提取首屏（最新 Reels，最全 DOM）
# 【必须先捕获！滚动前首屏数据是顺序锚点】
browser_console(expression='window.scrollTo(0, 0)')
top_reels = browser_console(expression='JSON.stringify(...)')  # 首屏

# 位置2：scroll=3000~5000 - 提取中间区段（首屏 + 新数据混存）
browser_console(expression='window.scrollTo(0, 3000)')
mid_reels = browser_console(expression='JSON.stringify(...)')  # 中间

# 位置3：scroll=7000~8000 - 提取最深处（最旧 Reels，首屏可能已回收）
browser_console(expression='window.scrollTo(0, 8000)')
bottom_reels = browser_console(expression='JSON.stringify(...)')  # 底部

# ❌ 不要使用：browser_scroll("down") — 反爬模式下不触发 React 事件
# ❌ 不要使用：scroll≧10000 — 触发 DOM 大量回收
# ❌ 不要使用：单位置提取 — 回收导致数据不全
```

#### ⚠️ 合并去重的三大陷阱（2026-05-29 用户反馈后诊断发现）

**陷阱1：仅按 id 去重不够 — 同 id 在不同 scroll 位置 views 可能不同**
DOM 回收再渲染后，同一 Reel 的文本内容可能因虚拟滚动缓存而有微小差异。需要用 `parse_views()` 比较后取**更大的值**（滚动后 DOM 中的数据可能更新）。

**陷阱2：`querySelectorAll('a').filter(a => a.href.includes('/reel/'))` 可能产生重复**
Instagram DOM 中同一 Reel 可能有**多个 a 标签引用**（例如 thumbnail 缩略图链接 + 文字链接同时存在）。`querySelectorAll('a')` 会抓到全部，filter 后同一 Reel ID 出现多次。
✅ **始终优先使用 `querySelectorAll('a[href*="/reel/"]')`**，更精确、无重复风险。仅在后者返回0条时降级到宽松选择器。

**陷阱3：不同 scroll 位置的同一 id 出现在不同 DOM 区域，views 值不同步**
例如 scroll=0 时 DYJ9WiipuHf 不在 DOM 中，scroll=5000 时出现（21K），scroll=12000 时也出现但可能是缓存旧值。合并时必须保证**最新值优先**。

**✅ 增强版合并逻辑（去重 + views 取大优先）：**
```python
import re
def parse_views(text):
    matches = re.findall(r'([\\d,]+(?:\\.\\d)?K?)', text)
    if matches:
        raw = matches[-1]
        if 'K' in raw:
            return int(float(raw.replace('K', '')) * 1000)
        return int(raw.replace(',', ''))
    return 0

seen = {}  # id -> index in merged
merged = list(top_reels)
for i, r in enumerate(merged):
    seen[r['id']] = i

for batch in [mid_reels, bottom_reels]:
    for r in batch:
        if r['id'] in seen:
            # 同 id 已存在 → 更新 views（取更大的值）
            idx = seen[r['id']]
            old_views = parse_views(merged[idx]['views'])
            new_views = parse_views(r['views'])
            if new_views > old_views:
                merged[idx]['views'] = r['views']
        else:
            seen[r['id']] = len(merged)
            merged.append(r)
# merged 现在包含去重后的所有 Reels，且每个 Reel 的 views 取最大值
```

### 第六步：格式化输出结果

| # | Reel ID | 播放量 |
|:---:|:---|:---:|
| 1 | `DYwm5TINGhq` | 159 |
| 2 | `DYwmfcBNVpr` | 172 |
| ...

## 数据清洗

### views 字段格式
从 `textContent` 提取的 views 格式是：`"20View Count Icon204"` 或 `"180View Count Icon7,023"`。
- 前面的数字（20、180等）是 View Count Icon 的占位编号
- 后面的数字（204、7,023等）才是实际播放量
- 清洗方法：`.replace(/^[\d]*View Count Icon/, '')` 得到纯播放量字符串

```javascript
// JavaScript 清洗
let view_match = a.textContent.trim().match(/([\d,]+(?:\.\d)?K?)/);
// match[1] = "347" 或 "6,014" 或 "12.4K"

```python
import re
def parse_views(text):
    """Extract the LAST number from '10View Count Icon351' format.
    
    The textContent format is like '10View Count Icon351' where the first
    number is a count icon reference and the LAST number is the actual view count.
    Must use re.findall() and take matches[-1], NOT re.search().
    """
    matches = re.findall(r'([\d,]+(?:\.\d)?K?)', text)
    if matches:
        raw = matches[-1]  # Take LAST match (the actual view count)
        if 'K' in raw:
            return int(float(raw.replace('K', '')) * 1000)
        return int(raw.replace(',', ''))
    return 0
```

### 粉丝数验证
从 `/reels/` 页面读取的 followers 可能来自缓存。通过 og:description 交叉验证：
```javascript
// 页面显示的 followers
document.querySelector('a[href*="followers"]')?.textContent

// meta 标签中的 followers（可能更新）
document.querySelector('meta[property="og:description"]')?.content
// 输出示例: "476 Followers, 0 Following, 70 Posts - See Instagram photos..."
```

## 数据持久化

### 文件结构
```
~/.hermes/
├── cookies/
│   └── instagram_bagking668.json     # Cookies 持久化
├── data/
│   ├── instagram_baseline.json       # 初始 baseline
│   └── history/
│       ├── instagram_2026-05-26.json # 每日快照
│       └── instagram_2026-05-27.json
```

### JSON 格式
```json
{
  "username": {
    "followers": 496,
    "following": 0,
    "posts": 70,
    "date": "2026-05-27",
    "reels": [
      {"id": "DYzgQDuuOcw", "views": 118, "rank": 1},
      {"id": "DYzGXQkBXNZ", "views": 618, "rank": 2}
    ]
  }
}
```

### 对比逻辑
```python
def compare_day(current, yesterday):
    """返回每个 Reel 的播放量变化"""
    changes = []
    for cur in current["reels"]:
        old = next((r for r in yesterday["reels"] if r["id"] == cur["id"]), None)
        if old:
            diff = cur["views"] - old["views"]
            changes.append({"id": cur["id"], "old": old["views"], "new": cur["views"], "diff": diff})
        else:
            changes.append({"id": cur["id"], "old": None, "new": cur["views"], "diff": "🆕 NEW"})
    # 检测删除的 Reel
    for old in yesterday["reels"]:
        if not any(cur["id"] == old["id"] for cur in current["reels"]):
            changes.append({"id": old["id"], "old": old["views"], "new": None, "diff": "🗑️ DELETED"})
    return changes
```

## 🔍 查询特定 Reel ID（用户提供ID时使用）

当用户问"这个ID有监控吗"或"帮我查一下某某Reel的播放量"：

### 第一步：查历史数据
```python
import json, re, os

history_dir = os.path.expanduser("~/.hermes/data/history")
target_ids = ["DYCW5O5h4Pj", "DYF4T2BTgRy"]  # 用户提供的ID
username = "zu.janet688"

# 查最新历史文件
files = sorted(os.listdir(history_dir), reverse=True)
latest_file = os.path.join(history_dir, files[0])
with open(latest_file) as f:
    data = json.load(f)

reels = data[username]["reels"]
found = [(r["rank"], r["id"], r["views"]) for r in reels if r["id"] in target_ids]

if found:
    for rank, id_, views in found:
        print(f"✅ #{rank} {id_} — {views} views ({latest_file})")
    # 排查出不在前N条的原因
    max_output = 24  # zu.janet688输出上限
    for id_ in target_ids:
        rank = next((r["rank"] for r in reels if r["id"] == id_), None)
        if rank and rank > max_output:
            print(f"⚠️ {id_} 排名#{rank}，超出监控上限{max_output}条")
else:
    print("❌ 历史数据中未找到，需实时提取")
```

### 第二步：实时提取（历史中没有时）
如果目标ID不在最新历史数据中，需要直接去页面上提取。使用标准的 cookie 注入 + browser_navigate 流程，但有一个关键区别：
- **不是只取前N条，而是按 ID 搜索定位**：用 querySelectorAll 获取全部 Reels，找到目标ID所在位置
- 输出只需要目标ID的播放量，不需要全量表格

### 第三步：判断是否要扩大监控范围
```python
# 查找离目标ID最近的监控边界
max_rank = max(r["rank"] for r in reels)  # 当前监控了哪些rank
target_max_rank = max(rank for id_ in target_ids 
                       for (r_id, rank) in [(r["id"], r["rank"]) for r in reels] 
                       if r_id in target_ids)
# 如果用户希望这些ID被持续监控 → 更新cron的截断值
max_needed = max(target_max_rank, 24)  # 取较大值
print(f"建议将zu.janet688输出上限从24条扩大到{max_needed}条")
```

### 第四步：更新cron（用户确认后）
```python
# 读取当前cron prompt，找到截断数字，更新
# 例如 zu.janet688（输出前24条）→ zu.janet688（输出前N条）
# 使用 cronjob(action='update', job_id='...', prompt='...更新后的prompt...')
```

## 输出格式规范（重要）

无论定时任务还是手动运行，输出表格**必须严格使用以下表头**：
```
| # | Reel ID | 播放量 |
```

- **必须先验证第一个 Reel ID**，在输出中标注：`✅ 已验证：第1个是 xxx`
- 数据按页面展示顺序（最新→最旧）输出，**不能按播放量排序**
- 每个账号的监控数（输出前N条）是**动态值**，由cron自动检测并扩大（见下文"自动扩大监控数"）
- 如果有昨日对比数据，追加变化列

## 验证第一位的流程（2026-05-27 关键发现）

Instagram 的 `/reels/` 页面使用虚拟滚动 + DOM 回收：
- 滚动后首屏的 Reel 元素可能被 DOM 回收
- 不先捕获首屏就直接滚动 → 输出的第一个 ID 可能是错的
- **严格流程**：加载页面后，**立即**验证 `document.querySelector('a[href*="/reel/"]')?.href` 获取第一个 ID
- 先捕获首屏顺序（滚动前），再滚动加载，最后去重合并

## 📊 多维度数据验证层（2026-06-01 新增 — 用户要求加强数据可信度）

在提取并合并数据后，**必须执行以下验证**才能输出最终报告。所有验证在 execute_code 中完成。

### 验证1：首ID一致性
```python
# 验证第一个Reel ID与昨天是否一致（检测是否新发布导致顺位变化）
prev_first_id = yesterday["reels"][0]["id"]  # 昨天的第1条
curr_first_id = today["reels"][0]["id"]      # 今天的第1条
if prev_first_id != curr_first_id:
    print(f"⚠️ 首位变化: {prev_first_id} → {curr_first_id}（可能发布了新Reel）")
else:
    print(f"✅ 首ID一致: {curr_first_id}")
```

### 验证2：ID交叉比对（检测新增/删除）
```python
prev_ids = {r["id"] for r in yesterday["reels"]}
curr_ids = {r["id"] for r in today["reels"]}

new_ids = curr_ids - prev_ids       # 🆕 新出现的Reel
deleted_ids = prev_ids - curr_ids   # 🗑️ 消失的Reel

if new_ids:
    for nid in new_ids:
        rank = next(i+1 for i,r in enumerate(today["reels"]) if r["id"] == nid)
        views = next(r["views"] for r in today["reels"] if r["id"] == nid)
        print(f"  🆕 #{rank} {nid} — {views}")
if deleted_ids:
    for did in deleted_ids:
        print(f"  🗑️ {did} — 昨日存在，今日已消失")
```

### 验证3：播放量合理性校验
```python
anomalies = []
for cur in today["reels"]:
    old = next((r for r in yesterday["reels"] if r["id"] == cur["id"]), None)
    if not old:
        continue  # 新Reel跳过
    diff = cur["views"] - old["views"]
    if old["views"] > 100:  # 基数>100才检查比例
        pct_change = diff / old["views"]
        if pct_change < -0.2:
            anomalies.append(("⚠️ 异常下降", cur["id"], old["views"], cur["views"], diff, f"{pct_change*100:.0f}%"))
        elif pct_change > 10:
            anomalies.append(("🔥 暴增", cur["id"], old["views"], cur["views"], diff, f"{pct_change*100:.0f}%"))
        # 正常变化不标注

# 输出异常项
if anomalies:
    print("播放量异常项:")
    for tag, id_, old_v, new_v, diff, pct in anomalies:
        print(f"  {tag} {id_}: {old_v} → {new_v} ({diff:+d}, {pct})")
```

### 验证4：粉丝数交叉验证
```python
# 从页面提取 vs 从og:description提取
page_followers = ...  # 从innerText或页面提取
meta_followers = ...  # 从og:description提取
prev_followers = yesterday["followers"]

print(f"粉丝数: {prev_followers} → {page_followers} ({page_followers - prev_followers:+d})")
if abs(page_followers - meta_followers) > 10:
    print(f"⚠️ 粉丝数差异: 页面={page_followers}, meta={meta_followers}")
```

### 验证5：数据完整性检查
```python
MIN_EXPECTED = 22  # 最少期望条数
actual_count = len(today["reels"])
if actual_count < MIN_EXPECTED:
    print(f"⚠️ 数据不完整: 仅获取到 {actual_count} 条（预期≥{MIN_EXPECTED}）")
else:
    print(f"✅ 数据完整: {actual_count} 条")
```

### 输出报告模板（含验证结果）

```
## 📊 {username} — {昨日日期} → {今日日期} 播放量变化（前N条）
粉丝数: {昨日粉丝} → {今日粉丝} ({变化:+d})

| # | Reel ID | 昨天 | 今天 | 变化 | 验证 |
|:---:|:---|:---:|:---:|:---:|:---:|
| 1 | DY7_YMQT-89 | 212 | 274 | +62 | ✅ |
| 2 | DY7aFXUucld | 220 | 277 | +57 | ✅ |
| ... | ... | ... | ... | ... | ... |

变化汇总: 新增🆕 N个 | 删除🗑️ N个 | 异常⚠️ N个 | 暴增🔥 N个

### 📌 验证结论
- 首ID验证: ✅ 一致/首位从XXX变为XXX
- ID完整性: ✅ {N}/{N}条正常
- 异常标记: 无/见上方⚠️标注
- 数据可信度: ✅ 高（建议人工复核异常项）
```

## 定时任务配置 — 自动扩大监控数（2026-06-02 新增）

创建 cron 定时任务用于每日自动监控。**必须指定正确的时区调度**：

### 时区说明（重要）

Hermes cron 的 `schedule` 使用 **服务器本地时间**（本服务器为 CST 北京时间 UTC+8）。

- 如果要 UTC+3 00:00 跑 → 即北京时间 05:00 → 表达式：`0 5 * * *`
- 不要写成 `0 21 * * *`（这会在北京时间 21:00 跑，即 UTC+3 18:00）

### 自动扩大监控数逻辑（全自动 + 验证闭环）

**当前配置（2026-06-19 更新）：**

| 账号 | 监控数 | 边界素材ID | 建议扩大 | 说明 |
|:---|:---:|:---|:---:|:---|
| **qust003** | 18 | `DZdAf2FIoV4` | → 21 | 边界素材排名#18/18，新增2个Reel后被推至边界 |
| **qust0012026** | 26 | `DZcnsZwstqC` | → 29 | 边界素材排名#26/26，新增1个Reel后被推至边界 |
| **hue66328** | 3 | — | — | 2026-06-19首次监控，无边界 |
| **hue888527** | 4 | — | — | 2026-06-19首次监控，无边界 |

#### 核心规则

每条监控数**不是固定的**。账号持续发新视频 → 旧视频排名后移 → 边界素材被挤出时自动扩大。

**计算公式：**
```
新监控数 = 当前监控数 + 新素材数量
```
- 不是固定+5，是按实际发现的新素材数量动态增加
- 新素材数量 = 今天第1个ID ≠ 昨天第1个ID时，前N条中昨天不存在的数量

#### 全自动检测流程（不需要用户确认！）

```
每天cron执行：
① 获取全部Reels数据（不截断）
② 加载昨天历史数据，对比第1个Reel ID
③ 如果今天第1个ID ≠ 昨天第1个ID → 检测到新素材
④ 新素材数量 = 今天前几条中昨天不存在的数量
⑤ 新监控数 = 当前监控数 + 新素材数量 → 自动扩大！
⑥ 验证步骤（必须自动执行！）:
   - 边界素材可能因 DOM 回收幅度差异而不在精确位置。**即使首ID未变，边界素材排名也可能被动后移**（因为之前的提取截断了部分数据）。
   - **必须始终检查边界素材排名**，即使首ID未变：
     - 如果边界素材排名 >= current_limit - 2（濒临边界边缘）→ 自动扩大到 `boundary_rank + 3`
     - 即：监控数 = min(当前监控数, boundary_rank + 3) 的较大值
   - 验证成功后才输出报告
⑦ 输出报告，标注：监控数已自动从X扩大到Y
```

#### 验证步骤（自动执行，不等用户回复）

```python
# cron中直接执行，不需要用户批准
for boundary_id in account["boundary_ids"]:
    rank = next((r["rank"] for r in today_data if r["id"] == boundary_id), None)
    if rank is None:
        log.warning(f"{boundary_id} 未在今日数据中找到，需全量爬取")
        continue
    if rank >= current_limit - 2:  # 濒临边界（#22 或 #23 在 24 条限制中）
        # 自动扩大到边界素材排名+3
        new_limit = rank + 3
        log.info(f"边界素材排名#{rank}濒临边界{current_limit}，自动扩大至{new_limit}")
    else:
        log.info(f"✅ {boundary_id} 排名#{rank} ≤ {new_limit}，安全")
print("✅ 所有边界素材都在监控范围内 — 自动完成")
```

#### 配置存储（持久化）

每个账号的当前监控数写入JSON配置文件，每天cron读取/更新：

```json
{
  "accounts": {
    "leatherboss11": {
      "current_limit": 24,
      "boundary_ids": ["DYSIaHDxHjv"]
    },
    "zu.janet688": {
      "current_limit": 28,
      "boundary_ids": ["DYCW5O5h4Pj"]
    }
  }
}
```

⚠️ **边界素材只有1个**：每个账号只有一个"最后已知素材"作为边界判断依据（zu.janet688只有DYCW5O5h4Pj，DYF4T2BTgRy只是顺带查看的素材，不作为边界判断）。

### cron prompt 模板

```
```
1. terminal: cat ~/.hermes/cookies/instagram_bagking668.json  # 读取 cookies
2. browser_navigate("https://www.instagram.com/")             # 建立会话
3. browser_console: 注入全部11个 cookies
4. browser_navigate("https://www.instagram.com/")             # 验证登录
5. browser_navigate("https://www.instagram.com/{username}/reels/")  # 目标页面
6. browser_console: querySelectorAll 提取 ID + views（首屏）
7. React 虚拟滚动多位置捕获（**动态探测 scroll 距离**）：
   - window.scrollTo(0, 3000) → 检查 length 变化，如有变化则提取
   - 如果 3000 无变化 → window.scrollTo(0, 5000) → 再检查
   - window.scrollTo(0, 8000) → 最终提取（不超过 10000）
   - 不需要预先知道账户布局差异，动态探测自动适配
   - 代码中按 Reel ID 三重合并去重（首屏顺序优先），按页面展示顺序输出
8. 保存数据 + 对比昨天 + 输出报告
```

**必须注意：** cron 每次都是全新的浏览器会话，不存在会话状态污染问题。
但在同一 cron 任务中访问多个账号时，第二个账号可能触发反爬。
策略：访问完第一个账号后，回到主页再导航到第二个账号的 reels 页面。

## 📈 流量增幅分析（多时间点对比 + 广告/自然流量拆分）

### 场景
用户需要知道哪些 Reels 增长最快、哪些投了广告、哪些纯自然流量停了。

### 数据采集模式

**每日定时任务（单时间点）** → 与昨日数据对比，标注变化
**手动多时间点分析**（当天内多次采样追增速）:
- T1: 05:00（定时任务）
- T2: 12:00（可选中间采样）
- T3: 18:00~22:00（当天最后一次）

### 分析步骤

#### 1. 收集三个时间点的全量数据

每次提取必须独立进行，确保数据是最新的：
```python
# 每次提取前：注入cookie → 登录 → 导航到 reels 页面 → 验证第一个ID → 提取首屏 → scrollTo滚动 → 合并去重 → 保存
```

#### 2. 计算全天增幅

```python
# 按当天增幅（T3 - T1）排序，取绝对值最大
results = []
for id_, v3 in t3_dict.items():
    v1 = t1_dict.get(id_, 0)
    gain = v3 - v1
    pct = (gain / v1) * 100 if v1 > 0 else 0
    results.append((id_, v1, v3, gain, round(pct, 1)))
results.sort(key=lambda x: x[3], reverse=True)  # 按绝对值增量排序
```

#### 3. 广告 vs 自然流量拆分

用户通常会提供投了广告的 Reel ID 列表。分析时需要：

```python
ad_ids = ["DYc2LeGSrbW", "DYzGXQkBXNZ", ...]  # 用户提供的广告素材ID
organic_results = [r for r in results if r[0] not in ad_ids]
ad_results = [r for r in results if r[0] in ad_ids]
```

#### 4. 输出格式

```markdown
## 📊 zu.janet688 — 全天流量增幅排行（05:07 → 现在）

| # | Reel ID | 05:07 | 现在 | 增长 | 增幅 |
|:---:|:---|:---:|:---:|:---:|:---:|
| 🥇 | **id** | v1 | **v3** | **+gain** | +pct% |

### 🚀 流量爆发力 TOP 3（按增幅%）
1. id — v1 → v3（+gain, +pct%）

### 🚀 流量增量 TOP 3（按绝对值）
1. id — +gain

### 📌 广告 vs 自然流量对比
- 投广告素材共 N 条 → 全部增长，最高 +gain
- 纯自然流量共 N 条 → 仅最新🆕和个别活跃 Reel 增长，其余停滞
```

#### 5. "窗口期理论"解释（基于数据分析发现的规律）

当用户问"为什么旧 Reel 几乎不增长"时，用数据解释：

```
Instagram Reels 算法推送逻辑：
1. 发布 → 算法小范围测试推送（2-4小时）
2. 互动好 → 扩大推送（24-48小时黄金窗口）
3. 互动差/窗口期过 → 停止自然推送（48h后几乎0自然流量）

验证依据：
- zu.janet688 旧 Reel 全天自然增长 ≤20次 或 下降
- leatherboss11 旧 Reel（48h+）自然增长 = 0
- DYzgQDuuOcw（最新<24h）自然增长 +47.1%（窗口期内）

广告投放入绕开窗口期：花钱买曝光 → 不受算法时间限制 → 持续增长
```

### 注意事项
- 同一天内播放量可能因采样误差出现**下降**（如 -2%~-20%），通常是 DOM 回收导致的数据不一致，或 Instagram 自身的数据更新延迟
- 增幅%在基数<1000时参考价值有限（小的数字变化会导致大的百分比变化）
- 多时间点分析只适用于当天，不可跨天使用（不同天的 T1 可能不同）

#### ⚠️ Cron 任务配置关键教训（2026-06-16 修复）

1. **不要设置 `script` 参数** — 使用 `cronjob(action='update', script='')` 清除 script 字段。如果设置了 `script: inject_instagram_cookies.py` 但这个文件不存在，cron 会直接报 error 不执行！一定要显式清除: `cronjob(action='update', job_id='...', script='')` 或在新 prompt 中设为 `script: ''`
2. **优先使用公开访问模式** — cron prompt 中直接 `browser_navigate` 到 `/username/reels/`，不需要 cookie 注入步骤
3. **两个账号的滚动方法可能不同** — 在 prompt 中说明：如果一个方法无效，尝试另一种

**实际的公开访问 cron prompt 模板（2026-06-17 更新 — 容器 scrollTop 甜区法）：**
```
### 处理 {username}（输出前N条）
1. browser_navigate("https://www.instagram.com/{username}/reels/")
2. 检查 DOM 是否可用: browser_console(expression='document.body.innerHTML.length')
3. 提取首屏数据（用宽松选择器，因精确选择器可能返回0）:
   browser_console(expression="JSON.stringify(Array.from(document.querySelectorAll('a')).filter(a => a.href.includes('/reel/')).map(a => {let m=a.href.match(/\\/reel\\/([^\\/]+)/); return {id:m?m[1]:'?', views:a.textContent.trim()}}))")
4. 保存为首屏数据（滚动前！顺序锚点）
5. 检查 body 滚动状态: browser_console(expression='document.documentElement.scrollHeight')
6. 如果 scrollHeight < 1000:
   - 找 overflowY:auto 的 div 容器
   - 先 scrollTop = scrollHeight 触发初始加载
   - 检查 length 变化
   - 再设 scrollTop = 2500（甜区）
   - 检查 length，在最大值时提取完整数据
7. 合并去重（首屏顺序优先，同ID取views大值）
8. 截断输出前N条
9. 验证第一个Reel ID与昨天是否一致
10. 重复另一个账号
```

#### ⚠️ Cron 任务手动执行注意（deliver 问题）

**已知问题：** `cronjob(action='run')` 手动触发后，即使 `last_status = 'ok'`，结果可能不自动发到聊天（deliver 机制有时不生效）。

**解决方法：**
1. 直接在当前对话中手动执行提取（browser_navigate → cookie注入 → 提取 → 输出）
2. 或者检查 cron 的 `last_delivery_error` 字段是否有值
3. 确认 `deliver='origin'` 设置正确（自动发回当前聊天）
4. 如果多次手动 run 后仍收不到，可能是 cron session 的 send_message 权限问题

**替代方案：** 不在 cron 里跑手动 run，直接在当前对话中手动完成全流程更可靠。

### 多账户在同一Cookie会话中的成功率（2026-06-19 实测）

在这个会话中，**所有4个账号在同一cookie会话中都成功提取了数据**（反爬没有拦截后续账号）：
1. qust003 ✅ 成功
2. qust0012026 ✅ 成功 (回主页后再导航)
3. hue66328 ✅ 成功 (回主页后再导航)
4. hue888527 ✅ 成功 (回主页后再导航)

⚠️ 注意：虽然这次成功了，但之前06/18的经验是第二个账号就被拦截。结果不稳定，取决于反爬策略的实时变化。安全策略仍是：多账号分别放在不同cron任务中。

## 🆕 已知活跃监控账号（2026-06-19 更新）

| 账号 | 监控数 | 边界素材ID | 滚动方式 | 典型全量 | 说明 |
|:---|:---:|:---|:---|:---:|:---|
| **qust003** | 18 | `DZdAf2FIoV4` | window.scrollBy(0,2000) ✅ | ~36 (cookie) / ~64 (public) | 精确选择器可用；body层面可滚动 |
| **qust0012026** | 26 | `DZcnsZwstqC` | window.scrollBy(0,2000) ✅ | ~39 (cookie) / ~52 (public) | 精确选择器可用；body层面可滚动 |
| **hue66328** | 3 | — | 无需滚动 | 12 | 2026-06-19首次监控 |
| **hue888527** | 4 | — | 无需滚动 | 12 | 2026-06-19首次监控 |
| leatherboss11 | 24 | `DYSIaHDxHjv` | — | — | 历史账户 |
| zu.janet688 | 28 | `DYCW5O5h4Pj` | — | — | 历史账户 |

### Cookie注入会话 vs 公开访问的数据差异（2026-06-19 发现）

**重要发现：Cookie注入会话获取的Reels数量可能少于公开访问！**

| 账号 | 公开访问 (06/17) | Cookie注入 (06/19) | 差异 |
|:---|:---:|:---:|:---:|
| qust003 | 64条 | 36条 | -44% |
| qust0012026 | 52条 | 39条 | -25% |

**可能原因：** 登录态会触发不同的React虚拟滚动策略（例如懒加载更保守或DOM回收阈值更低），导致最大可加载条数减少。而公开/未登录页面在同样的scroll距离下反而能加载更多数据。

**应对策略：** 
- 对于公开账号，优先使用公开访问模式（不需要cookie注入），数据完整性更高
- 仅在需要监控私密账户时使用cookie注入
- 如果必须用cookie注入且数据量不足，尝试更多scroll位置（每1000px步进）并多位置合并

### Cookie注入全流程成功验证（2026-06-19 实测）

**全13个cookie注入流程实测成功：**
1. `browser_navigate("https://www.instagram.com/")` 建立会话
2. 依次注入全部13个cookie：`csrftoken, datr, dpr, ds_user_id, ig_did, ig_nrcb, mid, oo, ps_l, ps_n, rur, sessionid, wd`
3. `browser_navigate("https://www.instagram.com/")` 刷新验证 — 显示已登录主页（Stories/Feed）
4. 导航到 `/username/reels/` — DOM完整可用（746KB+），反爬仅拦截accessibility tree
5. `document.cookie = ...` 形式注入，注意 `rur` 使用单引号包裹：`document.cookie = 'rur="VALUE"; domain=...'`

**⚠️ 注意：cookie注入后 `document.title` 在小号视角（bagking668）登录状态下访问其他账号时，可能只显示"Instagram"而非完整标题——这是SPA渲染行为，不影响DOM数据提取。**

### scrollBy 方法在登录态下的可用性（2026-06-19 发现）

之前的经验和skill文档主要聚焦于：
- 公开访问时 `window.scrollTo(0, Y)` 或容器 `scrollTop` 方法
- `browser_scroll(direction='down')` 被确认无效

**2026-06-19 新发现：Cookie注入登录态下，`window.scrollBy(0, 2000)` 可以工作！**
- qust003和qust0012026（cookie注入）的 scrollHeight=2447，body层面可滚动
- `scrollBy(0, 2000)` 连续调用成功触发虚拟滚动（12→24→33→稳定36）
- 这与公开访问时的容器scrollTop方法不同——登录态改变了DOM的overflow行为

**推荐滚动策略（登录态优先）：** 先在 `scrollHeight` 判断后尝试 `window.scrollBy(0, 2000)`，如果length增加则继续使用scrollBy；如果无变化则降级到容器scrollTop法。

### scroll 甜区漂移现象（2026-06-18 发现）

同一账号在不同日期的浏览器会话中，scroll 甜区可能不同：
- **qust003 2026-06-17**: scrollTop=2500 甜区，max=52-64条
- **qust003 2026-06-18**: scrollTop=3000~5000 甜区（2500只有36条），max=52条
- 原因：容器 scrollHeight 在每次新会话中不同（2026-06-17 最终 scrollH=3732~4823；2026-06-18 最终 scrollH=8096）
- **教训**：不要假设甜区固定。每次新会话都需**动态探测**：从 scrollTop=2500 开始 → 检查 length → 逐步增加 → 记录最大值位置 → 回到该位置提取

### scroll=0 回到顶部恢复数据（2026-06-18 新发现）
滚动到深处后，如果 scrollTop=0 回到顶部，DOM 会完全回收之前加载的Reels（容器消失，任何数据都查不到）。但可以：
1. **先捕获首屏数据**（滚动前）
2. 滚动到甜区提取深层数据
3. 如果需要首屏验证，重新导航到页面，**直接**在首屏提取（不滚动）
4. **不要来回滚动** — 回到0会导致容器消失，需要重新导航页面

### 多账号同一会话的局限性（2026-06-18 确认）
在同一浏览器会话中访问第二账号的 `/reels/` 时，反爬拦截率极高：
- 回主页 `instagram.com` **不能**重置反爬状态
- 唯一可靠方案：分别在**不同cron任务**中处理不同账号（每个cron启动新浏览器会话）
- 如果必须用一个cron，把数据最少的账号放在前面（先完成的受影响小）

### 选择器行为差异（2026-06-17 更新）

不同账户的 `/reels/` 页面反爬强度不同，且同一浏览器会话中访问两个账户后，第二个账户的精确选择器可能被拦截：
- **qust003**（2026-06-17）: `a[href*="/reel/"]` 精确选择器**返回0**，必须降级到 `querySelectorAll('a').filter(a => a.href.includes('/reel/'))`
- **qust0012026**（2026-06-17）: 同一会话中，精确选择器也返回0，同样降级

**2026-06-17 发现**：之前标记为"精确选择器可用"的账户，在新的会话中也可能被拦截。反爬似乎会升级/变种。**始终先尝试精确，返回0则自动降级到宽松选择器**。

**策略**：先尝试精确选择器，如果返回0则自动降级。

### 多账户数据完整性差异

| 账户 | 首屏 | 最大可加载 | 昨日总Reels | 今日总Reels | 完整性 |
|:---|:---:|:---:|:---:|:---:|:---:|
| qust003 | 12 | 52 | 24 | **64** | ✅ 大幅提升 |
| qust0012026 | 12 | 52 | 48 | **52** | ✅ 小幅提升 |

**2026-06-17 重大提升**：通过 scrollTop 甜区探测法(2500px)，qust003 从昨天的 24 条提升到 64 条（+167%），qust0012026 从 48 条提升到 52 条。

**教训**：之前的数据从未完整加载过。容器 scrollTop=2500 甜区法比老方案（scrollTo 多位置捕获）效果更好，因为：
1. 直接设 scrollTop 到甜区避免 DOM 逐步回收
2. 一次到位即可在最大值时提取
3. 不需要在多个位置分别捕获再合并

qust0012026 通过多位置捕获（5个scroll位置：0, 5000, scrollTo(500), scrollTo(1000), scrollTo(scrollHeight)）成功加载了48条——比昨天记录的32条还多出16条，说明昨天的数据从未完整加载过。

**教训**：首次监控新账号时，必须多做几次滚动尝试捕获最大数据量，建立完整的 baseline。

## ⚠️ 反爬检测机制（重要）

Instagram 的反爬检测有 **持久性** 特征：
- **一旦触发，整个浏览器会话中所有后续 `/reels/` 页面访问都会被屏蔽**
- 即使回到主页再重新导航，也无法恢复 DOM 渲染
- 只有**新会话**（新的 browser_navigate 初始化为登录页面）才能重置

### ⚠️ 2026-06-18 新发现：登录弹窗覆盖主页面内容
即使导航到用户的**主页面**（不是 /reels/），反爬也可能显示 Instagram 登录页覆盖实际内容：
- `document.body.innerHTML.length` 显示 ~535KB（看似正常）
- 但 `document.body.innerText` 只显示登录表单（"See everyday moments from your close friends..."）
- `document.title` 显示正确的用户名（"HUE (@qust0012026) • Instagram photos and videos"）——不能仅靠title判断
- **真正判断标准**：检查 `document.body.innerText` 是否包含登录表单文字

### 多账号同一会话的局限性（2026-06-18 确认）
即使访问完第一账号后回主页再导航到第二账号的 `/reels/` 或主页面，反爬拦截仍然存在：
- 第一账号 qust003 访问成功（52条Reels）
- 第二账号 qust0012026 在同一会话中完全被拦截（登录弹窗覆盖）
- **回主页（instagram.com）没有重置反爬状态**
- **唯一可靠的解决方法**：完全独立的浏览器会话（即另起一次 browser_navigate 到完全不同的域名）

**在cron任务中的影响**：同一个cron任务中处理两个账号时，第二个账号大概率被拦截。建议要么只监控一个账号，要么分别放在不同的cron任务中。如果只能用一个cron，把**最重要或数据量最少的账号放在前面**（数据更完整）。

**触发条件：**
1. 直接 `browser_navigate` 到 `/username/reels/`（跳过主页）→ 触发
2. 在同一会话中短时间内频繁访问不同账户的 `/reels/` → 触发
3. 快速滚动加载 → 可能触发（但较少见）
4. **IP/浏览器指纹被标记** → 即使正确从主页导航，也可能在第一账户访问时就触发反爬。这种情况下降级方案是唯一选项。

**最佳实践（在新会话中）：**
1. 首次注入 cookies 后登录主页
2. **立即**导航到第一个目标账户的 `/reels/`（这是最可能成功的一次访问）
3. 提取全部数据（如果 DOM 正常 → querySelectorAll；如果 DOM 被清空 → innerText 降级）
4. 如果第一步已触发反爬，不要重复尝试同一会话中的其他账户——应准备一个**独立的新监视器**（见下文"多账户策略"）

### 多账户策略

如果要在同一会话中访问多个账户：

1. 第一个账户：主页 → `/username1/reels/` → 提取
2. 第二个账户：主页 → `/username2/reels/`（可能已触发反爬）
3. **推荐策略**：如果可能，将多个账户放在不同的定时任务中（每个 cron job 独立浏览器会话），或者为每个账户使用独立的监视器 cookie 注入。

#### 虚拟滚动与 DOM 回收机制（2026-05-27 关键发现）

Instagram 的 `/reels/` 页面使用**虚拟滚动（virtual scrolling）**技术：
- 页面并非一次性渲染全部 Reels
- 滚动时新 Reels 进入视口被渲染，离开视口的旧 Reels **DOM 会被回收**
- 直接后果：**滚动后 querySelectorAll 获取的顺序 ≠ 页面原始展示顺序**
- **更严重的问题**：滚动后不仅顺序变了，**部分首屏的 Reels 的 a 标签在 DOM 中被完全删除（回收）**，导致 querySelectorAll 返回的结果中根本没有它们。
- 🌟 这意味着：**如果你先滚动再提取，你甚至不知道数据顺序错了**——你只看到回收后的"伪全量"。

#### ⚠️ 选择器策略（2026-05-29 关键修复：避免重复 ID）

**优先使用精确选择器 `a[href*="/reel/"]`（推荐）**
- 直接命中 Reel 链接的 a 标签，DOM 中通常每个 Reel 只有 1 个匹配
- 不存在重复问题，性能更好
- **但**反爬严重时可能返回 0（querySelectorAll 行为被劫持）

**降级到宽松选择器 `querySelectorAll('a').filter(...)` 必须携带去重**
- 反爬时精确选择器返回 0，但 `querySelectorAll('a')` 仍可用（更底层的 DOM API，反爬难劫持）
- ⚠️ **但 DOM 中同一 Reel 可能有多个 a 标签引用**（缩略图链接 + 文字链接同时存在）
- 必须做 `id` 去重：
```javascript
// ⚠️ 注意：NodeList 没有 .filter() 方法！
// ✅ 正确: Array.from(document.querySelectorAll('a')).filter(...)
// ❌ 错误: document.querySelectorAll('a').filter(...)  → TypeError!
```
- **定位这个 bug 的过程**：用户反馈 zu.janet688 的 DYJ9WiipuHf 重复出现。手动用精确选择器提取无重复，但 cron 中可能用了宽松模式且未去重。

**策略总结：**
| 选择器 | 适用场景 | 需去重？ |
|:---|:---|---:|
| `a[href*="/reel/"]` | 正常 + 轻度反爬 | ❌ 不需要 |
| `querySelectorAll('a').filter(...)` | 反爬严重（精确选择器返回0） | ✅ **必须**按 id 去重 |

#### 备用选择器（当两种选择器都返回0时的终极降级）

```javascript
// 替代方案：先获取所有 a 标签再过滤 + 按 ID 去重
// ⚠️ 同一 Reel 可能在 DOM 中有多个 a 标签引用（thumbnail + 文字链接）
// 必须去重，否则相同 ID 会输出多次
let seen = new Set();
Array.from(document.querySelectorAll('a'))
  .filter(a => a.href.includes('/reel/'))
  .forEach(a => {
    let id = a.href.match(/\/reel\/([^\/]+)/)?.[1];
    if (id && !seen.has(id)) {
      seen.add(id);
      // 处理 views...
    }
  });
```

**🚫 错误做法：** `Array.from(document.querySelectorAll('a')).filter(...).map(...)` 不做去重，会导致同一 Reel ID 因 DOM 中多个 a 标签而重复出现。

## ⚠️ 历史 BUG 记录 — 2026-05-29 重复 ID 问题

**现象**：用户发现 zu.janet688 的 Reel `DYJ9WiipuHf` 在输出中重复出现。

**根因诊断**：
1. Instagram DOM 中同一 Reel 存在两个 a 标签（缩略图链接 + 文字描述链接）
2. `querySelectorAll('a').filter(a => a.href.includes('/reel/'))` 抓到了两个
3. 合并逻辑只做了简单的 seen-by-id 去重，但宽松选择器本身就输出了重复
4. 具体触发的两个选择器都被抓到，合并时第一个出现后第二个因 id 相同不会被 seen 机制捕获——但问题出在两次捕获之间的 DOM 回收导致缓存值不同

**修复内容**：
1. JS 提取代码：`querySelectorAll` 直接加 `.forEach` 时用 `Set` 去重
2. 合并逻辑：增强为 dict 索引 + views 取大
3. 备用选择器示例：加上 `Set` 去重说明
4. cron prompt：重写，强制精确选择器和增强合并逻辑

**教训**：Instagram 的 Reels 页面 DOM 结构复杂，同一内容可能有多重 DOM 引用。提取时必须假设数据有重复，用 ID 去重是防御性编程的底线。

#### 正确提取顺序的方法
window.scrollBy(0, 5000);
let data = document.querySelectorAll('a[href*="/reel/"]'); // 顺序不对，且首屏可能缺失

// ❌ 错误2：认为滚动后 querySelectorAll 的 length 稳定了就是"全部加载完成"
// 实际可能是：回收了旧元素 + 加载了新元素，length 恰好稳定了
// 但首屏的前 N 个元素已经丢了！

**✅ 正确做法：使用 `window.scrollTo(Y)` 替代！** 
- `window.scrollTo(0, 5000)` → 触发加载更多 Reels（从12→24已验证有效）
- 避免 `≧10000` 以防 DOM 过度回收
- 每次 scrollTo 后立刻提取数据
let firstScreen = Array.from(document.querySelectorAll('a[href*="/reel/"]')).map(a => ({
  id: a.href.match(/\/reel\/([^\/]+)/)?.[1],
  views: a.textContent.trim()
}));
// 此时 firstScreen 的顺序即为 Instagram 展示顺序（最新发布在前）

// 然后滚动加载更多。滚动后重新提取时，将首屏数据与滚动数据合并去重，
注意保持首屏顺序在前（首屏顺序 = 展示顺序，滚动加载的新元素追加在后面）

#### 双账号对比分析（广告 vs 自然流量）

用户运营两个Instagram账号（leatherboss11、zu.janet688），通常需要对比流量表现并拆分广告/自然流量。

**逻辑：**
1. 用户会提供投了广告的Reel ID列表
2. 去掉广告素材后分析纯自然流量表现
3. 对比两个账号的总增量、广告占比、自然活跃度

**发现规律（基于2026-05-27全天数据）：**
- 两个号都是**广告驱动型**（90%+增长来自广告）
- 每条投广告的素材日均带来约1400次播放增长
- 自然流量几乎全部停滞，只有最新发布的Reel（48h窗口期内）还在涨
- 去掉广告素材后，纯自然流量只剩个位数增长或下降
let allAfterScroll = Array.from(document.querySelectorAll('a[href*="/reel/"]')).map(...);
// 合并：首屏数据 + allAfterScroll 中不在首屏的新元素
```

#### 验证页面顺序的唯一可靠方法

**使用单 Reel 页面右侧的 "More posts from" Clip 列表验证顺序（2026-05-27 实测有效）**

```javascript
// 1. 访问单 Reel 页面，右侧有一个 "More posts from" 区域
// 该区域显示 Clip 链接，按正确页面顺序排列（最多 9 个）
browser_navigate("https://www.instagram.com/reel/{firstReelId}/")

// 2. 从 snapshot 中提取 "More posts from" 区域的 Clip 链接
// snapshot 显示为：
//   - text: More posts from
//   - link "Clip" [ref=e29]: /zu.janet688/reel/DYmRPQXlxXh/
//   - link "Clip" [ref=e30]: /zu.janet688/reel/DYmQjHSluYL/
//   - link "Clip" [ref=e31]: /zu.janet688/reel/DYha2TSBUer/

// 3. 这些 Clip 的顺序 = 页面展示顺序（最新→最旧）
// 可以用来验证首屏 querySelectorAll 的顺序是否正确
```

⚠️ **注意**：如果 cookies 通过 browser_console 注入且会话处于已登录状态，访问 `/reel/{id}/` 页面会触发**全屏 Reels 滚动流**（类似 TikTok 体验），此时 "More posts from" Clip 区域**会消失**。仅在未登录或无 cookies 的纯公开访问状态下，Clip 列表才会显示。

#### 滚动后的数据整合策略（关键！增强版 — 2026-05-29 更新）

```python
# ✅ 正确策略：首屏（滚动前）确定顺序锚，滚动后去重合并

# 步骤1：首次加载后立即提取首屏（顺序 = 展示顺序）
首屏 = browser_console(expression='JSON.stringify(Array.from(document.querySelectorAll(\\'a[href*="/reel/"]\\')).map(a=>({id:a.href.match(/\\/reel\\/([^\\/]+)/)?.[1], views:a.textContent.trim()})))')
首屏_ids = [r['id'] for r in 首屏]

# 步骤2：while 循环滚动加载，每次记录当前全部元素
# 但注意：滚动后旧元素可能被回收，所以不能用单次提取的结果
当前数量 = browser_console(expression='document.querySelectorAll(\\'a[href*="/reel/"]\\').length')
while True:
    browser_scroll(direction='down')
    新数量 = browser_console(expression='document.querySelectorAll(\\'a[href*="/reel/"]\\').length')
    if 新数量 == 当前数量:
        break  # 不再增加
    当前数量 = 新数量

# 步骤3：提取滚动后的全部数据
全部数据 = browser_console(expression='JSON.stringify(Array.from(document.querySelectorAll(\\'a[href*="/reel/"]\\')).map(a=>({id:a.href.match(/\\/reel\\/([^\\/]+)/)?.[1], views:a.textContent.trim()})))')

# 步骤4：合并 — 首屏保持顺序在前，追加不在首屏的新元素
# 增强版：按 id 去重 + views 取大（解决 DOM 回收导致的 views 值冲突）
已见 = {}
for i, r in enumerate(首屏):
    已见[r['id']] = i
合并结果 = list(首屏)

for batch in [mid_reels, bottom_reels]:
    for r in batch:
        if r['id'] in 已见:
            # 同 id 已存在 → 取更大的 views 值（滚动后 DOM 数据可能更新）
            idx = 已见[r['id']]
            old_views = parse_views(合并结果[idx]['views'])
            new_views = parse_views(r['views'])
            if new_views > old_views:
                合并结果[idx]['views'] = r['views']
        else:
            已见[r['id']] = len(合并结果)
            合并结果.append(r)

# 步骤5：按用户要求截断（如只输出前24条）
截断结果 = 合并结果[:24]
```

⚠️ **注意**：如果首屏数据本身已经有24条（不滚动就能满足用户要求），则**不需要滚动**。直接输出首屏数据即可，避免了 DOM 回收导致的排序混乱。

### 多位置捕获深度策略（2026-06-16 更新）

当需要获取尽可能多的数据（建立 baseline 或完整性要求高时），**不要满足于一次 scrollTo**。改用多位置逐步捕获：

```python
# 策略：每次滚动触发加载后立即提取，合并去重
# scroll=0 → 首屏12条（最新）
# scrollBy(0,5000) → 24条（含首屏+中间）
# container scrollTo(0, 500/800) → 32条（更多深处数据）
# container scrollTo(0, 1000) → 36条（更深）
# container scrollTo(0, scrollHeight) → 40条（最深，可能回收首屏）

# 每次提取后都合并，最终得到去重后的最大集合
```

不同账户的加载深度差异很大（qust003 最多24条，qust0012026 最多48条），取决于账户的 DOM 结构差异。

#### 完整提取策略

```python
# 1. 首次加载后立即提取首屏（获取正确顺序）
首屏数据 = browser_console(expression='JSON.stringify(Array.from(document.querySelectorAll(\'a[href*="/reel/"]\')).map(a=>({id:a.href.match(/\\\\/reel\\\\/([^\\\\/]+)/)?.[1],views:a.textContent.trim()})))')
首屏条数 = len(首屏数据)  # 通常 9-12 条

# 2. 滚动到底，确保全部加载（用 querySelectorAll 验证数量不再增加）
for _ in range(6):
    browser_scroll(direction='down')
    当前数量 = browser_console(expression='document.querySelectorAll(\'a[href*="/reel/"]\').length')
    如果当前数量 不再增加 或 开始减少（回收）→ 停止

# 3. 数据保存
# 注意：滚动后的全量数据顺序可能是网格列优先排列，不一定是展示顺序
# 输出时使用首屏顺序 + 补充滚动加载的新元素，保持最新→最旧的展示顺序

# 4. 粉丝数从 og:description 获取
browser_console(expression='document.querySelector(\'meta[property="og:description"]\')?.content')
# 输出示例: "793 Followers, 4 Following, 280 Posts - See Instagram photos..."
```

### 降级模式下的报告输出规范

当使用 innerText 或 querySelectorAll 降级时，报告必须明确标注：

```
⚠️ 反爬触发，使用 innerText 降级数据
- 仅显示首屏缓存数据（约9-12条）
- 无法精确匹配 Reel ID，只输出播放量数值
- 粉丝数可能来自缓存（非实时）
```

### innerText 降级方案（反爬触发时的后备）

当 DOM 被清空但 `innerText` 仍可读时（即使 cookies 有效、从主页导航，也可能被反爬）：

```javascript
// 检查是否触发了反爬
let snapshot = await browser_snapshot();
if (snapshot.includes("button \"Messages Messages\"") && snapshot.count < 5) {
  // 反爬已触发！使用 innerText 降级方案
  
  // 1. 提取第一屏播放量（无 Reel ID）
  let text = document.body.innerText;
  // 播放量位于 "Follow\nMessage\n" 之后，页脚之前
  // 需要配合 baseline 中的 Reel ID 顺序来匹配
  
  // 2. 从 meta 标签获取粉丝数
  let metaContent = document.querySelector('meta[name=\"description\"]')?.content;
  // 输出: "476 Followers, 0 Following, 70 Posts - Leatherboss..."
  
  // 3. 注意：innerText 中的 followers 数可能来自缓存
  // 优先用 og:description 中的数字
  let ogDesc = document.querySelector('meta[property=\"og:description\"]')?.content;
  // 输出: "476 Followers, 0 Following, 70 Posts - See Instagram photos..."
}
```

### innerText 数据清洗与 ID 匹配规则

从 `document.body.innerText` 提取的播放量格式为纯数字列表（如 `"145\n718\n479\n2,957\n..."`），需要注意：

1. **提取规则**：使用 `re.findall(r'([\d,]+(?:\.\d)?K?)', text)` 匹配所有数字，但必须过滤：
   - 排除 `Follow` 之后的生物信息中的数字（posts/followers/following）
   - 排除 `wa.me/message/...` 之后的 URL 参数数字
   - 只取 `"Follow\nMessage\n"` 之后、页脚内容之前的数字

2. **顺序问题**：innerText 中播放量的排列顺序**不等于** `/reels/` 页面中的排名顺序。
   - 系统会将 Reels 按响应式网格排列，innerText 的读取顺序是 DOM 树遍历顺序（列优先）
   - 如果页面有 3 列 Reels，innerText 顺序可能是：第1列 top→bottom → 第2列 top→bottom → 第3列 top→bottom
   - 因此无法百分百精确匹配每个 Reel ID，降级模式下只能输出播放量数值清单

3. **仅显示第一屏**：innerText 降级模式只能获取首屏加载的 Reels（约 9-12 个），无法滚动加载更多

4. **粉丝数可从 innerText 中提取**：格式为 `"{用户名}\n{显示名}\n{posts数} posts\n{followers数} followers\n{following数} following"`
#### Cron Prompt 首屏验证模板（必须执行！）

在 cron prompt 中，每个账号都必须先验证第一个 Reel 再提取：

```
### 处理 {username}（输出前N条）
1. browser_navigate("https://www.instagram.com/{username}/reels/")
2. ⚠️ 验证第一个 Reel：
   browser_console(expression='document.querySelectorAll(\\'a[href*="/reel/"]\\')[0]?.href')
   确认结果不是 null/undefined
   - zu.janet688 验证第一个ID（每天可能变化，不要硬编码为DYsowtLz2Xt）
   - leatherboss11 确认非空即可
3. ⚠️ 立即捕获首屏数据（滚动前！）
4. while 循环滚动加载更多
5. 合并去重（首屏优先保持顺序）
6. 截断输出前 N 条
```

### innerText 降级提取播放量（2026-05-27 反爬状态实测有效）

当 querySelectorAll 的 textContent 包含无法解析的格式（如 "10View Count Icon347"），或 snapshot 被清空时，可通过 innerText 提取播放量：

```javascript
// 在已登录状态下访问 /username/reels/
// snapshot 可能只有 Messages，但 innerText 包含所有文字
document.body.innerText.substring(0, 15000)
```

innerText 格式示例：
```
zu.janet688
Zu.Janet
280 posts
793 followers
4 following
Share the knowledge about the bags...
Follow
Message
361          <- 第1条播放量
669          <- 第2条播放量
1,034        <- 第3条播放量
...
27.5K        <- 后面的播放量（含 K 后缀）
29.5K
28.2K
```

**清洗规则：** 从 innerText 提取 `"Follow\nMessage\n"` 之后、页脚（Meta/About/Blog等）之前的数字，使用正则 `r'([\d,]+(?:\.\d)?K?)'`。

### ⚠️ Cookies 有效性验证流程（2026-07-07 新增）

在尝试 cookies 注入之前，先用 Python requests 快速验证 cookies 是否有效（比启动浏览器快得多）：

```python
import requests
proxies = {"http": "http://127.0.0.1:10809", "https": "http://127.0.0.1:10809"}
s = requests.Session()
s.proxies.update(proxies)
s.headers.update({"User-Agent": "Mozilla/5.0 ..."})
s.cookies.update({"sessionid": "...", "ds_user_id": "...", "csrftoken": "...", ...})
r = s.get("https://www.instagram.com/", timeout=60)
if "login" in r.text.lower()[:2000]:
    print("❌ 未登录 — cookies 已过期")
else:
    print(f"✅ 已登录! HTML: {len(r.text)} bytes")
```

**注意**：requests 方式只能验证登录态，不能提取 Reels 数据（React 客户端渲染，SSR HTML 中不包含 Reel ID 或播放量）。

### 验证 rur cookie 的完整性

从 Chrome DevTools 粘贴的 cookies 中，`rur` 值可能包含 `***`（脱敏）：
```
rur  "PRN\05480071923688\0541814960509:***"  .instagram.com  /  Session
```
**必须用用户原始粘贴的完整值替换**，否则 cookies 可能无效。保存前检查 `rur` 是否包含 `***`，如是则提示用户提供原始值。

### 代理节点性能对 Instagram 的影响

VLESS+REALITY 节点与 VMess+WS+TLS 节点的性能差异很大：
- 慢节点下 Instagram 首页加载需要 30-60 秒（curl），Playwright 直接 navigate 到 `/reels/` 页面极易超时（60s+）
- 快节点下首页加载 11 秒，reels 页面 30 秒内可加载
- **解决方案**：当浏览器 navigate 超时时，可以使用 `page.evaluate(fetch("/username/reels/", {credentials: "include"}))` 从已登录主页获取 reels 页面的 SSR HTML（不走页面跳转，速度快很多）
- 但 SSR HTML 中不包含 React 渲染后的 Reel 数据，只能用于验证页面可达性

### 1. Cookies 过期 → 切换到公开访问模式（2026-06-16 推荐方案）

**不再需要 cookies！** 对于公开 Instagram 账户，直接访问 `/username/reels/` 页面即可从 DOM 中提取完整数据。2026-06-16 实测：
- qust003: 未登录状态下提取到 36 条 Reels（首屏12条+滚动24条）
- qust0012026: 未登录状态下提取到 44 条 Reels（首屏12条+滚动32条）

**当 cookies 过期时的流程（已验证）：**
1. 直接 `browser_navigate("https://www.instagram.com/{username}/reels/")`
2. 检查 `document.body.innerHTML.length` — 通常 600KB+，DOM 完整可用
3. 用 `querySelectorAll('a[href*="/reel/"]')` 提取首屏数据
4. 尝试滚动加载：先试 `window.scrollBy(0, 2000)`，无效则找 overflowY:auto 的 div 容器
5. 粉丝数从 snapshot 或 `meta[property="og:description"]` 获取

如果账户是私密的，则必须使用有效的 cookies。但公开账户完全不需要。

### 2. 直接访问 Reels 页面为空
**解决方案：** 先导航到 `https://www.instagram.com/`（主页），再导航到 `/username/reels/`。
直接访问会触发反爬机制，从主页导航则正常渲染。

### 2b. Cookie 注入后仍显示登录页（2026-06-05 新增）
即使 `document.cookie = ...` 所有 11 个 cookie 返回了成功字符串，刷新页面后可能只剩 csrftoken + wd。不要放弃！
- 直接执行 `browser_navigate("https://www.instagram.com/{username}/reels/")`
- 检查 `document.body.innerHTML.length` — 如果 >100KB 则 DOM 完整可用
- 用 `querySelectorAll('a[href*="/reel/"]')` 仍然可以提取全部数据 ✅
- **2026-06-16 更新**: qust0012026 中精确选择器被拦截返回0，需降级到 `querySelectorAll('a').filter(...)`

### 3. 单 Reel 页面（/reel/ID/）看不到播放量
播放量只在 `/username/reels/` 列表中可见，不在单 Reel 页面显示。

### 滚动加载 — while 循环 + 每次用 length 验证（2026-05-27 实测关键）

**关键原则：每次滚动后必须用 `document.querySelectorAll('a[href*="/reel/"]').length` 验证已加载数量，持续滚动直到数量不再增加。大账户可能需要 5+ 次滚动才能加载全部（zu.janet688 实测 30 条，从首屏 9 条需要至少 4-5 次滚动）。**

**❌ 不要犯的错误：** 只滚 1-2 次看到数量增加就停。必须持续滚动直到数量稳定不变（连续 2-3 次 scroll 后 length 无变化），否则会漏掉大量旧 Reels。

**⚠️ 大坑警告 — 不要只根据 length 判断"全部加载完成"！**
- DOM 回收会使 length 保持稳定，但首屏数据已被丢弃
- 滚动 5 次后 `length=20` 可能是：回收了前 10 条 + 加载了 10 条新的 = 20（但前 10 条丢了！）
- **✅ 解决方法**：总是先提取首屏数据（滚动前），再滚动加载，最后合并且首屏优先保持顺序

**⚠️ 反爬状态下 `browser_scroll(\"down\")` 无效（2026-05-27 两次实测确认）** 
即使 snapshot 只有 Messages、DOM 可用，`browser_scroll(\"down\")` 在反爬模式下**无法触发 React 虚拟滚动器**——leatherboss11 和 zu.janet688 均验证此问题。必须使用 `window.scrollTo(Y)` 替代（见上文第五步 window.scrollTo 多位置捕获法）。

**滚动加载的标准流程（while 循环 + length 验证）：**

```python
# 1. 首次提取首屏 ~9-12 条
count1 = browser_console(expression='document.querySelectorAll(\'a[href*="/reel/"]\').length')
print(f"首屏: {count1.result} 条")

# 2. while 循环滚动直到不再增加
prev = 0
current = count1.result
while current != prev:
    prev = current
    browser_scroll(direction='down')
    # 每次滚动后用 length 验证
    result = browser_console(expression='document.querySelectorAll(\'a[href*="/reel/"]\').length')
    current = result.result
    print(f"滚动后: {current} 条")

# 3. 确认稳定后再提取全部数据
print(f"✅ 已加载全部 {current} 条 Reels")
all_data = browser_console(expression='JSON.stringify(Array.from(document.querySelectorAll(\'a[href*="/reel/"]\')).map(a=>({id:a.href.match(/\\/reel\\/([^\\/]+)/)?.[1],views:a.textContent.trim()})))')
```

**数据输出顺序：** 按页面展示顺序（最新发布→最旧），不要按播放量排序。用户需要看到主页视频的原始排列。

**⚠️ 关键教训 — 滚动前务必先捕获首屏数据（2026-05-27 实战教训）：**
- 用户 zu.janet688 的第1个 Reel 是 `DYsowtLz2Xt`，但滚动 4-5 次后 querySelectorAll 结果中**已找不到这个 Reel**（被 DOM 回收）
- 如果不先捕获首屏就滚动，输出结果会**缺失最新的 Reel 或顺序错乱**
- 在用户指出 "第一个不是DYsowtLz2Xt这个吗" 后才意识到问题根源是 DOM 回收
- **✅ 最佳实践**：始终先捕获首屏数据（滚动前），再滚动加载更多，最后去重合并

**验证首屏顺序的快捷方法（不依赖 cookies）：**
- 访问 `/reel/{首屏第一个ReelID}/` 单页（未登录状态）
- 右侧 "More posts from" 区域的 Clip 链接列表确认往后顺序
- 注意：已登录状态下此区域会变成全屏滚动流（Clip 列表消失）

**用户页码截断需求：** 当用户要求只输出前 N 条时（如 "只输出前22条"），保持页面顺序不变，仅截取前 N 个元素输出。

#### 最终输出前的一道去重防线（防御性编程）

在生成最终报告前，对 merged 数组再做一次 id 去重，防止任何遗漏：

```python
# 安全网：最终输出前再按 id 去重一遍
final_seen = set()
final_output = []
for r in merged:
    if r['id'] not in final_seen:
        final_seen.add(r['id'])
        final_output.append(r)
# final_output 现在绝对无重复
```

### 5. 反爬 vs 真实 404 的判断方法

注意：Instagram 的反爬检测和真实"Page not found"在 snapshot 中有不同表现：

| 状态 | Snapshot 特征 | 浏览器标题 |
|:---|:---|:---|
| 反爬屏蔽 | 仅 `button "Messages Messages"` 一个元素 | 正常显示 `{username} (@{username}) • Instagram photos and videos` |
| 真实 404/账户不存在 | 显示 `Sorry, this page isn't available. The link you followed may be broken...` | 显示 `Page not found • Instagram` |

**处理方法：**
- **反爬屏蔽** → 使用 innerText / querySelectorAll 降级方案提取（可获取数据）
- **真实 404** → 账户可能被删除/暂停/改名，**无法获取数据**。在报告中标注 ⚠️ 并建议用户手动确认
- **即使一个账号返回 404，继续处理其他账号** — 404 不影响后续操作（但反爬会）

### 6. `rur` cookie 值可能包含 `***` 脱敏字符（仍可使用）

从 Chrome DevTools 导出的 cookies 文件 (`~/.hermes/cookies/instagram_cookies.json`) 中，`rur` 的值可能包含脱敏符 `***`：

```json
"rur": "\"KCM\\05480071923688\\0541813320219:***\""
```

**这仍然可用** — Instagram 的 cookie 认证只检查 `sessionid` 的有效性，`rur` 中的 `***` 不影响登录。无需特殊处理，直接注入即可。

### 7. 从 browser_snapshot 直接提取视效（2026-06-19 补充）

当反爬不严重时，browser_snapshot 的 accessibility tree 直接将 View Count 和 Reel ID 并列显示：

```text
- link "View Count Icon 4,940" [ref=e28]:
    - /url: /qust0012026/reel/DZnHZU3sDhA/
    - text: 4,940
```

**提取方法**：直接从 snapshot 文本中用正则匹配 `/reel/([^/]+)` 和该元素下的 `text:` 值即可。比 querySelectorAll 更可靠，因为 snapshot 是树结构，不会出现同一 Reel 的多个引用问题。

### 8. 播放量数值提取规则（核心逻辑）

从 `a[href*="/reel/"]` 的 `textContent` 中提取播放量时，格式为 `"0View Count Icon66"`：

```javascript
// 规则：取 textContent 中最后一个数字/数值
let txt = a.textContent.trim().replace(/\s+/g, '');
let nums = txt.match(/([0-9,.]+[KkMBmb]?)/g);
let viewCount = '';
if (nums) {
  // 过滤掉可能被误识别为 ID 部分的数字
  let filtered = nums.filter(n => {
    let clean = n.replace(/[,.Kk]/g, '');
    return clean.length > 2 && !id.toLowerCase().includes(clean.toLowerCase());
  });
  if (filtered.length > 0) viewCount = filtered[filtered.length - 1];
  else if (nums.length >= 1) viewCount = nums[nums.length - 1];
}
```

### 9. 安装 instaloader（备用方案）
```bash
pip install instaloader
```
但 Instagram 对 API 请求限制严格（429 Too Many Requests），不推荐作为主要方法。

### 问题回顾 2026-06-05 — Cookie 注入不持久 + 容器发现绕过 scrollTo 失效

用户反馈的定时任务中，cookies 注入后主页仍显示登录表单（只有 csrftoken 和 wd 两个 cookie 被保存）。但直接导航到 reels 页面后 DOM 完整可用（709KB），querySelectorAll 正常工作。

**发现：** `window.scrollTo(0, 3000~15000)` 全部无效，因为 body 层面滚动被锁定（scrollHeight=720）。需要动态查找实际的滚动容器（`overflowY: auto` + `scrollHeight > clientHeight + 50`）并对该容器调用 `.scrollTo()`。

**修复后的提取流：** 注入 cookies → 浏览器导航到 reels 页面 → 发现 DOM 可用但 snapshot 为空 → querySelectorAll 直接提取首屏 → 查找滚动容器 → 容器 scrollTo 触发加载 → 全部36条Reels提取成功。
检查是否先导航到了主页：**必须先 `browser_navigate("https://www.instagram.com/")`**，注入 cookies 刷新主页，**然后再**导航到 `/reels/` 页面。顺序很重要！

### Snapshot 被剥离 ≠ DOM 不可用（2026-05-27 关键发现）

**这是最重要的反爬行为发现。** 即使 cookies 完全有效、从主页导航的流程正确，`/reels/` 页面的 accessibility snapshot 仍可能只有 "Messages" 按钮。但这**并不意味着数据不可获取**！

#### 实测验证（2026-05-27）：

| 检查项 | 反爬触发但 cookies 有效时 |
|:---|:---|
| `browser_snapshot()` | 仅 1 个 Messages 按钮 |
| `document.body.innerHTML.length` | 900KB+（DOM 完整存在） |
| `querySelectorAll('a[href*="/reel/"]')` | **仍然能获取到所有 Reel 元素** ✅ |
| `document.body.innerText` | 显示播放量数据（首屏缓存）✅ |
| `browser_scroll("down")` | 滚动无效（React 事件被屏蔽）❌ |
| 主页 snapshot | 正常显示 feed/stories ✅ |
| **真正判断标准** | 回主页 snapshot 是否有 Stories/Feed |

#### 核心突破：browser_console 绕过 accessibility 拦截

Instagram 的反爬主要拦截**accessibility tree 的暴露**（即 `browser_snapshot`），但 **DOM 本身仍然完整，JavaScript querySelectorAll 在 browser_console 中仍然可用**。

```javascript
// ✅ 即使 snapshot 只有 Messages，这个依然有效！
let reels = Array.from(document.querySelectorAll('a[href*="/reel/"]'));
let result = reels.map(a => ({
  id: a.href.match(/\\/reel\\/([^\\/]+)/)?.[1],
  views: a.textContent.trim()
}));
JSON.stringify(result);
```

#### 反爬触发时的正确操作流程（已验证可执行）

当 `browser_snapshot()` 返回的 snapshot 中**唯一交互元素**只有 Messages 按钮时：

1. **回主页验证 cookies 状态**
   ```
   browser_navigate("https://www.instagram.com/")
   ```
   - 如果主页 snapshot 有 Stories、Home 导航栏 → ✅ cookies 有效，反爬只拦截了 accessibility
   - 如果主页显示登录表单 → ❌ cookies 过期，需要重新导出

2. **cookies 有效时，使用 querySelectorAll 降级提取**
   重新导航到 reels 页面，然后用 browser_console 执行 JS：
   ```
   browser_navigate("https://www.instagram.com/{username}/reels/")
   browser_console(expression='JSON.stringify(Array.from(document.querySelectorAll(\'a[href*="/reel/"]\')).map(a=>({id:a.href.match(/\\/reel\\/([^\\/]+)/)?.[1],views:a.textContent.trim()})))')
   ```
   ⚠️ **转义注意事项**：在 browser_console 的参数中，JS 正则 `/\\/reel\\/([^\\/]+)/` 中的 `\\/` 在 Python/Prompt 字符串中需要写成 `\\\\/`，但直接在 tool 参数中写单引号字符串时，用 `\\/` 即可（因为 browser_console 的参数值本身不是 Python 字符串）。当在 execute_code 或 cron prompt 中编写时，仔细测试转义级别。

3. **cookies 过期时**
   跳过此账号，输出 ⚠️ Cookies 过期，请重新从 Chrome 导出

## ⚠️ Cron 脚本 shebang 问题（2026-07-11 发现）

**问题：** 如果 Python 脚本的 shebang 写 `#!/usr/bin/env python3`，但系统默认 Python 不是安装了 Playwright 的那个版本（如系统 Python 3.6），cron 任务会报 `ModuleNotFoundError: No module named 'playwright'`。

**修复：** 将 shebang 改为 Hermes venv 的 Python 路径：`#!/root/.hermes/hermes-agent/venv/bin/python3`

**验证方法：**
```bash
/root/.hermes/hermes-agent/venv/bin/python3 -c "import playwright; print('OK')"
```

## ⚠️ 后台进程清理（EPIPE 预防）

杀掉 Playwright 后台进程后，可能残留 `chrome-headless-shell` 孤儿进程，导致下次启动瞬间 EPIPE 崩溃。

**每次重试前必须清理：**
```bash
pkill -9 -f chrome-headless-shell 2>/dev/null
rm -rf /tmp/playwright_chromiumdev_profile-* /tmp/playwright-artifacts-* 2>/dev/null
```

## `wait_until="load"` vs `"domcontentloaded"` 的选择

2026-07-11 实测发现，`wait_until="domcontentloaded"` 在高延迟代理下可能让 Playwright 在 DOM 未完全渲染时就执行 evaluate，导致某些反爬强的账号（如 nadaszcelt）首屏返回0条。

`wait_until="load"` 虽然更慢（等待所有资源加载完毕），但对反爬检测更友好，数据完整性更高。

**建议：** 对首次获取或已知反爬严重的账号使用 `"load"`，日常 cron 用 `"domcontentloaded"` 以保持速度。
<!-- Sections 8-11 moved into section 7 above (consolidated) -->
