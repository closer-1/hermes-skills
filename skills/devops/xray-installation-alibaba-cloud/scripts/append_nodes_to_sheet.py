#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
把部署脚本产出的节点信息追加到「socks5和vless存放表格」。

用法:
  append_nodes_to_sheet.py 1.2.3.4 5.6.7.8     # 指定 IP
  append_nodes_to_sheet.py --all                # 扫 ~/.hermes/data/sheetrow_*.json

特点:
  * **按表头名定位**——列顺序/列数变了也不会错位（2026-09-27 踩过：用户在中间插了 3x-ui 三列导致错位）
  * IP 去重
  * 二维码用活公式，自动指向「vless节点代码」所在列
"""
import glob, json, os, sys, time

import gspread
from google.oauth2.service_account import Credentials

SA = "/root/.hermes/gcp-service-account.json"
SID = "1tbckJUvL4oEtHkWcE8waMWyf3aAh4nGI0kjJ06bVyU0"
DATA = "/root/.hermes/data"

# sheetrow JSON 的 key -> 表头名
FIELD_MAP = [
    ("服务器国别", "国别"),
    ("服务器备注", "备注"),
    ("服务器IP地址", "ip"),
    ("服务器账号", "root"),
    ("服务器密码", "root_pass"),
    ("3x-ui地址", "panel"),
    ("3x-ui账号", "panel_user"),
    ("3x-ui密码", "panel_pass"),
    ("vless节点代码", "vless_link"),
    ("socks节点ip地址", "socks_ip"),
    ("socks节点端口", "socks_port"),
    ("socks节点账号", "socks_user"),
    ("socks节点密码", "socks_pass"),
]


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--all" in sys.argv or not args:
        files = sorted(glob.glob(os.path.join(DATA, "sheetrow_*.json")))
    else:
        files = [os.path.join(DATA, "sheetrow_%s.json" % ip) for ip in args]

    payloads = []
    for f in files:
        if not os.path.exists(f):
            print("⚠️ 找不到 %s" % f)
            continue
        payloads.append(json.load(open(f)))
    if not payloads:
        print("没有可写入的数据")
        sys.exit(1)

    creds = Credentials.from_service_account_file(
        SA, scopes=["https://www.googleapis.com/auth/spreadsheets"])
    ws = gspread.authorize(creds).open_by_key(SID).worksheets()[0]
    gid = ws.id

    hdr = ws.row_values(1)
    idx = {h.strip(): i for i, h in enumerate(hdr)}
    if "服务器IP地址" not in idx:
        print("❌ 表头里找不到「服务器IP地址」，请检查表结构：%s" % hdr)
        sys.exit(1)
    vless_col = gspread.utils.rowcol_to_a1(1, idx.get("vless节点代码", 0) + 1).rstrip("1")
    print("表头(%d列) OK，vless节点代码在第 %s 列" % (len(hdr), vless_col))

    col_ip = ws.col_values(idx["服务器IP地址"] + 1)
    existing = set(v.strip() for v in col_ip[1:] if v.strip())
    next_row = max(len(col_ip) + 1, 2)

    rows, targets = [], []
    for p in payloads:
        ip = str(p.get("ip", "")).strip()
        if ip and ip in existing:
            print("⏭️  %s 已在表中，跳过" % ip)
            continue
        rownum = next_row + len(rows)
        vals = {}
        for head, key in FIELD_MAP:
            vals[head] = str(p.get(key, "") or "")
        vals["vless节点二维码"] = (
            '=IMAGE("https://api.qrserver.com/v1/create-qr-code/?size=300x300&data="'
            '&ENCODEURL(%s%d))' % (vless_col, rownum))
        rows.append([vals.get(h.strip(), "") for h in hdr])
        targets.append(ip)

    if not rows:
        print("没有新增行")
        sys.exit(0)

    need = next_row + len(rows)
    if ws.row_count < need:
        ws.add_rows(need - ws.row_count + 5)

    for attempt in range(3):
        try:
            ws.update("A%d" % next_row, rows, value_input_option="USER_ENTERED")
            break
        except Exception as e:
            print("写入重试 %d: %s" % (attempt + 1, str(e)[:140]))
            time.sleep(3)
    else:
        print("❌ 写入失败")
        sys.exit(1)

    try:
        ws.spreadsheet.batch_update({"requests": [{"updateDimensionProperties": {
            "range": {"sheetId": gid, "dimension": "ROWS",
                      "startIndex": next_row - 1, "endIndex": next_row - 1 + len(rows)},
            "properties": {"pixelSize": 160}, "fields": "pixelSize"}}]})
    except Exception as e:
        print("(行高设置跳过: %s)" % str(e)[:100])

    print("=====RESULT=====")
    for i, t in enumerate(targets):
        print("  ✅ 第%d行 <- %s" % (next_row + i, t))
    print("URL=https://docs.google.com/spreadsheets/d/%s/edit#gid=%s" % (SID, gid))


if __name__ == "__main__":
    main()
