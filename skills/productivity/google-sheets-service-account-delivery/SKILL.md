---
name: google-sheets-service-account-delivery
description: 用 Service Account 把数据交付到 Google Sheets（用户说"建个 Google 表"/"写进表格"/"导出到表格"/"把 xlsx 搞进表格"时用）。核心红线：该 GCP 项目的 Drive API 未启用，gspread 的 create()/share() 必 403，所以只能写进用户已有权限的工作簿并新建 tab 或往既有表追加行。含 gspread 5.9 + Python 3.6 的写法、幂等去重追加、=IMAGE() 在本机必然 #REF! 的实测结论与降级方案（HYPERLINK/Drive 原生导入）、xlsx 带图带合并单元格的完整搬运管线（openpyxl 抽取 → JSON → gspread 写入 → 版式一次 batch）、图床选型、RAW/USER_ENTERED 取舍、gid 纪律、读取回验、加密凭据类表格的脱敏规范。
tags: [google-sheets, gspread, service-account, drive-api, data-delivery, google-api, xlsx-conversion, images]
difficulty: intermediate
---

# Google Sheets 交付（Service Account 方案）

## 触发条件

用户说「建个 Google 表出来」「写进那个表」「导出到表格」「整理成表」，且本机已有 Service Account 凭据。

⚠️ 本机**没有**用户 OAuth 流程，也**不走** `google-workspace` 技能的 `gws` CLI —— 那条路要用户花 5 分钟配 OAuth。本方案零用户操作。

## 凭据与环境（固定事实）

| 项 | 值 |
|:---|:---|
| SA 密钥 | `/root/.hermes/gcp-service-account.json` |
| SA 邮箱 | `sheets-agent-133@psychic-timing-475113-f6.iam.gserviceaccount.com` |
| 项目 | `psychic-timing-475113-f6` |
| Python | **`/usr/bin/python3`（3.6）** —— gspread 5.9 装在这里 |
| 用户主力工作簿 | `1tl8y7GJemuH8nnzyKi5qZ_TjCOw0EY57FSszbV_RNsw`（`hermes agent ins监控表`） |
| 服务器/节点表 | `1tbckJUvL4oEtHkWcE8waMWyf3aAh4nGI0kjJ06bVyU0`（`socks5和vless存放表格`，**用户自建并共享给 SA**）。⚠️ **表头归用户所有、随时会变**：2026-09-27 初版 11 列，之后用户在中间插了「3x-ui地址/账号/密码」三列 → 变 **14 列**。**每次写入前必须读第 1 行**，绝不能记住列数或列位 |

Google 访问走本机代理（环境变量 `HTTP_PROXY=http://127.0.0.1:10809` 已设，gspread/requests 自动用）。偶发抖动（Xray→Google）**重试即可**，不是代码问题。

```python
import gspread
from google.oauth2.service_account import Credentials
creds = Credentials.from_service_account_file(
    "/root/.hermes/gcp-service-account.json",
    scopes=["https://www.googleapis.com/auth/spreadsheets"])
gc = gspread.authorize(creds)
```

## 🔴 红线一：不能新建表，也不能设共享（Drive API 未启用）

**实测报错（2026-09-27）**：

```
gspread.exceptions.APIError: {'code': 403,
 'message': 'Google Drive API has not been used in project 953436372405 before or it is disabled',
 'reason': 'accessNotConfigured', 'status': 'PERMISSION_DENIED'}
```

原因：`gc.create()` 内部 POST 的是 **Drive API v3**（`gspread/client.py` → `DRIVE_FILES_API_V3_URL`），`sh.share()` 同理。
Sheets API 本身能用（所以读写已有表完全正常），**只是建表/共享这一步是 Drive API**。

> 补充：Sheets API 的 `spreadsheets.create` 严格来说不需要 Drive API，但建出来的表落在 **SA 自己的 Drive** 里，
> 依然**无法共享给用户**（`permissions.create` 属 Drive API）→ 用户打不开，等于白建。**别走这条。**

### 正确做法：写进用户已有权限的工作簿 + 新建 tab

```python
sh = gc.open_by_key("1tl8y7GJemuH8nnzyKi5qZ_TjCOw0EY57FSszbV_RNsw")
ws = sh.add_worksheet(title="节点清单", rows=40, cols=len(HEAD))
ws.update("A1", ROWS, value_input_option="RAW")
gid = ws.id
print("https://docs.google.com/spreadsheets/d/%s/edit#gid=%s" % (sh.id, gid))
```

交付时**把带 `#gid=` 的链接回给用户**，他点开直接落到新 tab。

### 用户若要「独立的新表」，只有两条路（都需他动手，30 秒）

