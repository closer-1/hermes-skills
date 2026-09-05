---
name: facebook-offline-conversion-sheet-write
description: 向 Facebook 线下转化回传模板 Google Sheet 写入数据（WhatsApp 聊单专用）。用户提供客户/订单数据后，整理成回传格式写入指定表格，用于后续 Facebook 线下转化回传（CAPI/Offline Conversions）。
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [google-sheets, facebook, offline-conversion, capi, whatsapp]
    related_skills: [public-google-sheets-access]
---

# Facebook 线下转化回传表格写入

向用户指定的 Google Sheet 写入 Facebook 线下回传数据。用户会提供数据（Excel/CSV/文本/截图），本技能负责整理并写入指定表格。

## 目标表格（固定）

| 项 | 值 |
|----|-----|
| 表名 | Facebook线下回传模板 (WhatsApp聊单专用) |
| Spreadsheet ID | `1ju11rTkdqAJb4ghhrBTnvFj-Ocnc7cv0jzymA5uaaGM` |
| sheetId | `1153089569` |
| 表头(13列) | Email, Phone, First Name, Last Name, City, State/Province, ZIP/Postal Code, Country, Event Name, Event Time, Value, Currency, Order ID |

## 环境要求（关键！）

**阿里云国内服务器访问 Google API 必须走代理：**
```python
import os
os.environ['http_proxy'] = 'http://127.0.0.1:10809'
os.environ['https_proxy'] = 'http://127.0.0.1:10809'
```
不设代理会 `ConnectTimeout` 到 `oauth2.googleapis.com`（重试120秒才报错）。走代理约1-2秒。

**服务账号认证：**
```python
creds = Credentials.from_service_account_file(
    '/root/.hermes/gcp-service-account.json',
    scopes=['https://spreadsheets.google.com/feeds',
            'https://www.googleapis.com/auth/drive'])
```
服务账号邮箱：`sheets-agent-133@psychic-timing-475113-f6.iam.gserviceaccount.com`（需已共享为编辑者）。

## 写入策略

**必须用全量覆盖写入（1次请求），不要逐行 update → 会触发429限速：**

```python
import gspread
from google.oauth2.service_account import Credentials

os.environ['http_proxy'] = 'http://127.0.0.1:10809'
os.environ['https_proxy'] = 'http://127.0.0.1:10809'

creds = Credentials.from_service_account_file(
    '/root/.hermes/gcp-service-account.json',
    scopes=['https://spreadsheets.google.com/feeds'])
client = gspread.authorize(creds)

SHEET_ID = '1ju11rTkdqAJb4ghhrBTnvFj-Ocnc7cv0jzymA5uaaGM'
sheet = client.open_by_key(SHEET_ID)
ws = sheet.get_worksheet(0)  # sheetId=1153089569

# 表头固定
HEADER = ['Email','Phone','First Name','Last Name','City','State/Province',
          'ZIP/Postal Code','Country','Event Name','Event Time','Value','Currency','Order ID']

# 构造数据行（13列对齐，缺的留空字符串）
rows = [HEADER]
for d in data:
    rows.append([
        d.get('email',''), d.get('phone',''),
        d.get('first_name',''), d.get('last_name',''),
        d.get('city',''), d.get('state',''), d.get('zip',''), d.get('country',''),
        d.get('event_name','Purchase'), d.get('event_time',''),
        d.get('value',''), d.get('currency','USD'), d.get('order_id','')
    ])

# 全量覆盖写入
ws.update(f'A1:M{len(rows)}', rows)
print(f"✅ 写入 {len(rows)-1} 行数据")
```

## 字段规范（Facebook 官方严格要求 - 必须遵守）

| 字段 | 强制规则 | 示例 |
|------|---------|------|
| **Phone** | 纯数字，含国家代码。去 `+ - 括号 空格`，去前导`00`。美国/科威特国内号需补国家码(us补1, kw补965) | `12025550178`、`966501234567` |
| **Email** | 全小写，去前后空格 | `johndoe@example.com` |
| **First/Last Name** | 全小写，去标点（多名字符全连一起） | `sara`、`abubakersultan` |
| **Country** | ISO 3166 两位小写码，禁全拼 | `us`/`gb`/`sa`/`ae`/`kw`/`bh`/`ch` |
| **City** | 全小写去标点 | `pleasanthill`(Pleasant Hill) |
| **State/Province** | 美国用2-3字母小写缩写(ca/va)，其他国去标点小写全名 | `ca`、`easternprovince` |
| **ZIP** | 去空格连字符，纯数字。地址码(如jDBA5210)、电话区号误填邮编→清空 | `w1d1an`、`51606` |
| **Event Name** | 只能 `Purchase`（首字母大写） | `Purchase` |
| **Event Time** | ISO 8601 必须含时分秒+时区Z | `2026-09-01T14:30:00Z` |
| **Value** | 纯数字，无千分位逗号无`$`，可留小数 | `2500.00`、`955.7` |
| **Currency** | ISO 4217 三位大写 | `USD`/`SAR` |
| **Order ID** | 每单唯一编号 | `ORD-0001` |
| **表头** | 纯英文，只留标准13列，禁中文/自定义列 | Email,Phone,First Name,... |

