# Hermes Skills

自助/自动化技能合集，用于 **Instagram Reels 监控、Facebook 广告投放、高客单私域运营、VPS 运维**等场景。

> 由 Hermes Agent 技能系统导出备份 · 最后更新 2026-09-05

## 目录结构

slots. Desc only top categories + note full.

**skills/** 现含 **59 个技能**、13 个分类：

- **social-media/** (16) — IG Reels 监控(monitoring-2026/views-extractor/reels-stage)、内容抓取、**自动举报(report-workflow/auto-report)**、douyin 实战转写、cookie 注入
- **facebook-advertising/** (7) — 广告漏斗、Sheets 导出、线下转化回传、封号分析、自然流量诊断、high-ticket 获客(douyin)
- **devops/** (5) — airport 机场切换、Xray 节点池/安装、telegram-gateway 自愈
- **research/** (5) — 搜索引擎绕过方法论、Meta 产品更新调研等
- **luxury-goods/** (3) — 高客单定制皮具顾问、鉴宝、报价
- **productivity/** (6) — Google Workspace/Sheets、PDF、OCR、简历
- **software-development/** (6) — PHP 网站分析、flask 查询 UI、调试逆向等
- 另有 gateway/ github/ ai/ creative/ data-science/ note-taking/ 分类

**scripts/** — 核心自动化
- `instagram_reel_monitor.py`  主力：IG Reels 播放量日监控(05:00 cron)
- `instagram_sheets_upload.py` 写 Google Sheets
- `ads_reels_analysis.py`      广告 vs Reels 交叉分析
- `cron_reel_monitor_prompt.txt`

## 怎么给另一个 AI 用
1. 给 AI 读本仓库
2. AI 读 skills/ 下 .md 按步骤执行
3. 配 scripts/ 的 Python 脚本跑自动化
4. 需具备：终端执行、API 调用、Google Sheets 写入

## 核心脚本依赖
- Instagram cookies（有效 sessionid）
- Xray 代理（HTTP 127.0.0.1:10809）
- Google Service Account 密钥

## 2026-09-05 更新
- 新增 25 个自研技能：IG 自动举报/举报流程、douyin 获客、行业调研、airport/网关运维等
- Skill 总数 34 → **59**
- 更新 reel-monitoring 的 cookie 校验法（移动API实测）、Xray/FB/Gateway 经验
