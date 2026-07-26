---
name: facebook-ads-export-to-google-sheets
description: 从Facebook广告管理工具导出的XLSX报表，解析后写入Google Sheets，包含账号名合并、日维度汇总、与现有IG Reels素材ID匹配标记、素材效率分析。
---

# Facebook广告数据导出 → Google Sheets 工作流

## 适用场景

从Facebook广告管理工具导出「广告系列-广告组-单日」报表（XLSX格式），需要：
1. 按账号+日期汇总花费/消息/访问量/展示/素材数
2. 写入Google Sheets，横行26天×5列+总花费列=132列
3. 匹配素材ID与已有IG Reels播放量sheet，标记跑过广告的视频
4. 分析每个素材的投放效率（消息成本），追加到各sheet末尾

## 前置条件

- Google Sheets Service Account 密钥文件：`/root/.config/gspread/service_account.json`
- GCP项目已启用 Sheets API，共享目标表格给服务账号邮箱
- Python 3.11 + gspread + google-auth + openpyxl（Hermes venv已装）

## 步骤

### 1. 读取XLSX导出文件

Facebook导出的XLSX通常只有一个sheet "Raw Data Report"，列结构：

| 列 | 含义 | 索引(1-based) |
|----|------|---------------|
| 广告系列名称 | 命名含账号+日期+素材，如 `hue66328-7-11-wc` | 1 |
| 广告组名称 | 素材ID，如 `DaBlkjWzOcW` | 2 |
| 单日 | 日期字符串 `2026-07-14` | 3 |
| 已花费金额 (USD) | 浮点数 | 6 |
| 成效类型 | 区分消息/访问量/其他 | 7 |
| 成效 | 数量 | 8 |
| 展示次数 | 数值 | 10（0-indexed:9） |

```python
import openpyxl
wb = openpyxl.load_workbook('/path/to/export.xlsx', data_only=True)
ws = wb['Raw Data Report']
rows = list(ws.iter_rows(min_row=2, values_only=True))
```

### 2. 账号名合并

广告系列名称格式：`{账号}-{日期}-{描述}`，但手动命名存在变体：

```python
def merge_account(name):
    name = name.strip()
    main_accounts = ['firenzeluxcraft', 'hu975380', 'hue66328', 'nadaszcelt', 'purecraftcuir', 'yikenwan']
    for main in main_accounts:
        if name.startswith(main) or main.startswith(name):
            return main
    return name
```

常见变体：`firenzeluxcraft 7` / `firenzeluxcraft  7` / `firenzeluxcraft-7-12-Sam` → `firenzeluxcraft`

⚠️ `@`前缀账号（如`@hue66328`）和普通账号（`hue66328`）是**不同**账号，不要合并。
⚠️ 空值/None：检查`row[1]`是否为空。
⚠️ "6"账号：来自纯数字命名的广告（需用户确认）。

### 3. 按账号+日期汇总

```python
from collections import defaultdict
daily = defaultdict(lambda: defaultdict(lambda: {
    'spend': 0.0, 'messages': 0, 'visits': 0, 'impressions': 0, 'ads': set()
}))

for row in rows:
    campaign, ad_name, date = str(row[0]), str(row[1]), str(row[2])
    account = merge_account(campaign.split('-')[0])
    spend = float(row[5]) if row[5] else 0
    rtype, results = str(row[6]) if row[6] else '', float(row[7]) if row[7] else 0
    impressions = float(row[9]) if row[9] else 0
    d = daily[account][date]
    d['spend'] += spend; d['impressions'] += impressions; d['ads'].add(ad_name)
    if rtype == '消息对话发起次数': d['messages'] += results
    elif rtype == 'Instagram 主页访问量': d['visits'] += results
```

### 4. 写入Google Sheets（横行汇总表）

**列字母转换**（列数可能超26）：
```python
def col_letter(n):
    result = ''
    while n > 0:
        n -= 1
        result = chr(65 + n % 26) + result
        n //= 26
    return result
# 132列 → "EB"
```

