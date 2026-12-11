---
name: php-vendor-codebase-whitebox-audit
description: 对「别人交给你的 PHP 商业代码包」（ThinkPHP/Laravel 外包站、买来的后台、落地页+API 一体站）做白盒安全审计并出 P0/P1/P2 分级报告。用户说"审计这个代码/做白盒测试/有没有漏洞"并丢来一个 zip 时用。含单点突破法（先找免鉴权入口）、ThinkPHP 高危模式表、从前端反推后端地址、以及"只出方案不改代码"的交付形态。
---

# PHP 第三方代码包 白盒审计

## 何时用
- 用户丢来一个 PHP 站点的 zip，说「审计一下 / 白盒测试 / 看看有没有漏洞」
- 用户问「我的后台地址会不会被人拿到 / 有没有前后端分离」
- 用户发来一个**已上线**的域名，问「你能不能拿到我的后台地址」

**不要**用 `adversarial-security-audit`（那是审自写 Python 服务的），也不只是 `chinese-php-website-analysis-from-zip`（那只管解压和认结构）。

## 核心原则

1. **先找免鉴权入口，再决定审计深度。** 第三方代码包 90% 的最严重问题在「中间件白名单 + 鉴权是摆设」这一条线上。先读中间件，再读控制器。找到 P0 就立刻写报告，别把 3000 行代码逐行读完才下结论。
2. **每条结论必须带原文 + 行号。** 用户会追问「你确定吗」。引用 `文件:行号` + 原代码，比任何形容词都有说服力。
3. **PoC 不一定要真跑。** 服务器常常没有 PHP 环境（见坑 §1）。用 Python 精确复现目标语言的关键逻辑（字符串拼接、编码、扩展名处理），并同时去读 **vendor 里框架的真实源码**验证前提（如 `File::move()` 到底做不做校验）。**框架源码 = 最好的 PoC 依据**。
4. **区分「已被利用」和「可被利用」。** 扫一遍上传目录、日志目录，看有没有 webshell 落地痕迹、有没有异常请求。报告里要明说：「门是开的，但还没人进来」——这句话价值极高。
5. **vendor 也要查完整性。** 用户最怕的不是漏洞，是**后门**。必须给出明确结论：有 / 没有预置后门。

## 步骤

### 1. 低成本全量通读（省 token 的关键技巧）

不要一个文件一个 `read_file`（30+ 次调用返回 30+ 次全文，token 爆炸）。合并成一个带行号标注的大文件，分页读：

```python
# 合并业务代码（排除 vendor/static），标注文件起点行号
out = []
for root in ("app", "route", "config", "public"):
    for dirpath, dirs, files in os.walk(f"{base}/{root}"):
        dirs[:] = [d for d in dirs if d not in ("vendor", "static", "upload", "node_modules")]
        for f in sorted(files):
            if not f.endswith((".php", ".html", ".js", ".json", ".htaccess")):
                continue
            p = os.path.join(dirpath, f)
            rel = os.path.relpath(p, base)
            src = open(p, encoding="utf-8", errors="replace").read()
            out.append(f"\n\n### FILE: {rel}  ({src.count(chr(10))+1} lines)\n")
            out.append(src)
open("/root/audit/allcode.txt", "w").write("".join(out))
```

- **注意 `public/static` 必须排除**，否则几 MB 的 jQuery/layui 会淹没输出。
- 先打印 `### FILE:` 索引（带起始行号），知道每个文件在哪一行，需要时直接 `read_file(offset=N)` 精读。
- 3000 行业务代码 ≈ 4~5 次 500 行读取就能通读，比逐文件省一个数量级。

### 2. 第一优先级：鉴权中间件（决定性的一步）

```bash
cat app/*/middleware.php                       # 挂了哪些全局中间件
cat app/*/middleware/JwtAuthMiddleware.php     # 白名单 + 校验逻辑
grep -rn 'user_id' app/ --include='*.php'      # ★ 关键：签发后有没有被校验
```

**必查三问**：
1. 白名单里有几个路径？逐个看这些路径能做什么。
2. token 校验之后，**里面的身份字段（`user_id`/`role`）有没有被真正使用**？
   - 常见致命缺陷：`checkToken()` 只验签名，`user_id` 签发后**全站无人读取** → 任何合法签名的 token 都等于超管。
3. `access_token` 走 URL 参数还是 `Authorization` 头？走 URL 会进 nginx log / Referer。

### 3. ThinkPHP 高危模式表

