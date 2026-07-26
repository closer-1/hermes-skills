#!/usr/bin/env python3
"""
广告数据 × INS Reels播放量 交叉分析
从Facebook Ads Manager导出的XLSX + Instagram Reels监控数据
计算PESO付费×自然效率模型，识别最佳WhatsApp素材
"""
import openpyxl
import json
import os
from collections import defaultdict

# ===== 配置 =====
AD_XLSX_PATH = "/root/.hermes/cache/documents/doc_bf793e3b60ab_广告数据表格.xlsx"
INS_DATA_PATH = "/root/.hermes/data"  # 目录，找最新的 instagram_YYYY-MM-DD.json
SHEET_NAME = "Raw Data Report"

def load_ad_data(xlsx_path, sheet_name):
    """从Facebook Ads Manager XLSX加载广告数据"""
    wb = openpyxl.load_workbook(xlsx_path, data_only=True)
    ws = wb[sheet_name]

    ad_stats = defaultdict(lambda: {
        "cost": 0, "messages": 0, "visits": 0,
        "impressions": 0, "campaigns": set(), "days": set()
    })

    for row in ws.iter_rows(min_row=2, values_only=True):
        if not row or len(row) < 10:
            continue
        campaign, ad_name, day, start, end, cost, result_type, result = row[:8]
        impressions = row[9] if len(row) > 9 else 0

        if not cost or not ad_name:
            continue
        try:
            cost_f = float(cost) if cost else 0
        except (ValueError, TypeError):
            cost_f = 0
        try:
            imps = float(impressions) if impressions else 0
        except (ValueError, TypeError):
            imps = 0

        msgs = float(result) if result and str(result_type) == "消息对话发起次数" else 0
        visits = float(result) if result and str(result_type) == "Instagram 主页访问量" else 0

        sid = str(ad_name).strip()
        ad_stats[sid]["cost"] += cost_f
        ad_stats[sid]["messages"] += msgs
        ad_stats[sid]["visits"] += visits
        ad_stats[sid]["impressions"] += imgs
        ad_stats[sid]["campaigns"].add(str(campaign))
        ad_stats[sid]["days"].add(str(day))

    return ad_stats

def load_latest_ins_data(data_dir):
    """加载最新的INS Reels监控数据"""
    files = [f for f in os.listdir(data_dir) if f.startswith("instagram_") and f.endswith(".json")]
    if not files:
        return {}
    latest = sorted(files)[-1]
    with open(os.path.join(data_dir, latest)) as f:
        return json.load(f)

def build_reel_lookup(ins_data):
    """建立 Reel ID → 播放量/账号 映射"""
    reel_views = {}
    reel_account = {}
    for username, d in ins_data.items():
        for r in d.get("reels", []):
            rid = r["id"]
            reel_views[rid] = r["views"]
            reel_account[rid] = username
    return reel_views, reel_account

def match_account(campaigns):
    """从广告系列名称反推账号"""
    known_accounts = ["hue66328", "hu975380", "purecraftcuir",
                      "nadaszcelt", "firenzeluxcraft", "yikenwan"]
    for campaign in campaigns:
        c = campaign.lower()
        for acc in known_accounts:
            if acc in c or acc.replace("@", "") in c:
                return acc
    return "?"

