---
name: lost-session-context-recovery
description: 用户在「新会话」里发来一句没有上下文的话（"我现在进去了 真的是X做的"、"分析"、"出文案"）且 session_search 搜不到时，直接从 ~/.hermes/sessions 的 JSONL 原文重建上下文，再用一行编号选项确认。用于 Telegram/CLI 会话超时后"必须接上上文"的场景。
tags: [hermes, session, context, telegram, recovery, troubleshooting]
---

# 会话上下文丢失后的重建（raw JSONL 法）

## 触发条件

- 用户消息本身不完整、指代不明（"我进去了"、"分析"、"继续"），当前会话里没有任何上文
- `session_search(query=...)` 返回 `No matching sessions found`，或返回的结果明显不沾边
- 用户前一轮会话已超时/过期（Telegram 长间隔最常见）

## 铁律

1. **session_search 搜不到 ≠ 没有这个会话**。实测：几小时前刚结束的会话，用它搜其中确定存在的关键词（如「亚马逊 产品图」）返回 **0 条**，但该会话 JSONL 就在盘上。新会话索引有滞后 → **搜一次，搜不到立刻回落读原文**，别据此认定"没聊过"。
2. **不要瞎猜用户指代的东西**。指代不明时猜错方向 = 用户要重说一遍，比问一句更糟；但也别长篇追问。
3. **clarify 工具在部分执行上下文不可用**（报 `Clarify tool is not available in this execution context`）→ 直接发文本，写成**编号选项**让用户点一下。

## 步骤

### 1. 按修改时间列最近会话

```bash
ls -t /root/.hermes/sessions/*.jsonl | head -5
```

### 2. 只抽「user 消息」还原话题线（最省 token 的读法）

```python
import json
p="/root/.hermes/sessions/<session_id>.jsonl"
for l in open(p,encoding='utf-8',errors='ignore'):
    try: d=json.loads(l)
    except: continue
    if d.get("role")!="user": continue
    c=d.get("content")
    if isinstance(c,list):
        c=" ".join([x.get("text","") if isinstance(x,dict) else str(x) for x in c])
    print("U>",str(c).replace("\n"," ")[:300])
```
> 一个会话上百行、绝大多数是 tool 输出；**只读 user 行**就能还原"用户要什么"。

### 3. 关键词跨会话定位：判断"哪一轮在讲这件事"

```python
import glob,os
for f in sorted(glob.glob("/root/.hermes/sessions/*.jsonl"), key=os.path.getmtime, reverse=True)[:8]:
    txt=open(f,encoding='utf-8',errors='ignore').read()
    hits={k:txt.count(k) for k in ["主页","华人","进去","后台","独立站","Ad Library"] if txt.count(k)}
    if hits: print(os.path.basename(f), hits)
```
命中数最高的那个文件 = 最可能的上下文来源；对它再做步骤 4。

### 4. 读那一轮的「结论」与关键词上下文

```python
# 尾部几条 assistant 消息 = 上一轮结论 / 未闭环的待办
import json
lines=open(p,encoding='utf-8',errors='ignore').read().strip().split("\n")
for l in lines[-6:]:
    d=json.loads(l)
    ...
# 关键词前后 ±120 字 = 用户现在这句话指代的对象
import re
for m in re.finditer("华人", txt):
    print(txt[max(0,m.start()-120):m.start()+120])
```

### 5. 顺手查"今天有没有用户上传 / 系统产物"

```bash
find /root/.hermes -newermt "$(date +%F) 00:00" -type f | grep -v -E "logs/|sessions/|state.db"
ls -lt /root/.hermes/cache/documents/ | head
```

### 6. 回给用户：一行确认 + 候选选项

格式：
> 上一轮会话超时断了，先对一句：「X」是指 **① A ② B ③ C ④ 别的（说名字）**？

用户回一句就能接上，之后立刻按既有 skill / memory 里的记录把活干完。

## 常见陷阱

- ❌ 用 session_search 搜不到就回答"我们没聊过这个" → 索引滞后，实际存在
- ❌ 把整个会话文件 dump 进上下文 → 上百行 tool 输出，token 爆炸且无信息增量；**只读 user 行 + 尾部结论 + 关键词上下文**
- ❌ 直接按自己理解开干 → 指代不明时猜错方向，用户要重说一遍
- ❌ 依赖 clarify 工具 → 部分上下文不可用，改发文本编号选项
- ⚠️ 用户消息里若带**明确名词**（如"亦森/freedumx 那个 AI 课盘"）→ 先用 memory / 已有 skill 里的既有记录接上，不必回溯原文

## 相关技能

- `hermes-agent` — 会话文件位置（`~/.hermes/sessions/`）、CLI session 命令
- `fb-ad-library-competitor-teardown` — 接上"某个盘/主页在投什么"类上下文后的实测方法