**写入流程**：
1. 创建/清空 `广告汇总` sheet
2. `resize(rows=len(accounts)+20, cols=num_cols)` 确保行/列足够
3. `ws.update(range_name='A1:{lc}1', values=[headers], value_input_option='USER_ENTERED')`
4. 数据分5批写入（每批2-3个账号），间隔1秒
6. 高亮总花费列（黄色加粗）
7. ⚠️ 日期列header解析：Facebook日期格式 `2026-07-11`，写入时header用 `{date} 播放` 和 `{date} 点赞`。遍历date列时用 `if date_key in available_dates` 判断，不要用 `'/' in h` 过滤（因为日期格式为 `2026-07-11` 不包含 `/` 但 `7/11` 包含）

⚠️ gspread 新版本必须用 named arguments：
```python
# ✅ 正确
ws.update(range_name='A1:Z100', values=data, value_input_option='USER_ENTERED')
# ❌ 错误（旧版语法）
ws.update('A1:Z100', data)
```

### 5. 素材ID匹配标记

在IG账号的Reels播放量sheet中，找出A列包含的广告素材ID，标记为黑底白字加粗：

```python
# 收集所有sheet的A列视频ID→行号映射
svr = {}
for sname, sws in existing.items():
    col_a = sws.col_values(1)
    svr[sname] = {}
    for idx, val in enumerate(col_a):
        if idx == 0: continue
        if val: svr[sname][str(val).strip()] = idx + 1

# 匹配广告ID到sheet
to_mark = []
for ad_id in ad_ids:
    for sname, vids in svr.items():
        if ad_id in vids:
            to_mark.append((ad_id, sname, vids[ad_id]))
            break

# 分批标记（每批10个，间隔1.5秒）
for ad_id, sname, row_num in batch:
    existing[sname].format(f'A{row_num}', {
        'textFormat': {'bold': True, 'foregroundColor': {'red': 1, 'green': 1, 'blue': 1}},
        'backgroundColor': {'red': 0.15, 'green': 0.15, 'blue': 0.15}
    })
    time.sleep(1.5)
```

### 6. 素材效率分析

每个素材ID计算消息成本并分级：

#### 效率分级体系

| 等级 | 条件 | 含义 | 行动建议 |
|------|------|------|---------|
| 🟢 A | 消息≥3条 且 成本≤$5 | 高效素材 | 加预算、放大 |
| 🔵 B | 消息≥3条 且 $5<成本≤$15 | 优质素材 | 保持预算 |
| 🟡 C | 有转化但成本$15-30 或 仅有访问量 | 观望 | 优化素材/落地页 |
| 🔴 D | 花费>$20 且 0消息 | 烧钱 | 立即关闭 |
| ⚪ E | 花费≤$20 且 0消息 | 数据不足 | 继续观察 |

```python
if d['messages'] >= 3:
    if msg_cost <= 5: grade = 'A'
    elif msg_cost <= 15: grade = 'B'
    elif msg_cost <= 30: grade = 'C'
    else: grade = 'D'
elif d['messages'] > 0:
    if msg_cost <= 10: grade = 'B'
    elif msg_cost <= 20: grade = 'C'
    else: grade = 'D'
else:
    if d['visits'] > 0 and d['spend']/d['visits'] <= 2:
        grade = 'C'
    elif d['spend'] > 20: grade = 'D'
    else: grade = 'E'
```

#### 写入效率分析sheet

创建「素材效率分析」sheet，列结构：
`效率 | 素材ID | 主要账号 | 花费 | 消息数 | 消息成本 | 主页访问量 | 展示次数 | 活跃天数 | 日均花费 | 全部账号`

按消息成本升序排列。效率等级列用颜色标注（A绿/B蓝/C黄/D红/E灰）。

#### 在Reels sheet追加标记列

每个IG账号sheet末尾追加两列：「广告效率」和「消息成本」：

```python
all_vals = sws.get_all_values()
current_cols = len(all_vals[0])
grade_col = col_letter(current_cols + 1)
cost_col = col_letter(current_cols + 2)

sws.update(f'{grade_col}1', [['广告效率']])
sws.update(f'{cost_col}1', [['消息成本']])

for row_idx in range(1, len(col_a)):
    vid = col_a[row_idx]
    grade = ad_grade.get(vid)
    if grade:
        sws.format(f'{grade_col}{row_idx+1}', {
            'textFormat': {'bold': True, 'foregroundColor': fg},
            'backgroundColor': bg
        })
        time.sleep(0.3)  # 重要：每个format=1次API请求
```

