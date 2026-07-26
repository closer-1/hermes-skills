---
name: instagram-cookie-injection-workflow
description: 用户提供Instagram cookies后，注入浏览器实现认证访问 — 用于竞品监控、粉丝趋势追踪、Reels内容提取等需要登录态的操作。包含cookies提取指导、浏览器注入、状态验证和定时监控设置。
tags: [instagram, cookies, authentication, competitor-monitoring, browser-injection, cron]
---

# Instagram Cookie 注入工作流

当用户提供 Instagram cookies（开发者工具导出）时，注入浏览器实现登录态访问。

## ⚠️ 2025-2026 封控收紧警告

**Meta 在2025-2026年明显收紧了反自动化检测：**

| 变化 | 详情 |
|------|------|
| 2026年2月 | 平台条款更新：明确禁止脚本批量操作，**关联封禁范围扩大** |
| 2025年12月 | 虚假行为政策细化：新增"外国干预"定义，加强虚假身份检测 |
| 2025年3月 | 未经官方API的脚本操作**明确违规** |
| 2025全年 | Meta删除**1.59亿条欺诈广告**、**1090万诈骗关联账户** |
| 2025Q3 | 推出**多模态AI检测系统**（文本+图像+上下文综合分析） |

**中文社区反馈（V2EX 2026年1月）：**
- 新注册即秒封成为普遍现象
- **核心原因**：低质量代理IP被Meta标记为高风险
- 干净云IP（GCP等）暂时可行但风险在增加

**对 Cookie 注入工作流的具体影响：**
- 🟥 Cookie 寿命缩短至**3-7天**（以前可维持2-4周）
- 🟥 异常会话检测更快（多次注入同一cookie会触发验证码）
- 🟥 关联封禁风险：**一个账号被封可能牵连同一IP下的其他账号**
- 🟨 建议对策：住宅代理 + 养号策略 + 降低操作频率（每天≤5次导航）

## 使用前必读：风险评估

在开始之前，评估这个操作是否值得承担风险：
1. **低风险操作**：手动浏览器登录后手动浏览竞品 → 正常用户行为，无风险
2. **中风险操作**：导出cookies → 注入Hermes浏览器 → 每周查看一次竞品 → 可能触发检测
3. **高风险操作**：高频cron自动抓取、批量爬取多个账号 → 非常可能触发封禁

如果风险可接受或别无选择，继续以下步骤。

## 使用场景

- 用户需要监控竞争对手的发帖频率、内容、Reels、粉丝趋势
- 用户不希望使用账号密码登录（封号风险高）
- 用户提供 cookies 而非账号密码

## 第一步：指导用户导出 Cookies

让用户在 Chrome 浏览器中执行以下操作：

### 方法 A（推荐 — 从 Application 面板导出）

1. 打开 Chrome，登录 instagram.com
2. 按 F12 打开开发者工具
3. 点击顶部 **Application** 标签
4. 左边栏找到 **Cookies** → 点击 `https://www.instagram.com`
5. 点击任意一条 cookie，按 **Ctrl+A** 全选，再按 **Ctrl+C** 复制
6. 粘贴给 Hermes

### 方法 B（Console 导出 — ⚠️ 2026-07-13: HttpOnly 限制）

```javascript
document.cookie
```

或者尝试完整对象导出：
```javascript
copy(JSON.stringify(document.cookie.split('; ').reduce((a,c)=>{let [n,...v]=c.split('='); a[n]=v.join('='); return a},{})))
```

**⚠️ 2026年7月起：Instagram 已将 `sessionid` 标记为 HttpOnly！**
`document.cookie` **只能读取到非 HttpOnly 的 cookies**（csrftoken, ds_user_id, dpr, wd），**拿不到 sessionid、rur 等关键 cookie**。

**如果用户用 Console 方法只返回了4个字段（ds_user_id, dpr, csrftoken, wd），说明 sessionid 是 HttpOnly，必须用 Application 面板导出。**

### 方法 C（2026-07-13 推荐 — Application 面板导出 HttpOnly cookies）

当 Console 方法拿不到 sessionid 时：

