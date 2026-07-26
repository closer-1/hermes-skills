#!/usr/bin/env python3
"""
Combined analysis: Instagram Reel data + Facebook Ads data
Determine which creative drives best WhatsApp funnel performance
"""
import json, os, openpyxl
from collections import defaultdict

def safe_float(v):
    if v is None or v == '' or v == 'None':
        return 0.0
    try:
        return float(v)
    except:
        return 0.0

def safe_int(v):
    if v is None or v == '' or v == 'None':
        return 0
    try:
        return int(float(v))
    except:
        return 0

# ===== 1. LOAD REEL DATA =====
history_dir = os.path.expanduser("~/.hermes/data/history")
files = sorted([f for f in os.listdir(history_dir) if f.startswith("instagram_")])
latest_file = files[-1]
print(f"📱 Latest Reel data: {latest_file}")

with open(os.path.join(history_dir, latest_file)) as f:
    reel_data = json.load(f)

for username in reel_data:
    info = reel_data[username]
    reels = info.get("reels", [])
    sorted_reels = sorted(reels, key=lambda r: r["views"], reverse=True)
    print(f"\n📊 {username} — {info.get('followers','?')} followers — Top 10 by views:")
    for r in sorted_reels[:10]:
        print(f"   #{r['rank']} {r['id']} — {r['views']:,} views")

# ===== 2. LOAD AD DATA (file 11 = complete) =====
xlsx = '/root/.hermes/cache/documents/doc_1ee23c2de241_每日导出数据表副本 (11).xlsx'
wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
ws = wb.active

headers = None
rows = []
for i, row in enumerate(ws.iter_rows(values_only=True)):
    if i == 0:
        headers = [str(h) if h else f"col_{i}" for i, h in enumerate(row)]
        continue
    rows.append(list(row))
wb.close()

print(f"\n\n📊 Ad data: {len(rows)} rows, {len(headers)} columns")
for i, h in enumerate(headers):
    print(f"   col[{i}] = {h}")

# ===== 3. GROUP BY CREATIVE (广告名称 = ad_name) =====
by_creative = defaultdict(list)
for r in rows:
    creative = str(r[2]) if r[2] and r[2] != 'None' else 'unknown'
    by_creative[creative].append(r)

print(f"\n🧩 Unique creatives: {len([c for c in by_creative if c != 'unknown'])}")

# ===== 4. CALCULATE METRICS PER CREATIVE =====
creative_stats = []
for creative, group in by_creative.items():
    if creative == 'unknown':
        continue
    
    spend = sum(safe_float(r[7]) for r in group)
    clicks = sum(safe_float(r[11]) for r in group)
    impressions = sum(safe_float(r[15]) for r in group)
    reach = sum(safe_float(r[16]) for r in group)
    follows = sum(safe_float(r[17]) for r in group)
    
    ctr = (clicks / impressions * 100) if impressions > 0 else 0
    cpm = (spend / impressions * 1000) if impressions > 0 else 0
    cpc = (spend / clicks) if clicks > 0 else 0
    
    # Collect outcome types (WhatsApp signals)
    outcome_types = defaultdict(float)
    for r in group:
        ot = str(r[8]) if r[8] else ''
        ov = safe_float(r[9])
        if ot and ov > 0:
            outcome_types[ot] += ov
    
    # Find the campaign name for context
    campaigns = set()
    for r in group:
        if r[0]:
            campaigns.add(str(r[0]))
    
    creative_stats.append({
        'creative': creative,
        'campaigns': list(campaigns)[:3],
        'spend': round(spend, 2),
        'clicks': int(clicks),
        'impressions': int(impressions),
        'reach': int(reach),
        'follows': int(follows),
        'ctr': round(ctr, 2),
        'cpm': round(cpm, 2),
        'cpc': round(cpc, 4),
        'outcomes': dict(outcome_types),
        'rows': len(group),
    })

# Sort by total spend desc
creative_stats.sort(key=lambda x: x['spend'], reverse=True)

# ===== 5. PRINT TOP CREATIVES =====
print(f"\n{'='*100}")
print(f"{'RANK':<5} {'CREATIVE (ad_name)':<20} {'SPEND':>8} {'IMPR':>8} {'CLICKS':>7} {'CTR%':>6} {'CPM':>7} {'CPC':>8} {'FOLLOWS':>7} {'ROWS':>5}")
print(f"{'-'*100}")
for i, s in enumerate(creative_stats[:35]):
    creative_short = s['creative'][:18] if s['creative'] else 'N/A'
    print(f"{i+1:<5} {creative_short:<20} ${s['spend']:<6.2f} {s['impressions']:<8,} {s['clicks']:<7,} {s['ctr']:<5.2f}% ${s['cpm']:<4.2f} ${s['cpc']:<6.4f} {s['follows']:<7,} {s['rows']:<5}")

# ===== 6. CROSS-REFERENCE REELS vs ADS =====
print(f"\n\n{'='*100}")
print(f"CROSS-REFERENCE: AD NAMES vs REEL IDS")
print(f"{'='*100}")

# Check if any ad_name matches reel IDs
ad_name_ids = set()
for s in creative_stats:
    # ad names might be reel IDs or descriptive names
    cn = s['creative'].strip()
    if len(cn) == 11 and cn.isalnum():  # typical reel ID format
        ad_name_ids.add(cn)

print(f"\nAd names that look like Reel IDs: {len(ad_name_ids)}")
for aid in sorted(ad_name_ids)[:20]:
    # Check which reels match
    for username in reel_data:
        reels = reel_data[username].get("reels", [])
        for r in reels:
            if r["id"] == aid:
                print(f"  ✅ {aid} — found in {username} — rank #{r['rank']}, {r['views']:,} views")

# ===== 7. FIND WHICH CREATIVES GENERATE WHATSAPP OUTCOMES =====
print(f"\n\n{'='*100}")
print(f"CREATIVES WITH WHATSAPP-EQUIVALENT OUTCOMES")
print(f"{'='*100}")

# List all outcome types found
all_outcomes = set()
for s in creative_stats[:50]:
    for ot in s['outcomes']:
        all_outcomes.add(ot)
print(f"\nAll outcome types found: {sorted(all_outcomes)}")

# Find creatives with high-priority outcomes (Lead, CompleteRegistration, Purchase)
print(f"\nTop 15 creatives by total outcome events:")
print(f"{'CREATIVE':<20} {'SPEND':>8} {'OUTCOMES':>40}")
for s in sorted(creative_stats, key=lambda x: sum(x['outcomes'].values()), reverse=True)[:15]:
    outcomes_str = ', '.join([f"{k}={int(v)}" for k, v in s['outcomes'].items() if v > 0])
    cn = s['creative'][:18]
    print(f"{cn:<20} ${s['spend']:<6.2f} {outcomes_str[:40]:>40}")

# ===== 8. FINAL ANALYSIS FOR WHATSAPP FUNNEL =====
print(f"\n\n{'='*100}")
print(f"🔍 WHATSAPP FUNNEL ANALYSIS — KEY FINDINGS")
print(f"{'='*100}")

# Identify creatives that seem to be Reels (by ID format)
print(f"\n📱 Reels that also ran as ads:")
for s in creative_stats[:50]:
    cn = s['creative'].strip()
    if len(cn) == 11 and cn.isalnum():
        for username in reel_data:
            reels = reel_data[username].get("reels", [])
            for r in reels:
                if r["id"] == cn:
                    print(f"  ✅ {cn} — views:{r['views']:,} | ad_spend:${s['spend']} | CTR:{s['ctr']}% | CPC:${s['cpc']}")