| 模式 | 代码特征 | 后果 |
|:--|:--|:--|
| **上传无扩展名白名单** | `$newname = date('Ymd').rand().'.'.$file->getOriginalName();` 然后 `$file->move($path,$newname)` | **RCE**。`File::move()` 只做 `rename()`（见 `vendor/topthink/framework/src/think/File.php` 的 `move()`/`getName()`），不校验后缀。传 `shell.php` 直接落地可执行 |
| **上传接口在免鉴权白名单** | 白名单含 `/system/insertImg`、`/system/inserteditorimg` | 未授权 RCE |
| **JWT 密钥硬编码** | `private static $key='xxx';` | 拿到源码即可自签 token |
| **`strict(false)` 泛滥** | `->strict(false)->insert($getData)` / `->update($getData)` | 传什么字段写什么字段 → 可改任意列（含超管密码） |
| **改密码用 md5、登录用明文** | `md5($pw)` vs `where(['user_pw'=>$pw])` | 两套体系互不兼容 → 改过密码的账号永远登不上（**附带功能 bug，要一并报告**） |
| **`deny_app_list => []`** | `config/app.php` | 绑定域名形同虚设，主域名也能打 api 应用 |
| **`show_error_msg => true` + `trigger_sql`** | `config/app.php` / `config/database.php` | SQL 语句、路径、版本号全吐给前端 |
| **配置里的默认值兜底** | `env('database.password', '明文密码')` | **zip 一泄露 = 库密码公开**，必须建议立即改密码 |
| **公开回调接口无签名** | CAPI 回传、支付回调只读 `request()->param()` | 任何人可伪造事件污染像素 / 白嫖订单 |
| **SSRF** | 用户可控参数直接拼进 curl URL | 内网探测 / 以你的名义打第三方 API |
| **分页无边界** | `->limit($getData['limit'])` | `limit=99999999` 打爆内存 |

**PoC 写法**（没有 PHP 时）：复现字符串拼接逻辑 + 引用框架源码证明无校验。

```python
# 复现 getOriginalName() + 拼接，输出落盘路径
def move(raw):
    original = raw.replace("\\", "/").split("/")[-1]
    return f"./upload/{date}%s.{original}"
for f in ["shell.php", "shell.phtml", ".htaccess", "shell.php.jpg"]:
    print(f, "->", move(f))
```
结论要点：**`shell.php` 能过，`shell.php.jpg` 反而不能**（因为随机前缀会让后缀变成 `.jpg`）—— 这种反直觉细节必须写清楚，否则开发会以为“加了 .jpg 后缀就安全了”。

### 4. 后门 / 完整性检查（用户最在意）

```bash
# 只看业务代码里的危险组合（排除 vendor 噪音）
grep -rn -E 'eval\s*\(|assert\s*\(|base64_decode\s*\(|system\s*\(|passthru|shell_exec' \
  app/ route/ config/ public/ --include='*.php'

# vendor 是否被植入
grep -rln -E 'eval\s*\(\s*\$(POST|GET|REQUEST)' vendor --include='*.php'
find vendor -type f -newermt '<交付日期>' | head -30    # 有无晚于交付的改动

# 上传目录里有没有 php 类文件（= 是否已被利用）
find public/upload -type f \( -iname '*.php*' -o -iname '*.phtml' -o -iname '*.htaccess' \)
find public/upload -type f | sed 's/.*\.//' | sort | uniq -c | sort -rn   # 扩展名分布
```

结论要写成三句话：**有没有后门 / 有没有利用痕迹 / 问题来自开发缺陷还是入侵**。

### 5. 从前端反推后端地址（前后端分离专项）

用户问「攻击者能不能从我的前端拿到后端地址」时，查这几处：

```bash
# 1. 后台前端壳里的硬编码域名（layuiAdmin/vue-element 最常见 config.js/setting.js）
grep -rn "http[s]\?://\|baseUrl\|BASE_URL\|homeUrl\|apiUrl" public/*/src/ public/*/static/ --include='*.js'

# 2. 接口清单（这些文件本身就是一份 API 文档）
grep -rn "url:" public/*/src/views --include='*.html'

# 3. 后端是否真隔离
grep -n 'domain_bind\|deny_app_list\|url_route_must' config/app.php config/route.php
```

**典型结论句式**：「分离开发了，但没分离部署。后台前端是静态文件放在 `public/` 下，公网可直接下载 `config.js`，里面明文写着后台域名；`views/**` 里明文写着全部接口路径。攻击者不需要猜，下载一个 JS 就拿到 API 文档。」

**修复方向（不改业务代码即可）**：
- 后台前端移出 web 根，或 nginx `location ^~ /xxx/ { allow <IP>; deny all; }`
- `config.js` 的后端域名改为空字符串（同源相对路径）
- 后端加 HostGuard 中间件 + `'deny_app_list' => ['api']`
- 后台域名加 IP 白名单（固定出口 IP 时几乎零成本、收益最大）

### 6. 从外部探测已上线站点（黑盒旁证）

用户丢来一个线上域名问「你能拿到我后台吗」，按这个顺序，**每一步都记录结果**，最后要能明确说「能 / 不能」：