1. 打开 Instagram（已登录）→ F12
2. 点顶部 **Application**（应用）选项卡
3. 左边栏 **Cookies** → `https://www.instagram.com`
4. 在表格中：
   - 找到 **sessionid** 行 → 双击 **Value** 列 → Ctrl+C 复制值
   - 找到 **rur** 行 → 双击 **Value** 列 → Ctrl+C 复制值
   - 其他字段（csrftoken, ds_user_id, ig_did, mid, datr）可用 Console 方法获取
5. 手动拼接成 JSON 或分别发给 Hermes

> 🟡 **注意**：某些情况下用户确认已登录，但 Instagram 可能只加载了 csrftoken 级别的会话（半登录态），实际浏览器中还在等待"Continue"点击。需要确认用户能看到完整的首页 feed（帖子/Story），而不是"See everyday moments from your close friends"。

## 第二步：从用户粘贴的表格提取关键 Cookies

用户粘贴的格式通常是 Chrome 的表格格式：
```
name	value	domain	path	expires	size	httpOnly	secure	sameSite	sitePriority
sessionid	7594...%3A...	.instagram.com	/	2027-...	87	✓	✓		Medium
```

**必须注入的关键 cookies：**
- `sessionid` — 最重要的认证 cookie（有时是 httponly，需要特殊处理）
- `ds_user_id` — 用户 ID
- `csrftoken` — CSRF 防护
- `ig_did` — 设备 ID
- `mid` — 会话标识
- `datr` — 域名验证
- `rur` — 路由/区域 cookie

## 第三步：注入 cookies 到浏览器

使用 `browser_console` 通过 JavaScript 设置 cookies：

```javascript
// 先导航到 Instagram 域名建立 cookies 空间
// browser_navigate("https://www.instagram.com/")

// 注入 cookies — 每个关键 cookie 单独设置
document.cookie = "sessionid=VALUE; domain=.instagram.com; path=/; max-age=7776000; secure";
document.cookie = "ds_user_id=VALUE; domain=.instagram.com; path=/; max-age=7776000; secure";
document.cookie = "csrftoken=VALUE; domain=.instagram.com; path=/; max-age=7776000; secure; samesite=lax";
document.cookie = "ig_did=VALUE; domain=.instagram.com; path=/; max-age=7776000; secure";
document.cookie = "mid=VALUE; domain=.instagram.com; path=/; max-age=7776000; secure";
document.cookie = "datr=VALUE; domain=.instagram.com; path=/; max-age=7776000; secure; httponly";
// rur 可能包含特殊字符，需要转义
document.cookie = 'rur="VALUE_ESCAPED"; domain=.instagram.com; path=/; max-age=7776000; secure; httponly';
```

**注意事项：**
- `sessionid` 中可能包含 `%3A`（URL编码的 `:`）等特殊字符，保持原样
- `rur` cookie 的值可能包含双引号，需要用单引号包裹整条 cookie 字符串
- `httponly` 标记的 cookies 在 `document.cookie` 中无法读取，但可以通过 `browser_console` 设置
- `max-age=7776000` = 90天，匹配 cookie 的原始过期时间

## 第四步：验证登录状态

注入 cookies 后，**刷新页面**验证登录：

```javascript
browser_navigate("https://www.instagram.com/")
```

**验证方法：**
1. 浏览器 snapshot 显示 feed 内容（帖子、故事、导航栏） → 登录成功
2. 如果显示登录页面（用户名/密码输入框） → cookies 无效或过期
3. 如果显示空白页 → Instagram 反爬机制，需要等待或刷新

**验证登陆后的页面上有哪些元素：**
- 导航栏出现：Home, Reels, Messages, Search, Explore, Notifications
- 出现 Stories 栏（圆型头像）
- 出现 Feed 帖子（用户名、图片描述、点赞数）
- 右侧出现 Suggested for you 推荐账户
- 左下角显示当前登录用户（`de.ng2238` 等）

## 第五步：访问竞品账户获取数据

登录成功后，导航到竞品账户进行数据提取：

```python
from hermes_tools import browser_navigate, browser_console

username = "竞品用户名"

# 导航到竞品页面
browser_navigate(url=f"https://www.instagram.com/{username}/")

# 提取页面文本 — 包含 bio、粉丝数、帖子分类等
result = browser_console(expression='document.body.innerText.substring(0, 8000)')
```

