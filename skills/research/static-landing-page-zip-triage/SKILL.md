---
name: static-landing-page-zip-triage
title: 静态落地页 ZIP 三分钟取证（有无明文数据 / 联系方式是否真绑 / 素材可复用性）
description: 用户丢来一个落地页 ZIP（"有明文数据吗 你看看"、"这站是不是半成品"），快速判定里面到底有没有可用的数据、联系方式是真绑了还是空壳、图片素材里藏了什么，并区分它到底是模板还是生产页。适用于纯静态 HTML/CSS/JS 单页投放页，不是 PHP 源码审计。
tags: [landing-page, zip, html, forensics, metadata, outreach, fb-ads]
---

# 静态落地页 ZIP 取证

## 什么时候用
- 用户发来 `.zip`（名字常是「数据库.zip」「网站.zip」「源码.zip」）+ 一句「**有明文数据吗 / 你看看**」
- 拿到竞品/同行的投放落地页包，想知道能不能扒出真实联系方式、客户数据、投放线索
- 判断一个页面是**能跑的生产页**还是**没跑通的模板/半成品**

**不适用**：里面有 `.php` / `composer.json` / `application/` → 用 `chinese-php-website-analysis-from-zip`。

## 关键认知（先定预期，别浪费十次工具调用）
用户说「数据库」时，**八成不是数据库**。常见是：
| 用户以为 | 实际是 |
|---|---|
| MySQL 导出 | 静态营销单页（`index.html` + `img/` + `layui`/`jquery`） |
| 客户名单 | 只有英文广告文案，没任何 PII |
| 网站后台 | 前端模板，表单 `name=""` 且无 action |

**先跑第 1 步 30 秒定性**，不要在没定性前就去逐张图做 vision（贵且慢）。

## Step 1 — 30 秒定性（一条命令）
```bash
mkdir -p /tmp/pk && cd /tmp/pk && unzip -o "/path/to/xxx.zip" >/dev/null 2>&1
echo "=== 非静态资源文件 ==="
find . -type f | grep -vE "^\./(css|fonts|img|images|js|layui|wow|static|assets)/" | sort
echo "=== 总量 ==="; find . -type f | wc -l; du -sh .
```
判据：
- 只有 `index.html` / `video.html` / `mobile.html` 这类页 → **静态页，直接走 Step 2**
- 出现 `*.php` / `*.sql` / `.env` / `composer.json` / `wp-config.php` → 换 PHP/WordPress 审计技能
- 出现 `.sqlite` / `*.db` / `*.json` 大文件 → 那才是真数据，直接 dump

## Step 2 — 找明文联系方式（用户最想要的）
```bash
grep -rniE "wa\.me|api\.whatsapp|whatsapp|telegram|t\.me|mailto:|@gmail|@[a-z0-9-]+\.(com|net)|skype|wechat|vx:|qrcode|tel:\+?[0-9]{6,}" \
  --include="*.html" --include="*.js" --include="*.json" --include="*.txt" . \
  | grep -vE "^\./(js/jquery.min.js|layui/|wow/)"
# 也扫被注释掉的（很常见：联系方式被注释在 <!-- --> 里）
grep -rniE "whatsapp|wa\.me|http" --include="*.html" . | head -40
```
**结论要明确写**：找到了就抄原文；没找到就直说「页面里不存在任何明文手机号/wa.me/邮箱/网址」，别含糊。

## Step 3 — 判断联系入口是「真绑」还是「空壳」（这一步最能出洞察）
多数投放模板的联系按钮和表单是**没接上的**。逐一核验：

```bash
# 抽出所有 onclick / href / form action
grep -noE '(onclick|href|action|onsubmit)="[^"]*"' index.html
# 看表单是否真的能提交
grep -n "<form" -A6 index.html
# 看按钮初始状态（disabled = 默认不可点，只有前端 JS 解除）
grep -noE 'class="[^"]*layui-btn[^"]*"' index.html
```
红旗清单：
- `<input name="">` → 空 name，后端收不到字段
- 无 `<form>` 或 `<form>` 无 `action`，且 JS 里没有 `fetch`/`$.ajax`/`postMessage` → **纯死表单**
- 多个联系按钮只有一个有 `onclick`，其它没绑事件 → 点了没反应
- 按钮带 `layui-btn-disabled`，JS 里只有 `handleInputChange` 解禁 → 解禁了也没用，没人接

**产出这句结论**：比如「4 个联系入口里只有 WeChat 绑了二维码弹层，WhatsApp/INS/TikTok 全部未绑事件；手机号表单无 action 无提交逻辑，填了也发不出去」。

## Step 4 — 图片取证（元数据优先，vision 其次）
⚠️ **`PIL` 不在系统 python 里**，用 `/opt/miniconda3/bin/python`（已装 Pillow）。
```bash
# 尺寸/真格式（很多 .jpg 其实是 WebP）
cd img && /opt/miniconda3/bin/python -c "
from PIL import Image; import glob
for f in sorted(glob.glob('*')):
    im=Image.open(f); print(f, im.size, im.format, im.mode)"
```

