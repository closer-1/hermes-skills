#!/root/.hermes/hermes-agent/venv/bin/python3
"""
Instagram Reels 全自动监控 + 写入Google Sheets + 涨幅标记
每天5点由cron触发，输出报告到Telegram

v2.1 - Fixed: URL encoding for sheet ranges, grid expansion for columns > Z
"""
import requests, json, os, time, sys, re, random
from datetime import datetime, timedelta

import urllib.parse

# ========== 配置 ==========
COOKIES_FILE = "/root/.hermes/cookies/instagram_cookies.json"
PROXY = "http://127.0.0.1:10809"
SPREADSHEET_ID = "1tl8y7GJemuH8nnzyKi5qZ_TjCOw0EY57FSszbV_RNsw"
GCP_SA_FILE = "/root/.hermes/gcp-service-account.json"
HISTORY_DIR = "/root/.hermes/data"

# 已移除：purecraftcuir（号被找回）, nadaszcelt（无公开数据/已死）
# 注：bagmaster6688 早已重新加入监控（见下方 INITIAL_LIMITS），旧注释曾误写为"已移除"，2026-09-29 更正。

# ===== 自动扩量机制（2026-08-01 新增）=====
# 不再写死监控数。每个账号的监控条数存入状态文件 react_tracking_state.json，
# 每次运行自动探测账号当前实际 video reels 总数，若发现新素材(实际数>已监控数)
# 则自动扩大监控范围（更新一个扩大一个）。SAFE_CAPS 仅作超时保护上限，非写入量。
STATE_FILE = "/root/.hermes/data/reel_tracking_state.json"
# 各账号安全保护上限（防止探测翻页过多导致cron超时），不是监控目标数
SAFE_CAPS = {
    "hue66328": 150,
    "hu975380": 200,
    "firenzeluxcraft": 150,
    "yikenwan": 420,       # 产品号，全量监控（实测373条）
    "bagmaster6688": 400,  # 同行号，全量监控内容素材（A 方案下唯一账号，给足断档追平空间）
}
# 初始监控数：首次运行/状态缺失时的默认值（=该号实测应监控素材数）
INITIAL_LIMITS = {
    "hue66328": 57,        # 人设号：剔产品后留57人设（124=67产品+57人设）
    "hu975380": 81,        # 人设号：剔产品后留81人设（149=68产品+81人设）
    "firenzeluxcraft": 53, # 人设号：剔产品后留53人设（109=56产品+53人设）
    "yikenwan": 373,       # 产品号：直接监控全部（实测373条，不过滤）
    "bagmaster6688": 195,  # 同行号：几乎全是内容素材（198=1纯tag+195内容）
}
# ===== 素材类型过滤（仅人设号开启，产品号/同行号按需）=====
# 人设号：剔除"纯#tag"产品素材，只监控真人讲解类人设素材。
# 产品号(yikenwan)：全量监控，不过滤。同行号(bagmaster6688)：剔除极少纯#tag，基本全量。
SKIP_HASH_ONLY = {
    "hue66328": True,       # 人设号：剔纯#tag产品
    "hu975380": True,       # 人设号：剔纯#tag产品
    "firenzeluxcraft": True,  # 人设号：剔纯#tag产品
    "yikenwan": False,      # 产品号：直接监控全部，不过滤
    "bagmaster6688": True,  # 同行号：剔纯#tag(仅1条)，基本全量监控内容
}

# ===== 本次运行监控的账号（2026-09-29 用户选定 A 方案）=====
# A 方案：只监控同行号 bagmaster6688。单号请求量约为原来的 1/5，最不易再触发 IG spam 节流。
# 其余 4 个号的配置（INITIAL_LIMITS / SAFE_CAPS / SKIP_HASH_ONLY）全部保留未动。
# 想恢复全量：把这行改成 list(INITIAL_LIMITS.keys()) 即可，无需改别处。
ACTIVE_ACCOUNTS = ["bagmaster6688"]

# 单号翻页超时放宽（断档 24 天，bagmaster6688 可能已长到 300+ 条 → 约 30+ 页）。
# 多号运行时自动收紧回 120s，避免 5 个号累加超出 cron 的 300s 脚本时限。
PAGE_TIMEOUT = 210 if len(ACTIVE_ACCOUNTS) == 1 else 120


