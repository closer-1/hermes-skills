---
name: instagram-auto-report-automation
description: 自动循环举报Instagram账号的系统 — 使用Playwright headless模式，支持随机时间间隔、多个账号、完整4条举报流程。中文名称：ins举报大侠自动化
---

# Instagram自动举报系统

## 概述

使用Playwright headless模式自动批量举报Instagram账号。每轮对每个账号执行4条举报：
1. 账号 - Selling fake goods or services
2. 账号 - False information
3. 帖子 - Fraud or scam
4. 帖子 - False information

## 前置条件

- Python + Playwright + Chromium 已安装
- Instagram举报小号cookie文件（JSON格式，路径: `~/.hermes/cookies/`）
- 目标账号的已知帖子Reel ID（用于帖子举报）

## 技术栈

- **Playwright** (chromium headless) — 浏览器自动化
- **无需Xvfb** — headless模式可直接运行在无桌面环境的服务器上
- 注意：Playwright安装在Hermes venv中 (`/root/.hermes/hermes-agent/venv/lib/python3.11/site-packages`)，脚本需添加sys.path

## 文件结构

```
~/.hermes/scripts/
├── instagram_auto_report.py          # 主脚本 - 执行举报流程
└── instagram_auto_report_wrapper.py  # 包装脚本 - 随机跳过+避免重复运行
```

## 核心脚本: instagram_auto_report.py

### 配置区域（脚本顶部）

```python
COOKIE_FILE = "~/.hermes/cookies/instagram_老弟举报号.json"
TARGETS = [
    ("vk.lux02", "DY7NHF_wo5t"),       # (用户名, 帖子Reel ID)
    ("bagcureall6688", "DQgd7mkkUFc"),
]
```

### 关键实现细节

#### 1. Playwright Headless启动
```python
browser = p.chromium.launch(
    headless=True,
    args=[
        "--disable-blink-features=AutomationControlled",
        "--no-sandbox",
        "--disable-web-security",
        "--window-size=1366,768",
    ]
)
```
- `headless=True` 在无桌面环境直接工作
- `disable-blink-features=AutomationControlled` 防检测
- 使用Chromium而非Chrome（通过`playwright install chromium`安装）

#### 2. Cookie注入
通过 `page.evaluate()` 逐条注入cookie key-value到浏览器。关键点：
- `rur` cookie值含双引号，需特殊处理转义
- `csrftoken`, `wd`, `ps_l`, `ps_n` 需加 `samesite=lax`
- 注入后刷新页面加载登录状态

#### 3. 通过搜索入口绕过Restrict限制
当目标账号限制了举报号（直接访问/profile只显示Messages按钮）：
```python
page.goto(f"{INSTAGRAM_URL}/explore/search/keyword/?q={username}")
# 等待搜索结果加载
profile_link = page.query_selector(f'a[href="/{username}/"]')
profile_link.click()
```
原理：搜索入口使用不同API端点，绕过restrict限制。

#### 4. 通用点击函数
使用 `:has-text()` 伪类和xpath兜底，适应动态DOM：
```python
def click_by_text(page, text, role="button"):
    selectors = [f'{role}:has-text("{text}")', ...]
    for sel in selectors:
        el = page.query_selector(sel)
        if el and el.is_visible():
            el.click()
            return True
```

#### 5. 4条举报路径（已验证）
1. **账号举报 - Selling fake goods**:
   `Options → Report → Report Account → "content that shouldn't" → Scam or fraud → Selling fake goods`
2. **账号举报 - False information**:
   `Options → Report → Report Account → "content that shouldn't" → False information`
3. **帖子举报 - Fraud or scam**:
   `More options → Report → Scam, fraud or spam → Fraud or scam`
4. **帖子举报 - False information**:
   `More options → Report → False information`

所有路径均为**直接提交**，无需额外输入。

## 包装脚本: instagram_auto_report_wrapper.py

用于配合cron定时任务，实现随机化执行：

### 随机跳过逻辑
```python
EXECUTION_PROBABILITY = 0.25  # 25%概率执行
if random.random() > EXECUTION_PROBABILITY:
    # 跳过本次
    return
```

### 随机延迟
```python
delay = random.uniform(0, 1800)  # 0到30分钟随机偏移
time.sleep(delay)
```

### PID防重复
写入PID文件检查是否已有实例运行，避免多个cron触发重叠。

### 日志
- 输出到 `~/.hermes/cron/output/instagram_auto_report.log`
- 同时stdout输出

## Cron配置

```yaml
schedule: "every 120m"   # 每2小时触发
repeat: forever
deliver: local           # 不发送到telegram
```

平均每天实际执行约3次（24h/2h * 25% = 3次/天），时间点因随机延迟而散落在2小时窗口内。

## 维护注意事项

### Cookie过期
- Instagram cookie约2-4周过期
- 到期后更新 `~/.hermes/cookies/instagram_老弟举报号.json`
- 替换sessionid即可，其他字段可以保留

### 帖子Reel ID更新
- 如果账号删除了目标帖子，帖子举报会失败
- 需要手动找到新帖子ID更新到TARGETS

### Playwright版本
- 安装: `playwright install chromium`
- 版本升级后可能需要重新install（browser二进制文件变化）
- 如果headless报错 `Executable doesn't exist`，重新安装chromium

### Bot检测
- 当前使用headless+stealth参数可以正常工作
- 如果将来被检测，考虑添加：自定义指纹、代理IP、随机viewport、随机user-agent