### 4a 先扫 XMP / EXIF / IPTC（免费，常一击命中）
```bash
/opt/miniconda3/bin/python - <<'EOF'
import glob
for f in sorted(glob.glob('img/*')):
    d=open(f,'rb').read()
    for tag in (b'<x:xmpmeta', b'Photoshop 3.0', b'Exif'):
        i=d.find(tag)
        if i>=0:
            seg = d[i:i+1500].decode('utf8','ignore').replace('\x00',' ')
            print('##', f, tag.decode()); print(seg[:900]); print()
EOF
```
重点抠：
- `AIGC:ContentProducer` / `ProduceID` → **AI 生成内容溯源标记**，说明图是 AI 图/合成图（投放页常见，可当"素材真实性"论据，但要谨慎下结论）
- `xmp:CreatorTool`、`stEvt:softwareAgent`、`xmpMM:DocumentID` → 谁用什么软件做的
- IPTC `By-line` / `Credit` / `Caption` → 摄影师/机构名

### 4b 再对**大图**做 vision（只挑 ≥700px 宽的）
```bash
/opt/miniconda3/bin/python -c "
from PIL import Image; import glob,os
for f in sorted(glob.glob('img/*')):
    im=Image.open(f)
    if im.size[0]>=700: im.convert('RGB').save('/tmp/pk/big_'+os.path.splitext(os.path.basename(f))[0]+'.png')"
```
vision 提问模板：**「图上有文字吗？逐字抄下来（包括角标、水印、账号名、联系方式）」**
- 产品图/logo 图 → 会读出盲压印（`HERMÈS / PARIS / MADE IN FRANCE`）、logo 文字
- 二维码 gif → 只能看出"是普通 QR，无文字"，**别指望 vision 解码**；要解就 `pip` 装 `pyzbar` 或让用户扫
- ⚠️ 极暗的噪点/棋盘格图（`bg.jpg`/`bgok.jpg` 这种占位背景）vision 会**反复胡说**（一次说"无文字"，一次说"01.2017"，一次说"知乎"）→ **直接判为无意义占位图，别多跑**

## Step 5 — 找出「页面没引用」的资产（常有意外之财）
```bash
grep -oE '(src|href|layer-src|url\().*?[a-zA-Z0-9_./-]+\.(png|jpg|jpeg|gif|webp|mp4|css|js)' *.html | \
  grep -oE '[a-zA-Z0-9_./-]+\.(png|jpg|jpeg|gif|webp|mp4)' | sed 's|^|img/|' | sort -u > /tmp/used.txt
ls img/ | sed 's|^|img/|' | sort > /tmp/all.txt
echo "=== 未被引用 ==="; comm -13 /tmp/used.txt /tmp/all.txt
```
未被引用的图往往是：**展厅现货陈列照（信任素材）、更高清的成品图、旧版 banner**。对做投放的用户这是能直接复用的素材，**主动指出**。

## Step 6 — 判定"生产页 vs 半成品"（用户会问的那半句）
- `<title></title>`、`<meta name="Description" content="">` 为空 → 没做完
- CSS 被 `<!-- -->` 注释掉但 HTML 仍在用那些 class（`wow`、`layui-btn`）→ 动画/样式实际不生效
- 子页引用 `css/styles.css`，但该文件里没有那些 class 定义（定义在另一个页面的 inline `<style>`）→ 跨页样式依赖断了
- `js/scripts.js` 是 StartBootstrap 模板残留、页面根本没那个 DOM 节点 → 模板没清理

## 输出格式（用户偏好：短句 + 表格 + 直给结论）
1. **一句话结论**（放最前）："没有可用的明文数据，这是个静态落地页，不是数据库"
2. 文件清单表：类别 / 内容
3. **页面明文文案原文抄录**（品牌名、Slogan、流程描述）
4. 关键发现（号码 1/2/3/4）：联系方式空壳、未引用素材、元数据、半成品迹象
5. **结尾给两个可执行选项 + 反问来源**（"你是从哪拿到这个包的？想顺着挖什么？"）

## Pitfalls
- **别一上来就 vision 全部图**：先 Step 4a 的元数据扫描，往往不用 vision 就拿到答案
- **PIL 路径**：系统 `python3` 无 Pillow，用 `/opt/miniconda3/bin/python`
- **`grep img/` 引用的坑**：`layer-src="img/1.png"` 只写在 `index.html`，`video.html` 不引；两页都要单独 grep 再比
- **别把 AI 溯源标记写成"图是假的"**：只陈述 `AIGC:ContentProducer=xxx` 这个事实（用户明确禁止过度解读）
- **别用代理 curl 反查图片哈希**：会挂住；要反查就 `--noproxy '*'` 或走浏览器
- 用户要的是**"有没有数据"**，不是技术炫技；先回答问题，再附技术细节

## 相关技能
- `chinese-php-website-analysis-from-zip`（有 PHP 源码时）
- `troubleshoot-zip-file-extraction`（解压失败时）
- `fb-ad-library-competitor-teardown`（要顺着落地页查投放时）
- `competitor-site-batch-audit`（要查域名/技术指纹时）