1. 去 GCP 控制台给项目 `psychic-timing-475113-f6` 开启 **Google Drive API** → 之后可建独立表并自动共享
2. 他自己建一张空白表，**分享给上面那个 SA 邮箱（给编辑权）** → 我再往里写

主动把这两条说清楚，别默默交付一个他打不开的表。

### 诊断「没共享」：两个状态码交叉判定（2026-09-29 实战）

| gspread `open_by_key` | 公开 CSV 导出 | 结论 |
|:---|:---|:---|
| `403 PERMISSION_DENIED` | `401` | 表私有，且**没共享给 SA** → 阻塞，要用户动手 |
| `403` | `200` | 表是「知道链接可看」，但 SA 仍无权限 → 同样要用户共享 |

```bash
curl -s -o /tmp/x.csv -w "http=%{http_code}\n" \
  "https://docs.google.com/spreadsheets/d/$SID/export?format=csv&gid=0"
```

⚠️ `401` 返回的是 Google 登录页 HTML（~9KB，`<!DOCTYPE html>` 开头），**别当数据解析**。
两个都拿到就等于确诊，可以直接向用户要共享，不用再猜。

**顺带**：用户一开始只给链接不给权限是很常见的。别反复试，一次就确诊、一次就要权限。

### 交给用户的共享话术（实测有效，直接抄）

> 打开表 → 右上角「共享」→ 粘贴这个邮箱 → 权限选 **「编辑者」** → 发送
> ⚠️ 粘贴后**要按回车让它变成蓝色联系人标签**，直接点发送有时不生效
> ⚠️ **别勾「通知对方」** —— 这是机器人邮箱，不看邮件
> ⚠️ 别选「查看者」，否则写不进去

**同时把完整内容在聊天里先给一份**，别让他共享完才第一次看到东西 —— 用户要的是"能照着发"。

### 计划变更要重写表时：清旧行 + 把腾空行格式刷回白

需求会变（真实案例：7 条计划 → 用户改成自己剪的 4 条）：

```python
hdr = [h.strip() for h in ws.row_values(1)]
assert hdr[:4] == HEADERS, "表头被改过，停手人工确认"   # 对不上就停，别硬写
ws.batch_clear(["A2:D200"])                            # 只清数据区，保留表头与 gid
ws.update("A2", ROWS, value_input_option="RAW")
n = len(ROWS) + 1
# 行数变少 → 原来刷过底色的空行必须刷回白，否则表格看起来"底下还有内容"
sh.batch_update({"requests": [{"repeatCell": {
    "range": {"sheetId": gid, "startRowIndex": n, "endRowIndex": 20},
    "cell": {"userEnteredFormat": {"backgroundColor": {"red": 1, "green": 1, "blue": 1}}},
    "fields": "userEnteredFormat.backgroundColor"}}]})
```

### 预检：5 秒判权限，别先写一堆代码再撞 403

用户丢来一个新表链接时，**先跑这一句**：

```bash
curl -s -o /tmp/t.csv -w "http=%{http_code} size=%{size_download}\n" \
  "https://docs.google.com/spreadsheets/d/<SID>/export?format=csv&gid=0"
```

| 返回 | 含义 | 下一步 |
|:---|:---|:---|
| `200` + CSV 内容 | 公开表 | 读得到；写还是要 SA 权限 |
| **`401` + HTML 登录页** | **非公开，且没共享给 SA** | 直接找用户要共享，别去试 gspread |
| `403` + HTML 权限页 | 同上（另一种表现） | 同上 |
| gspread 抛 `403 The caller does not have permission` | SA 无权限，确认无疑 | 抛阻塞项给用户 |

⚠️ 注意这里 **401 ≠ 表不存在**，而是"匿名读不了"。别误报成"表被删了"。

### 抛阻塞项时的正确姿势（2026-09-29）
既然表写不进去，**别让用户干等**：把要写的内容在聊天里先给全（哪怕只是速览表），
同时把「共享给 `sheets-agent-133@psychic-timing-475113-f6.iam.gserviceaccount.com`（编辑者）」当**一句话阻塞项**顶到最前面。
用户的表是新表时这几乎必然发生 —— 他建完表就发链接，不会想到要共享。

## 🔴 红线二：写入前的表结构纪律

