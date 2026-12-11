# Hermes Skills

自建/自动化技能合集 —— 覆盖 **Instagram Reels 监控、Facebook 广告投放、高客单私域运营、ThinkPHP 投放站运维、VPS 节点部署** 等工作场景。

> 由 Hermes Agent 技能系统导出 · 当前共 **113 个自建技能** · 最后同步 2026-12-11

## 📋 更新日志（Changelog）

### 2026-12-11
| 变更 | 技能 | 说明 |
|---|---|---|
| 🔒 安全 | 全部 16 个含敏感信息的技能 | 转 Public 前脱敏：真实公网 IP / 生产域名 / TG chat_id / 订阅密钥 全部改为占位符或从 `.env` 读取 |
| ✨ 新增脚本 | `devops/xray-installation-alibaba-cloud` | 补齐 5 个执行脚本：`deploy_3xui_node.sh`(一键部署·幂等) / `create_reality_inbounds.py`(面板API建Reality) / `reality_variant_test.py`(密钥×shortId×dest 矩阵自测) / `parse_clienthello.py`(pcap ClientHello 解析) / `append_nodes_to_sheet.py`(按表头名写表格防错位) |
| 📄 文档 | `devops/xray-installation-alibaba-cloud` | 新增「脚本用法表 + 前置条件(glibc≥2.28) + 节点类 skill 分工图」；修正脚本与文档不一致 |
| 📄 文档 | `devops/hermes-skills-github-backup` | 新增「⚠️ 公开仓库前强制脱敏清单」(四类必删项 / 扫描正则 / 白名单规则 / 匿名复核法)；记录 terminal git BLOCKED 与 execute_code 增量同步法 |
| 🐛 修复 | `devops/vless-reality-connectivity-diagnosis` | `flow_analyze.py` 示例里的真实客户端 IP 换为文档保留段 |

### 2026-12-10
| 变更 | 技能 | 说明 |
|---|---|---|
| ✨ 更新 | `devops/thinkphp6-migrate-to-new-server` | 迁移流程补充 PHP 版本矩阵、Nginx PATH_INFO、多应用 404 等实战坑 |
| ✨ 更新 | `software-development/static-site-to-editable-cms-clone` | 补充「部署到已有域名前必须先侦察目标机器」章节 |

## 📂 技能目录

