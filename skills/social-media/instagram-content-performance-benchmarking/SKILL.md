---
name: instagram-content-performance-benchmarking
category: social-media
description: 量化对比两到多个Instagram账号的Reels表现，找出内容策略差距。核心方法论：拉取100+条Reels数据，按主题分类，对比播放量分布、时长分布、Caption风格、爆款规律。用于竞品对标、自身内容策略优化建议生成。
---

# Instagram Reels 内容表现基准对比

## 适用场景

- 想量化自己的Reels内容和竞品差距到底在哪（不是"感觉"而是"数据"）
- 同一类内容（如皮料对比），为什么对方播放高你播放低 — 找出具体指标差异
- 内容策略调整前的诊断分析

## 前置条件

- 有效Instagram cookies（dict格式，可访问IG内部API）
- Xray代理（`HTTP_PROXY=http://127.0.0.1:10809`）
- Python 3.6+ requests库

## 步骤

### 第一步：批量拉取两个账号的Reels数据

用 `feed/user/{username}/username/` API翻页拉取所有Reels。翻页上限设20页（约240条，够用）。

关键字段采集：
```python
{
    'code': reel.get('code', ''),       # 短码
    'views': reel.get('play_count', 0),  # 播放量
    'likes': reel.get('like_count', 0),  # 点赞
    'comments': reel.get('comment_count', 0),  # 评论
    'duration': round(reel.get('video_duration', 0)),  # 时长（秒）
    'date': dt.fromtimestamp(reel.get('taken_at', 0)).strftime('%m-%d'),  # 日期
    'caption': reel.get('caption', {}).get('text', '')[:300] if reel.get('caption') else '',
}
```

采集间隔：每页0.5秒防429限速。

### 第二步：核心指标对比

对比以下维度，**不要只给平均值，要给分布**：

| 指标 | 计算方式 | 说明 |
|:---|---|:---|
| 平均播放 | sum(views)/N | 整体流量水平 |
| 中位播放 | sorted(views)[N/2] | 排除爆款干扰的真实水平 |
| 最高播放 | max(views) | 爆款上限 |
| >1K播放占比 | count(views>=1000)/N | 内容稳定性 |
| >10K播放占比 | count(views>=10000)/N | 爆发力 |
| 平均时长 | sum(duration)/N | 风格差异 |
| 中位时长 | sorted(duration)[N/2] | 典型视频长度 |

播放量分布按区间统计（0-100, 101-500, 501-1000, 1001-5000, 5001-10000, 10001-50000, 50001-100000, 100001-500000, 500000+），看**数量占比**而非只看极值。

### 第三步：主题分类分析

根据Caption关键词做分类，统计每类内容的平均播放和最高播放：

```python
def categorize(caption):
    c = caption.lower()
    if 'collision' in c and 'craftsmanship' in c:
        return '工艺×风格碰撞'
    elif 'expensive' in c and 'leather' in c:
        return '价值感/珍稀工艺'
    elif 'quality' in c:
        return '品质口碑'
    elif 'details' in c or 'determine' in c:
        return '品质细节对比'
    elif 'comparison' in c or 'imitation' in c:
        return '皮料对比'
    elif 'anniversary' in c or 'sale' in c or 'discount' in c:
        return '促销'
    else:
        return '其他'
```

分类后输出表格：
```
素材类型        数量    总播放     平均播放    最高播放    平均时长
工艺×风格碰撞     31  1,467,224   47,329    531,870     65s
品质细节对比      39    974,132   24,977    421,892     72s
```

**哪个主题最爆、哪个主题最好产、哪个主题最浪费** — 一目了然。

### 第四步：Caption风格分析

不是逐条分析，而是提取**句式结构**：

| 账号 | 典型Caption句式 | 受众心理 |
|:---|---|:---|
| Bagmaster | "How to tell good and bad leather..." / "Details determine the grade..." | **教学姿态** — 观众觉得你专业，信任感强 |
| 你 | "Let's take a look at..." / "Let's talk about..." | **展示姿态** — 观众被动看，没有获得感 |

同样的画面（皮料对比），换个标题逻辑效果完全不同。

### 第五步：产出结论

输出格式建议：

```
## 问题诊断

### 致命差距（双位数倍数差异）
| 维度 | 竞品 | 你 | 差距 |
|:---|---:|---:|---:|
| 最高播放 | 531,949 | 39,380 | 13.5x |

### 结构性差距（2-5倍差异）
| 维度 | 竞品 | 你 | 差距 |
|:---|---:|---:|---:|
| 平均播放 | 14,435 | 2,515 | 5.7x |
| >10K播放占比 | 19% | 6% | 3x |

### 风格差异（非数据指标，但影响上述数据）
| 维度 | 竞品 | 你 |
|:---|---|:---|
| 定位 | 内容号 — 用知识吸引自然流量 | 投放号 — 广告引流 |
| 视频时长 | 36s（中位） | 68s（中位） |
| 标题句式 | "How to..." | "Let's look at..." |
| 系列化 | 连续10+条追同一个主题 | 同一天发完Part1-4 |
```

## 常见陷阱

1. **不要只看平均数** — 中位数比平均数更能反映真实水平。爆款会拉高平均数。
2. **时长对比要用中位** — 因为有些账号有长短混合内容，平均会被拉偏。
3. **分类不要凭感觉** — 基于Caption关键词做自动化分类，再人工校验。
4. **翻页上限20页** — IG API每页12条，20页=240条，对于一个账号足够。超过这个数量耗时过长（20页约40秒/账号）。
5. **采集间隔0.5秒就够** — 实测1.5秒太保守，0.5秒不触发429。
6. **注意cookies过期** — API返回200+HTML（非401）是cookie过期的表现，在JSON解析前检查Content-Type。

## 输出交付

1. 先给对比表格（硬数据，不做解读）
2. 再给问题诊断（哪些是致命差距，哪些是结构性差距）
3. 最后给风格差异分析（caption句式、系列化程度、账号定位）
4. 不要直接给"你应该这样做" — 让数据说话，用户自己会决策
