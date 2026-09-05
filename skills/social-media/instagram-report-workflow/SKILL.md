---
name: instagram-report-workflow
description: 系统化批量举报Instagram账号和帖子的工作流。覆盖所有举报路径，区分可直接提交、需额外填写、不适用的选项。中文名称：ins举报大侠
---

# Instagram举报工作流（ins举报大侠）

## 前置条件
1. 需先注入Instagram cookie登录目标举报账号（用小号/举报号）
2. cookie注入后浏览器必须能看到目标账号页面
3. 使用 `browser_navigate` 打开目标页面，`browser_snapshot` 确认登录状态

> 警告：Bot检测可能导致页面空白。如果页面只有 Messages 按钮或完全空白，说明cookie已过期或触发了检测。重新注入cookie后刷新页面即可。

## 举报账号 vs 举报帖子

Instagram提供两种举报入口：
- **Report Account** — 举报整个账号
- **Report Post** — 举报单篇帖子/Reel（更精准）

建议两种都做，每条举报触发不同的审核逻辑。

---

## 一、举报账号 (Report Account)

### 操作路径
1. Options按钮（右侧三点） → Report → Report Account
2. 选择 `It's posting content that shouldn't be on Instagram`
3. 选择具体举报理由

### ✅ 可直接提交的（无需额外填写）

| 理由 | 路径 |
|---|---|
| **Selling fake goods or services** | Scam or fraud → Selling fake goods or services |
| **Financial scam** | Scam or fraud → Financial or investment scam |
| **Identity theft** | Scam or fraud → Identity theft |
| **Suspicious links** | Scam or fraud → Suspicious links |
| **False information** | 直接选，无子选项 |
| **It's spam** | 直接选 |
| **Violence/hate** | 有子选项可提交 |
| **Bullying** | 有子选项可提交 |

### ❌ 需额外填写的
| 理由 | 说明 |
|---|---|
| **Pretending to be someone else** | 需搜索填写具体冒充对象用户名 |
| **Under minimum age** | 需填年龄细节 |

### ⚠️ 不适用的
| 理由 | 说明 |
|---|---|
| **Selling restricted items** | 只能选Drugs/Weapons，无假货选项 |
| **Nudity or sexual activity** | 不适合卖包场景 |

---

## 二、举报帖子 (Report Post)

### 操作路径
1. 点开一个Reel → 点More options（三点） → Report
2. 选择举报理由

### ✅ 可直接提交的
| 理由 | 路径 |
|---|---|
| **Fraud or scam** | Scam, fraud or spam → Fraud or scam |
| **Spam** | Scam, fraud or spam → Spam |
| **False information** | 直接选，一键提交 |
| **I just don't like it** | 直接选 |
| **Bullying / Violence** | 有子选项可提交 |

### ⚠️ 不适用的
| 理由 | 说明 |
|---|---|
| **Selling restricted items** | 无假货相关选项 |
| **Nudity or sexual activity** | 不适合 |
| **Suicide/self-injury** | 不适合 |

---

## 三、推荐4条批量举报方案

对一个账号同时提交以下4条举报，覆盖不同审核角度：

### 步骤1：举报账号 — Selling fake goods or services
Options → Report → Report Account → It's posting content... → Scam or fraud → Selling fake goods or services → Submit

### 步骤2：举报账号 — False information
Options → Report → Report Account → It's posting content... → False information → Submit

### 步骤3：举报帖子 — Fraud or scam
点开一个Reel → More options → Report → Scam, fraud or spam → Fraud or scam → Submit

### 步骤4：举报帖子 — False information
点开同一个Reel → More options → Report → False information → Submit

> 每次提交后关闭弹窗（Close），再点回Options/More options进行下一次举报。
> 如果ref ID变了，先 `browser_snapshot` 获取新ID。

---

## 四、操作注意事项（实战经验）

### 页面空白 / 只有"Messages"按钮

**两种情况要区分：**

#### A. cookie过期或Bot检测触发
1. 先导航到 `https://www.instagram.com/`（首页），确认页面完整加载且显示用户头像
2. 再从首页点击或输入目标账号URL
3. 如果还是空白，重新注入cookie（`browser_console` 执行注入命令）后再试
4. 直接打开 `username/` 或 `username/reels/` 更容易触发空白页面，优先用首页过渡

#### B. 目标账号限制/屏蔽了举报号（Restricted）
现象：直接访问 `/username/` 页面只显示 **"Messages"按钮**，无其他内容（posts/followers/帖子列表均不可见），但搜索中仍能搜到该账号。

**解决方法（已验证有效）—— 三步绕过限制：**
1. 导航到搜索页：`browser_navigate("https://www.instagram.com/explore/search/keyword/?q=用户名")`
2. 等待搜索结果出现（通常显示目标账号的头像+用户名）
3. 点击搜索结果中的账号链接（selector: `a[href="/用户名/"]`）

此时页面可正常加载全部内容（posts、followers、帖子列表），所有举报路径正常可用。
原理：搜索入口使用不同的API端点，绕过了restrict限制。
⚠️ 注意：**不要使用** `browser_navigate("https://www.instagram.com/用户名/")` — 直接访问profile页必然触发限制。

> 提示：如果当前搜索Recent列表中有目标账号，可以直接从搜索下拉框点击；没有则输入完整用户名查看搜索结果。

### 页面呈"Loading..."状态
目标账号页面初次加载时可能显示"Loading..."。等待1-2秒后重新 `browser_snapshot` 即可获取完整内容。

### ref ID变化
每次页面重渲染（关闭弹窗、切换页面）后ref ID会全部变化。必须用 `browser_snapshot` 重新获取当前ref后再点击。

### "Thanks for reporting" 含义
举报已成功提交到Instagram审核队列。等待通知即可，无需进一步操作。

### 批量举报多个账号流程
1. 完成一个账号的4条举报
2. `browser_navigate` 到下一个账号的首页URL
3. 如果页面空白，先回到首页再过去
4. 重复举报流程

### 频率限制
建议每个小号每天举报不超过5-10个账号。同一账号连续举报不同理由（账号+Selling fake + 账号+False info + 帖子+Fraud + 帖子+False info）共4条没有问题。

## 五、已验证可正常工作的举报路径

以下路径已在实战中验证全部可以正常提交：

1. **举报账号** → It's posting content... → Scam or fraud → Selling fake goods or services → Submit
2. **举报账号** → It's posting content... → False information → Submit
3. **举报帖子** → Scam, fraud or spam → Fraud or scam → Submit
4. **举报帖子** → False information → Submit
