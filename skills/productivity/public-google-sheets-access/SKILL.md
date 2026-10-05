---
name: public-google-sheets-access
description: Access publicly shared Google Sheets without OAuth authentication using CSV export. Extract specific data, search for patterns, and parse sheet contents.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [google-sheets, csv, data-extraction, public-access]
    related_skills: [google-workspace]
---

# Public Google Sheets Access

Access publicly shared Google Sheets without OAuth authentication by using Google's CSV export feature. This is useful when sheets are shared with "Anyone with the link can view" permissions.

## When to Use This Skill

Use this skill when:
- The Google Sheet is publicly accessible (shared with "Anyone with the link")
- You only need to read data from the sheet
- You want to avoid OAuth setup complexity
- You need to extract specific information or search for patterns

Do NOT use this skill when:
- The sheet requires authentication
- The sheet has complex formatting or formulas that don't export well to CSV

## Use Cases

This skill covers **two scenarios**:

1. **读取公开表** — 使用 CSV 导出 / GViz API，无需认证
2. **写入/读写** — 使用 Google Cloud 服务账号（Service Account），需要创建 GCP 凭证（见下文"进阶"部分）

---

# 读取公开 Google Sheets（无认证方案）

## Step-by-Step Workflow

### 1. Extract Sheet ID from URL

Google Sheets URLs typically look like:
- `https://docs.google.com/spreadsheets/d/1-VfZM148oLlPFPkpiVfltG7f4vRQhGtiQN_-g-hPOAQ/edit`
- `https://docs.google.com/spreadsheets/d/1McVsajquSrE6JzavdxQGwb04UrMB33iFYdJU54k9QDw/edit?usp=drive_link`

The Sheet ID is the part between `/d/` and `/edit`:
- `1-VfZM148oLlPFPkpiVfltG7f4vRQhGtiQN_-g-hPOAQ`
- `1McVsajquSrE6JzavdxQGwb04UrMB33iFYdJU54k9QDw`

### 2. Download CSV Data

```bash
# Basic download (may redirect)
curl -L -s "https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=csv"

# Save to file
curl -L -s "https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=csv" > /tmp/sheet.csv
```

**Important**: Use `-L` flag to follow redirects, as Google often redirects to a temporary URL.

### 3. Search and Extract Data

```bash
# Search for specific terms (case-insensitive)
cat /tmp/sheet.csv | grep -i "search term"

# Search with regex patterns
cat /tmp/sheet.csv | grep -i -E "pattern1|pattern2"

# Get specific number of lines
head -50 /tmp/sheet.csv  # First 50 lines
tail -50 /tmp/sheet.csv  # Last 50 lines

# Count total lines
wc -l /tmp/sheet.csv
```

### 4. Parse CSV Data

For simple CSV parsing in bash:
```bash
# Extract specific column (e.g., 4th column = Price)
cat /tmp/sheet.csv | cut -d',' -f4

# View with column formatting
cat /tmp/sheet.csv | column -t -s','
```

## Common Use Cases

### Finding Product Prices

```bash
# Search for specific product and price
SHEET_ID="1McVsajquSrE6JzavdxQGwb04UrMB33iFYdJU54k9QDw"
curl -L -s "https://docs.google.com/spreadsheets/d/$SHEET_ID/export?format=csv" > /tmp/prices.csv

# Search for Kelly 25 prices
cat /tmp/prices.csv | grep -i "kelly.*25\|凯利.*25"

# Extract price column for specific product
cat /tmp/prices.csv | grep -i "birkin 35" | cut -d',' -f4
```

### Checking Sheet Structure

```bash
# View headers (first row)
head -1 /tmp/sheet.csv

# View sample data
head -20 /tmp/sheet.csv

# Check for empty cells or formatting issues
cat /tmp/sheet.csv | grep -n ",,"
```

## Troubleshooting

### Issue: CSV export returns HTML instead of data
**Cause**: Sheet may not be publicly accessible or requires authentication.
**Solution**: Check sharing settings. The sheet must be shared with "Anyone with the link can view" permissions.

### Issue: Data appears truncated or malformed
**Cause**: Complex formatting, merged cells, or formulas may not export cleanly to CSV.
**Solution**: 
1. Check if the sheet has simple tabular data
2. Look for alternative export formats or consider using the full Google Workspace skill with OAuth