| 纪律 | 说明 |
|:---|:---|
| **一次 `ws.update` 写完** | 逐行写会被限速；把二维 list 攒好一次提交 |
| **`value_input_option="RAW"`** | 只要表里有小数/价格/编号/长数字就用 RAW，否则 Sheets 会四舍五入（`¥0.199` → `¥0.20`）。数字保真是这个用户的硬纪律 |
| **横向宽表** | 用户偏好「字段为列、记录为行」的宽表布局 |
| **复用 tab 而非删重建** | `ws.clear()` + 重写能保住 gid；删了重建 **gid 会变 → 用户手上的链接失效，且会 fallback 到第一个 tab**（可能是有敏感数据的 tab） |
| **先确认 gid 指向哪个 tab** | 用户给的链接带 `#gid=N` 时，先 `sh.worksheets()` 比对 `(title, id)`，别把数据写进存着密钥的 tab |

### 🔴 红线二·补二：往「中间插行」而不是覆盖（表尾挂着说明区时，2026-09-29 实战）

用户的表常在**数据区下面挂一块「说明」区**（图例/口径/注意事项/变更记录）。
要追加新内容时，直接往数据区最后一行下面写会**顶进说明区**；整体覆盖写又会毁掉他的说明。

**正解：用 `insertDimension` 在说明区之前插空行** → 说明区整体下移，内容一行不丢。

```python
colA = ws.col_values(1)
note_row = next(i for i, v in enumerate(colA, 1) if v.strip() == "说明")   # 先定位说明区起点
N = len(NEW_ROWS)

sh.batch_update({"requests": [{"insertDimension": {
    "range": {"sheetId": gid, "dimension": "ROWS",
              "startIndex": note_row - 1, "endIndex": note_row - 1 + N + 1},  # +1 = 数据与说明间留一空行
    "inheritFromBefore": False}}]})          # False：新行不继承上一行的底色/格式

ws.update("A%d:G%d" % (note_row, note_row + N - 1), ROWS, value_input_option="RAW")
```

| 要点 | 说明 |
|:---|:---|
| **`inheritFromBefore: False`** | 否则新行会继承上一行背景色（说明区常刷了底色 → 新数据行也带色） |
| **多插 1 行** | 数据区与说明区之间留一空行，视觉上仍是两块 |
| **插完必须回验** | 读 `A<note_row>` 起十几行，确认「说明」标题还在、原条目一条没丢 |
| **往说明区追加条目** | 不必插行：找 col A 最后一个非空行号 +1，直接 `update` 即可 |
| **别用 `values.append`** | 它按"表里最后有内容的行"往下找，**会插进说明区中间** |

**写含 `+86…` / `+1 605…` 这类以 `+` 开头的列**：`USER_ENTERED` 会当公式解析报错 →
这类行**一律 `RAW`**（本技能红线二已述，实测再次踩到，必查）。

### 🔴 红线二·补：写入必须「按表头名定位」，绝不硬编码列位（2026-09-27 真实错位事故）

用户自建的表，**表头是他的地盘** —— 他会在中间插列、改列名、调顺序。硬编码列号的代码一写就错位。

**事故经过**：节点表原本 11 列，脚本按 `A..K` 固定写入。用户在中间插了「3x-ui地址/账号/密码」三列后重跑，
结果整行**右移 3 格**：`vless链接` 落进了「3x-ui地址」列、`二维码公式` 落进「3x-ui账号」列、
`socks密码` 落进「socks ip」列 —— 表看着有数据，其实全是错位的。

**正确写法**：每次写入前读第 1 行建映射，按名字取值、按名字回填。

```python
hdr = ws.row_values(1)                                  # 用户随时会改这一行
idx = {h.strip(): i for i, h in enumerate(hdr)}          # 列名 -> 0-based 下标

# 按表头顺序拼整行，表里没有的字段留空、表里多的列也不会被挤掉
def build(vals):
    return [vals.get(h.strip(), "") for h in hdr]

ws.update("A2", [build({"服务器国别": "美国 · 洛杉矶", "服务器IP地址": "1.2.3.4"})],
          value_input_option="USER_ENTERED")

# 公式要引用的列也必须查出来，不能写死 F
vless_col = gspread.utils.rowcol_to_a1(1, idx["vless节点代码"] + 1).rstrip("1")
row_range = "=IMAGE(\"...&data=\"&ENCODEURL(%s%d))" % (vless_col, rownum)
```

| 纪律 | 说明 |
|:---|:---|
| 写入前**必读第 1 行** | 哪怕「昨天刚确认过」也要读 —— 用户可能就在这半小时里插了列 |
| 缺字段宁可留空 | 用 `vals.get(name, "")`，**不要**因为少一列就截断整行 |
| 公式引用列要动态算 | `rowcol_to_a1(1, idx["列名"]+1)` |
| 错位了怎么修 | 读回整行 → 按表头名重建 → 整行 `update` 覆盖；顺手把同表其他行也扫一遍 |

### 🔴 红线二·补二：表底有「说明区」时，追加行必须 insertDimension，不能往第一个空行写

