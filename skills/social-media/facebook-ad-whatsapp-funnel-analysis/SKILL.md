---
name: facebook-ad-whatsapp-funnel-analysis
description: 利用Facebook广告数据与WhatsApp客服对话数据，建立端到端漏斗数学模型分析。涵盖归因衰减曲线、素材双重表现矩阵、客服响应速度影响模型、转化路径优化等。
---

# Facebook广告 → WhatsApp客服漏斗分析

## 适用场景
用户同时拥有以下两类数据时使用：
1. **Facebook广告数据**（素材级：花费、展示、点击、主页访问、WhatsApp对话数，分日维度）
2. **WhatsApp客服对话数据**（会话ID、联系人、消息内容、时间戳、接待客服）

目标：建立广告曝光→WhatsApp咨询→成交的完整数学漏斗模型。

## 前置条件
- 广告数据需包含：日期、素材ID、广告目标、花费、展示次数、链接点击、主页访问、WhatsApp对话
- 客服数据需包含：会话ID、时间戳、完整对话文本、渠道来源
- 最好有**7天以上**的分日数据

## 前置注意：数据去重验证

用户经常导出多个 Excel 副本，存在重叠。**必须先做去重验证**，否则分析结果有偏差。

```python
# 去重验证标准流程
# 广告数据表结构: (广告系列名称, 广告组名称, 广告名称, 单日, 成效类型)
# 用这4+1列作为唯一键去重
keys_a = set()
keys_b = set()
for r in rows_a: keys_a.add((str(r[0]), str(r[1]), str(r[2]), str(r[3])[:10]))
for r in rows_b: keys_b.add((str(r[0]), str(r[1]), str(r[2]), str(r[3])[:10]))
overlap = keys_a & keys_b
only_a = keys_a - keys_b
only_b = keys_b - keys_a
# 结论：如果 overlap + only_a == total_a，说明a完全包含在b中，只用b即可
```

## 分析流程

### Step 1: 数据获取
广告数据：优先使用Google Sheets（设置公开权限：Anyone with the link → Viewer）
```python
# 从Google Sheets读取
import requests
url = f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/export?format=csv&gid={GID}"
response = requests.get(url)
```

客服数据：同样用Google Sheets或本地xlsx文件。

### Step 1b: Instagram Reels 自然流量数据（交叉分析用）
从 cron 历史数据中获取 Reel 播放量，与广告素材进行交叉对比。
```python
import json, os
history_dir = os.path.expanduser("~/.hermes/data/history")
files = sorted([f for f in os.listdir(history_dir) if f.startswith("instagram_")])
with open(os.path.join(history_dir, files[-1])) as f:
    reel_data = json.load(f)
# 建立 Reel ID 查找表
reel_lookup = {}
for username in reel_data:
    for r in reel_data[username].get("reels", []):
        reel_lookup[r["id"]] = {"views": r["views"], "rank": r["rank"], "username": username}
```

### Step 2: 关键指标计算
- **CPWA（单次WhatsApp对话成本）** = 花费 / WhatsApp对话数
- **流量→对话转化率** = WhatsApp对话数 / 主页访问量
- **素材效率指数** = WhatsApp对话数 / 展示次数 × 10000（标准化为每万次曝光的对话产出）
- **CTR%** = 链接点击量 / 展示次数 × 100
- **CPC** = 花费 / 链接点击量
- **CPM** = 花费 / 展示次数 × 1000
- **消息率（MSG%）** = 消息对话数 / 主页访问量 × 100 — 衡量素材引导用户发消息的能力

### Step 2: Raw Data Report 分日Excel处理

用户从Facebook Ads Manager导出的XLSX文件通常包含 `Raw Data Report` sheet，结构为：

| 广告系列名称 | 广告组名称(素材ID) | 单日 | 已花费金额 | 成效类型 | 成效 | 展示次数 | 覆盖人数 | CPM | 点击率 |
|-----------|------------------|------|-----------|---------|------|---------|---------|-----|-------|

**关键处理**：
- 素材ID在 `广告组名称` 列中（即Reel的shortcode）
- `成效类型` 区分「消息对话发起次数」vs 「Instagram 主页访问量」
- 同一素材ID可能出现在多个广告系列中，需聚合统计
- 用 `str(ad_name).strip()` 处理数值型ID（openpyxl可能读成float）

```python
from collections import defaultdict
ad_stats = defaultdict(lambda: {"cost": 0, "messages": 0, "visits": 0, "impressions": 0})
for row in ws.iter_rows(min_row=2, values_only=True):
    campaign, ad_name, day, cost, result_type, result, impressions = ...
    sid = str(ad_name).strip()
    msgs = float(result) if result and result_type == "消息对话发起次数" else 0
    visits = float(result) if result and result_type == "Instagram 主页访问量" else 0
    ad_stats[sid]["cost"] += cost_f
    ad_stats[sid]["messages"] += msgs
    ...
```

### Step 2b: Reel-Ad 交叉分析关键指标
对广告名称匹配 Reel ID 的素材，额外计算：
- **自然热度 vs 广告效率**：同一素材的自然播放量与 CPWA 对比
- **自然→转化关系**：高自然播放量不一定等于高 WhatsApp 转化，需分别看**访问→消息率**
- **素材特质判断**：
  - 高播放量+高CPWA = 内容吸引人但不主动引导私信
  - 低播放量+低CPWA = 内容精准命中痛点击中意愿强用户

