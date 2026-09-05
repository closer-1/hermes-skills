---
name: instagram-reels-stage-analysis
description: 对Instagram账号的Reels播放量进行阶段分析，识别爆款规律、识别算法变化拐点、多账号横向对比。适用于自有账号诊断、竞品分析、内容策略复盘。
tags: [instagram, reels, analysis, algorithm-change, stage-analysis, competitor-benchmark]
---

# Instagram Reels 阶段分析与算法拐点诊断

## 适用场景

- 自有账号播放量突然下降，需要诊断原因
- 竞品账号的内容策略和爆款规律分析
- 多账号横向对比，发现平台算法变化趋势
- 复盘账号生命周期，提取可复用的爆款公式

## 分析框架

### 第一步：账号基础数据抽取

使用Instagram内部API（需cookies）拉取完整Reels数据：

```python
import requests, json, time
from datetime import datetime

# 初始化session + cookies（参考instagram-reel-monitoring-2026技能）
session = requests.Session()
with open('/root/.hermes/cookies/instagram_cookies.json') as f:
    raw = json.load(f)
for key, val in raw.items():
    session.cookies.set(key, val, domain='.instagram.com', path='/')

proxy = {'http': 'http://127.0.0.1:10809', 'https': 'http://127.0.0.1:10809'}
session.headers.update({
    'User-Agent': 'Mozilla/5.0 (Linux; Android 14; Pixel 8 Pro) AppleWebKit/537.36',
    'Accept': '*/*', 'X-IG-App-ID': '936619743392459',
    'X-CSRFToken': raw.get('csrftoken', ''),
    'X-Requested-With': 'XMLHttpRequest', 'Referer': 'https://www.instagram.com/',
})
session.get('https://www.instagram.com/', proxies=proxy, timeout=30)

def fetch_all_reels(username, max_pages=10):
    all_items = []
    max_id = None
    for p in range(max_pages):
        params = {} if not max_id else {'max_id': max_id}
        resp = session.get(f'https://www.instagram.com/api/v1/feed/user/{username}/username/', params=params, proxies=proxy, timeout=30)
        if resp.status_code != 200: break
        d = resp.json()
        items = d.get('items', [])
        if not items: break
        all_items.extend([i for i in items if i.get('media_type') == 2])
        if not d.get('more_available'): break
        max_id = d.get('next_max_id')
        time.sleep(0.5)
    return all_items
```

**⚠️ 注意：** 用哪个号的cookies去查竞品，会在Instagram留下关联记录。如果查的是竞品/非自有号，用专门的小号cookies，不要用主号。

### 第二步：按阶段划分（关键方法）

不要只看总体平均，**按时间切片**才是找出算法拐点的核心方法。以7天为一周期，或按内容系列切换点划分：

```python
def get_stage(reel, cutoffs):
    """将reel分配到对应阶段"""
    ts = reel['taken_at']
    for i, (start, end, name) in enumerate(cutoffs):
        if start <= ts < end:
            return name
    return '未知'

# 示例：bagmaster6688的阶段划分
cutoffs = [
    (datetime(2026,5,29).timestamp(), datetime(2026,6,10).timestamp(),   '冷启动期'),
    (datetime(2026,6,10).timestamp(),  datetime(2026,6,19).timestamp(),   '内容转型期'),
    (datetime(2026,6,19).timestamp(),  datetime(2026,6,28).timestamp(),   '矩阵爆发期'),
    (datetime(2026,6,28).timestamp(),  datetime(2026,7,6).timestamp(),    '超级爆款期'),
    (datetime(2026,7,6).timestamp(),   datetime(2026,7,23).timestamp(),   '回落期'),
]

stages = {}
for reel in reels:
    s = get_stage(reel, cutoffs)
    if s not in stages: stages[s] = []
    stages[s].append(reel)
```

**阶段划分依据（参考案例）：**
- **冷启动期**：播放几百到几千，内容在测试方向
- **内容转型期**：找到爆款方向（如"Details determine the grade"系列突然42万播放）
- **矩阵爆发期**：用爆款系列疯狂出part，形成叠加效应
- **超级爆款期**：同一系列多次出10万+播放，均播最高点
- **回落期**：播放骤降（可能因算法变化、发帖减少、或号被限流）

### 第三步：多账号横向对比（7月5日算法拐点诊断）

```python
def stage_stats(reels):
    vs = [r['play_count'] for r in reels]
    lks = [r.get('like_count',0) for r in reels]
    return {
        'count': len(reels),
        'total_views': sum(vs),
        'avg_views': sum(vs)/len(vs) if vs else 0,
        'max_views': max(vs) if vs else 0,
        'min_views': min(vs) if vs else 0,
        'pct_over_10k': sum(1 for v in vs if v>=10000)/len(vs)*100 if vs else 0,
        'pct_over_100k': sum(1 for v in vs if v>=100000)/len(vs)*100 if vs else 0,
        'avg_likes': sum(lks)/len(lks) if lks else 0,
    }
```

**关键诊断指标**：将目标日期（如7月5日）前后数据分别计算均播，对比降幅：
- 降幅>50% → 账号可能被限流或算法变化
- 多个账号在同一天同时掉量 → **平台级算法变化**（不是单个号的问题）
- 一个号掉量但竞品同期反而涨 → 账号自身问题（内容质量/违规/降权）

### 第四步：爆款公式提取

**按内容系列分组分析播放量：**

```python
def group_by_series(reels, patterns):
    """patterns = {'系列名': ['关键词1', '关键词2']}"""
    result = {}
    ungrouped = []
    for r in reels:
        cap = (r.get('caption') or {}).get('text','').lower()
        matched = False
        for name, keywords in patterns.items():
            if any(k in cap for k in keywords):
                if name not in result: result[name] = []
                result[name].append(r)
                matched = True
                break
        if not matched:
            ungrouped.append(r)
    result['未分类'] = ungrouped
    return result
```

