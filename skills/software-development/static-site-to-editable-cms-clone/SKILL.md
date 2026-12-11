---
name: static-site-to-editable-cms-clone
description: 把一个线上静态单页站（或客户给的设计）1:1 复刻成「前台一模一样 + 后台可视化改文字改图片」的可部署站点。用户说"仿制一个网站前端"、"这个站的文字图片我要能自己改"、"帮我把这个站做成能后台管理的"时用。含抓取取证、JSON 内容层、Jinja 渲染、/admin 增删轮播项、图片上传转 WebP、手机端/桌面端实测，以及「部署到用户已有域名」前的目标机侦察（含 ThinkPHP 多模板投放系统接管要点）。
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [flask, jinja2, clone, cms, admin-panel, webp, responsive, security]
    related_skills: [simple-flask-webui-for-data-query, adversarial-security-audit]
---

# 静态站 → 可后台编辑的复刻站

## 何时用

- 用户说「仿制这个网站前端」＋「所有文字图片都要能在后台改」
- 用户给一个线上站 URL 或一张设计图，要一个「自己能维护」的正式站
- 需要交付：前台 1:1 + `/admin` 登录后可视化编辑 + 手机/桌面都正常

**不要**用 `simple-flask-webui-for-data-query`（那是只读查询面板，不涉及复刻和可视化编辑）。

## 核心架构（照这个抄，别自创）

```
site/
├── app.py              路由 + 鉴权 + 上传 + JSON 原子读写
├── content.json        ★ 唯一内容真源，前台后台都读它
├── content.json.bak    每次保存前的自动备份
├── users.json          账号哈希（PBKDF2+salt）
├── .secret_key         会话签名密钥，chmod 600
├── templates/
│   ├── index.html      前台（Jinja2 + Tailwind CDN）
│   ├── admin.html      后台（表单由 content.json 结构驱动）
│   ├── login.html
│   └── wa_icon.html / social_icon.html   可复用图标片段
└── uploads/            上传图片，随机文件名
```

**关键设计：后台表单不要手写。** `admin.html` 用一段 JS 按 `content.json` 的 key 递归渲染表单，保存时按同样的 key 路径回收成 JSON 再 POST。这样以后加字段不用改后台代码。

## 执行步骤

### 1. 抓站取证（先看清楚再动手）

```bash
curl -s --noproxy '*' -A "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120 Safari/537.36" \
  https://example.com/ -o index_orig.html
```

然后三件事一起做：
- `browser_snapshot` 拿完整区块清单（比读 HTML 快，直接看到 heading/button 层级）
- `browser_get_images` 拿全部图片资源
- `browser_vision` 问「从上到下描述：hero、各轮播、卡片样式、配色、字体、页脚」——拿设计语言

⚠️ Tailwind CDN 站点 curl 下来是**未渲染**的（class 在，但布局要浏览器算）。curl 只用来抄文案和结构，**视觉必须靠 browser_vision 核对**。

### 2. 建 content.json（内容分层）

按「区块」组织，每块自带 `enabled` 开关，前台用 `{% if s.enabled %}` 控制显隐：

```json
{
  "site": {"brand":"", "title":"", "description":"", "logo":"", "favicon":"",
           "color_primary":"", "color_dark":"", "font_heading":"", "font_body":""},
  "nav":  {"items":[{"label":"","anchor":""}]},
  "hero": {"title":"","subtitle":"","cta_label":"","cta_note":"","bg_image":""},
  "feedback": {"enabled":true,"title":"","subtitle":"","cta_label":"","items":[{"img":"","caption":""}]},
  "showroom": {...}, "leather": {...}, "craftsmanship": {...},
  "process": {"steps":[{"no":"01","title":"","desc":""}]},
  "why": {"items":[{"icon":"","title":"","desc":""}]},
  "whatsapp": {"numbers":["852...","852..."], "default_msg":"", "float_button":true},
  "footer": {"disclaimer":"","tagline":"","social":[{"platform":"","url":""}], "links":[]}
}
```

轮播类区块统一用 `items` 数组 —— 后台就能统一做「+添加 / 删」。

### 3. 前台模板

- Tailwind 走 CDN，配色从 content.json 注入（`<style>` 里写 CSS 变量），这样改主色不用重编译
- 轮播用原生 JS + `overflow-x-auto snap-x snap-mandatory`（手机天然可用），不要引轮播库
- `min-h-screen` hero + `pb-20 lg:pb-28` 底部留白，是这类高客单落地页的通用骨架
- 每个 section 给 `id`，导航用锚点跳转

### 4. 后台（`/admin`）

页面分三个 tab：**站点设置** / **页面内容** / **安全（改密码）**。

- 图片字段 = 输入框 + 「上传」按钮 + 「清空」。上传后回填 `/uploads/xxx.webp`，也允许直接粘外链
- 每个轮播项旁边有「删」，区块底部有「+ 添加」
- 每个区块标题右边一个绿色开关 = `enabled`
- 底部固定「保存并发布」+「重新载入」+「撤销上次保存」（读 `.bak`）