def is_hash_only_product(caption):
    """判断是否为纯 hashtag 产品素材（如仅 '#bag'、'##bag'、'#bag bag'），无实质讲解文案。
    规则：去掉所有 #开头标签（含多井号、井号后带词）后，若剩余实质文字 <5 个字符则视为产品。"""
    if not caption or not caption.strip():
        return True
    # 去掉所有 #单词 标签（兼容 '##bag' 双井号、'#bag bag' 等）
    text = re.sub(r"#[\w]+", "", caption)
    text = re.sub(r"#\s+", "", text).strip()   # 处理多余井号残留
    text = re.sub(r"\s+", " ", text).strip()
    return len(text) < 5


def is_persona(caption, skip_hash_only=False):
    """判断素材是否应纳入监控（人设素材）。skip_hash_only=True 时，纯#tag产品剔除。"""
    if skip_hash_only and is_hash_only_product(caption):
        return False
    return True

def load_state():
    """读取每个账号当前应监控的素材数。缺失则用 INITIAL_LIMITS 兜底。"""
    state = {}
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE) as f:
                saved = json.load(f)
                state = saved.get("limits", saved)
        except Exception:
            state = {}
    for acc, init in INITIAL_LIMITS.items():
        if acc not in state or not isinstance(state.get(acc), int):
            state[acc] = init
    return state

def save_state(state):
    with open(STATE_FILE, "w") as f:
        json.dump({"limits": state, "updated_at": datetime.now().isoformat()}, f, indent=2)


MOBILE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Linux; Android 14; Pixel 8 Pro) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Mobile Safari/537.36",
    "Accept": "*/*",
    "Accept-Language": "en-US,en;q=0.9",
    "X-IG-App-ID": "936619743392459",
    "X-Requested-With": "XMLHttpRequest",
    "Referer": "https://www.instagram.com/",
    "Origin": "https://www.instagram.com",
}

os.environ["http_proxy"] = PROXY
os.environ["https_proxy"] = PROXY


def log(msg):
    now = datetime.now().strftime("%H:%M:%S")
    print(f"[{now}] {msg}")
    sys.stdout.flush()


def col_letter(idx):
    """0-based 列索引 → Excel 列字母（支持超过 52 列，如 51→AZ, 52→BA）。"""
    n = idx + 1
    s = ""
    while n > 0:
        n, rem = divmod(n - 1, 26)
        s = chr(65 + rem) + s
    return s


# ========== Helper for Sheets API ==========
def url_enc_range(sheet_name, range_str):
    """Return URL-encoded A1 notation range with single-quoted sheet name."""
    return urllib.parse.quote(f"'{sheet_name}'!{range_str}", safe='')

def sheets_get(spreadsheet_id, sheet_name, range_str, headers):
    rng = url_enc_range(sheet_name, range_str)
    return requests.get(
        f"https://sheets.googleapis.com/v4/spreadsheets/{spreadsheet_id}/values/{rng}",
        headers=headers, timeout=45)

def sheets_put(spreadsheet_id, sheet_name, range_str, values, headers):
    rng = url_enc_range(sheet_name, range_str)
    body = {"range": f"'{sheet_name}'!{range_str}", "majorDimension": "ROWS", "values": values}
    return requests.put(
        f"https://sheets.googleapis.com/v4/spreadsheets/{spreadsheet_id}/values/{rng}",
        headers=headers, json=body, params={"valueInputOption": "USER_ENTERED"}, timeout=60)

def expand_grid(spreadsheet_id, sid, needed_cols, headers):
    """Expand sheet grid to accommodate needed columns."""
    requests.post(
        f"https://sheets.googleapis.com/v4/spreadsheets/{spreadsheet_id}:batchUpdate",
        headers=headers, json={"requests": [{
            "updateSheetProperties": {
                "properties": {"sheetId": sid, "gridProperties": {"columnCount": needed_cols}},
                "fields": "gridProperties.columnCount"
            }
        }]}, timeout=15)


# ========== 第一步：跑监控 ==========
log("📡 暖IG session...")
with open(COOKIES_FILE) as f:
    cookies_data = json.load(f)

session = requests.Session()
for k, v in cookies_data.items():
    session.cookies.set(k, v, domain=".instagram.com", path="/")
session.headers.update(MOBILE_HEADERS)

resp = session.get("https://www.instagram.com/", proxies={"http": PROXY, "https": PROXY}, timeout=30)
csrf = session.cookies.get("csrftoken", domain=".instagram.com")
if csrf:
    session.headers.update({"X-CSRFToken": csrf})
log(f"Session: status={resp.status_code}, csrf={'✅' if csrf else '❌'}")