**分析输出的关键指标：**
- 每个系列的总条数、总播放、均播
- 最高播放（衡量爆款潜力）
- >1万和>10万的比例（衡量稳定性）
- 排除"噪音系列"（低均播、少条数）

### 第五步：7月5日算法归因模板

当多个账号同步掉量时，按以下模板分析可能的算法原因：

**已知的Instagram算法变化（2026年）：**
1. **6月28日** — Instagram测试更多算法控制功能（最接近7月5日的事件）
2. **6月10日** — "Your Algorithm"扩展到主页Feed，用户可减少商业内容
3. **4月30日** — 反"聚合账号"算法更新，不推荐转发他人内容的账号
4. **Shares > Saves/Likes** — 分享权重提升，分享少的商业内容降权
5. **Trial Reels** — 新Reels先展示给小部分非粉丝，表现差则不推广

**诊断问题：**
- 掉量是突然的（一天内），还是逐日下降的？
- 所有账号同时掉，还是逐个掉？
- 竞品是否也同步掉量？
- 掉量前后内容方向有没有变化？
- 账号在掉量前有没有违规记录（限流通知、内容被删）？

### 第六步：输出报告模板

```
📌 @{username} 分析报告

📅 时间跨度: {start} → {end}（{days}天）
🎬 总Reels: {total}
📊 日均: {daily_avg:.1f}条

📊 阶段对比
| 阶段 | 天数 | 条数 | 日均 | 均播 | >1万 | >10万 | 核心内容 |
|------|------|------|------|------|------|-------|---------|
| {s1} | {d1} | {n1} | {da1} | {avg1} | {p1} | {pp1} | {topic1} |
| ... | ... | ... | ... | ... | ... | ... | ... |

🔥 爆款公式
- 最佳系列: {best_series}（均播{best_avg}，最高{best_max}）
- 最差系列: {worst_series}（均播{worst_avg}）
- 发布时间偏好: {time_pattern}
- 爆款主题词: {top_keywords}

📉 回落诊断
- 触发时间: {crash_date}
- 降幅: {drop_pct}%
- 可能原因: {likely_cause}

📋 时间线（标注爆款🔥 >1万, 💥 >10万）
{timeline}
```

## 快速账号健康诊断：从cron日报解析累计播放趋势

当需要回答"Ins流量现在怎么样"（账号健康/限流/复苏判断）时，**不需要重新拉取API数据**，直接解析已有的每日监控日报存档即可。cron日报保存在 `~/.hermes/cron/output/<job_id>/*.md`（每个日期一个文件）。

**诊断两个关键账号状态：**
1. **限流锁死**：账号累计播放量连续多天（>2周）几乎不动，每天只涨几到几十播放 → 算法彻底卡死，铺内容无效。
2. **健康复苏**：累计播放量每日稳定递增，且单日增量持续放大（加速）→ 账号回归健康，值得加码投放/内容。

**用execute_code批量解析日报提取累计播放序列：**

```python
import os, re, glob
from collections import OrderedDict

d = "/root/.hermes/cron/output/58499214b9d4/"  # 替换为实际job_id
files = sorted(glob.glob(d + "*.md"))
by_date = OrderedDict()
for f in files:
    date = os.path.basename(f)[:10]
    if not ("2026-0" in date or "2026-1" in date): continue
    with open(f) as fh: content = fh.read()
    acc_stats = {}
    # 匹配script output行: "[05:00:59] hue66328: 57条 ▶730,639 ♥466"
    for m in re.finditer(r'\[05:\d\d:\d+\]\s+(\w+):\s*(\d+)条\s*▶([\d,]+)\s*♥(\d+)', content):
        acc, cnt, views = m.group(1), int(m.group(2)), int(m.group(3).replace(',',''))
        acc_stats[acc] = (cnt, views)
    # 若script段没匹配到，尝试从Response的markdown表格提取:
    #   r'\|\s*(\w+)\s*\|\s*(\d+)\s*\|\s*([\d,]+)\s*\|\s*([\d,]+)'
    if acc_stats: by_date[date] = acc_stats
# 打印各账号按日累计播放，看趋势
```

**诊断判据：**
- 单账号累计播放**连续15天以上日均增量 < 50** → 判定限流锁死（如 hue66328 22天仅+735）。
- 单账号累计播放**每日增量稳定在千级且递增** → 健康复苏（如 hu975380 日增+6000~6500 且8/18后加速到1.1万）。
- 判断"这个号还能不能救"：锁死的号集中精力到健康号，别浪费内容产能。

**⚠️ 注意口径变化**：8/2前后若监控新增了账号，总播放量不可直接跨段对比，要**按账号分别看**，别被大盘总数误导。

## 关键经验

1. **不要只看总体平均** — 按阶段切分才能发现拐点
2. **多号横向对比是诊断算法变化的最可靠方法** — 一个号掉量是号的问题，多个号同时掉量是平台问题
3. **系列化内容是稳定的流量引擎** — "part1→part2→...→partN"的追剧效应，比散发的单条内容均播高3-5倍
4. **重发机制有效** — 同一个系列的"part1"在不同日期重发，依然能有不错的播放
5. **教育型内容（"how to tell good leather"）的互动率高于纯展示内容**，但在2026年7月后也可能被算法判别为"非原创聚合"
6. **直接带WhatsApp/转化链接的销售号**（如attaluxury_tr）在7月后受影响最小，说明内容目的明确的内容可能更受新算法青睐

## 关联技能

- `instagram-reel-monitoring-2026` — 数据采集的技术实现
- `instagram-competitor-profile-analysis` — 竞品全面分析