### 7. AB素材交叉分析（与Reels播放量结合）

在素材效率分析基础上，读取A/B级素材的Reels播放量数据，写入「AB素材交叉分析」sheet：

```python
# 读取每个Reels sheet的全部数据（注意get_all_values可能截断，用get_all_values确认完整列）
def get_fb_playback_data(sh, account_sheets):
    """从各IG Reels sheet读取视频播放量数据"""
    videos = {}
    for sname in account_sheets:
        try:
            sws = sh.worksheet(sname)
        except:
            continue
        all_data = sws.get_all_values()
        if not all_data:
            continue
        headers = all_data[0]
        # 找出所有日期列（跳过A列=视频ID，空格列=分隔）
        date_cols = []
        for col_idx in range(1, len(headers)):
            h = str(headers[col_idx]).strip()
            if not h:
                continue
            date_cols.append(col_idx)
        # 读取数据行
        for row_data in all_data[1:]:
            vid = str(row_data[0]).strip()
            if not vid:
                continue
            plays = {}
            for i in range(1, len(row_data), 3):
                if i+1 < len(row_data):
                    plays[headers[i]] = row_data[i]
            videos[vid] = (sname, plays)
    return videos
```

注意：Reels sheet的日期列可能不是连续1:1映射，需适配实际列结构。AB素材匹配不上时，先检查素材ID是否在A列中（print对比）。

| 操作 | 单次耗时 | 限制 |
|------|---------|------|
| `ws.update()` 100行 | ~0.5s | 60次/min |
| `ws.format()` 单格 | ~0.3s | 60次/min |
| `ws.resize()` | ~0.3s | 不限 |
| 建议最小间隔 | 1-1.5秒 | — |

### 🚨 Sheet ID 陷阱：`gid=` ≠ `sheetId`

Google Sheets URL上的 `?gid=1351268135` 和 Sheets API返回的 `sheetId` 是**不同的数字**！

```python
# ❌ 错误：用URL中的gid做颜色格式化
# URL: .../edit?gid=1351268135#gid=1351268135
bad_sheet_id = 1351268135  # 这是purecraftcuir旧Sheet的ID！

# ✅ 正确：从API获取真实sheetId
import requests, jwt
# ...获取token...
r = requests.get(f'https://sheets.googleapis.com/v4/spreadsheets/{SPREADSHEET_ID}',
                  headers={'Authorization': f'Bearer {token}'})
for s in r.json().get('sheets', []):
    if s['properties']['title'] == '目标Sheet名':
        real_sheet_id = s['properties']['sheetId']  # 比如 1341914222
        break
```

### 🚨 CPA涨幅趋势分析（分周期 vs 分日）

**不要用单日维度**做CPA趋势分析，数据波动太大。改用**按周期分桶**：

```python
# ✅ 正确：4天或5天一个周期
periods = [
    ('6/26-6/29', ['2026-06-26','2026-06-27','2026-06-28','2026-06-29']),
    ('6/30-7/3', ['2026-06-30','2026-07-01','2026-07-02','2026-07-03']),
    ('7/4-7/7',   ['2026-07-04','2026-07-05','2026-07-06','2026-07-07']),
    ('7/8-7/11',  ['2026-07-08','2026-07-09','2026-07-10','2026-07-11']),
    ('7/12-7/15', ['2026-07-12','2026-07-13','2026-07-14','2026-07-15']),
    ('7/16-7/20', ['2026-07-16','2026-07-17','2026-07-18','2026-07-19','2026-07-20']),
]

for pn, pdates in periods:
    p_spend = sum(r['spend'] for r in rlist if r['date'] in pdates)
    p_msg = sum(r['action_count'] for r in rlist if r['date'] in pdates and r['action_type'] == '消息对话发起次数')
    period_cpas.append(round(p_spend/p_msg, 2) if p_msg > 0 else '')
```

### 🚨 CPA涨幅颜色标记逻辑

**只标记有WhatsApp对话成效的素材**，无成效的保持白色：