def fetch_reels(username, max_count=999, page_timeout=120):
    all_reels, max_id = [], None
    start_time = time.time()
    first_page = True
    while len(all_reels) < max_count:
        if time.time() - start_time > page_timeout:
            log(f"  ⏰ 单账号超过{page_timeout}s，停止获取")
            break
        needed = max_count - len(all_reels)
        params = {"count": min(12, needed)}
        if max_id:
            params["max_id"] = max_id
        try:
            r = session.get(
                f"https://www.instagram.com/api/v1/feed/user/{username}/username/",
                params=params, proxies={"http": PROXY, "https": PROXY}, timeout=45,
            )
        except:
            break
        if r.status_code != 200:
            log(f"  ⚠️ API返回HTTP {r.status_code}")
            break
        content_type = r.headers.get("Content-Type", "")
        if "application/json" not in content_type and "text/javascript" not in content_type:
            log(f"  ⚠️ API返回非JSON (Content-Type: {content_type}), size={len(r.content)}, 可能是cookie过期")
            break
        data = r.json()
        items = data.get("items", [])
        if not items:
            if first_page:
                log(f"  ⚠️ 账号无公开数据（可能已删除/私密/不存在）")
            break
        first_page = False
        for reel in items:
            if reel.get("media_type") == 2:
                all_reels.append({
                    "id": reel.get("code", ""),
                    "views": reel.get("play_count", 0),
                    "like_count": reel.get("like_count", 0),
                    "comment_count": reel.get("comment_count", 0),
                    "taken_at": reel.get("taken_at", 0),
                    "caption": (reel.get("caption") or {}).get("text", ""),
                })
        if not data.get("more_available"):
            break
        max_id = data.get("next_max_id")
        # 反滥用保护：每页间隔随机化，避免固定节奏被IG风控规律识别
        time.sleep(random.uniform(0.4, 1.2))
    all_reels.sort(key=lambda r: r.get("taken_at", 0), reverse=True)
    return all_reels[:max_count]


all_data = {}
state = load_state()
today = datetime.now().strftime("%Y-%m-%d")
log(f"📊 监控 {today}（自动扩量模式）")

expanded_notice = []
filtered_notice = []
for username in ACTIVE_ACCOUNTS:
    # 当前应监控数 + 探测窗口（多抓若干条探测是否有新素材）
    current_monitor = state.get(username, INITIAL_LIMITS[username])
    # 探测窗口 = 当前数 + 涨幅探测余量(15条)，但不超过 SAFE_CAP 防超时
    fetch_cnt = min(current_monitor + 15, SAFE_CAPS.get(username, current_monitor + 15))
    reels = fetch_reels(username, fetch_cnt, page_timeout=PAGE_TIMEOUT)
    if not reels:
        log(f"  {username}: ❌ 无数据")
        continue
    # 过滤产品素材（纯#tag）——只对已配置 SKIP_HASH_ONLY 的账号生效
    skip_hash = SKIP_HASH_ONLY.get(username, False)
    if skip_hash:
        before = len(reels)
        reels = [r for r in reels if is_persona(r.get("caption", ""), skip_hash_only=True)]
        dropped = before - len(reels)
        if dropped > 0:
            filtered_notice.append(f"{username} 剔除{dropped}条产品素材")
    actual_count = len(reels)  # 过滤后实际人设素材条数
    truncated = reels  # 全部纳入监控（自动扩量）
    # 自动扩量：新人设素材出现(实际数>当前监控数) → 自动扩大监控范围
    if actual_count > current_monitor:
        state[username] = actual_count
        save_state(state)
        added = actual_count - current_monitor
        expanded_notice.append(f"{username}: {current_monitor}→{actual_count}（+{added}）")
    all_data[username] = {"reels": truncated, "total": len(truncated), "date": today}
    tv = sum(r["views"] for r in truncated)
    tl = sum(r.get("like_count", 0) for r in truncated)
    log(f"  {username}: {len(truncated)}条 ▶{tv:,} ♥{tl}")
    # 反滥用保护：账号间随机间隔2~6秒，模拟人工查阅节奏，降低单次全量轮询的机器特征
    time.sleep(random.uniform(2, 6))

if filtered_notice:
    log("  🚫 产品素材过滤: " + "; ".join(filtered_notice))
if expanded_notice:
    log("  🔄 自动扩量: " + "; ".join(expanded_notice))
save_state(state)

# 保存
os.makedirs(HISTORY_DIR, exist_ok=True)
outfile = os.path.join(HISTORY_DIR, f"instagram_{today}.json")
with open(outfile, "w") as f:
    json.dump(all_data, f, indent=2)