## 清洗函数（Python）

```python
def clean_phone(p):
    if not p: return ''
    digits = ''.join(ch for ch in str(p) if ch.isdigit())
    return digits[2:] if digits.startswith('00') else digits

def clean_email(e):
    if not e: return ''
    e = str(e).strip().lower().replace(' ','')
    return e if '@' in e and e not in ['-',''] else ''

def clean_name(n):
    if not n: return ''
    return ''.join(ch for ch in str(n).strip().lower() if ch.isalpha())

def clean_city(c):
    if not c: return ''
    return ''.join(ch for ch in str(c).lower() if ch.isalpha())

def clean_state(s, country):
    if not s: return ''
    us_map={'california':'ca','virginia':'va','texas':'tx','new york':'ny','florida':'fl'}
    s=str(s).strip().lower()
    return us_map[s] if country=='us' and s in us_map else ''.join(ch for ch in s if ch.isalpha())

def clean_zip(z):
    if not z: return ''
    return ''.join(ch for ch in str(z) if ch.isdigit())

country_code_map={'kuwait':'kw','saudi arabia':'sa','uae':'ae','united arab emirates':'ae',
                  'bahrain':'bh','switzerland':'ch','united states':'us','unite arab emirates':'ae'}

def fix_phone(p, country):
    cc = country_code_map.get(str(country).strip().lower())
    if p and cc=='us' and len(p)==10: return '1'+p
    elif p and country=='kuwait' and len(p)==8: return '965'+p
    return p
```

## 随机 Event Time 生成（用户要求）

用户要求：有日期的单子在原日期随机时分秒；无日期的单子随机整日期+时分秒。均用UTC(Z)格式。

```python
import random
def rand_hms():
    return f"{random.randint(9,21):02d}:{random.randint(10,59):02d}:{random.randint(10,59):02d}"

# 对每行(Event Time在index 9):
for i in range(1, len(vals)):
    cur = vals[i][9]
    if cur and cur.endswith('T00:00:00Z'):   # 有日期，随机时分秒
        vals[i][9] = f"{cur.split('T')[0]}T{rand_hms()}Z"
    elif not cur:                            # 无日期，随机整日期+时分秒
        m, dd = random.randint(1,9), random.randint(1,28)
        vals[i][9] = f"2026-{m:02d}-{dd:02d}T{rand_hms()}Z"
```

## 删除多余列（batchUpdate deleteDimension）

当需要删掉非标准列（如第2批加的 Status/Date/Payment 备注列）时，用 Sheets API deleteDimension，**必须从后往前删**避免索引偏移：

```python
import requests
creds.refresh(Request())  # 先刷新token
body = {"requests": [
    {"deleteDimension": {"range": {"sheetId": 1153089569, "dimension":"COLUMNS",
        "startIndex":15, "endIndex":16}}},  # P
    {"deleteDimension": {"range": {"sheetId": 1153089569, "dimension":"COLUMNS",
        "startIndex":14, "endIndex":15}}},  # O
    {"deleteDimension": {"range": {"sheetId": 1153089569, "dimension":"COLUMNS",
        "startIndex":13, "endIndex":14}}},  # N
]}
r = requests.post(f"https://sheets.googleapis.com/v4/spreadsheets/{SHEET_ID}:batchUpdate",
    headers={'Authorization': f'Bearer {token}', 'Content-Type':'application/json'}, json=body)
```

## 写入前必须确认

| 问题 | 解决 |
|------|------|
| `ConnectTimeout` to oauth2 | 没设代理，加环境变量 |
| `429` 限速 | 用全量 `ws.update()` 一次写完，别逐行写 |
| 表被清空但还在 | 先 `ws.get_all_values()` 读出来确认现有内容再改 |
| 服务账号 403 | 检查表是否已共享给 `sheets-agent-133@...` 为编辑者 |

## 写入前必须确认

1. 先 `ws.get_all_values()` 读取现有内容，看已有数据到哪一行（避免覆盖用户已有数据）
2. 确认新数据和旧数据是追加还是覆盖——除非明确要求覆盖，否则保留原有行，追加新行