用户的排期表/清单表**常在数据区下面挂一个「说明区」**（图例、口径、注意事项），中间隔一个空行。
这时表格长这样：

```
1  表头
2..N  数据行
N+1   空行（分隔）
N+2  「说明」← 说明区起始
N+3..  说明条目
```

**❌ 错法**：直接往第一个空行（N+1）写 → 新数据和说明区粘在一起，下次再追加就分不清了。
**✅ 对法**：在说明区**之前**插入行，把说明区整体下移。说明区内容一行不丢（用户通常会检查这个）。

```python
# 1) 先扫 A 列找到说明区的哨兵行（不要硬编码行号，用户随时会加/删行）
colA = ws.col_values(1)
note_row = next(i for i, v in enumerate(colA, 1) if v.strip() == "说明")

# 2) 在说明区前插入 N+1 行（N 条新数据 + 1 行分隔空行）
sh.batch_update({"requests": [{"insertDimension": {
    "range": {"sheetId": gid, "dimension": "ROWS",
              "startIndex": note_row - 1, "endIndex": note_row - 1 + N + 1},
    "inheritFromBefore": False}}]})   # ⚠️ False：别把上面的说明格式带下来

# 3) 写入新行（起始行 = 原 note_row）
ws.update("A%d:G%d" % (note_row, note_row + N - 1), ROWS, value_input_option="RAW")

# 4) 若要在说明区追加新条目：找 A 列最后一个非空行，往下写
colA2 = ws.col_values(1)
last = max(i for i, v in enumerate(colA2, 1) if v.strip())
ws.update("A%d:B%d" % (last + 1, last + 1), [[标题, 说明]], value_input_option="RAW")
```

| 纪律 | 说明 |
|:---|:---|
| `inheritFromBefore: False` | 否则新行会继承上方行的格式（底色/加粗），看着像"旧数据" |
| **插入后立刻写**，别先做别的写操作 | 行号已位移，中间再插一次就错位 |
| 🔴 **插 N+1 行（数据 N 行 + 1 分隔空行）后，`update` 范围只覆盖 N 行数据** | 实测翻车：插了 5 行（1 空 + 4 数据），却把\"空行+4 数据\"共 5 行的 block 写进 `A22:H25`（4 行）→ 400 `tried writing to row [26]`。正解：`block` 只放 4 行数据，空行靠插入时已产生的空行自然分隔，别把分隔空行算进 update 的 values |
| 回验时**同时打印说明区** | 确认说明条目一条没丢（用户会看） |
| **顺手补一条说明** | 用户表底的说明区就是他的 changelog。加了新批次就写清「这批是什么/为什么这么改」，别让他一周后自己猜 |

### ⚠️ 文案单元格一定用 RAW（`+` 开头会被当公式）

追加**配文/文案**类单元格时，正文里常含电话号行，形如：

```
Or message us on WhatsApp:
+1 605 900 2846
```

`USER_ENTERED` 会把 `+1 605 900 2846` 当公式解析而**报错或改写**。
这类列**一律 `value_input_option="RAW"`**，写完用 `value_render_option="FORMULA"` 读回，断言 `'+1 605 900 2846' in cell` 才算过。

### ⚠️ 读配额 60 次/分钟 —— 别在循环里逐行 `row_values()`（2026-10-11 实测翻车）

```
429 RESOURCE_EXHAUSTED: Quota exceeded for quota metric 'Read requests'
... quota_limit_value: 60, 'ReadRequestsPerMinutePerUser'
```

为了「列一下每行是什么」而写 `for i in range(...): ws.row_values(i)` = **每行一次 API 调用**，
扫 30 行就撞爆 60/min 上限（尤其在刚做过多次读写之后）。

```python
# ❌ 逐行 = N 次请求
for r in range(2, 60):
    print(ws.row_values(r))

# ✅ 一次拿整个区间，本地切片
data = ws.get("A1:H60")                      # 1 次请求
for i, row in enumerate(data, 1):
    if any(str(c).strip() for c in row):
        print(i, "|", row[0], "|", row[1])

# ✅ 回验同理：一次 get，别循环
data = ws.get("A31:H40", value_render_option="FORMULA")
```

配额按**分钟**滑动，撞上了就等 60 秒再重试（不是代码问题）。

### 验收入库：读取回验（必做）

写完**读一次**再回复用户，防止「写了个空壳」：

```python
vals = ws.get("A1:M11")
print("行数:", len(vals))
for r in vals: print(" | ".join(str(c)[:32] for c in r))
```

回验能同时抓出：写入失败、行错位、格式被 Sheets 改写。

