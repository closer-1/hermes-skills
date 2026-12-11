# 批量广告库扫描指令模板（喂给任意浏览器 Agent / Muse / 人工执行）

> 用途：把「按关键词批量扫 Meta 广告资料库并结构化」的需求，打包成**一条可直接复制粘贴**的指令。
> 用户偏好：要求 + 内容合并成一条完整成品，别拆段。
> 出处：2026-10 AI 课赛道调研。

---

## 主指令（整段复制）

```
任务：从 Meta 广告资料库（facebook.com/ads/library）批量提取正在投放的 AI 课程广告数据。

步骤：
1. 打开 https://www.facebook.com/ads/library/
2. 筛选设置：
   - 广告类型：全部
   - 广告状态：在投中（Active）
   - 媒体类型：全部
   - 国家/地区：见下方「关键词与批次」每批指定
   - 搜索框左侧选「关键词」
3. 依次搜索下列关键词
4. 每个关键词向下滚动加载至少 20 条结果
5. 每条广告提取字段：
   广告主名称 | 广告主主页链接 | 广告文案(原文照抄) | 素材类型(视频/图片/轮播) |
   落地页域名 | 开始投放日期 | 投放平台(FB/IG/Threads) | 曝光档
6. 一个关键词出一段表格，最后汇总并去掉重复广告主

铁律：
- 文案必须原文照抄，不要总结、不要改写
- 抓不到的字段留空并标注「未获取」，不要编
- 遇到登录/验证墙就停下来告诉我
```

## 追加提示（可并入主指令）

- 每条结果**截图**，人工肉眼对一遍（AI 抄文案容易串行）
- 按**曝光量排序**：点 Sort by → Total impressions
- 中文关键词在 FB 库匹配很烂 → 搜中文时多滚两屏，或**只搜广告主名**
- 一次别给太多词，**分批**（一轮 3~5 个），否则后半程会偷懒/漏抓

---

## 关键词与批次

### 英文盘（国家 US → GB → CA → AU 各跑一遍）
```
AI course
AI automation agency
AI side hustle
make money with AI
AI cashflow
faceless reels
prompt engineering course
AI bootcamp
done for you AI
```

### 中文盘（国家 MY → SG → HK → TW 各跑一遍）
```
AI课
AI课程
AI变现
AI副业
AI搞钱
超级IP获客
私域变现
知识付费
训练营
```

### 广告主名（最准，直接搜名字）
```
Shelby Sapp
ALGO Online Retail
FacelessReels
MasterlyAI
Fiction Profits Academy
Jake Setterlun
超级IP获客变现
AI网络自由创业
```

---

## 手动兜底入口（Agent 不可用时）

```
Meta 广告资料库：
https://www.facebook.com/ads/library/?active_status=active&ad_type=all&country=<国家码>&q=<关键词>&search_type=keyword_unordered&media_type=all
按曝光排序追加：&sort_data[mode]=total_impressions&sort_data[direction]=desc

TikTok 创意中心：https://ads.tiktok.com/business/creativecenter/topads/pc/en
Google 广告透明度中心：https://adstransparency.google.com/  （输域名/广告主名）
```

⚠️ 国家盘口参考：英文 US/GB/CA/AU；中文 MY/SG/HK/TW。
⚠️ 中文关键词匹配差（`亦森` 返回 5 万条无关）→ 中文盘优先搜**广告主名**。