log(f"✅ 数据保存: {outfile}")


# ========== 第二步：写入Google Sheets ==========
log("\n📤 写入Google Sheets...")
from google.oauth2.service_account import Credentials
import google.auth.transport.requests as google_requests

gcp_creds = Credentials.from_service_account_file(
    GCP_SA_FILE,
    scopes=["https://www.googleapis.com/auth/spreadsheets", "https://www.googleapis.com/auth/drive"],
)
gcp_creds.refresh(google_requests.Request())
auth_headers = {"Authorization": f"Bearer {gcp_creds.token}", "Content-Type": "application/json"}

resp = requests.get(
    f"https://sheets.googleapis.com/v4/spreadsheets/{SPREADSHEET_ID}?fields=sheets.properties",
    headers=auth_headers, timeout=45,
)
sheet_id_map = {s["properties"]["title"]: s["properties"]["sheetId"] for s in resp.json()["sheets"]}

accounts = list(ACTIVE_ACCOUNTS)

for acc in accounts:
    sid = sheet_id_map.get(acc)
    if sid is None:
        log(f"  {acc}: 无Sheet，跳过")
        continue
    
    # 读取当前表格 (读足够宽，超过52列，避免漏读今天已存在列导致重复追加)
    r = sheets_get(SPREADSHEET_ID, acc, "A1:GC", auth_headers)
    vals = r.json().get("values", [])
    header = vals[0] if vals else []
    
    play_col = next((i for i, h in enumerate(header) if today in h and "播放" in h), None)
    like_col = next((i for i, h in enumerate(header) if today in h and "点赞" in h), None)
    
    reel_data = all_data.get(acc, {}).get("reels", [])
    new_map = {r["id"]: (r["views"], r.get("like_count", 0)) for r in reel_data}
    
    if play_col is not None:
        # 已有今天列 → 覆盖更新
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
                    p_letter = col_letter(play_col)
                    l_letter = col_letter(like_col)
                    updates.append({"range": f"'{acc}'!{p_letter}{row_idx+1}", "values": [[str(v)]]})
                    updates.append({"range": f"'{acc}'!{l_letter}{row_idx+1}", "values": [[str(lk)]]})
        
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
            ec = col_letter(len(header) - 1)
            sheets_put(SPREADSHEET_ID, acc, f"A{new_start}:{ec}{new_start + len(new_rows) - 1}", new_rows, auth_headers)
        
        log(f"  {acc}: 更新{len(updates)//2}条, 新增{len(new_rows)}条")
    else:
        # 没有今天列 → 追加新列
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
        
        # First expand grid if needed
        new_col_count = len(new_header)
        if new_col_count > 26:
            expand_grid(SPREADSHEET_ID, sid, new_col_count + 5, auth_headers)
        
        ec = col_letter(new_col_count - 1)
        result = sheets_put(SPREADSHEET_ID, acc, f"A1:{ec}{len(new_rows)}", new_rows, auth_headers)
        status = "✅" if result.status_code == 200 else f"⚠️{result.status_code}"
        log(f"  {acc}: {status} 追加列→{new_col_count}列, {len(new_rows)}行")
    
    time.sleep(0.5)

log("✅ Sheets写入完成")


# ========== 数据完整性校验（2026-08-11 新增，防止cron"ok"但写入失败/缺数据） ==========
log("\n🔍 数据完整性校验...")
def ensure_int(v):
    try: return int(float(v))
    except: return 0