### Issue: Curl command hangs or times out
**Cause**: Network issues or Google redirects.
**Solution**: 
1. Add timeout: `curl -L -m 30 -s "..."`
2. Check if the sheet URL is correct
3. Verify internet connectivity

## Example: Complete Price Lookup Workflow

```bash
#!/bin/bash
# Look up Kelly 25 prices from a public price sheet

SHEET_ID="1McVsajquSrE6JzavdxQGwb04UrMB33iFYdJU54k9QDw"
OUTPUT_FILE="/tmp/price_sheet.csv"

echo "Downloading price sheet..."
curl -L -s "https://docs.google.com/spreadsheets/d/$SHEET_ID/export?format=csv" > $OUTPUT_FILE

echo "Searching for Kelly 25 prices..."
echo "================================="
cat $OUTPUT_FILE | grep -i "kelly.*25\|凯利.*25" | while read line; do
  echo "$line" | column -t -s','
done

echo "================================="
echo "Total products in sheet: $(wc -l < $OUTPUT_FILE)"
```

## Advanced Pattern: Parse Extra Columns

When Google Sheets have additional information beyond the main headers (columns 5+), use this Python pattern:

```python
import csv
import io
import requests
from typing import List, Dict

def fetch_sheet_data_with_extras(sheet_url: str) -> List[Dict]:
    """Fetch Google Sheet data and parse extra columns"""
    response = requests.get(sheet_url, allow_redirects=True, timeout=10)
    response.raise_for_status()
    
    content = response.content.decode('utf-8')
    reader = csv.reader(io.StringIO(content))
    headers = next(reader)
    
    data = []
    for row_num, row in enumerate(reader, 2):
        if not row or not row[0]:
            continue
            
        # Basic columns (first 4)
        item = {headers[i]: row[i] if i < len(row) else '' 
                for i in range(min(4, len(headers)))}
        
        # Extra info from columns 5+
        extra_info = []
        for i in range(4, len(row)):
            if row[i] and row[i].strip():
                extra_info.append(row[i].strip())
        
        if extra_info:
            item['extra_info'] = extra_info
            
        data.append(item)
    
    return data
```

## 进阶：服务账号（Service Account）写入

当需要向 Google Sheets **写入数据** 时，必须使用 Google Cloud 的服务账号（Service Account），不能通过公开 CSV 接口写入。

### 配置流程

#### Step 1: 创建 GCP 项目并启用 Sheets API

