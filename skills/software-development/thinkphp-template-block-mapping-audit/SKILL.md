---
name: thinkphp-template-block-mapping-audit
description: 接手一个「多套模板 + 后台可切换关联页面」的 ThinkPHP 老站（外包站/买来的源码），用户说「模板怎么变成这样了」「后台关联页面显示空白」「你是不是把我模板代码改了」「模板丢了」时用。核心是不要凭猜测改模板，而是把 controller 的 switch/case 映射表读出来，画出「后台下拉项 → meta_block 值 → 具体模板文件 → 读取哪张数据表 id」的完整对应关系。
---

# ThinkPHP 多模板站点：模板映射审计与"数据未填"误判排查

## 何时用

- 用户说「**我的模板怎么变这样了**」「**原来不是这样的**」「**模板丢失了**」
- 用户说「**后台关联页面那列是空白的**」
- 用户说「**你是不是把一号模板的代码改了**」（要自证清白）
- 一套站点有多套模板（template-a / template-b / template / template-c…），后台能按页面切换
- 页面上出现 `null` / 大片空黑块 / 九宫格全空

## 核心判据（先记住这三条）

1. **"模板显示不对" 90% 不是代码被改，而是 `meta_block` 值指到了别的模板。**
2. **后台下拉里的「1号模版」不等于 `meta_block=1`。** 映射常常是错位的（后台 1号 → block 0，后台 2号 → block 1，依此类推）。必须读 controller 源码确认。
3. **每个 case 分支硬编码了读哪张表的哪条 id。** 填错表 = 页面永远空，而代码一行没错。

## 步骤

### 第 0 步：先备份（用户强要求，也为了自证）

```bash
mkdir -p /root/backups/before_template_audit_$(date +%Y%m%d_%H%M%S)
cd /var/www/<site>
mysqldump <db> > /root/backups/.../db.sql
tar czf /root/backups/.../code.tar.gz app public
```

### 第 1 步：证明代码没被改（回答"你是不是改了"）

不要靠记忆辩解，用**字节比对**：

```bash
# 解出初始备份里的同一文件到临时目录，逐个 diff
mkdir -p /tmp/orig && tar xzf /root/backups/<原始备份>/code.tar.gz -C /tmp/orig
for f in app/index/view/template*/index.html; do
  echo "$f $(stat -c%s $f) vs $(stat -c%s /tmp/orig/$f)"
  diff -q "$f" "/tmp/orig/$f" && echo "  identical"
done
```

报告格式：`template 4651/4651 ✅  template-a 20068/20068 ✅ ...` —— 字节数相等 + diff 无输出 = 铁证。

### 第 2 步：读 controller 的 switch/case（这是本 skill 的核心）

```bash
grep -n "meta_block" app/*/controller/*.php
grep -n "findView" -A2 -B2 app/index/controller/Index.php
sed -n '<start>,<end>p' app/index/controller/Index.php   # 把整个 switch 打出来
```

典型形态（务必逐行核对）：

```php
switch ($block) {
  case 0: View::assign('tem', Db::table('s_template')->find(1)); ... View::fetch($this->getTemplateView(1));
  case 1: View::assign('index', Db::table('s_template_a')->find(1)); ... View::fetch($this->getTemplateView(2));
  case 2: ... Db::table('s_template_a')->find(2) ... getTemplateView(3)
  case 3: ... find(3) ... getTemplateView(4)
  case 4: ... find(4) ... getTemplateView(5)
}
```

**注意 `getTemplateView(N)` 的偏移**：`N=1` 常常是通用 `template`，`N=2` 才是 `template-a`，`N=3`→`template-b`。也就是说 `getTemplateView` 的参数和模板名字母序号差 1。别假设。

同时读 `getTemplateView()` 本体确认它返回什么路径。

### 第 3 步：产出映射表，贴给用户看

| meta_block | 后台下拉显示 | 实际模板文件 | 读哪张表 / 哪条 id |
|---|---|---|---|
| 0 | 1号模版 | template | `s_template` id=1 |
| 1 | 1号模版 | template-a | `s_template_a` id=1 |
| 2 | 2号模版 | template-b | `s_template_a` id=2 |

（上表只是示例，实际必须从自己这台机器的源码里读出来。）

若发现某个值（如 `5`）在下拉里**不存在**但源码里有 `case 5`，那是有人（可能就是你）手工 `UPDATE` 塞进去的 —— 后台下拉会显示空白，这就是用户看到"关联页面列表是空白"的直接原因。

### 第 4 步：查当前各页面的实际值

```bash
mysql <db> -e "SELECT meta_id, meta_title, meta_block, meta_home, meta_service FROM s_meta;"
```

对照第 3 步的表 → 指出哪一行的 `meta_block` 指向了非预期模板。

### 第 5 步：改回正确值