```python
# CPA涨幅%列必须存纯数字（float），不要混文字
row += [pct, status, trend_str]  
# [14]=CPA涨幅%(float), [15]=涨幅状态(str), [16]=对话趋势(str)

# 上色判定
def safe_float(v):
    try: return float(v) if v and str(v).strip() != '' else None
    except: return None

green, orange, red, white = [], [], [], []
for i in range(1, len(data)):
    row = data[i]
    msg = safe_float(row[5])  # 总对话
    if not msg or msg == 0:
        white.append(i)
        continue
    pct = safe_float(row[14])  # CPA涨幅%
    if pct is None:
        white.append(i)
    elif pct <= -30:
        green.append(i)      # 🟢 CPA下降≥30%，越来越好
    elif pct >= 30:
        red.append(i)        # 🔴 CPA上升≥30%，越来越贵
    else:
        orange.append(i)     # 🟠 ±30%以内，稳定
```

### 🚨 列对齐验证（关键！）

构建行数据时，如果中间有变长列表（如period_cpas），**务必验证列对齐**再写入：

```python
header = ['广告系列', '素材ID', ...]  # 8个基础列
for pn, _ in periods:                # 6个周期列
    header.append(f'{pn} CPA')
header += ['CPA涨幅%', '涨幅状态', '对话趋势']  # 3列
# len(header) = 8 + 6 + 3 = 17

# 行数据构建：
row = [campaign, adset, ...]  # 8个基础值
row += period_cpas            # 6个周期值
row += [pct, status, trend_str]  # 3个
# len(row) = 8 + 6 + 3 = 17 ✅

# 写入前打印验证
for i, (h, v) in enumerate(zip(header, row)):
    print(f"[{i}] {h} = {v}")
```

### 🚨 颜色写入 — 必须先清再写

batchUpdate的repeatCell是**覆盖**不是追加，所以：
1. 先一次性清空所有行颜色（1次请求）
2. 再分批上色（每批≤100行）

```python
# Step 1: 全部清回白色
clear_req = {'requests': [{
    'repeatCell': {
        'range': {'sheetId': sid, 'startRowIndex': 1, 'endRowIndex': total_rows,
                  'startColumnIndex': 0, 'endColumnIndex': num_cols},
        'cell': {'userEnteredFormat': {'backgroundColor': {'red': 1, 'green': 1, 'blue': 1}}},
        'fields': 'userEnteredFormat.backgroundColor'
    }
}]}

# Step 2: 分批上色（每批≤100个repeatCell请求）
def color_rows(rows, r, g, b):
    if not rows: return
    for j in range(0, len(rows), 100):
        batch = rows[j:j+100]
        reqs = [{'repeatCell': {'range': {'sheetId': sid, ...}, 'cell': {...}, 'fields': '...'}}
                for rn in batch]
        requests.post(f'.../spreadsheets/{SPREADSHEET_ID}:batchUpdate', json={'requests': reqs})
```

## 已知坑（Hard-learned Lessons）

### 🚨 gc.create() 需要启用 Drive API

如果尝试用 `gc.create('新表格名')` 报错 `403: Google Drive API has not been used in project X before or it is disabled`：

1. 去 GCP Console → APIs & Services → Library
2. 搜索并启用 **Google Drive API**
3. 等待几分钟生效
4. 或者更简单：直接去 Google Sheets 手动创建表格 → 共享给服务账号邮箱 → 用 `gc.open_by_key('SHEET_ID')` 打开

### 🚨 Google Sheets API 429配额限制

- **60次写入请求/分钟/用户**（所有write操作共享）
- `ws.update()` = 1次请求（无论更新1行还是100行）
- `ws.format()` = 1次请求/每次调用
- 标记286个素材ID = 286次format()调用 = 约5分钟

**解决办法**：分批跑，每批4-10个，间隔1.5秒。写一个支持batch参数的脚本循环调用。

### ⚠️ pip install 超时

阿里云/腾讯云镜像均超时，无法安装额外包：
- `oauth2client` — 用 `google.oauth2.service_account.Credentials` 替代
- `google-api-python-client` — 下载15MB超时，用 gspread 替代
- 尽量用系统已有包

### ⚠️ 列超26 + 中文sheet名

- 132列需要: `col_letter(132)` → "EB"
- 中文sheet名在API调用中直接使用，如 `sum_sheet.update(range_name='广告汇总!A1:EB1', ...)`

### ⚠️ Sheet行数不足

`ws.resize(rows=N, cols=M)` 必须在写入前调用，否则超出部分不显示。如果sheet已有数据，需先清空再resize。