validate_issues = []
for acc in accounts:
    sid = sheet_id_map.get(acc)
    if sid is None:
        continue
    try:
        r = sheets_get(SPREADSHEET_ID, acc, "A1:GC", auth_headers)
        vals = r.json().get("values", [])
        if not vals:
            validate_issues.append(f"⚠️ {acc}: 表格无数据")
            continue
        header = vals[0]
        play_col = next((i for i, h in enumerate(header) if today in h and "播放" in h), None)
        like_col = next((i for i, h in enumerate(header) if today in h and "点赞" in h), None)
        prev_play = next((i for i, h in enumerate(header)
                          if (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d") in h and "播放" in h), None)

        if play_col is None:
            validate_issues.append(f"❌ {acc}: 今天({today})写入的播放列未找到！")
            continue

        # 数据行（A列有ID）
        data_rows = [row for row in vals[1:] if row and row[0].strip()]
        total_rows = len(data_rows)

        # 1) 今天列的有值行数 vs 采集到的 reel 数
        today_rows = sum(1 for row in data_rows if play_col < len(row) and str(row[play_col]).strip())
        scraped = len(all_data.get(acc, {}).get("reels", []))
        if today_rows < scraped * 0.9:
            validate_issues.append(f"⚠️ {acc}: 今天写入{scraped}条应写, 但表格只有{today_rows}行有值")

        # 2) 昨天列缺失导致的对比预警
        if prev_play is None:
            validate_issues.append(f"🟡 {acc}: 缺前一天({(datetime.now()-timedelta(days=1)).strftime('%Y-%m-%d')})列, 无法做涨幅对比")
            continue

        # 3) 播放量合理性：今天 vs 昨天（只应增长）
        drops = 0; rises = 0; drop_rows = []
        for row in data_rows:
            pv = ensure_int(row[prev_play]) if prev_play < len(row) else 0
            cv = ensure_int(row[play_col]) if play_col < len(row) else 0
            if pv > 0 and cv < pv:
                drops += 1
                if len(drop_rows) < 3:
                    drop_rows.append(f"{row[0].strip()}:{pv}→{cv}")
            elif cv > pv:
                rises += 1
        if drops > 0 and drops >= total_rows * 0.9:
            validate_issues.append(f"⚠️ {acc}: 播放量全线下降({drops}/{total_rows}) — 疑似IG清洗/删帖, 非脚本问题")
        elif drops > total_rows * 0.3:
            validate_issues.append(f"🟡 {acc}: {drops}条播放量下降({drops}/{total_rows}), 例:{drop_rows}")

        log(f"  {acc}: 今天列{today_rows}行, 较昨日↑{rises} ↓{drops}")
    except Exception as e:
        validate_issues.append(f"❌ {acc}: 校验异常 {e!r}")

if validate_issues:
    log("⚠️ 校验发现问题 (" + str(len(validate_issues)) + "条):")
    for iss in validate_issues:
        log("    " + iss)
else:
    log("✅ 数据完整性校验通过：所有账号今天数据已完整写入且播放量合理")


# ========== 第三步：涨幅标记 ==========
log("\n🎨 标记涨幅...")

for acc in accounts:
    sid = sheet_id_map.get(acc)
    if sid is None:
        continue
    
    r = sheets_get(SPREADSHEET_ID, acc, "A1:GC", auth_headers)
    vals = r.json().get("values", [])
    if not vals:
        continue
    header = vals[0]
    
    yesterday_str = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    play_prev = next((i for i, h in enumerate(header) if yesterday_str in h and "播放" in h), None)
    play_curr = next((i for i, h in enumerate(header) if today in h and "播放" in h), None)
    
    if play_prev is None or play_curr is None:
        log(f"  {acc}: 缺对比列 (prev={yesterday_str}, curr={today})")
        continue
    
    # 清除旧格式
    clear_reqs = [{
        "repeatCell": {
            "range": {"sheetId": sid, "startRowIndex": 0, "endRowIndex": len(vals),
                      "startColumnIndex": play_curr, "endColumnIndex": play_curr + 2},
            "cell": {
                "userEnteredFormat": {
                    "backgroundColor": {"red": 1, "green": 1, "blue": 1},
                    "textFormat": {"bold": False, "foregroundColor": {"red": 0, "green": 0, "blue": 0}},
                },
                "note": "",
            },
            "fields": "userEnteredFormat(backgroundColor,textFormat),note",
        }
    }]
    requests.post(
        f"https://sheets.googleapis.com/v4/spreadsheets/{SPREADSHEET_ID}:batchUpdate",
        headers=auth_headers, json={"requests": clear_reqs}, timeout=30,
    )
    time.sleep(0.3)
    
    # 计算涨幅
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

log("\n✅ 全部完成！")


# ========== 输出报告 ==========
log("\n📋 今日报告")
log("=" * 40)
total_views_all = 0
for username, data in all_data.items():
    tv = sum(r["views"] for r in data["reels"])
    tl = sum(r.get("like_count", 0) for r in data["reels"])
    total_views_all += tv
    log(f"{username}: {data['total']}条 ▶{tv:,} ♥{tl}")
    top1 = data["reels"][0] if data["reels"] else None
    if top1:
        log(f"  最佳: {top1['id']} ▶{top1['views']:,}")
log(f"\n总播放量: {total_views_all:,}")
log(f"已更新: https://docs.google.com/spreadsheets/d/{SPREADSHEET_ID}")
