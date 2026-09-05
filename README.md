# Hermes Skills

自助/自动化技能合集，用于 **Instagram Reels 监控、Facebook 广告投放、高客单私域运营、VPS 运维**等工作场景。

> 由 Hermes Agent 技能系统导出备份 · 当前共 **59 个技能** · 最后更新 2026-09-05

## 📂 目录结构

```
  ai/              # 1 skills
    persona-imitation-analysis/
  creative/              # 1 skills
    creative-ideation/    (+1 refs/scripts)
  data-science/              # 1 skills
    jupyter-live-kernel/
  devops/              # 5 skills
    airport-subscription-node-switcher/
    telegram-gateway-auto-daemon/    (+1 refs/scripts)
    webhook-subscriptions/
    xray-installation-alibaba-cloud/
    xray-node-pool-manager/
  facebook-advertising/              # 7 skills
    facebook-ad-whatsapp-funnel-adops/
    facebook-ads-export-to-google-sheets/
    facebook-offline-conversion-sheet-write/
    high-ticket-ip-lead-gen-douyin/    (+2 refs/scripts)
    high-ticket-whatsapp-conversion-analysis/
    instagram-multi-account-ban-analysis/
    instagram-organic-reach-drop-diagnosis/
  gateway/              # 2 skills
    gateway-proxy-dns/
    telegram-gateway-troubleshooting/
  github/              # 5 skills
    github-auth/    (+1 refs/scripts)
    github-code-review/    (+1 refs/scripts)
    github-issues/    (+2 refs/scripts)
    github-pr-workflow/    (+4 refs/scripts)
    github-repo-management/    (+1 refs/scripts)
  luxury-goods/              # 3 skills
    bespoke-luxury-whatsapp-advisor/
    hermes-bag-expertise-learning/
    hermes-bag-price-check/    (+4 refs/scripts)
  note-taking/              # 1 skills
    obsidian/
  productivity/              # 6 skills
    google-workspace/    (+4 refs/scripts)
    nano-pdf/
    ocr-and-documents/    (+3 refs/scripts)
    pdf-troubleshooting-and-analysis/
    public-google-sheets-access/
    resume-overhaul-for-ad-operators/
  research/              # 5 skills
    cloudflare-protected-forum-access/
    deep-investigation-fictional-concept/
    information-sourcing-transparency/
    meta-product-updates-research/
    search-engine-bypass-methodology/
  social-media/              # 16 skills
    douyin-blogger-content-extraction/    (+1 refs/scripts)
    facebook-ad-whatsapp-funnel-analysis/    (+1 refs/scripts)
    facebook-advertising-handbook/
    instagram-auto-report/
    instagram-auto-report-automation/
    instagram-competitor-profile-analysis/
    instagram-content-extraction-workflow/
    instagram-content-performance-benchmarking/
    instagram-cookie-injection-workflow/
    instagram-reel-monitoring-2026/
    instagram-reel-transcription-workflow/    (+2 refs/scripts)
    instagram-reel-views-extractor/    (+2 refs/scripts)
    instagram-reels-stage-analysis/
    instagram-report-account-workflow/
    instagram-report-workflow/
    meta-ad-review-regional-differences/
  software-development/              # 6 skills
    chinese-php-website-analysis-from-zip/
    install-microsoft-edge-on-alibaba-cloud-linux/
    python-version-compatibility-troubleshooting/
    simple-flask-webui-for-data-query/
    systematic-debugging/
    troubleshoot-zip-file-extraction/

  scripts/
    instagram_reel_monitor.py        # IG Reels 播放量日监控（主力，05:00 cron）
    instagram_sheets_upload.py       # 播放量数据写入 Google Sheets
    ads_reels_analysis.py            # 广告 与 Reels 交叉分析
    cron_reel_monitor_prompt.txt     # 监控 cron 任务提示词
```

## 🚀 怎么给另一个 AI 用

1. 把这个仓库给 AI 读取
2. 让 AI 读 `skills/` 目录下的 `.md`（SKILL.md）文件，按步骤执行
3. 配合 `scripts/` 里的 Python 脚本运行自动化任务
4. AI 需要具备：**终端执行、API 调用、Google Sheets 写入**能力

## 🔧 核心脚本

| 脚本 | 用途 |
|------|------|
| `scripts/instagram_reel_monitor.py` | 主力：每天 cron 05:00 拉 6 个 IG 号 Reels 播放量→写 Sheets→标记涨幅 |
| `scripts/instagram_sheets_upload.py` | 播放量数据上传 Google Sheets |
| `scripts/ads_reels_analysis.py` | 广告投放 与 Reels 表现交叉分析 |

**前置依赖**：有效 Instagram cookies(sessionid)、Xray 代理(HTTP 127.0.0.1:10809)、Google Service Account 密钥。

## 🆕 2026-09-05 本次更新

- 新增 25 个自研技能，Skill 总数 34 → **59**
  - **IG 自动举报**：`instagram-auto-report` / `auto-report-automation` / `report-account-workflow` / `report-workflow`
  - **内容抓取**：`douyin-blogger-content-extraction`、`instagram-content-*`
  - **获客/调研**：high-ticket(fb-offline / douyin / handbook)、search-engine-bypass、meta-product-updates
  - **运维**：airport-subscription-node-switcher、telegram-gateway-auto-daemon、edge 安装等
- 更新 `instagram-reel-monitoring-2026` 的 **cookie 校验法**（mobile API 实测，非桌面UA）等经验
- README 补全真实完整目录结构