### ⚠️ `batch_update` 的 fields 掩码：逗号分割会被当成**两个根路径**

```python
# ❌ 报 400: Invalid requests[4].repeatCell: Invalid field: horizontal_alignment
"fields": "userEnteredFormat.backgroundColor,horizontalAlignment"
```
逗号在这里是**字段掩码顶层分隔符**，所以它被解析成两条路径：
`userEnteredFormat.backgroundColor` 和 `horizontalAlignment` —— 后者不是 `CellData` 的字段 → 400。
（Google 报错里会把它规范化成 snake_case，所以看到 `horizontal_alignment` 别懵。）

```python
# ✅ 两种写法都对
"fields": "userEnteredFormat(backgroundColor,horizontalAlignment)"      # 括号：推荐，短
"fields": "userEnteredFormat.backgroundColor,userEnteredFormat.horizontalAlignment"
```
**同一个掩码里塞多个字段一律用括号形式**，最不容易错。

### 格式（可选，一次 batch_update）

```python
sh.batch_update({"requests": [
  {"repeatCell": {"range": {"sheetId": gid, "startRowIndex": 0, "endRowIndex": 1},
    "cell": {"userEnteredFormat": {"textFormat": {"bold": True},
             "backgroundColor": {"red": .93, "green": .93, "blue": .93}}},
    "fields": "userEnteredFormat(textFormat,backgroundColor)"}},
  {"updateSheetProperties": {"properties": {"sheetId": gid,
     "gridProperties": {"frozenRowCount": 1}}, "fields": "gridProperties.frozenRowCount"}}]})
```

## 技巧：往用户既有表「追加行」（去重 / 扩容 / 二维码）

用户自建的表往往已有固定表头，只需往下追加。要点（2026-09-27 实战）：

```python
ws = sh.worksheets()[0]
col_key = ws.col_values(3)                        # 挑一列当去重键（例：IP）
existing = set(v.strip() for v in col_key[1:] if v.strip())
next_row = len(col_key) + 1 if col_key else 2     # 空表时数据从第 2 行开始
if key in existing: 跳过                            # 幂等：重复跑不会塞重复行
if ws.row_count < next_row + len(rows):           # 行数不够必须先扩容
    ws.add_rows(next_row + len(rows) - ws.row_count + 5)
ws.update("A%d" % next_row, rows, value_input_option="USER_ENTERED")
```

**幂等去重是刚需** —— 批量任务会被重跑，没有去重就会写出重复行。

### ⚠️ `RAW` vs `USER_ENTERED`：要写公式就只能 USER_ENTERED

红线二说「数字保真用 RAW」，但 **RAW 会把 `=IMAGE(...)` 当纯文本存进去，公式不生效**。
同一张表里既要保真数字又要公式 → 用 `USER_ENTERED`，然后**靠读取回验确认数字没被改写**。
另注意：`USER_ENTERED` 下形如 `+86 138...` 的字符串可能被当公式解析报错，这类列要单独处理。

### 单元格里放二维码（不用 Drive API、不用手动贴图）

Sheets API **没有**插入图片的能力（只能走 Drive/UI 手动）。唯一纯 API 的路子是 `IMAGE()` + 公开图片 URL：

```
=IMAGE("https://api.qrserver.com/v1/create-qr-code/?size=300x300&data="&ENCODEURL(F2))
```

| 要点 | 说明 |
|:---|:---|
| 用 `ENCODEURL(单元格)` 引用同表数据 | **改了源单元格，二维码自动跟着变**，不用重贴图 —— 用户后面改链接不会失效 |
| 必须 `USER_ENTERED` | 否则存成纯文本 |
| 行高要放大 | 否则二维码显示不出来：`{"updateDimensionProperties": {"range": {"sheetId": gid, "dimension": "ROWS", "startIndex": n-1, "endIndex": n}, "properties": {"pixelSize": 160}, "fields": "pixelSize"}}` |
| **`=IMAGE()` 一律 #REF!** | 任何公开图床都不行，写在表里用户也清不掉 | 降级 `HYPERLINK`，或让用户启用 Drive API 走原生 Sheet 导入（见下节） |
| 第三方服务会看到被编码的内容 | 这里是节点链接（≈访问凭据）。交付时**主动说明**「二维码走的是 api.qrserver.com，链接会经过它」，并给用户「介意就清空 G 列」的选项 —— 别默默用 |

### 回验要换 render option（默认看不到公式）

```python
ws.get("A1:K3", value_render_option="FORMULA")          # 公式本体，确认存成了公式
ws.get("A1:K3", value_render_option="FORMATTED_VALUE")  # 显示值，确认数字没被改写
```

