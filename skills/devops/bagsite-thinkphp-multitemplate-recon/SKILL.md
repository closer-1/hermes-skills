---
name: bagsite-thinkphp-multitemplate-recon
description: bagexpertcraft.com 投放站的架构档案 —— 用户问「那台服务器/后台地址在哪」「模板怎么切换」「内容存哪」「怎么部署新前端」时直接取用，不用重新摸一遍。凭据不放这里，另问用户。
---

# bagexpertcraft.com 投放站（ThinkPHP 多模板 + cloaking）

## 服务器
| 项 | 值 |
|---|---|
| IP | 166.88.73.164 |
| SSH | 端口 22 / 用户 root / 密码认证（密码问用户，勿写入文件） |
| 系统 | Ubuntu 26.04 LTS (Evoxt)，主机名 z-nngy-01.evoxt.com |
| 内网 / IPv6 | 10.2.1.5 / 2400:8d60:1::1:af6a:4d37 |

- 该机未配置 SSH 公钥，只能密码登录。改密钥/禁密码前必须先问用户（用户重视安全，但这是生产投放机，别擅自锁掉自己）。

## 站点结构
- 路径 `/var/www/bagsite`，**ThinkPHP 6.1 多模板**：`template`、`a`~`f` 共 7 套目录
- DB `bagsite_db`，内容全存在 `s_template_a` 表 40+ 字段
- `s_meta.meta_block` 决定当前用哪套模板 → 线上 `meta_id=1` 时 `block=6` → **template-e**
- 只有 `index` 和 `api` 两个 app，**没有图形后台应用**
- 附带：FB Pixel 回传（s_meta 里 pixel 配置）、cloaking（`s_cloak` / `s_black_ip` 按国家·IP 跳转）、`meta_service` 客服组绑定（为 0 时站点直接返回「请绑定客服组」）

## 后台
- 地址 `https://admin.z3p9k.xyz/sdkemcjke/login/`（账号密码问用户）
- 图形验证码与会话绑定 → 脚本 / 单独下载图片识别必然失败，必须浏览器内截图识别或人工输入
- ⚠️ 主域名下 `/sdkemcjke/` 被 nginx `location ^~ /sdkemcjke/ { return 404; }` 故意伪装，别去主域名找后台
- 后台改的是 template-e，注意别改错模板

## 踩坑记录
- 直接往 nginx 根目录丢静态/Flask 站会顶掉 template-e → Pixel 回传和 cloaking 全失效。要动先跟用户确认三种方案。
- 内容改动只能走数据库或那个后台，没有别的操作入口。
- 验证码登录：别用 curl 或单独拉验证码图识别，一定绑定浏览器会话。

## bagmastervip.com 复刻站（待部署）
- 源码备份 `/root/bagmaster-clone.tar.gz`：Flask + content.json + WebP 上传后台 + PBKDF2 加盐 + 登录限流 + 图片内容嗅探白名单
- 本地预览端口 8100
- 三候选方案：**A** 新路径/子域名并存（推荐，零风险）；**B** 改造成 template-g 注册进 ThinkPHP 复用 Pixel+cloaking（需自己写 SQL 或做小后台）；**C** 直接覆盖根目录（不建议，会废掉现有投放）
- 用户尚未选定
