#!/root/.hermes/hermes-agent/venv/bin/python3
"""
Standalone Google Sheets uploader for Instagram Reels data.
Reads from saved JSON, writes to Sheets, marks growth.
Run after instagram_reel_monitor.py if it timed out on sheets phase.
"""
import requests, json, os, sys, time
from datetime import datetime, timedelta
from google.oauth2.service_account import Credentials
import google.auth.transport.requests as google_requests

SPREADSHEET_ID = "1tl8y7GJemuH8nnzyKi5qZ_TjCOw0EY57FSszbV_RNsw"
GCP_SA_FILE = "/root/.hermes/gcp-service-account.json"
HISTORY_DIR = "/root/.hermes/data"
PROXY = "http://127.0.0.1:10809"

os.environ["http_proxy"] = PROXY
os.environ["https_proxy"] = PROXY

today = datetime.now().strftime("%Y-%m-%d")
yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")

def log(msg):
    now = datetime.now().strftime("%H:%M:%S")
    print(f"[{now}] {msg}")
    sys.stdout.flush()

# Load data
data_file = os.path.join(HISTORY_DIR, f"instagram_{today}.json")
if not os.path.exists(data_file):
    log(f"❌ 数据文件不存在: {data_file}")
    sys.exit(1)

with open(data_file) as f:
    all_data = json.load(f)
log(f"📂 读取 {len(all_data)} 个账号")

# Auth
gcp_creds = Credentials.from_service_account_file(
    GCP_SA_FILE,
    scopes=["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"],
)
auth_req = google_requests.Request()
gcp_creds.refresh(auth_req)
token = gcp_creds.token
auth_headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
log("✅ GCP认证成功")

# Get sheet metadata
resp = requests.get(
    f"https://sheets.googleapis.com/v4/spreadsheets/{SPREADSHEET_ID}?fields=sheets.properties",
    headers=auth_headers, timeout=15,
)
sheet_id_map = {}
for s in resp.json()["sheets"]:
    sheet_id_map[s["properties"]["title"]] = s["properties"]["sheetId"]
log(f"📊 找到 {len(sheet_id_map)} 个Sheet")

accounts = list(all_data.keys())
total_updates = 0
total_new = 0
total_green = 0

# ========== STEP 1: Write data ==========
log("\n📤 写入数据...")

for acc in accounts:
    sid = sheet_id_map.get(acc)
    if sid is None:
        log(f"  {acc}: 无Sheet，跳过")
        continue

    reel_data = all_data[acc]["reels"]
    new_map = {r["id"]: (r["views"], r.get("like_count", 0)) for r in reel_data}

    # Read current table
    r = requests.get(
        f"https://sheets.googleapis.com/v4/spreadsheets/{SPREADSHEET_ID}/values/'{acc}'!A1:Z",
        headers=auth_headers, timeout=15,
    )
    vals = r.json().get("values", [])
    header = vals[0] if vals else []

    play_col = next((i for i, h in enumerate(header) if today in h and "播放" in h), None)
    like_col = next((i for i, h in enumerate(header) if today in h and "点赞" in h), None)

    if play_col is not None:
        # Overwrite existing rows
        updates = []
        existing_ids = set()
        for row_idx in range(1, len(vals)):
            row = vals[row_idx]
            rid = row[0].strip() if row and row[0] else ""
            existing_ids.add(rid)
            if rid in new_map:
                v, lk = new_map[rid]
                old_v = int(float(row[play_col])) if play_col < len(row) and row[play_col] else -1
                old_l = int(float(row[like_col])) if like_col < len(row) and row[like_col] else -1
                if old_v != v or old_l != lk:
                    p_letter = chr(65 + play_col) if play_col < 26 else "A" + chr(65 + play_col - 26)
                    l_letter = chr(65 + like_col) if like_col < 26 else "A" + chr(65 + like_col - 26)
                    updates.append({"range": f"'{acc}'!{p_letter}{row_idx+1}", "values": [[str(v)]]})
                    updates.append({"range": f"'{acc}'!{l_letter}{row_idx+1}", "values": [[str(lk)]]})

        # New rows
        new_reels = [r for r in reel_data if r["id"] not in existing_ids]
        new_rows = []
        for r in new_reels:
            nr = [""] * len(header)
            nr[0] = r["id"]
            nr[play_col] = str(r["views"])
            nr[like_col] = str(r.get("like_count", 0))
            new_rows.append(nr)

        if updates:
            for i in range(0, len(updates), 100):
                batch = updates[i:i+100]
                body = {"valueInputOption": "USER_ENTERED", "data": batch}
                requests.post(
                    f"https://sheets.googleapis.com/v4/spreadsheets/{SPREADSHEET_ID}/values:batchUpdate",
                    headers=auth_headers, json=body, timeout=60,
                )

        if new_rows:
            new_start = len(vals) + 1
            ec = chr(64 + len(header))
            range_str = f"'{acc}'!A{new_start}:{ec}{new_start + len(new_rows) - 1}"
            body = {"range": range_str, "majorDimension": "ROWS", "values": new_rows}
            requests.post(
                f"https://sheets.googleapis.com/v4/spreadsheets/{SPREADSHEET_ID}/values/{range_str}:append",
                headers=auth_headers, json=body,
                params={"valueInputOption": "USER_ENTERED", "insertDataOption": "INSERT_ROWS"},
                timeout=60,
            )

        log(f"  {acc}: 更新{len(updates)//2}条, 新增{len(new_rows)}条")
        total_updates += len(updates)//2
        total_new += len(new_rows)
    else:
        # Append new columns
        new_header = header + [f"{today} 播放", f"{today} 点赞"]
        new_rows = [new_header]
        existing_ids = set()

        for row in vals[1:]:
            rid = row[0].strip() if row and row[0] else ""
            existing_ids.add(rid)
            if rid in new_map:
                v, lk = new_map[rid]
                new_row = row + [str(v), str(lk)]
            else:
                new_row = row + ["", ""]
            new_rows.append(new_row)

        for r in reel_data:
            if r["id"] not in existing_ids:
                nr = [""] * len(new_header)
                nr[0] = r["id"]
                nr[-2] = str(r["views"])
                nr[-1] = str(r.get("like_count", 0))
                new_rows.append(nr)

        ec = chr(64 + len(new_header))
        body = {"valueInputOption": "USER_ENTERED", "data": [{"range": f"'{acc}'!A1:{ec}{len(new_rows)}", "values": new_rows}]}
        requests.post(
            f"https://sheets.googleapis.com/v4/spreadsheets/{SPREADSHEET_ID}/values:batchUpdate",
            headers=auth_headers, json=body, timeout=60,
        )
        log(f"  {acc}: 追加列, {len(new_rows)}行 x {len(new_header)}列")
        total_new += len(new_rows)

    time.sleep(0.5)