1. 去 [Google Cloud Console](https://console.cloud.google.com/)
2. 创建新项目或选择已有项目
3. 在搜索栏搜 **"Google Sheets API"** → 启用

#### Step 2: 创建服务账号

1. 搜索栏搜 **"服务账号 (Service Accounts)"** → 进入
2. 点「创建服务账号」
3. 名称随意（如 `sheets-robot`）
4. 角色选 **未选择角色**（不需要任何权限）
5. 点「完成」

#### Step 3: 生成密钥文件

1. 在服务账号列表找到刚创建的账号 → 点右边 `⋮` → **「管理密钥」**
2. 「添加密钥」→ 「新建密钥」→ 选 **JSON** → 创建
3. 浏览器自动下载一个 `.json` 文件（凭证文件）

#### Step 4: 共享表格给机器人

1. 打开目标 Google Sheet
2. 点右上角「共享」
3. 输入服务账号邮箱（如 `sheets-robot@project-id.iam.gserviceaccount.com`）
4. 权限选 **「编辑者」**

### 代码写入

将 JSON 凭证文件保存到服务器（如 `/root/.hermes/gcp-credentials.json`），然后用 `gspread` 库操作：

```python
import gspread
from google.oauth2.service_account import Credentials

# 认证
scope = ['https://spreadsheets.google.com/feeds',
         'https://www.googleapis.com/auth/drive']
creds = Credentials.from_service_account_file(
    '/root/.hermes/gcp-credentials.json', scopes=scope)
client = gspread.authorize(creds)

# 打开表格
sheet = client.open_by_key('SHEET_ID')
worksheet = sheet.get_worksheet(0)  # 第一个sheet（gid=0）

# 写入数据
worksheet.append_row(['2026-07-14', 'hue66328', 690908, 416])

# 批量写入
worksheet.update('A1:D4', [
    ['日期', '账号', '播放量', '点赞'],
    ['2026-07-14', 'hue66328', 690908, 416],
    ['2026-07-14', 'hu975380', 107089, 246],
    ['2026-07-14', 'purecraftcuir', 228803, 803],
])

# 清空sheet
worksheet.clear()

# 获取所有数据
data = worksheet.get_all_records()

# 按sheet名称获取
ws = sheet.worksheet('hue66328')
```

### 安装依赖

```bash
pip install gspread google-auth
```

如果 pip 超时，用国内镜像：
```bash
pip install gspread google-auth -i https://mirrors.aliyun.com/pypi/simple/
```

### 验证连通性

配置完成后执行快速测试：

```python
import gspread
from google.oauth2.service_account import Credentials

creds = Credentials.from_service_account_file(
    '/root/.hermes/gcp-credentials.json',
    scopes=['https://spreadsheets.google.com/feeds'])
client = gspread.authorize(creds)

sheet = client.open_by_key('SHEET_ID')
ws = sheet.get_worksheet(0)
ws.append_row(['test', 'ok'])
print(f"写入成功！当前有 {len(ws.get_all_values())} 行")
```

### 代理环境（关键！）

**阿里云/国内服务器必须走代理才能访问 Google API！**

```python
import os
os.environ['http_proxy'] = 'http://127.0.0.1:10809'
os.environ['https_proxy'] = 'http://127.0.0.1:10809'

# 如果gspread在requests超时，检查是否忘记设置代理
# gspread底层走google.auth.transport.requests，也读环境变量
```

不设代理会报 `Connection timed out` 到 `oauth2.googleapis.com`，且重试120秒后才报错。

### 429 限速——写入策略

**`ws.update()` 逐行/逐单元格更新** → 秒级触发429（Write requests per minute per user quota）

**正确做法：全量覆盖写入（1次请求搞定整个Sheet）**

```python
# ❌ 错误：逐行更新
for row in rows:
    ws.update(f'A{row_idx}:Z{row_idx}', [row])  # 触发429！

# ✅ 正确：一次性读取全部 → 修改 → 全量写回
vals = ws.get_all_values()          # 1次读取
header = vals[0]
new_header = header + ['新列1', '新列2']
new_rows = [new_header] + [
    row + [str(val1), str(val2)] for row in vals[1:]
]
end_col = chr(64 + len(new_header))
ws.update(f'A1:{end_col}{len(new_rows)}', new_rows)  # 1次写入
```

**全量覆盖的额外好处**：同时处理了新增Reels行 + 更新已有行 + 追加列，不需要分批操作。

### 检查已有数据避免重复写入

写入前检查表头是否已经包含今天日期，防止cron重复写入：

```python
today = datetime.now().strftime('%Y-%m-%d')
header = ws.get_all_values()[0]
if len(header) >= 2 and header[-2] == f'{today} 播放':
    print(f"⏭ {acc}: 已有{today}数据，跳过")
    continue
```

### 格式化与颜色标记（batchUpdate）

颜色标记不能通过 gspread 的 `ws.update()` 完成，必须用 Sheets API 的 `batchUpdate` + `repeatCell`。

**关键陷阱：确认正确的 sheetId！**

```python
# 先获取spreadsheet信息找到正确的sheetId
r = requests.get(f'https://sheets.googleapis.com/v4/spreadsheets/{SHEET_ID}',
    headers={'Authorization': f'Bearer {token}'})

# 找到目标Sheet的ID（不是URL中的gid！新建Sheet的ID和URL gid不同）
target_sheet_id = None
for s in r.json()['sheets']:
    if s['properties']['title'] == '目标Sheet名':
        target_sheet_id = s['properties']['sheetId']  # <-- 用这个！

# 颜色标记
requests_body = {'requests': []}
for row_num in wa_rows:
    requests_body['requests'].append({
        'repeatCell': {
            'range': {
                'sheetId': target_sheet_id,  # 用获取到的ID，不要猜！
                'startRowIndex': row_num - 1,
                'endRowIndex': row_num,
                'startColumnIndex': 0,
                'endColumnIndex': 21
            },
            'cell': {
                'userEnteredFormat': {
                    'backgroundColor': {'red': 0.6, 'green': 0.9, 'blue': 0.6}
                }
            },
            'fields': 'userEnteredFormat.backgroundColor'
        }
    })

requests.post(
    f'https://sheets.googleapis.com/v4/spreadsheets/{SHEET_ID}:batchUpdate',
    headers={'Authorization': f'Bearer {token}', 'Content-Type': 'application/json'},
    json=requests_body, timeout=60)
```

**警告**：`spreadsheet.properties.sheets[].properties.sheetId` 和 URL `?gid=` 的数字不一定是同一个！新建Sheet尤其如此。**每次发起颜色操作前必须从API获取sheetId，不要缓存。**

---

## Google Docs（文档，非表格）读取限制

**Service Account 不能直接读 Google Doc**，即使 Sheets 读写都正常。2026-09-24 实测（项目 `psychic-timing-475113-f6`，账号 `sheets-agent-133@...`）：

| 尝试 | 结果 |
|------|------|
| 匿名导出 `docs.google.com/document/d/{ID}/export?format=txt` | **401**（文档未公开） |
| 带 SA token 导出 | **403**（未共享给 SA） |
| Drive API `files/{ID}/permissions` | **403** — 项目未启用 Drive API |
| Docs API `documents/{ID}` | **403** — 项目未启用 Docs API |

**根因两条，缺一即失败**：① 文档没共享给 SA 邮箱 ② GCP 项目里 **Docs API（docs.googleapis.com）和 Drive API（drive.googleapis.com）都没启用**。

**注意**：Sheets 走得通是因为 Sheets API 已启用 + 表已共享；Docs 是独立的 API 和独立的共享关系，不要假设"能读表就能读文档"。

### 解法优先顺序

1. **最快（推荐）**：让用户自己打开文档 → `⋮` → 下载 → **Microsoft Word (.docx)** 或 **纯文本 (.txt)** → 文件直接发给 agent。无需改任何权限。
2. **次快**：文档内容全选复制，粘贴到聊天里发过来。适合文档不长。
3. **一劳永逸**：用户手动做两件事——
   - 文档 → 分享 → 添加 SA 邮箱，给「查看者」
   - 去 `console.cloud.google.com/apis/library/docs.googleapis.com?project={PROJECT_ID}` 和 `.../drive.googleapis.com?project={PROJECT_ID}` 各点一次「启用」（30 秒）

**SA 无权启用自己项目的 API**，第 3 步必须用户手动点，agent 做不了。不要在这上面反复重试浪费轮次——测两次失败就直接把上面三个选项摆给用户。

### 排查指南

| 问题 | 原因 | 解决 |
|------|------|------|
| `403 - PERMISSION_DENIED` | 机器人邮箱没共享到表格 | 去表格共享里添加机器人邮箱为编辑者 |
| `403 - The caller does not have permission` | 用Service Account `gc.create()` 需要Drive API授权 | 不要在项目里直接create，写入用户已有的表（用户已共享） |
| `404 - Requested entity was not found` | SHEET_ID 错误 | 检查 URL 中 `/d/.../` 之间的 ID |
| `gspread.exceptions.APIError: 429` | 请求频率过高 | **不要用 `time.sleep(1)` 慢慢等** → 改用全量覆盖写入（见上方\"写入策略\"） |
| `ConnectTimeout` to `oauth2.googleapis.com` | 国内服务器没设代理 | 设置 `http_proxy`/`https_proxy` 环境变量 |
| `ModuleNotFoundError` | 没装 gspread | `pip install gspread google-auth` |
| `Credentials.from_service_account_file` 报错 | JSON 路径不对或文件损坏 | 确认文件存在且格式正确 |
| `values_batch_update` 报 400 | gspread传参格式不对 | 用 `ws.update()` 全量覆盖替代 batch API |

### 重要提醒

- JSON 凭证文件是敏感信息，**不要提交到代码仓库**
- 服务账号不需要人工登录，适合定时任务写入
- 如果只是临时写入不想建服务账号：用公开可编辑链接 + 人工粘贴 CSV，或通过 Google Forms 接口
- CSV 导出 (`/export?format=csv`) **只对 "公开查看" 生效**，对 "公开编辑" 可能返回空