def analyze(ad_stats, reel_views, reel_account):
    """执行交叉分析"""
    # 构建匹配列表
    matched = []
    for sid, s in ad_stats.items():
        if s["messages"] == 0 and s["visits"] == 0:
            continue
        views = reel_views.get(sid, 0)
        account = reel_account.get(sid, "?")
        if account == "?":
            account = match_account(s["campaigns"])
        cpm = s["cost"] / max(s["impressions"], 0.01) * 1000
        cost_per_msg = s["cost"] / max(s["messages"], 0.01)
        cost_per_visit = s["cost"] / max(s["visits"], 0.01)
        matched.append({
            "id": sid, "account": account,
            "cost": round(s["cost"], 2),
            "messages": int(s["messages"]),
            "visits": int(s["visits"]),
            "impressions": int(s["impressions"]),
            "cpm": round(cpm, 2),
            "cost_per_msg": round(cost_per_msg, 2),
            "cost_per_visit": round(cost_per_visit, 2),
            "views": views,
            "days": len(s["days"]),
        })

    # ===== 视图1：成本效率 =====
    valid_msg = [m for m in matched if m["messages"] >= 3 and m["views"] > 0]
    valid_msg.sort(key=lambda x: x["cost_per_msg"])

    print("=" * 80)
    print("📊 广告素材 × INS流量 交叉分析")
    print("=" * 80)
    print("共 %d 个素材有广告成效记录" % len(matched))
    print()

    print("【1】消息成本效率 TOP 15（消息≥3 + 有INS播放）")
    print("%-22s %-14s %10s %5s %9s %10s %8s %4s" %
          ("素材ID", "账号", "成本/消息", "消息", "INS播放", "展示", "CPM", "天数"))
    print("-" * 85)
    for m in valid_msg[:15]:
        print("%-22s %-14s $%8.2f %5d %9s %10s $%7.2f %4d" % (
            m["id"], m["account"], m["cost_per_msg"], m["messages"],
            format(m["views"], ","), format(m["impressions"], ","),
            m["cpm"], m["days"]))

    # ===== 视图2：转化漏斗 =====
    valid_both = [m for m in matched if m["messages"] >= 3 and m["views"] > 100]
    valid_both.sort(key=lambda x: x["messages"] / max(x["views"], 1), reverse=True)

    print()
    print("【2】INS流量→广告消息 转化漏斗 TOP 15")
    print("%-22s %-14s %9s %10s %5s %8s %9s %10s" %
          ("素材ID", "账号", "INS播放", "广告展示", "消息", "播→消率", "展→消率", "成本/消息"))
    print("-" * 90)
    for m in valid_both[:15]:
        play_to_msg = m["messages"] / max(m["views"], 1) * 100
        imp_to_msg = m["messages"] / max(m["impressions"], 1) * 100
        print("%-22s %-14s %9s %10s %5d %7.3f%% %8.3f%% $%8.2f" % (
            m["id"], m["account"],
            format(m["views"], ","), format(m["impressions"], ","),
            m["messages"], play_to_msg, imp_to_msg, m["cost_per_msg"]))

    # ===== 视图3：PESO综合评分 =====
    print()
    print("【3】PESO 付费×自然 交叉效率矩阵")
    print("%-22s %-14s %9s %5s %9s %10s %11s %8s" %
          ("素材ID", "账号", "广告花费", "消息", "INS播放", "成本/消息", "INS/展示比", "综合评分"))
    print("-" * 95)

    peso = []
    for m in matched:
        if m["views"] == 0:
            continue
        ins_ratio = m["views"] / max(m["impressions"], 1)
        efficiency = 1 / max(m["cost_per_msg"], 0.01)
        score = m["messages"] * efficiency * min(ins_ratio, 10)
        peso.append({**m, "ins_ratio": ins_ratio, "score": round(score, 1)})

    peso.sort(key=lambda x: x["score"], reverse=True)
    for m in peso[:15]:
        ins_ratio_pct = m["ins_ratio"] * 100
        print("%-22s %-14s $%8.2f %5d %9s $%8.2f %10.1f%% %8.1f" % (
            m["id"], m["account"], m["cost"], m["messages"],
            format(m["views"], ","), m["cost_per_msg"],
            ins_ratio_pct, m["score"]))

    # ===== 结论 =====
    print()
    print("=" * 80)
    print("📌 结论")
    print("=" * 80)

    # 各账号最佳
    print()
    print("各账号最佳素材:")
    best_per_account = defaultdict(list)
    for m in peso[:30]:
        best_per_account[m["account"]].append(m)
    for acc in ["hue66328", "hu975380", "purecraftcuir", "firenzeluxcraft", "yikenwan"]:
        items = best_per_account.get(acc, [])
        if items:
            best = items[0]
            print("  %s: 最佳 %s → 成本/消息 $%.2f, INS播放 %s, 评分 %.1f" % (
                acc, best["id"], best["cost_per_msg"],
                format(best["views"], ","), best["score"]))

    # 纯广告驱动
    low_ins = [m for m in valid_msg if m["views"] < 500 and m["messages"] >= 5]
    low_ins.sort(key=lambda x: x["cost_per_msg"])
    if low_ins:
        print()
        print("⚠️ 低INS播放但高消息转化（纯广告驱动）:")
        for m in low_ins[:10]:
            print("  %-22s %-14s INS▶%s 消息%d 成本/消息$%.2f" % (
                m["id"], m["account"],
                format(m["views"], ","), m["messages"], m["cost_per_msg"]))

    # 双驱动
    high_both = [m for m in peso if m["views"] > 2000 and m["messages"] >= 5]
    high_both.sort(key=lambda x: x["score"], reverse=True)
    if high_both:
        print()
        print("🔥 高INS播放+高消息转化（自然+付费双驱动）:")
        for m in high_both[:10]:
            print("  %-22s %-14s INS▶%s 消息%d CPM$%.2f 成本/消息$%.2f" % (
                m["id"], m["account"],
                format(m["views"], ","), m["messages"],
                m["cpm"], m["cost_per_msg"]))

if __name__ == "__main__":
    ad_stats = load_ad_data(AD_XLSX_PATH, SHEET_NAME)
    ins_data = load_latest_ins_data(INS_DATA_PATH)
    reel_views, reel_account = build_reel_lookup(ins_data)
    analyze(ad_stats, reel_views, reel_account)