log(f"✅ Sheets写入完成: {total_updates}条更新, {total_new}条新增")

# ========== STEP 2: Mark growth ==========
log("\n🎨 标记涨幅...")

for acc in accounts:
    sid = sheet_id_map.get(acc)
    if sid is None:
        continue

    r = requests.get(
        f"https://sheets.googleapis.com/v4/spreadsheets/{SPREADSHEET_ID}/values/'{acc}'!A1:Z",
        headers=auth_headers, timeout=15,
    )
    vals = r.json().get("values", [])
    header = vals[0]

    play_prev = next((i for i, h in enumerate(header) if yesterday in h and "播放" in h), None)
    play_curr = next((i for i, h in enumerate(header) if today in h and "播放" in h), None)

    if play_prev is None or play_curr is None:
        log(f"  {acc}: 缺对比列 (prev={yesterday}, curr={today})")
        continue

    # Clear old formatting
    clear_reqs = []
    for ci in [play_curr, play_curr + 1]:
        clear_reqs.append({
            "repeatCell": {
                "range": {"sheetId": sid, "startRowIndex": 0, "endRowIndex": len(vals),
                          "startColumnIndex": ci, "endColumnIndex": ci + 1},
                "cell": {
                    "userEnteredFormat": {
                        "backgroundColor": {"red": 1, "green": 1, "blue": 1},
                        "textFormat": {"bold": False, "foregroundColor": {"red": 0, "green": 0, "blue": 0}},
                    },
                    "note": "",
                },
                "fields": "userEnteredFormat(backgroundColor,textFormat),note",
            }
        })
    requests.post(
        f"https://sheets.googleapis.com/v4/spreadsheets/{SPREADSHEET_ID}:batchUpdate",
        headers=auth_headers, json={"requests": clear_reqs}, timeout=60,
    )
    time.sleep(0.3)

    # Calculate growth
    mark_reqs = []
    green_count = 0
    for row_idx in range(1, len(vals)):
        row = vals[row_idx]
        if not row or not row[0]:
            continue
        try:
            prev_v = int(float(row[play_prev])) if play_prev < len(row) and row[play_prev] else 0
            curr_v = int(float(row[play_curr])) if play_curr < len(row) and row[play_curr] else 0
        except:
            continue

        if curr_v > prev_v and prev_v > 0:
            inc = curr_v - prev_v
            pct = round(inc / prev_v * 100, 1)
            mark_reqs.append({
                "repeatCell": {
                    "range": {"sheetId": sid, "startRowIndex": row_idx, "endRowIndex": row_idx + 1,
                              "startColumnIndex": play_curr, "endColumnIndex": play_curr + 1},
                    "cell": {
                        "userEnteredFormat": {
                            "backgroundColor": {"red": 0.8, "green": 0.95, "blue": 0.8},
                            "textFormat": {"bold": True, "foregroundColor": {"red": 0.0, "green": 0.4, "blue": 0.0}},
                        },
                        "note": f"📈 +{inc} (+{pct}%)",
                    },
                    "fields": "userEnteredFormat(backgroundColor,textFormat),note",
                }
            })
            green_count += 1

    for i in range(0, len(mark_reqs), 200):
        batch = mark_reqs[i:i+200]
        requests.post(
            f"https://sheets.googleapis.com/v4/spreadsheets/{SPREADSHEET_ID}:batchUpdate",
            headers=auth_headers, json={"requests": batch}, timeout=60,
        )

    log(f"  {acc}: 🟢 {green_count}个标记")
    total_green += green_count

log(f"\n✅ 全部完成！标记 {total_green} 条涨幅")
log(f"📊 表格: https://docs.google.com/spreadsheets/d/{SPREADSHEET_ID}")
