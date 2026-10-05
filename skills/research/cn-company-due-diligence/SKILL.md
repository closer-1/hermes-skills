---
name: cn-company-due-diligence
description: 对中国大陆公司/主体做网络背景与口碑尽调 —— 用户问"搜一下XX公司在网上的反馈 / 怎么样 / 靠不靠谱 / 是不是骗子"时用。核心：主流搜索+企业库+社交全部封海外IP或要登录，正解是用 360搜索(so.com) 的"AI智能问答"聚合块拿到 企查查/水滴/BOSS直聘 的信息。
tags: [research, due-diligence, china, company-background, 360, ai-answer, reputation]
---

# 中国公司网络尽调（背景 + 口碑）

## 触发条件
用户给一个**中文公司名**，问："搜一下这家公司在网络上的反馈 / 怎么样 / 靠谱吗 / 是不是骗子 / 有没有负面"。

## 核心难点：本机出口在境外，常规渠道全挂（2026-10-05 全量实测）

| 渠道 | 结果 |
|---|---|
| Google | `/sorry/index` 异常流量 |
| Bing | 200 但结果全空/污染 |
| 百度 | 滑块验证码 |
| DuckDuckGo | 鸭子验证码 |
| 爱企查（aiqicha.baidu.com） | ❌「中国大陆以外的地区暂不支持访问」 |
| 天眼查 | ❌ 同上（页面回显当前境外 IP + HK） |
| 企查查（qcc.com） | ❌ JS 反爬壳 |
| 水滴信用（shuidi.cn） | ❌ 登录页 |
| BOSS直聘 | ❌ 安全验证 |
| 小红书 | ❌「IP存在风险」 |
| 微博 `s.weibo.com` | ❌ Sina Visitor System 登录墙 |
| 黑猫投诉 | ❌ 不渲染（body 只有两个字） |

## 正解：360搜索（so.com）

**浏览器可用；curl 也可用**（推荐 curl，快 + 可批量）：

```bash
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
CJ=/tmp/scj.txt
curl -s -m 20 --proxy http://127.0.0.1:10809 -A "$UA" -c $CJ -o /dev/null "https://www.so.com/"   # 预热 cookie（关键，不做这步可能 302）
Q=$(python3 -c "import urllib.parse,sys;print(urllib.parse.quote(sys.argv[1]))" '厦门亦森出海科技')
curl -s -m 25 --proxy http://127.0.0.1:10809 -A "$UA" -b $CJ -c $CJ -L -o /tmp/r.html "https://www.so.com/s?q=$Q"
```

- **判活**：返回 **~350–430KB** 且 `grep -c 'res-list'` > 0 才是真结果页。
- **金矿 = `AI智能问答` 块**：360 自己把 **企查查 / 水滴信用 / BOSS直聘 / 天眼查** 的内容聚合成一段答案 → 直接读那段 = 拿到付费会员级信息。
- 搜狗(sogou)：**首次 curl 可用(~404KB)，第二次即触发滑块验证码** → 只够查一次。
- ⚠️ 362 的「其他人还搜了 / 相关搜索」是**自动联想词**（含 `XX是不是骗子`），**不是该公司的负面证据**，别当实证。

提取文本：
```python
import re, html
h = open('/tmp/r.html', encoding='utf-8', errors='ignore').read()
h2 = re.sub(r'<script.*?</script>', ' ', h, flags=re.S)
t = html.unescape(re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', h2)))
i = t.find('AI智能回答'); print(t[i:i+1800])            # AI 聚合答案
for it in re.findall(r'<li class="res-list.*?</li>', h, re.S):
    print(re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', it))).strip()[:250])
```

## 尽调动作清单（按顺序搜）

1. **工商底子**：成立时间 / 法人 / 监事 / 注册资本 vs **实缴** / 企业类型 / 行业 / 地址 / 状态 / **参保人数**（← 最能戳破吹牛）/ 有无诉讼・经营异常・行政处罚。搜 `<全名> 股东 出资`、`<全名> 法律诉讼 经营异常 行政处罚`。
2. **它做什么**：从**招聘岗位职责**反推业务（BOSS/智联/猎聘 的岗位描述最诚实，比官网宣传准）。搜 `<全名> 招聘`。
3. **员工口碑**：BOSS直聘「在XX工作怎么样」页（多数要登录，但 360 常能带出摘要）+ 职友集/看准网。
4. **关联主体**：搜 `品牌名 法人名 城市` —— 同品牌/同法人/同地的其他公司、**注销记录**、换地重开，都是重要信号。注意重名主体要用信用代码/法人/成立日期区分。
5. **投诉**：黑猫投诉/微博/知乎/小红书/抖音 —— 用 360 站内搜 `<品牌> 投诉 维权 退款`。
6. **风险词直搜**：`<全名> 骗 退款 拖欠工资 面试`。

## 判读纪律（踩过的坑）

- **别过度解读**：360 的结果页含大量同名噪声（不同城市的同名公司、甚至同名产品）。只记**页面实证**（原文抄录），不套结论词。
- **同名不同主体**：中文公司名重名极多。必须用 **统一社会信用代码 / 法人 / 成立日期** 锁死主体，别把别家的算进来。
- **实缴 vs 认缴**：注册资本 100 万但实缴仅 40.5 万 + 参保 1 人 = 典型微壳/初创，跟"团队多大厂背景"类宣传直接矛盾 → 核心风险信号。
- **信息真空本身是信号**：一家成立数年、多地招人的公司若全网 0 条真实用户反馈 —— 要么刚起步，要么刻意不留痕。如实告诉用户。

## 相关技能
- `search-engine-bypass-methodology` — 搜索引擎全封时的总方法论（本技能的上游）
- `information-sourcing-transparency` — 信息可信度分级标注