```bash
mysql <db> -e "UPDATE s_meta SET meta_block=<正确值> WHERE meta_id=1;"
rm -rf runtime/temp/* runtime/cache/*        # ThinkPHP 模板缓存，不改这个看不到变化
curl -sk -o /tmp/x.html -w "%{http_code} %{size_download}B\n" -H "Host: <域名>" https://127.0.0.1/
```

### 第 6 步：页面空了 → 查 AJAX 接口读了哪张表（第二个大坑）

模板的九宫格/列表常常是 **layui flow + ajax** 异步拉的：

```bash
grep -n "ajax" -A10 app/index/view/template-a/index.html | head -40
# 看到 url: '/Template/getProductList?pid=1'
curl -sk -X POST -H "Host: <域名>" -d "page=1&limit=9" "https://127.0.0.1/Template/getProductList?pid=1"
# 返回 {"code":0,"data":[],...} = 表是空的 或 查错表
grep -n "function getProductList" -A8 app/index/controller/Template.php
```

**⚠️ 最大的坑：表名不一定叫你以为的那个。** 实际遇到过：template-a 读的是 `s_template_a_product`，而不是 `s_template_product`；`s_template_product` 是给 `meta_block=0` 的通用商城模板用的。**两张表都在、都合法，填错了页面就是空，代码完全没错。**

同理 `s_template_nav` 也可能为空，导致九宫格的上层分组不存在。

### 第 7 步：按实际的表结构填数据

先 `SHOW COLUMNS FROM <表>`，再按字段插入。注意：
- 有的表有 `_site`（tinyint，`0`=前台可见，`1`=隐藏）—— **填 1 就永远看不到**，这是另一个静默失效点
- 有 `_sort`（排序）、`_hot`（热门，被单独 `find()` 取）
- `pid` 要等于 ajax 里的 `pid` 参数

```bash
mysql <db> <<'SQL'
INSERT INTO s_template_a_product (template_a_product_pid, template_a_product_title,
  template_a_product_img, template_a_product_describe, template_a_product_sort,
  template_a_product_site, create_time) VALUES
(1,'Bag 01','/static/template-a/img/1.png','',90,0,UNIX_TIMESTAMP()), ...;
SQL
```

### 第 8 步：验证（两层）

```bash
# 层1：HTTP + 字面量
curl -sk -H "Host: <域名>" https://127.0.0.1/ -o /tmp/p.html
grep -c -i null /tmp/p.html
grep -oE "template-a/img/[a-zA-Z0-9._-]+" /tmp/p.html | sort -u
```

**层2：必须用浏览器实际渲染。** layui flow 是 JS 异步的，curl 里永远看不到九宫格图片元素 —— 只能看到模板里的占位容器。用 `browser_navigate` 加个 `?v=随机` 破缓存，再 `browser_vision` 问"九宫格几张图、有没有空黑格"。

加 `?v=` 参数是必须的，否则浏览器/CF 缓存会让你以为没改成功。

## 陷阱清单

| 现象 | 真实原因 | 处置 |
|---|---|---|
| 后台"关联页面"列空白 | `meta_block` 值在下拉映射表里不存在 | 改成下拉里有的值 |
| 用户说"1号模板变了" | 后台 1号模版 ≠ block 1；映射错位 | 读 switch/case 画出真表 |
| 九宫格空黑块 + `null` | ajax 接口返回空 = 填错表 / `_site=1` / sort 未设 | 读接口源码确认表名 |
| curl 有 HTML 但浏览器还是空 | layui flow 异步加载，或者缓存 | `?v=随机` + browser_vision |
| 改了数据页面没动 | ThinkPHP 模板缓存 | `rm -rf runtime/temp/* runtime/cache/*` |
| `null` 还能看到但不影响视觉 | layui flow 的 `end:` 提示文案本身就是 `<p>Null</p>` | 不是 bug，别去"修"它 |
| 新模板大图/九宫格空白 | 新 case 读 `find(2)` 但产品数据都在 `pid=1` | 复制产品行到 pid=2 |
| 新模板按钮点了没反应、也无 JS 报错 | jQuery 加载顺序晚于业务脚本 | 把 jquery `<script>` 提到业务脚本之前 |
| `grep` 搜到设计名但其实是类名 | 厂商 CSS 前缀（如 `#sposp`） | `grep -n` 看上下文确认 |

## 与用户的沟通要点

- 用户问"是不是你改的" → **先给字节比对结论，再解释原因**，不要先说"我觉得应该不是我"。
- 用户是运营不是开发 → 给**表格**，不要给代码片段。
- 用户在意模板的**原版模样** → 原静态站常被保留在 `public/_orig/` 或 `/tmp`，用它做视觉对照。
- 填完数据后必须**主动指出还缺什么**（真实 WhatsApp 号 / IG / TikTok 链接 / 真实产品图），否则用户以为全好了。

## 用户丢来一张截图说"一号模板大概是这样的"（设计不在代码里）

