---
name: resume-overhaul-for-ad-operators
description: 针对海外广告投放/独立站操盘岗位的简历重构与升维。核心方法论：只写真实做过的事、用真实量化数据做爆点、剔除Gemini等AI会凭空捏造的能力（如没做过的Shopify/特定Pixel/自研机器人）。用于按一页A4精致排版生成可直接投递的简历+求职信+面试话术。
---

# 简历重构：海外投流/独立站操盘手

## 触发条件
用户是出海广告投放/独立站操盘背景，求职高级投放、独立站操盘手、海外增长负责人岗位，需要简历、求职信、面试话术。

## 核心原则（最重要）
1. **严禁伪造技能**：AI工具（如Gemini）重写简历时常常把用户没做过的事写成做过（如自编Shopify独立站、Omega Pixel、DeepSeek自研机器人、把人民币消耗偷偷说成美元）。照抄必在面试露馅。简历只写用户真实做过的。
2. **量化爆点优先**：真实数字（ROAS、日消耗、复购率、月成交额、粉丝数）比形容词值钱百倍，放核心优势第一条。
3. **剔除空泛内容**：身高体重、"个人评价"套话、强行包装教育背景（如"工程背景为投流奠定逻辑基础"）都不写，篇幅留给硬数据。
4. **AI能力如实定位**：写"把AI工具工程化到业务流程提效"而非"自研机器人"，反而更成熟可信。

## 简历结构（一页A4）
- 姓名 + 求职意向 + 联系方式
- 核心优势（4条，带量化数据）
- 工作经历（倒序，每段用bullet：投流成果/追踪架构/私域转化/内容操盘）
- 专业技能（投流引擎/数据归因/基础工具/出海基建）
- 教育背景（一句话带过）

## 一页A4排版要点
用python-docx生成时确保一页：页边距约0.9cm，字号10-11pt，段后距小，行距1.15，bullet用符号。A4可用高度27.9cm，预留富余约3cm最稳。本环境无LibreOffice无法转PDF验证页数，用行数估算（每行约0.42cm）验证。

### 视觉美化方案（提升"好看"度）
- 配色：主色深藏青 `RGBColor(0x14,0x2B,0x4E)` + 强调香槟金 `RGBColor(0xC9,0xA2,0x4C)`，商务高级感
- 分节标题用**1×2表格**：左侧窄列填充香槟金底色（`shade_cell`+`w:shd`），右侧放标题文字；表格边框只留底部细线（`w:tblBorders` 其他 none）
- 姓名下方用金色下边框线（`w:pBdr` + `w:bottom` sz=12 color金子）
- 工作经历行用 `<公司> <岗位(斜体灰)> \t\t\t <时间>`，设右对齐制表位（`w:tabs` w:pos=8950），时间用强调色加粗
- bullet 用 `▪ ` 着金色 + label 用藏青色加粗
- 字号：正文9.5pt、姓名22pt、分节标题11.5pt

### 环境陷阱（重要）
- 系统 `python3` = python3.6 已装 python-docx，但 **`pip`/`pip3` 命令不存在**，`execute_code` 沙箱也无 docx → 验证脚本必须用 `python3 -c` 跑，不能 `pip install docx`，也别在 execute_code 里 import docx。
- **docx→PDF 转换（重要环境坑）**：yum/dnf 镜像源被代理拦截（请求被劫持到 127.0.0.1，alinux3-updates/epel 均 503/截断）→ **装不上 LibreOffice**，无法用 headless 转 PDF，也无法渲染数页数。唯一可行路径：`/root/.hermes/hermes-agent/venv/bin/python`（Python 3.11，可装 fpdf2+Pillow）+ 下载 **TTF 格式中文字体**（fpdf2 不支持 OTF/CFF，思源黑体 .otf 不可用，需 TTF/ttc；GitHub raw 可能被拦，注意下载文件魔数校验）。用户本地用 Word/WPS「另存为 PDF」最省事保险。
- 页面验证脚本：用 docx 遍历 paragraphs 按字符数估算行数（中文每字符约0.33cm，正文宽约18.4cm），累加行高验证一页；富余≥4cm最稳（实测v2富余10.8cm）。

## 交付物
简历docx + 求职信模板（克制的自荐，点出核心数字）+ 面试高频问答话术（ROAS怎么做到、CAPI链路、怎么控CPC防封、AI到啥程度）。

## 陷阱
- send_message文件投递在本环境未配置，无法直接推Word给用户。**可用交付方式：在回复正文用 `MEDIA:/绝对路径/文件.docx` 语法**（在Telegram DM会话中可直接推送文件），其次才贴纯文本成稿或告知服务器路径让用户自取。
- CAPI链路话术（真实可讲）：Meta BM建CAPI token→ThinkPHP后端配置→加购/购买事件+金额value通过graph.facebook.com HTTPS回传→解决iOS隐私cookie丢失。
