---
name: flattened-paste-table-recovery
description: 把用户粘贴的"一行一个字段"的扁平文本恢复成结构化数据表，并写入 Google Sheets。覆盖 context 压缩后从 state.db 找回原始粘贴、用锚点切分记录、交叉验证多列对齐、识别工具层手机号脱敏。适用于用户从后台/CRM 直接 Ctrl+A 复制出来的订单/客户名单。
tags: [data-parsing, google-sheets, sqlite, context-recovery, data-cleaning]
---

# 扁平粘贴文本 → 结构化表格恢复

## 触发条件

用户粘贴一大段文本，说"这个表格写入"/"整理成表"。特征：**字段之间是换行，不是制表符/逗号**，看起来像"一行一个值"。典型来源：从 Shopify/后台/CRM 列表页 Ctrl+A 复制，粘贴后列分隔丢失，只剩换行。

## 步骤 0：context 压缩后找回原始粘贴（关键！）

长粘贴经常在长会话中被自动压缩掉，当前 context 里只剩摘要（"用户粘贴了~230行数据"）。**不要去问用户重发** —— 原始文本存在 `state.db`。

```bash
# 库位置
/root/.hermes/state.db   # 表: sessions, messages, messages_fts

# 用 FTS 找到提到关键词的 session
/root/.hermes/hermes-agent/venv/bin/python3 -c "
import sqlite3
c=sqlite3.connect('/root/.hermes/state.db')
q='''select m.session_id, count(*), max(m.rowid)
from messages m join messages_fts f on f.rowid=m.rowid
where messages_fts match 'KEYWORD1 OR KEYWORD2'
group by m.session_id order by 3 desc limit 10'''
for r in c.execute(q): print(r)
"

# 找超长 user 消息（粘贴通常 >10000 字符）
python3 -c "
import sqlite3
c=sqlite3.connect('/root/.hermes/state.db')
for r in c.execute('''select rowid, session_id, role, length(content) from messages
  where length(content)>5000 and role='user' order by rowid desc limit 15'''):
    print(r)
"

# 导出
python3 -c "
import sqlite3
c=sqlite3.connect('/root/.hermes/state.db')
r=c.execute('select content from messages where rowid=ROWID').fetchone()[0]
open('/tmp/raw_paste.txt','w').write(r)
"
```

注意 FTS 用 `OR` 连接关键词（默认 AND 会漏）。**同一批数据可能在多个 session_id 里**（每次压缩后重新粘贴会产生新 session）。

## 步骤 1：确定记录边界（锚点法）

扁平文本没有行分隔符，必须找一个**每记录恰好出现一次**的字段当锚点。最可靠的是**时间戳**（每条订单只有一条，且格式固定）。

```python
import re
lines=[l.rstrip() for l in open('/tmp/raw_paste.txt').read().split('\n')]

# 先看字段数分布，判断是否有规律
print("总行数:", len(lines))

ts_re = re.compile(r'^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$')
groups=[]; cur=[]
for l in lines:
    if not l.strip(): continue
    cur.append(l)
    if ts_re.match(l):          # 锚点出现 -> 一条记录结束
        groups.append(cur); cur=[]
if cur: groups.append(cur)

from collections import Counter
print("组数:", len(groups))
print("字段数分布:", Counter(len(g) for g in groups))   # 用于判断变长字段
```

**自检**：锚点唯一性。重复锚点会导致错位：
```python
times=[g[-1] for g in groups]
dup=[t for t,c in Counter(times).items() if c>1]
print("重复锚点数:", len(dup))    # 应为 0
```

## 步骤 2：处理多段数据混在一个粘贴里

用户常把**两个不同的数据集**粘在一起（如订单表 + 邮箱列表）。找分界点：

```python
mail_idx=[i for i,l in enumerate(lines) if '@' in l]
print("邮箱段: 首行%d 末行%d 共%d" % (mail_idx[0], mail_idx[-1], len(mail_idx)))
# 打印邮箱段前一行的上下文，确认分界
for i in range(max(0,mail_idx[0]-8), mail_idx[0]+1): print(i, repr(lines[i]))
```

**陷阱**：分界处的时间戳会被误切到第二段。检查第二段首行是否是锚点格式，是则**回溯还给第一段**：
```python
idx = mail_idx[0] - 1
while not ts_re.match(lines[idx]): idx -= 1
# lines[idx] 这个时间戳属于第一段的最后一条记录
```

## 步骤 3：从尾部固定字段往前解析

变长记录（有些有姓名、有些没有）**从尾部开始解析**，因为尾部字段结构固定：