配套可复用脚本：`/root/.hermes/scripts/append_nodes_to_sheet.py`（追加行 + IP 去重 + 活二维码 + 行高）。

### 🔴 `=IMAGE()` 在本机环境下**整体不可用**（2026-10-22 实测，别再试第二个图床）

用户要求「把这个 xlsx 搞到 Google Sheet 里、图片别丢」时，`=IMAGE(url)` 是**死路**：

```
UNFORMATTED_VALUE -> '#REF! (Please use a desktop web browser to allow access to fetch
data from external urls.)'
```

| 事实 | 说明 |
|:---|:---|
| 任何外部 URL 都一样 | imgur / catbox / litterbox / tmpfiles **四个图床全部 #REF!** —— 不是图床问题，是 Sheets 对这个 workstations 拒绝抓外部 URL |
| **用户在电脑上打开也清不掉** | 这是持久化的错误结果，不是浏览器渲染问题。别骗用户「你在 PC 上打开就好了」 |
| `FORMATTED_VALUE` / `gviz` 都显示 `#REF!` | 只有 `FORMULA` 能看到公式本体，所以回验务必用 `FORMULA` + `UNFORMATTED_VALUE` 两个都读 |
| `mergeStrategy: MERGE_ROWS` 也不存在 | `repeatCell` 没有这个字段 → 400 `Unknown name "mergeStrategy"`（那是粘贴行为，不是单元格格式） |

**替代方案（按优先级）**：

1. **Drive API 启用后上传原生 Sheet**（最干净，图片是真正的浮层图）
   - GCP 控制台给 `psychic-timing-475113-f6` 开 Drive API（用户点一次，2 分钟生效）
   - 然后 `POST https://www.googleapis.com/upload/drive/v3/files?uploadType=multipart`，
     meta 里 `"mimeType": "application/vnd.google-apps.spreadsheet"` +media part 用 xlsx mime
     → **xlsx 在导入时转换，图片作为 illustration 保留下来**
   - ⚠️ 走 `uploadType=media` 传**图片字节**找"图床"是行不通的：SA 存储配额 0，必 403
2. **图片列降级成超链接**：`=HYPERLINK("<url>","View 2")` —— 点开新标签页看图。数值/价格/版式全部保真，只是图不在格子里
3. 让用户自己在 PC 上把图贴回去

交付时**必须在第一条消息里就说清楚**走了哪条、代价是什么，别交付完等他发现点不开。

### 图床选型（临时链接也可，但要挑对）

| 服务 | 结论 |
|:---|:---|
| **litterbox.catbox.moe**（`time=72h`） | ✅ 唯一稳定能用的。API 在 `/resources/internals/api.php`，字段 `reqtype=fileupload&time=72h&fileToUpload=@f`，**返回纯文本 URL** |
| catbox.moe 永久 | ❌ `412 Invalid uploader`（服务器 IP 被拉黑，换 UA 无用） |
| imgur `Client-ID 546c25a59c58ad7` | ⚠️ 前几张能传，很快就 `429 Too Many Requests`。不适合批量 |
| uguu.se | ⚠️ 能传，但**链接立即失效**（域名在 h./n. 之间轮换），写完读回全 `#REF` |
| 0x0.st / tmpfiles / sm.ms / freeimage | ❌ 关闭上传 / 需要 key |

先缩图再传：`PIL` 缩到长边 ≤900px、JPEG q85，体积从 8MB 降到 ~20KB。

### ⚠️ `mergeCells` 一次失败 = 整批回滚，且"unmerge 再 merge"是死循环

实测连环坑：

```
Invalid requests[3].mergeCells: You must select all cells in a merged range to merge or unmerge them.
```

- `batch_update` 里**任何一个请求非法，整批都不生效**（前面的也不算）→ 拆分成单个请求重试是对的，但会**撞 60/min 写配额**
- 上一轮已经合过一部分后，**再发 mergeCells 就报上面那句**；先 `unmergeCells` 再 `mergeCells` 依然报 → **不要做「先拆再合」的修复循环**，会无限失败
- 结论：**一个 tab 只跑一次版式**。写内容（1 次）+ 版式（1 次 batch）= 2 次写调用，稳在配额内
- 行高/列宽合并成**连续等值区间**再发，`Ares` 那种 161 个请求能压到 43 个

可复用脚本（都在 `/root/.hermes/scripts/`）：

| 脚本 | 跑在 | 作用 |
|:---|:---|:---|
| `xlsx_extract.py` | `/opt/miniconda3/bin/python` | xlsx → JSON（值矩阵 + merges + 行高列宽 + 图片锚点），顺带裁掉 `max_column=637` 这类幽灵尾列、导出缩好的 jpg |
| `gs_push.py` | `/usr/bin/python3` | JSON → 新 tab（写值 + 传图 + 基础版式） |
| `gs_finish.py` | `/usr/bin/python3` | 幂等补版式：行高/列宽按连续区间压缩 + 冻结 + 换行居中，一次 batch，429 自动等待重试 |