这是高频场景，且和上面的"填数据"完全不同。**先分清两种截图：**

| 截图内容 | 判断 | 做法 |
|---|---|---|
| 就是本站某个现有模板（CSS 类名/文案能对上） | 数据没填 or 映射错了 | 走上面第 2~8 步 |
| 完全是另一套设计（`demo.xxx.com`、品牌导航、大图 CTA…） | **代码里根本没有** | 必须先确认，再新建模板 |

**第 0 步永远是先搜代码，别急着动手：**

```bash
grep -rln "截图里的标志性文案" .            # 例如 "Luxury without Borders"
grep -rln "stylist\|品牌名" --include="*.html" .
```

搜不到 = 这套设计不在你接手的代码包里（可能来自用户看过的别人的演示站）。此时去打开那个 demo 站也常已 404 —— 不要指望它，**直接按截图复刻**。

**注意假阳性**：`grep -l "sposp"` 可能命中，但那只是原厂商的 CSS 类名前缀 `#sposp{...}`，不是那个站。看到命中要 `grep -n` 看上下文，确认是类名还是真内容。

**动手前必须跟用户确认一遍**（复刻是重活，别猜错）：把截图逐区块列表对照现有模板，指出"截图有、现在没有"的区块，然后给选项：A 新建模板复刻 / B 只作参考不改。用户选 A 再干。

### 怎么给这个 switch/case 系统"新增"一个模板（不破坏原有映射）

**绝对不要改 `meta_block` 到不存在的值**（会重演"后台关联页面空白"）。正确姿势是**补全整条链路**，四处都要改：

```bash
cd /var/www/<site>
cp app/index/controller/Index.php /root/Index.php.bak_before_<名字>
# 1) 建目录 + 传文件
mkdir -p app/index/view/template-f
scp index.html root@host:/var/www/<site>/app/index/view/template-f/index.html
```

```php
// 2) getTemplateView() 追加一个 case，指向新目录
case '7': return 'template-f/index'; break;

// 3) findView() 的 switch 末尾追加 case，读一条数据
case 6:
    $jump = $this->forjump($meta['meta_service']);
    View::assign('jump', $jump['jump_url']);
    View::assign('id', $meta['meta_id']);
    View::assign('index', Db::table('s_template_a')->find(2));   // 复用内容表某一行
    View::assign('meta', $this->getMetaForArticle($meta));
    View::assign('Mobile', request()->isMobile());
    return View::fetch($this->getTemplateView(7));
break;
```

```bash
php -l app/index/controller/Index.php    # 4) 语法检查，必须
mysql <db> -e "UPDATE s_template_a SET template_a_1='...',template_a_2='...' WHERE template_a_id=2"
mysql <db> -e "UPDATE s_meta SET meta_block=6 WHERE meta_id=1"   # 5) 切主站过去
rm -rf runtime/temp/* runtime/cache/*
```

**关键：复用已有的 `s_template_a` 行，不要建新表。** 这样后台仍能看到并编辑内容；而且把 `meta_block` 切回原值就能一键回滚，旧模板完全没动。

**别忘了产品数据挂在哪个 pid**：新 case 读 `find(2)`，前端 ajax 就是 `pid=2`。之前的 9 条产品在 `pid=1` 下 → 大图空白。要么改 ajax 的 pid，要么 `INSERT ... SELECT` 复制一份到 pid=2：

```sql
INSERT INTO s_template_a_product (template_a_product_pid, template_a_product_title,
  template_a_product_img, template_a_product_describe, template_a_product_sort,
  template_a_product_site, create_time)
SELECT 2, template_a_product_title, template_a_product_img, template_a_product_describe,
       template_a_product_sort, 0, UNIX_TIMESTAMP()
FROM s_template_a_product WHERE template_a_product_pid = 1;
```

**php 模板里的默认值写法**：`{$index.template_a_1|default='Luxury without Borders'}` 可以在数据为空时不显示空白。JS 里嵌入模板变量用引号包住：`var WA_LINK = "{$index.template_a_6|default=''}";` —— 数据为空时得到空字符串而不是 `undefined` 报错。

**jQuery 顺序**：这类老模板用 `$` 写业务 JS，必须把 `<script src=".../jquery.min.js">` 放在业务 `<script>` **之前**。写反了整页交互静默失效（无报错，最难查）。

## 判断"该填数据"还是"该自建模板"（重要）

老站的模板常常是**代码完整、数据库全 NULL 的半成品**（外包交付常态）。先验证：

```bash
grep -A6 "INSERT INTO \`s_template_a\`" /root/backups/<原始备份>/db.sql | head
```

如果**原始备份里就是 NULL**，说明厂商从没配过数据 → 正确做法是**把数据填进原模板**，而不是自己另写一个 `template-e`。自建模板会让后台下拉映射失效、用户认不出、并且引入"我是不是被改了"的信任危机。**不要为了绕开空数据而新建模板。**