```bash
# 1. 页面本身：表单、API 调用、iframe、内联 JS 里的 URL
#    用 browser_console 跑 performance.getEntriesByType('resource') 汇总，
#    比人眼看源码靠谱（能一次拿到全部网络请求）

# 2. 常见后台路径（看真实状态码，不只看 200）
for p in /admin /admin/login /manage /backend /api /system /wp-admin /upload; do
  curl --noproxy '*' -o /dev/null -w "$p %{http_code} %{size_download}\n" "https://site$p"
done

# 3. 子域名枚举（本机常无 dig，用 Python socket 逐个解析，失败记 NXDOMAIN）

# 4. ★ 证书透明度日志 —— 会暴露历史上签发过的所有子域，且不触发风控
curl --noproxy '*' -s 'https://crt.sh/?q=%25.site&output=json'

# 5. robots.txt / 响应头 / CDN trace（判断是否纯 CF 托管）
curl --noproxy '*' -sI https://site/ ; curl --noproxy '*' -s https://site/cdn-cgi/trace
```

**判断「该放弃」的分水岭**（避免过度承诺）：
- 纯静态托管（Cloudflare Pages / Vercel）+ `cf-cache-status: HIT` + 全部非首页路径 404 + crt.sh 只有泛域名 → **确实拿不到**，直接说结论，不要硬猜。
- 有个别路径返回 307/302 而不是 404 → 追一下 `location`，可能只是静态站的重写规则（如 `/index/index` → `/index` → `/`），**别当成后台**。

**顺带能发现的运营风险**（这条经常被忽略、但对用户实际价值很高）：
前端 JS 里硬编码的**业务资源池**（如 WhatsApp 号码数组 + 轮换/洗牌算法）右键查看源码就能全部读到 → 同行能看到你有几个号、号段、分配策略。建议挪到 Workers/Functions 里按需返回单个号码。

### 7. 报告结构

用户要的是**结论 + 可执行的修复清单**，不是漏洞库里的一段描述。

```
一、先说结论          ← 表格：P0/P1/P2/P3 数量 + "最要命的三条"
二、P0 致命漏洞        ← 每条：位置/入口/鉴权情况 + 原文代码 + 为什么必然成功 + PoC + 修复代码
三、P1 高危
四、P2 中危
五、P3 加固项
六、后门与完整性结论   ← 明确"没发现预置后门"
七、修复优先级（上线前必须做完 / 第一周 / 持续）
八、直白提醒          ← 用户是人不是安全工程师：说清"这个 zip 不能再乱发了""现在改还来得及"
```

**每条漏洞四件套**：`文件:行号` → 原文代码 → 攻击链（能照着敲） → 可直接粘贴的修复代码。

## 坑

| 坑 | 说明 |
|:--|:--|
| **服务器没有 PHP** | 阿里云镜像 yum 源可能已 dead（`yum list available` 直接超时 60s）。**别浪费时间装 PHP**，用 Python 复现逻辑 + 读 vendor 框架源码来证明，效果一样甚至更有说服力 |
| **外网下载被卡** | `dl.static-php.dev` 等静态 PHP 包常挂住 → 不要反复重试，转 Python 复现 |
| **本机无 dig/nslookup** | 用 Python 标准库 `socket` 模块逐个域名解析即可，不要在这上面耗 |
| **`public/static` 没排除** | 合并代码时会把几 MB 的 jQuery/layui 混进来，白烧 token |
| **代理导致 curl 挂死** | 查线上站点一律 `--noproxy '*'`，否则命令会 BLOCKED |
| **把 307 当后台** | 静态托管的重写规则也会返回 307/302，先追 `location` 再下判断 |
| **只报告不给对方可执行的东西** | 用户/开发看不懂 CWE 编号。每条都要有能直接粘贴的修复代码 + 验收命令 |
| **⭐ 用户说「不要改我的代码」** | 这是明确收到过的指令。**只写方案文档，一个字节都不动源码**。也不要 "顺手帮你改好了" —— 连 `sed -i` 做小修都不要。方案里写清楚"需要改哪个文件的哪几行"，让用户自己或开发执行 |
| **报告写得像学术论文** | 用户是投放操盘手不是安全工程师。P0 要说"传个 shell.php 就能执行命令"，不要写"存在任意文件上传导致 RCE 的风险" |

## 交付形态
- 主报告：`AUDIT.md`（P0-P3 分级 + 修复代码）
- 专项方案：`PLAN-xxx.md`（如"前端暴露后端地址整改方案"），含**执行顺序 + 验收命令 + 打勾清单**
- 用 `MEDIA:/绝对路径` 发给用户
- 报告结尾主动问一句「要我直接按报告改代码吗？」——**在用户没说"别改"之前，这是有效邀约**；一旦用户说了别改，之后所有交付都只出方案