⚠️ 两个 python 环境的依赖是**互补**的：`/opt/miniconda3/bin/python` 有 openpyxl+PIL 没 gspread；
`/usr/bin/python3` 有 gspread 没 PIL。**必须分两步跑，用 JSON 当交接格式**。

## 🔴 红线三：含凭据的表格只放客户端参数

给的是**节点/账号清单**这类表时：

- ✅ 放：地址、端口、UUID、公钥(pbk)、SNI、shortId、指纹、flow、分享链接、状态
- ❌ **不放：服务端 privateKey、API Token、面板密码以外的后台密钥**
- 表尾加一段「说明」区，写清「本表不含服务端私钥（客户端不需要，且泄露=可被冒充）」

## 🔴 红线零：必须用 `terminal` 跑 `/usr/bin/python3` 脚本，别用 `execute_code`（2026-10-16 实测）

**症状**：在 `execute_code` 沙箱里 `gc.open_by_key(...)` 报
`ConnectTimeoutError: Connection to oauth2.googleapis.com timed out (connect timeout=120)`，
重试 4 次后整个脚本 300s 超时被杀。但同一时刻在 `terminal` 里
`curl -x http://127.0.0.1:10809 https://oauth2.googleapis.com/token` 只要 **0.1s** 就返回 404（=通）。

**结论**：**沙箱里的 requests 不走 `HTTP_PROXY` 环境变量**（或走了但连接被沙箱网络层挂住），
Google 直连又被封。→ **凡是 gspread 读写，一律写成 `.py` 文件、用 `terminal` + `timeout N /usr/bin/python3 xxx.py` 跑**。

```bash
# ✅ 正解：写文件 → terminal 跑
cd /root/.hermes && timeout 120 /usr/bin/python3 scripts/my_sheet_task.py
```

脚本开头**显式再设一次代理**（别只依赖环境变量）：

```python
import os
for k in ["HTTP_PROXY","HTTPS_PROXY","http_proxy","https_proxy"]:
    os.environ[k] = "http://127.0.0.1:10809"
```

**先跑 5 秒探针确认通路**（省得写完一屏代码才撞超时）：

```bash
curl -s -o /dev/null -w "sheets=%{http_code} time=%{time_total}s\n" --max-time 20 \
  -x http://127.0.0.1:10809 \
  https://sheets.googleapis.com/v4/spreadsheets/<SID>
# 期望：403（无 auth 头，但端点活着）+ time < 1s。若 000/超时 → 代理或 Xray 有问题，先修网络
```

## ⚠️ `/usr/bin/python3` 上的 gspread 是 3.x API，不是 5.9（2026-10-16 实测）

`/usr/bin/python3 -c "import gspread; print(gspread.__version__)"` 打印 **5.9.0**，
但 `ws.update()` 的**关键字签名是老 3.x 的**，传新版 kwargs 会直接 `TypeError`：

```python
# ❌ 报错 TypeError: update got unexpected keyword arguments: ['values', 'range_name']
ws.update(values=rows, range_name="A41", value_input_option="RAW")

# ✅ 位置参数（跨版本都稳）
ws.update("A41", rows)
```

| 别用（新版 kwargs） | 用（位置参数，最稳） |
|:---|:---|
| `ws.update(values=..., range_name=...)` | `ws.update("A41", rows)` |
| `ws.update(range_name="A41", values=rows)` | 同上 |

`value_input_option` 这里也不接（老签名无此 kwarg）→ 需要保真数字/`+`开头文本时，
改用 `ws.update("A1:M40", rows, value_input_option="RAW")` 若报错，就退回位置参数并把数字强制成文本（前导 `'`）。
**写完必读回验**，确认数字没被 Sheets 改写。

## Python 3.6 / gspread 的坑

| 坑 | 表现 | 解法 |
|:---|:---|:---|
| `execute_code` 沙箱写表 | oauth2/googleapis 连接超时 120s → 脚本 300s 被杀 | **改用 `terminal` 跑 `.py`**（见红线零） |
| `ws.update(kwargs)` | `TypeError: unexpected keyword arguments` | 用位置参数 `ws.update("A41", rows)` |
| `subprocess.run(capture_output=True)` | `TypeError: __init__() got an unexpected keyword argument` | Py3.6 没有，用 `stdout=subprocess.PIPE` 再 `.decode()` |
| `gc.http_client` | 不存在（那是 gspread 6.x） | 用 `gc.session` 发原生请求 |
| 工具层脱敏 | 长随机串/密码在终端回显被打码 | 分片打印，或直接从已知 JSON 重新编码 |