| 分类 | 数量 | 技能 |
|---|---|---|
| **ai** | 1 | `persona-imitation-analysis` |
| **autonomous-ai-agents** | 1 | `lost-session-context-recovery` |
| **creative** | 2 | `creative-ideation`(r,e,f,e,r,e,n,c,e,s)<br>`product-bundle-flyer-generator`(t,e,m,p,l,a,t,e,s) |
| **data-science** | 2 | `flattened-paste-table-recovery`<br>`jupyter-live-kernel` |
| **devops** | 16 | `adopting-existing-3xui-host`<br>`airport-subscription-node-switcher`<br>`bagsite-thinkphp-multitemplate-recon`<br>`file-upload-endpoint-via-reverse-tunnel`(s,c,r,i,p,t,s) (r,e,f,e,r,e,n,c,e,s)<br>`gateway-health-alert-cron`(s,c,r,i,p,t,s)<br>`hermes-gateway-health-diagnosis`<br>`hermes-skills-github-backup`<br>`jump-host-deploy-for-blocked-ip`<br>`saas-admin-internal-api-reverse-engineering`(r,e,f,e,r,e,n,c,e,s)<br>`telegram-gateway-auto-daemon`(s,c,r,i,p,t,s)<br>`thinkphp6-migrate-to-new-server`<br>`vless-reality-connection-diagnosis`(s,c,r,i,p,t,s)<br>`vless-reality-connectivity-diagnosis`(s,c,r,i,p,t,s)<br>`webhook-subscriptions`<br>`xray-installation-alibaba-cloud`(s,c,r,i,p,t,s)<br>`xray-node-pool-manager` |
| **facebook-advertising** | 13 | `facebook-ad-account-funnel-benchmark-diagnosis`<br>`facebook-ad-whatsapp-funnel-adops`<br>`facebook-ads-export-to-google-sheets`<br>`facebook-offline-conversion-sheet-write`<br>`fb-account-isolation-mindmap`<br>`fb-purchase-event-50-threshold-diagnosis`<br>`freedumx-checkout-funnel-diagnosis`<br>`high-ticket-ip-lead-gen-douyin`(r,e,f,e,r,e,n,c,e,s)<br>`high-ticket-whatsapp-conversion-analysis`<br>`hnw-audience-research-for-ad-targeting`<br>`instagram-multi-account-ban-analysis`<br>`instagram-organic-reach-drop-diagnosis`<br>`saas-checkout-market-param-diagnosis`(r,e,f,e,r,e,n,c,e,s) |
| **gateway** | 3 | `gateway-proxy-dns`<br>`hermes-gateway-access-control-audit`<br>`telegram-gateway-troubleshooting` |
| **github** | 5 | `github-auth`(s,c,r,i,p,t,s)<br>`github-code-review`(r,e,f,e,r,e,n,c,e,s)<br>`github-issues`(t,e,m,p,l,a,t,e,s)<br>`github-pr-workflow`(r,e,f,e,r,e,n,c,e,s) (t,e,m,p,l,a,t,e,s)<br>`github-repo-management`(r,e,f,e,r,e,n,c,e,s) |
| **luxury-goods** | 3 | `bespoke-luxury-whatsapp-advisor`<br>`hermes-bag-expertise-learning`<br>`hermes-bag-price-check`(s,c,r,i,p,t,s) (r,e,f,e,r,e,n,c,e,s) |
| **media** | 3 | `low-token-video-cutting`(s,c,r,i,p,t,s)<br>`trending-song-chart-to-audition-page`<br>`video-keyframe-vision-analysis`(s,c,r,i,p,t,s) |
| **note-taking** | 1 | `obsidian` |
| **productivity** | 10 | `google-sheets-service-account-delivery`<br>`google-workspace`(s,c,r,i,p,t,s) (r,e,f,e,r,e,n,c,e,s)<br>`mark-six-zodiac-wave-tables`<br>`nano-pdf`<br>`ocr-and-documents`(s,c,r,i,p,t,s)<br>`pdf-troubleshooting-and-analysis`<br>`public-google-sheets-access`<br>`resume-overhaul-for-ad-operators`<br>`windows-batch-file-rename-bat`<br>`xlsx-quotation-translate-and-restyle`(s,c,r,i,p,t,s) |
| **research** | 20 | `ad-operator-offer-evaluation`<br>`cloudflare-protected-forum-access`<br>`cn-company-due-diligence`<br>`competitor-site-batch-audit`<br>`course-landing-checkout-teardown`<br>`deep-investigation-fictional-concept`<br>`fb-ad-library-competitor-teardown`(t,e,m,p,l,a,t,e,s)<br>`google-ads-transparency-domain-check`<br>`info-product-fb-monetization-teardown`<br>`information-sourcing-transparency`<br>`jp-ecig-regulatory-fact-verification`<br>`jp-vape-price-cost-margin-teardown`<br>`js-rendered-page-dom-dump-extraction`(r,e,f,e,r,e,n,c,e,s)<br>`meta-product-updates-research`<br>`own-site-market-readiness-audit`<br>`product-image-text-extraction`<br>`search-engine-bypass-methodology`(s,c,r,i,p,t,s)<br>`skool-community-competitor-recon`<br>`static-landing-page-zip-triage`<br>`youtube-competitor-channel-recon` |
| **social-media** | 23 | `bgm-style-matching-audio-analysis`<br>`douyin-blogger-content-extraction`(s,c,r,i,p,t,s)<br>`facebook-ad-whatsapp-funnel-analysis`(s,c,r,i,p,t,s)<br>`facebook-advertising-handbook`<br>`ig-reels-caption-hashtag`<br>`ig-trending-bgm-audition-page`<br>`instagram-auto-report`<br>`instagram-auto-report-automation`<br>`instagram-competitor-profile-analysis`<br>`instagram-content-extraction-workflow`<br>`instagram-content-performance-benchmarking`<br>`instagram-cookie-injection-workflow`<br>`instagram-reel-monitoring-2026`(s,c,r,i,p,t,s)<br>`instagram-reel-transcription-workflow`(r,e,f,e,r,e,n,c,e,s) (t,e,m,p,l,a,t,e,s)<br>`instagram-reel-views-extractor`(r,e,f,e,r,e,n,c,e,s) (t,e,m,p,l,a,t,e,s)<br>`instagram-reel-viral-hook-teardown`<br>`instagram-reels-stage-analysis`<br>`instagram-report-account-workflow`<br>`instagram-report-workflow`<br>`jp-vape-ecig-ad-compliance-teardown`(r,e,f,e,r,e,n,c,e,s)<br>`long-video-to-shorts-series`(s,c,r,i,p,t,s) (t,e,m,p,l,a,t,e,s)<br>`meta-ad-review-regional-differences`<br>`raw-ad-clip-teardown-to-caption-sheet` |
| **software-development** | 10 | `adversarial-security-audit`<br>`chinese-php-website-analysis-from-zip`<br>`install-microsoft-edge-on-alibaba-cloud-linux`<br>`php-vendor-codebase-whitebox-audit`<br>`python-version-compatibility-troubleshooting`<br>`simple-flask-webui-for-data-query`<br>`static-site-to-editable-cms-clone`<br>`systematic-debugging`<br>`thinkphp-template-block-mapping-audit`<br>`troubleshoot-zip-file-extraction` |

## 🔐 脱敏约定

- 本仓库**不含**任何真实生产 IP、域名、后台路径、账号密码、Token、TG chat_id。
- 脚本一律从 **环境变量 / `.env`** 读取敏感值（`TELEGRAM_CHAT_ID`、`SUBS_URL`、`SSH_HOST_OVERRIDE` 等）。
- 文中出现的 `1.2.3.4`、`203.0.113.45`、`198.51.100.0/24` 等均为**文档保留地址**，不是真实资产。
- 新版 `Chrome/126.0.0.0` 这类 UA 版本号会被 IP 正则误伤，已加白名单排除。

## 🧭 常用入口

| 场景 | 技能 |
|---|---|
| 开一台新 VPS 节点 | `devops/xray-installation-alibaba-cloud`（含一键脚本）|
| 目标机 IP 进不去 | `devops/jump-host-deploy-for-blocked-ip` |
| 接手别人装好的 3x-ui | `devops/adopting-existing-3xui-host` |
| Reality 连不上排障 | `devops/vless-reality-connection-diagnosis` |
| 同步/备份本仓库 | `devops/hermes-skills-github-backup` |
| IG Reels 播放监控 | `social-media/instagram-reel-monitoring-2026` |
| FB 广告排查 | `facebook-advertising/facebook-ad-account-funnel-benchmark-diagnosis` |