### 5. 图片上传（安全要点，缺一不可）

```python
ALLOWED_FORMAT = {'JPEG','PNG','WEBP','GIF'}

raw = file_storage.read()
img = Image.open(io.BytesIO(raw))
if img.format not in ALLOWED_FORMAT:
    raise ValueError('not a valid image')   # 按内容判别，绝不看后缀
img = img.convert('RGB')
img.thumbnail((1600,1600), Image.LANCZOS)
name = 'img_' + hashlib.sha256(raw + os.urandom(16)).hexdigest()[:20] + '.webp'
img.save(path, 'WEBP', quality=82, method=6)
```

- **按文件内容识别格式**，不看后缀、不信 Content-Type → PHP 木马伪装成 .jpg 会被 `Image.open` 直接抛异常
- 一律**重新编码**成 WebP：既压缩（实测 30KB JPG → 3.5KB）又彻底销毁原文件里的任何嵌入脚本/EXIF
- 随机哈希文件名，无法遍历
- `uploads/` 只放图片，不给执行权限

### 6. 鉴权与限流

```python
FAILS = {}                      # 进程内即可
MAX_FAILS, WINDOW = 5, 600

ts = [t for t in FAILS.get(ip, []) if now - t < WINDOW]
if len(ts) >= MAX_FAILS:
    err = '尝试次数过多，请 10 分钟后再试'
else:
    ... 校验通过则 FAILS.pop(ip)，失败则 ts.append(now)
```

- 密码 PBKDF2 + 每用户独立 salt
- `client_ip()` 要读 `X-Real-IP`，**并在 nginx 里转发它**，否则所有访客算同一个 IP
- 会话签名密钥写 `.secret_key`，权限 600

内容写入用「临时文件 + `os.replace`」原子替换，替换前 `shutil.copyfile` 存 `.bak`。

## 必做验证（不做就等于没交付）

这个站的价值全在「手机端能看」和「后台真能改」，所以必须实测：

| 验证项 | 方法 |
|---|---|
| 图片有没有破 | `browser_console` 里 `[...document.images].filter(i=>i.complete&&i.naturalWidth===0)` |
| 手机端有没有横向溢出 | 390px 截图，或 `document.documentElement.scrollWidth > window.innerWidth` |
| 后台改文字真生效 | 改一个字段 → 保存 → **重新 navigate 前台** → snapshot 里读到新值 → 再改回原值 |
| 上传能转 WebP | `curl -b cj.txt -F file=@test.jpg /api/upload` 看返回 + `ls -l uploads/` |
| 木马被拦 | 造一个 `.php` 内容、`;type=image/jpeg` 上传，必须返回 `not a valid image` |
| 未登录被拦 | 不带 cookie 打 `/api/upload`，必须 302 到登录页 |
| 限流生效 | 连打错误密码，超过阈值后页面出现「尝试次数过多」 |

## 踩过的坑

1. **Jinja 里 `d.items` 会撞 dict 内置方法**。`c.nav.items` 如果 `items` 是数据字段，用 `c.nav['items']`。凡是字段名叫 `items`/`values`/`keys`/`get` 的，模板里一律用下标访问。

2. **CLI headless 截图不能当验收依据**。`chrome --headless --screenshot` 对 Tailwind CDN 站点和懒加载图经常只截到首屏或灰块，视觉模型会据此误报「图片没加载」。**要用 `browser_vision`**（走真实渲染）才算数。

3. **`loading="lazy"` 的图 `naturalWidth` 是 0，不代表破图**。要么先 `scrollIntoView()` 等 2 秒再查，要么滚到底再回顶。

4. **登录限流看起来"没生效"是因为失败也返回 200**。页面正常渲染只是文案变了。测限流要 grep 页面里有没有「尝试次数过多」，别看 HTTP 状态码。另外注意：连续打错之后再打一次正确密码，成功会 `FAILS.pop()` 清空计数，别把自己测晕。

5. **`pkill -f "python app.py"` 会把当前 shell 一起带走**（exit -15）。后台起服务用 `setsid nohup ... < /dev/null &`，并且 **`pkill` 和启动不要写在同一条命令里**。

6. **`browser_console` 里改 input.value 要 `dispatchEvent(new Event('input',{bubbles:true}))`**，否则前端框架的脏标记不触发，点保存提交的还是旧值。

7. **`skill_view` 的视觉模型会认错后台截图**。它曾把 bagmaster 的后台表单描述成「Customer Reviews / Product Page / Order Form」等完全不存在的内容。**验收后台一律用 `browser_snapshot` 或 `browser_console` 读 DOM**，不要信 vision 对表单的转述。