### Step 3: 素材双重表现矩阵
```
横轴：流量CPE（低→高）  纵轴：WhatsApp CPE（低→高）
划分为4象限：
- 双优（高流量+高WA）→ 主力素材
- 高流量低WA → 优化CTA引导
- 低流量高WA → 潜力股加预算
- 双差 → 关停
```

### Step 3b: WhatsApp 素材排名（核心实用产出）
按综合评分排序素材，评分公式：
```
综合评分 = 消息数 × 3 + (1000/CPWA) + 访问→消息率 × 2 - CPC × 100
```
输出 Top 10-15 素材的完整表：素材名称 | 消息数 | CPWA | CPC | CTR% | 访问→消息率 | 自然播放量

### Step 3c: PESO 付费×自然交叉效率模型（当有INS Reel播放量数据时）

当同时有广告数据和INS Reels播放量数据时，使用PESO模型识别最佳WhatsApp素材：

**三个核心分析视角：**

1️⃣ **成本效率排行** — 按 `成本/消息` 排序，找出最便宜的获客素材
   - 关注点：低CPM素材（<$5）+ 低成本/消息（<$4）

2️⃣ **INS流量→广告消息转化漏斗** — 计算播→消率
   ```
   播→消率 = 消息数 / INS播放量 × 100%
   展→消率 = 消息数 / 广告展示数 × 100%
   ```
   - 播→消率 > 0.25% = 优秀（内容强引导）
   - INS播放高但消息少 → 素材吸引人但不引导私信

3️⃣ **PESO综合评分（核心推荐公式）**
   ```
   INS占展示比 = INS播放量 / 广告展示数
   效率指数 = 1 / max(成本/消息, 0.01)
   综合评分 = 消息数 × 效率指数 × min(INS占展示比, 10)
   ```
   - 惩罚「只靠广告砸钱、INS没人看」的素材
   - 奖励「INS本身跑得好、广告转化也划算」的素材

**判断标准：**
- 🔥 **双驱动素材**（INS播放>2000 + 消息≥5）：自然+付费都有效，主力投放
- ⚡ **低成本素材**（成本/消息<$4）：不考虑INS流量时也划算
- 📉 **纯广告驱动**（INS播放≈0 + 消息多）：广告有效但内容不吸自然流量，可继续投

**账号维度分析：**
从广告系列名称反推素材所属IG账号（匹配 `hue66328`, `hu975380`, `purecraftcuir` 等关键词），汇总各账号的广告效果：
- 平均成本/消息
- 广告素材数
- INS总播放量 vs 广告总消息量

### Step 3d: 交叉分析代码（完整生产版）

完整代码见 `/tmp/analyze_ad_ins.py`（参考该技能SKILL.md以获取最新分析脚本）。关键步骤：
1. 用openpyxl读取Raw Data Report
2. 聚合素材ID的广告数据（花费、消息、访问、展示）
3. 加载INS Reels数据（`~/.hermes/data/instagram_YYYY-MM-DD.json`）
4. 用素材ID做JOIN，计算上述三个视角的指标
5. 输出排行榜和结论

**关键洞察方向：**
- 量最大的素材（消息数最多）vs 成本最低的素材（CPWA最低）
- 访问→消息率最高的素材（说明内容直接激发了咨询欲望）
- 自然播放量高的素材在广告中表现不一定好，反之亦然

### Step 4: 客服响应速度分析
计算每条会话的首次回复延迟（第一次客服消息时间 - 用户第一条消息时间）。
分组：5分钟内、1小时内、1-4小时、4小时以上。
数学关系：回复延迟 vs 对话轮数 vs 是否进入询价阶段。

### Step 5: 对话深度分析
对话轮数分布（1-5轮浅层 / 6-15轮 / 16-30轮 / 30+轮深度转化）。
每个阶段的流失率 = 该轮数区间停止响应的会话数 / 总会话数。

### Step 6: 产品偏好分析
从对话内容中提取关键词（Kelly, Birkin, Picotin, Lindy, Constance等）。
统计各产品提及频率，结合广告数据看哪些产品转化更好。

### Step 7: 归因窗口建议
- 流量广告：建议点后7天归因（高客单产品考虑期长）
- WhatsApp广告：点后7天+浏览1天

## 输出格式
以结构化中文报告输出，包含：
1. 漏斗各层数据
2. 关键数学指标
3. 素材表现矩阵
4. 客服效率缺陷
5. 优先级排序的优化建议

## 已知陷阱
- Google Sheets必须设为公开（Anyone with link）才能用requests读取
- 客服对话中的联系人手机号可能不完整，影响去重分析
- 如果缺少成交数据（Purchase），漏斗末端无法定量计算ROI，需提示用户补充
- **openpyxl读取XLSX时广告组名称可能是float而非string**，需要用 `str(ad_name).strip()` 处理
- **Python 3.6兼容性**：阿里云服务器默认Python 3.6，不支持f-string和某些语法特性，脚本需用 `.format()` 或 `%` 格式化
