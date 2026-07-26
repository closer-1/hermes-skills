# Hermes Skills

这是一套自助/自动化技能合集，用于 **Instagram Reels 监控、Facebook 广告投放、高客单私域运营、VPS 运维**等工作场景。

> 由 Hermes Agent 的技能系统导出备份

## 📂 目录结构

```
skills/                     # Hermes Agent 技能（纯文本 SOP，跨AI可用）
  devops/                   # VPS/Xray 运维
  facebook-advertising/     # Facebook 广告投放分析
  social-media/             # Instagram 监控、数据提取
  luxury-goods/             # 高客单定制皮具运营
  gateway/                  # Telegram/Discord 网关
  software-development/     # 代码审查、调试、逆向
  github/                   # GitHub 工作流
  productivity/             # Google Sheets、PDF、OCR
  data-science/             # Jupyter 数据探索
  
scripts/                    # Python 自动化脚本
  instagram_reel_monitor.py # IG Reels 播放量日监控（主力脚本）
  instagram_sheets_upload.py# 数据写入 Google Sheets
  ads_reels_analysis.py     # 广告与Reels交叉分析

config/                     # 配置示例（密文已脱敏）
```

## 🚀 怎么给另一个 AI 用

1. 把这个仓库给 AI 读取
2. 让 AI 读 `skills/` 目录下的 `.md` 文件，按步骤执行
3. 配合 `scripts/` 里的 Python 脚本运行自动化任务
4. AI 需要具备：**终端执行、API 调用、Google Sheets 写入**能力

## 🔧 核心脚本说明

### `instagram_reel_monitor.py`
每天早上 Cron 执行（05:00）：
- 拉取 6 个 IG 号的 Reels 播放量
- 写入 Google Sheets
- 计算涨幅并标记绿色+备注

### 前置依赖
- Instagram cookies（有效 sessionid）
- Xray 代理（HTTP 127.0.0.1:10809）
- Google Service Account 密钥

## 📊 监控的 Instagram 账号

| 账号 | 类型 | 监控数 |
|------|------|--------|
| hue66328 | 教育内容号 | 49条 |
| hu975380 | 主力投放号 | 55条 |
| firenzeluxcraft | 内容号 | 45条 |
| yikenwan | 产品号(cap) | 100条 |

*注：purecraftcuir、nadaszcelt 已无公开数据（号已死）*