与未登录相比，登录后能获取到：
- 完整的帖子列表（而不是只能看到公开 og:meta）
- 故事 (Stories) 列表
- 关注按钮状态
- 更多关联账户推荐
- 账号的 \"Following\" 列表（部分可见）

### ✅ Reels 播放量获取方法（2026年5月实测有效）

**现状确认：**
- Instagram 网页版 `https://www.instagram.com/用户名/reels/` 在**已登录状态**下，可以通过 `document.body.innerText` 提取到 Reels 播放量（格式如 "102"、"12.4K"、"36.5K"）
- Reel ID 可从 Reel 单页 URL（`/reel/DYSIaHDxHjv/`）或用户提供的列表中获取

**播放量提取流程（核心方案）：**

1. **注入 cookies 登录**（参照本技能前三步）
2. **访问 `/用户名/reels/` 页面**
3. **提取播放量**（DOM 被 Instagram SPA 清空，但 `innerText` 仍保留数据）：
   ```javascript
   // 注入 cookies
   browser_console(expression='document.cookie = "..."; ...')
   // 导航到竞品 reels 页面
   browser_navigate(url='https://www.instagram.com/用户名/reels/')
   // 提取文字数据
   browser_console(expression='document.body.innerText.substring(0, 15000)')
   ```
4. **滚动加载更多**：Instagram 分页加载，需要多次 `browser_scroll(direction='down')` 触发懒加载，每次滚动后重新提取 `innerText`
5. **获取 Reel ID**：
   - 方法 A：用户手动提供（运行 `document.querySelectorAll('a[href*="/reel/"]')` 从 Console 复制链接）
   - 方法 B：从 Reel 单页右侧 "More posts from" 区域的 Clip 链接中提取
   - 方法 C：通过 ID 的字母顺序大致判断新旧（`DYz` > `DYX` 表示更新）

**⚠️ Instagram DOM 反爬特征（重要！）：**
- Instagram SPA 会**清空 `document.body.innerHTML`**，只剩 `<html><head></head><body></body></html>`
- `document.querySelectorAll('a')` 返回空数组
- `document.getElementById('react-root')` 不存在
- `window.__INITIAL_STATE__` 为 undefined
- 但 **`document.body.innerText` 仍然包含所有可见文字数据**（播放量、粉丝数、描述等）
- 传统 API（`?__a=1`）、GraphQL 接口均返回 1357004 错误，已封禁

**播放量排列规则：**
- 播放量数字在 `innerText` 中的顺序 = 页面上从上到下的顺序（最新 Reel 在最上面）
- 用户看到的播放量卡片顺序与 `innerText` 中提取的数字顺序一致
- 去掉粉丝数、帖子数等非播放量数字后，剩下的纯数字（含 K 后缀）即为播放量列表

**变通方案：**
1. 用点赞数作为替代指标
2. 让用户手动提供手机 app 上的播放量
3. YouTube 交叉分析
- 注意：页码只显示最近的 N 个 Reel，滚动可加载更多

**Reel 播放页面的限制：**
- 单个 Reel 播放页（`/reel/{id}/`）即使在登录状态下，snapshot 和 innerText 也**不显示播放量**
- 播放量**只在 `/reels/` 列表页面**可见

## 第六步：设置定时监控（cron）

使用 `cronjob` 工具设置定时任务，自动抓取竞品数据：

```python
cronjob(
    action="create",
    name="instagram-competitor-monitor",
    schedule="0 9 * * 1",  # 每周一上午9点
    prompt=f"""
    1. 加载 instagram-cookie-injection-workflow skill
    2. 加载 instagram-competitor-profile-analysis skill
    3. 使用 cookies 注入浏览器登录 Instagram
    4. 访问竞品账户列表: [username1, username2, ...]
    5. 提取以下信息:
       - 粉丝数
       - 帖子数
       - 最新帖子的标题/描述
       - 最近发帖时间
       - Bio 是否有变化
    6. 对比上次数据，报告变化
    """,
    deliver="origin"  # 自动发送回当前对话
)
```

## 常见陷阱