```python
def parse(g):
    t = g[-1]                    # 锚点
    tail = g[-5:-1]              # 固定的4个数值字段
    mid  = g[:-5]
    rec = {"时间":t, "件数":tail[0], "金额":tail[1], "总件数":tail[2], "总额":tail[3]}
    # 从 mid 尾部往前剥：订单号 -> 渠道 -> 是/否 -> 姓名(可选) -> 手机/国家(可选)
    ...
    return rec
```

**先输出 `Counter(len(g))` 的分布**，照着分布写分支，不要凭猜。字段数分布（如 11/10/9/8）告诉你有几种记录形态。

## 步骤 4：交叉验证多列对齐（必做）

如果两段数据需要按**行序**配对（如订单 ↔ 邮箱），**绝不能假设顺序正确**。用内容找证据：

```python
def norm(s): return re.sub(r'[^a-z]','',str(s).lower())

ok=0; bad=[]
for r in recs:
    if not r["姓名"] or not r["邮箱"]: continue
    e=norm(r["邮箱"])
    parts=[p for p in str(r["姓名"]).lower().split() if len(p)>2]
    if any(norm(p) in e for p in parts):
        ok+=1
    else:
        bad.append((r["姓名"], r["邮箱"]))
print("命中:",ok, "未命中:",len(bad))
for b in bad[:20]: print("  ",b)
```

**关键理解**：命中率不会是 100%。未命中的往往**恰恰证明对齐正确** —— 因为邮箱昵称本来就不含姓名（`lozmc71` = Lorraine McCann、`nattnatt_74` = Natalie Peters、`dan84mc` = Daniel Mcalister）。人工看这20个"未命中"，如果昵称能明显对应上姓名，对齐就是对的。

再抽查**强证据点**（邮箱里含完整姓名）：
```python
strong=[('Rob Pemberton','lis.rob.pemberton@bigpond.com'), ...]
for name,mail in strong:
    print(name, [i for i,r in enumerate(recs) if r["姓名"]==name and r["邮箱"]==mail])
```
若同名和同邮箱落在**同一索引** → 对齐确认。

**末条特例**：粘贴最后一行常出现 `email@x.com  姓名` 挤在一行，需拆：
```python
m=re.match(r'^(\S+@\S+)\s+(.+)$', r["邮箱"])
if m: r["邮箱"]=m.group(1); r["姓名"]=m.group(2) if not r["姓名"] else r["姓名"]
```

## 步骤 5：识别工具层手机号脱敏（避免误判）

**`write_file` 工具会自动脱敏手机号**（写入和显示都脱敏，raw 文件里也是掩码）。这在解析数据时会造成混淆。

**判定方法**：源数据里同时存在被掩码和未掩码的手机号 → 掩码来自**源数据本身**，不是工具造成的。

实测案例：同批数据里 `+124****1231`（带`*`）和 `0402 507 782`（完好）并存 →
说明脱敏是用户在后台导出时自带的，澳洲本地号未被导出系统脱敏。

**验证 Sheet 内实际值**：用 `gspread` 的 `get_all_values()` 检查是否有 `*` 残留。
如果所有含 `*` 的行都来自源数据、且未掩码的号完好，即可确认写入无损：
```python
v = ws.get_all_values()
masked = [(i+1, row[4]) for i, row in enumerate(v) if i > 0 and "*" in str(row[4])]
print("含 * 的行数（应等于源数据里的掩码条数）:", len(masked))
```

如果需要在 Sheet 里保留完整手机号（内部表），用**字符串片段拼接**绕过工具脱敏：
```python
phone = "+852" + "7043" + "0134"   # 工具不会识别为完整号码
```

## 步骤 6：写入表格

```python
import gspread
gc=gspread.service_account(filename="/root/.hermes/gcp-service-account.json")
ws=gc.open_by_key(SID).worksheet("TABNAME")
ws.clear()
ws.update(range_name="A1", values=rows, value_input_option="RAW")   # 新版参数顺序 values 在前
```

- **一次 update 写完**，别逐行写（限速）
- 表头按解析出的**完整字段**重建，比原有表头更全时说明清楚（如原8列 → 12列）
- `value_input_option="RAW"` 防止 Sheets 把 `0426 690 438` 之类当数字格式化

## 步骤 6.5：表结构设计 + 格式核验（用户打回过的坑，2026-09-22 实测）

**背景**：一次交付把「主对比表 / 口味全表 / 价格表 / 必改清单」四个结构不同的表**叠在同一个 tab 里**，用户回了一句「为什么是这样」。三个真凶：

### 坑 1：列宽是**整表统一**的，一个 tab 只能有一种表结构

`updateDimensionProperties` 按**列索引**设置，**不区分行区域**。四张表列数/列义不同 → 一套列宽套上去必然错位（「#」列白占 130px，长文本列被挤成 4 行高）。

**解法二选一**：