## 实战：往「剪辑文案表格」追加投放文案批次（2026-10-02）

投放素材文案表 = `1UPbqzFZf6FBzC2dTqMI96krkfHQABv2ZoZEHDFDVFyY`（「剪辑文案表格」，工作表1，gid=0）。
用户把待发素材交来时只说「进表」，就走这条：

| 项 | 口径 |
|:---|:---|
| 结构 | **8 列**：日期(美东) · 视频(时长) · **文案+标签（同格）** · 评论钩子 · 发布时间 · 北京时间 · 状态 · 优化后文案(卖包版) |
| 布局 | 横向；**批次之间留 1 个空行**；数据区下方挂「说明」区（= 用户的 changelog） |
| 批次编号 | **连续递进、用 ⑰⑱⑲⑳ 这类序号**。⚠️ 20 以后换码位：**㉑=U+3251 / ㉒=U+3252 / ㉓=U+3253**（继续 ㉔㉕…）。2026-10-09 已排到 **㉓**（1009 系列 Constance 18）。别误用 ①(U+2460) 当批次号 |
| 行样式 | 数据行**只有 A 列（日期）有底色+加粗**（近期批次=淡紫 rgb(0.92,0.82,0.96)；最早一批=灰 0.94），B~H 白底。新行插完用 **copyPaste `PASTE_FORMAT`**：source=最后一条现有数据行（如第 25 行）→ dest=新插入的行，一行格式平铺到 N+1 行，省得手拼背景色 |
| 追加方式 | `insertDimension` 插在「说明」区**之前**（+1 行分隔空行）；`update` 范围**只写 N 行数据**，把分隔空行算进去会报 `400 tried writing to row [..]`（已实测翻车） |
| 说明区 | 追加一条「这批是什么」（批次来源、CTA 排布、改写说明、待核项）——别让用户一周后自己猜 |
| 发布时间 | 美东 20:00–23:00 发 = 北京时间**次日** 08:00–11:00；每条隔 1 天 |
| CTA 排布 | **1:4** —— 前 3 条不带私信 CTA，只有收口条带 |
| ⚠️ 时令 | 11/1 美国转冬令时后，北京对应时间**整体后推 1 小时** |
| 文案格 | 含 `+1 605 …` 电话行 → **必须 `RAW`**，写完用 `value_render_option="FORMULA"` 断言号码保真 |

## 表格溯源：用户问「这个表格/tab 是谁让你写的」怎么查（2026-10-07 实测）

用户丢来一个带 `#gid=` 的链接、直接问\"这个表格是谁让你写的\"时 —— 这是**信任/审计类提问**，
必须给事实、不能糊弄，也**绝不能猜**。三步：

1. **gid → tab 名**：`sh.worksheets()` 里比对 `w.id == gid` → 拿到工作表标题
   （用户通常只给链接，gid 在 URL 里）
2. **tab 名当单一关键词 `session_search`**：多词组合常返 0（FTS5 默认 AND），
   **用 tab 名本身、或拆成单个词**分别搜（例：搜\"术语\"命中了「FB术语速查」的来源会话）
3. **回给用户**：创建日期 + 来源会话 ID + **用户当时的原话（触发点）** + 写了什么内容
   > 例：`FB术语速查`(gid=416749131) → 2026-09-29，会话 `20260929_125540_d6da2f31`，
   > 用户先问 CBO/VEO/VOCC/ASC，我提议做完整速查表、用户回\"好\" → 建表

⚠️ 查不到就说\"没查到来源\"，**别编**。
⚠️ 用户连着追问多个 tab = 在做**整张工作簿审计** → 主动提议
   \"一次性把工作簿所有 tab + 创建时间 + 触发来源列出来\"，省得他一个个问。
⚠️ 本技能里的表（`1tl8y7...`）大部分 tab 是**用户本人下指令建的**，别误答成\"系统/cron 自动写的\"；
   只有确凿指向 cron 会话（如 `cron_<jobid>_...`）才那么说。

## 相关技能

- `flattened-paste-table-recovery` — 同一套写入管线，外加「扁平粘贴文本→结构化」的解析方法学
- `facebook-ads-export-to-google-sheets` / `facebook-offline-conversion-sheet-write` — 具体业务表的写入
- `xray-installation-alibaba-cloud` — 反向引用：批量部署节点后，用本技能的追加模式写 `socks5和vless存放表格`
- `google-workspace` — 用户 OAuth 路线（本机未采用）