1. **Cookies 会过期**：一般 **3-7天** 需要重新导出（2025年前可维持2-4周，Meta收紧了会话过期策略）。`sessionid` 的过期时间可以从 Application 面板查看
2. **httponly cookies**：`sessionid` 和 `datr` 通常是 httponly，意味着 `document.cookie` 读不到它们。但只要用 `browser_console` 设置时带了正确的 domain/path/secure 标记，浏览器仍然会接受
3. **反爬机制升级**：Instagram 现在有**多模态AI检测系统**，同时分析你的行为模式（鼠标移动、页面停留时间、导航节奏）。频繁的 navigate → console → navigate 序列会被标记。建议在操作之间加入随机等待（2-5秒）
4. **验证码升级**：2025年底开始，Instagram 在检测到异常后会弹出**滑块验证**甚至**视频帧验证**，browser环境下无法自动通过
5. **rur cookie 特殊字符**：值中可能包含 `\\054`（逗号的八进制）和双引号。注入时用字符串拼接处理
6. **多个浏览器会话**：每次 `browser_navigate` 都在同一个浏览器上下文。注入一次 cookies，后续所有导航都保持登录态，直到浏览器会话结束
4. **关联封禁风险**：2026年条款更新后，如果多个账号使用同一IP或设备指纹，**一个被封可能牵连所有账号**。建议为不同任务使用独立IP+独立cookies

5. **Cookies 跨导航丢失**：每次 `browser_navigate` 到新 URL 后，之前注入的 cookies 可能丢失（Instagram 的 SPA 行为）。每次导航到新的 Instagram 页面之前，需要**重新注入 cookies**。推荐流程：inject cookies → navigate → inject cookies again → navigate → ...

6. **Reels 页面 DOM 被隐藏**：登录后访问 `/reels/` 页面，`document.querySelector` 无法找到 Reel 链接元素（React shadow DOM），但 `document.body.innerText` 可以提取到文字数据（包括播放量数字）。Reel ID 无法通过 DOM 直接获取，需要用户手动提供链接或通过其他 API 途径。

## 已登录状态下提取 Reels 播放量的方法

**发现（2026年5月）：Instagram 网页版已登录状态下现在显示 Reels 播放量了。**

提取流程：

```
1. inject cookies → browser_navigate(instagram.com) (验证登录)
2. 再次 inject cookies (防止丢失)
3. browser_navigate(https://www.instagram.com/{username}/reels/)
4. 再次 inject cookies
5. browser_console(expression='document.body.innerText')
```

返回的文字中，播放量数字按 Reels 排列顺序出现。注意页面文字中**播放量数字和其他数字混在一起**（粉丝数、帖子数等），需要手动对应：
- 第一行通常是用户名
- 然后是 bio 信息（posts, followers, following）
- 接着是 Follow/Message 按钮文字
- 然后是一串数字 → 这些就是按顺序排列的 Reels 播放量（从最新到最旧）

**已知限制：**
- 🟡 只能拿到播放量数字，**拿不到对应的 Reel ID/链接**
- 🟡 需要用户手动提供 Reel URL 才能建立对应关系
- 🟡 每次导航后 cookies 可能丢失，需要反复注入
- 🟡 无法通过 GraphQL/API 获取 Reels 列表（接口 1357004 错误已封禁）
- 🟡 Reels 页面默认只加载前12个 Reel 的播放量，**需要手动滚动**（`browser_scroll(direction='down')` 重复 2-3 次）才能加载更多
- 🟡 单 Reel 播放页（`/reel/{id}/`）即使在登录状态下**不显示播放量**，只能在列表页查看

**最佳实践：**
用户先在浏览器中打开竞品的 `/reels/` 页面，在 Console 中执行：
```javascript
console.log([...new Set([...document.querySelectorAll('a[href*="/reel/"]')].map(a => a.href))].join('\n'));
```
将输出的 Reel 链接列表发给 Hermes，然后 Hermes 再通过 innerText 拿到播放量数字对应起来。

## 与竞品分析 skill 的配合

```
instagram-cookie-injection-workflow  →  提供认证层
      ↓
instagram-competitor-profile-analysis  →  数据提取和分析
      ↓
instagram-content-extraction-workflow  →  Reels 视频/脚本提取
```