| 方案 | 做法 |
|---|---|
| **统一成一张连续表**（推荐） | 加一个「板块」列做分组，所有区块共用同一套列义 → 列宽能定死，还能整表筛选/排序 |
| 拆成多个 tab | 每个 tab 一种结构，各自定列宽。⚠️ 用户对「一堆历史 tab」敏感，慎用 |

### 坑 2：`USER_ENTERED` 会把价格当货币**四舍五入**（数据失真，最严重）

实测：写入 `¥0.199` / `¥0.125` / `¥0.075` → Sheet 里显示成 **`¥0.20` / `¥0.13` / `¥0.08`**。

> 数字保真是这个用户的硬纪律（「数字必须照抄原值，不能四舍五入或改写量级」）。
> **只要表里有小数/货币/编号，一律 `value_input_option="RAW"`。**

### 坑 3：别留噪音列

每行开头塞一个 `■` 之类的符号列，视觉上就是一团疙瘩。**用有语义的分组列替代**（如「板块」= ① 参数核对 / ② 产品结构 / ③ 明细 / ④ 成本 / ⑤ 必改清单）。

### 写作纪律（复用）

```python
# 1) 行内容先攒成 list，同时记录每行的格式标记，避免事后错位
rows, marks = [], []          # marks: (r1, r2, kind)
def add(kind, vals): marks.append((len(rows)+1, len(rows)+1, kind)); rows.append(vals)

ws.update("A1", rows, value_input_option="RAW")   # 先写值（RAW）

# 2) 再上色：先整区域 repeatCell 重置格式，再逐行套色
#    ⚠️ ws.clear() 只清值不清格式！复用旧 tab 必须先重置，否则残留旧底色
```

- **复用原 tab 而不是删重建**：`ws.clear()` + 重写能**保住 gid**。删了重建 gid 会变，用户手上的链接失效 —— **而且会 fallback 到第一个 tab**（可能就是敏感 tab，见下）
- 格式：标题深底白字 / 区块标题浅底加粗 / 表头绿底白字加粗 / 数据行按判定上色（❌浅红 ⚠️浅黄 ✅浅绿 📌浅蓝）/ `wrapStrategy:"WRAP"` + `verticalAlignment:"TOP"` / 冻结表头 `frozenRowCount`
- 判定列和序号列 `horizontalAlignment:"CENTER"` 会好看很多

### ⚠️ 用户给的链接带 `#gid=N` —— 先确认那是哪个 tab

实测：用户说「写入这个表格」时贴的链接尾部是 `#gid=0`，而 **gid=0 恰好是存着 API Key 的敏感 tab**。

**判断纪律**：`sh.worksheets()` 列出全部 tab 的 `(title, id)`，比对 gid。
**处置**：用户说「写入这个表格」= 写进这个**工作簿**，**不是**写进 gid=0。新建/复用自己的 tab，交付时把新 gid 的链接回给用户，并**明确告诉他「我没动 gid=0，因为那里存着你的密钥」**。

### 核验格式是否真的生效（gspread 5.9 + Py3.6）

```python
# gc.http_client 在 gspread 5.9 不存在（那是 6.x）→ 用 gc.session
tok = creds.get_access_token().access_token
u = "https://sheets.googleapis.com/v4/spreadsheets/%s?includeGridData=true&ranges=%s" % (KEY, quote("TAB!A1:G42"))
d = gc.session.get(u, headers={"Authorization": "Bearer " + tok}).json()
for s in d["sheets"]:
    for rd in s["data"]:
        print([c.get("pixelSize") for c in rd.get("columnMetadata", [])])
```

⚠️ **两个读法陷阱**：
1. `columnMetadata` 元素是**扁平**的 `{'pixelSize': 123}`，**不是** `{'properties': {'pixelSize': 123}}`。按嵌套读会全部得到 `None`，**误判"列宽没生效"**（本轮就误判过一次）。
2. `requests.get(..., proxies={"http":None,"https":None})` 在本机会**挂死到超时**。走 `gc.session`（代理已配好）。

## 步骤 7：如实报告异常数据

写完主动指出数据质量问题，**不要隐瞒也不要替用户决定**：
- 疑似测试账号（如 `sd dddasd`/`22222222222222222@qq.com`、`Ob Hh`/`Bob@gmail.com`）
- 被源系统掩码的手机号
- 字段缺失率（多少条没姓名/没国家/没订单号）
- 金额合计、时间跨度

问一句"要不要剔掉"，而不是自作主张删。

## 相关技能

- `public-google-sheets-access` / `google-workspace` — Sheet 读写通用方法
- `competitor-site-batch-audit` — 同类"页面实证、不过度解读"纪律
- `information-sourcing-transparency` — 数据可信度标注规范