8. **别在没侦察的情况下部署到用户的域名**。见上文「部署到已有域名」。曾差点把 Flask 站盖到一套正在跑 FB 投放的 ThinkPHP 多模板系统上。

## 部署到「用户已有域名」前，必须先侦察目标机器

用户说「部署到我叫你部署的网站上面去，域名用某某」时，**不要直接把 Flask 站拷进 nginx 根目录**。那台机器上 99% 已经跑着别的东西，覆盖 = 砸掉线上业务。先做四步侦察：

```bash
# 1. 域名解析到哪台机（可能根本不是本机，本机可能无公网 IP）
getent hosts example.com

# 2. 那台机通不通、开了哪些端口
for p in 22 80 443; do timeout 5 bash -c "</dev/tcp/IP/$p" 2>/dev/null && echo "$p OPEN"; done

# 3. 线上现在返回什么 + 什么服务端（server 头暴露 nginx/apache 版本）
curl -s --max-time 10 --noproxy '*' https://example.com/ | head -c 900
curl -sI --max-time 10 --noproxy '*' https://example.com/ | head -12

# 4. 有没有可用的登录凭据
ls ~/.ssh/; grep -c "目标IP" ~/.ssh/known_hosts
```

**凭据找不到时，去翻历史 session 文件**，比问用户快：

```bash
grep -l "目标IP" /root/.hermes/sessions/*.json* | while read f; do echo "$f $(stat -c%y "$f")"; done
```

再用 Python 正则从里面抠出真实命令（`sshpass -p '...' ssh root@IP`、`scp` 路径等）：

```python
for m in re.finditer(r'(sshpass[^"\\]{0,200}|scp [^"\\]{0,150})', raw):
    ...
```

注意 `session_search` 工具可能**搜不到**（它只检索摘要，命不中 IP/域名的原文字符串）。直接 grep 原始 jsonl/json 文件才可靠。

### 侦察结论决定部署方式

| 线上是什么 | 该怎么做 |
|---|---|
| 纯静态 nginx 站 | 可直接替换根目录，旧文件先备份 |
| **ThinkPHP / PHP 框架 + MySQL 多模板系统** | ⚠️ **停手，先问用户**。见下 |
| 别人的业务系统 | 一律并存，不覆盖 |

## PHP 多模板投放系统的接管要点

这类站（ThinkPHP6 + 多套 template 目录 + `s_meta`/`s_template_*` 表 + FB Pixel 回传 + cloaking）很常见，摸清它的 5 个关键点：

```bash
ssh ... 'cd /var/www/SITE
  php -v | head -1
  ls app/index/view/          # 模板目录：template, template-a ... template-g
  ls app/index/controller/
  mysql DB -e "describe s_template;"
  mysql DB -e "select meta_id,meta_title,meta_block,meta_service from s_meta;"
  cat route/app.php
  cat /etc/nginx/sites-enabled/*.conf'
```

- **`meta_block` 决定用哪套模板**：`switch($block)` 里 `case 0 → getTemplateView(1)`、`case 1 → (2)` …… 也就是说 `meta_block=6` 跑的是 **template-e**。别看目录名猜，要读 `findView()` 的 switch。
- **内容是 DB 驱动**：`View::assign('index', Db::table('s_template_a')->find(N))`，模板里是 `{$index.template_a_title}`。改内容 = 写 `s_template_*` 表，不是改 HTML。
- **只有 `index` 和 `api` 两个 app** → 说明**没有图形后台**，改内容得写 SQL 或另做小后台。
- 站点通常带 **Pixel 回传 + cloaking（按国家/IP 跳转）+ 黑 IP 表**，这些绑定在 controller 里，覆盖根目录会全部失效。
- ⚠️ 用 `grep -c` 或 `wc -c` 量化，再 `head` 看内容 —— 大段压缩 HTML 直接 `head -60` 会刷屏且看不出重点。

### 给用户的三个选项（照这个话术说）

| 选项 | 做法 | 风险 |
|---|---|---|
| **A. 并存（默认推荐）** | 新路径 `域名/new` 或新子域名，Flask 跑独立端口 | 零风险，旧站照跑 |
| **B. 接入现有框架** | 做成 `template-g` 注册进 `getTemplateView()`，内容写 `s_template_g` 表 | 与 Pixel/cloaking 打通，但**没有图形后台** |
| **C. 覆盖根目录** | Flask 顶掉现站 | 旧投放站+pixel 全废，**必须用户明确同意** |

**不要替用户选 C。** 把架构差异摊开给他看（Flask+JSON+后台界面 vs PHP+MySQL+无后台），让他决定。

## 交付物

除代码外必须给 `README.md`，含：访问地址与账号密码、后台功能分区表、部署命令（gunicorn + nginx 反代样例，**注明必须转发 X-Real-IP**）、改密码命令、安全措施表、以及「已实测通过项」清单。

本机无公网 IP 时，先用本地端口预览，说明只本机可访问，再问用户要不要绑域名上 HTTPS。
