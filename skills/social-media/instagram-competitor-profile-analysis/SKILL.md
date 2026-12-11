---
name: instagram-competitor-profile-analysis
description: 系统化分析Instagram竞品账户的完整工作流 — 从基本信息提取到视频风格、受众、广告投放、社交媒体矩阵的全维度分析。适用于竞品调研、商业情报搜集、内容策略参考。
tags: [instagram, competitor-analysis, social-media-intelligence, market-research, profile-analysis]
---

# Instagram 竞品账户分析工作流

对给定的 Instagram 用户名，系统化收集和分析以下维度：
1. 账户基本数据（粉丝、关注、帖子数）
2. 账户所在地推断
3. Bio 简介和网站链接
4. 社交媒体矩阵（Facebook, YouTube, TikTok, Pinterest）
5. 是否投放 Facebook 广告
6. 视频风格和内容策略分析
7. 受众画像推断

## 前置条件

- 浏览器工具可用
- 网络可访问 instagram.com, google.com, youtube.com
- curl/wget 可用

## 步骤

### 第一步：基础元数据提取（无登录）

使用 wget 配合移动端 User-Agent 获取 Instagram 页面的 OG 元数据：

```bash
# 移动端 User-Agent 更容易获取数据
UA='Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.0 Mobile/15E148 Safari/604.1'

# 提取 og:description（含粉丝/关注/帖子数）
wget -qO- --header="User-Agent: $UA" "https://www.instagram.com/USERNAME/" \
  | grep -oP 'og:description"[^>]*content="([^"]+)"' \
  | sed 's/.*content="//' | sed 's/" \/>//'

# 提取 og:title
wget -qO- --header="User-Agent: $UA" "https://www.instagram.com/USERNAME/" \
  | grep -oP 'og:title"[^>]*content="([^"]+)"'

# 提取 og:image（头像URL — CDN区域代码可推断位置）
wget -qO- --header="User-Agent: $UA" "https://www.instagram.com/USERNAME/" \
  | grep -oP 'og:image"[^>]*content="([^"]+)"'
```

**CDN 区域代码推断位置**：
- `lax` = Los Angeles（美国西部）
- `iad` = 华盛顿杜勒斯（美国东部）  
- `ams` = 阿姆斯特丹（欧洲）
- `fra` = 法兰克福（欧洲）
- `hkg` = 香港（亚太）
- `nrt` = 东京（亚太）
- `syd` = 悉尼（澳洲）
- `gru` = 圣保罗（南美）

### 第一步补充：用登录 cookie 批量「找同行 + 拿粉丝数」（2026-10 实测）

有登录 cookie 时（本机 `~/.hermes/cookies/instagram_cookies.json`，含 `csrftoken`/`sessionid`/`ds_user_id`），
可**按关键词批量搜同行账号**再批量拿粉丝数，比手查快一个量级。

**A. 关键词搜账号 —— topsearch API（本机实测唯一好用的搜索端点）**
```bash
CSRF=$(python3 -c "import json;print(json.load(open('/root/.hermes/cookies/instagram_cookies.json'))['csrftoken'])")
# sessionid / ds_user_id 同理取出；移动端 UA + 下面这组头是必须的
curl -s -m 20 --proxy http://127.0.0.1:10809 \
  -A "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 Safari/604.1" \
  -H "Cookie: csrftoken=$CSRF; sessionid=$SESSION; ds_user_id=$DS" \
  -H "X-CSRFToken: $CSRF" -H "X-IG-App-ID: 936619743392459" -H "X-Requested-With: XMLHttpRequest" \
  "https://www.instagram.com/web/search/topsearch/?context=blended&query=KEYWORD&count=20"
```
返回 `users[].user`：`username` / `full_name` / `pk`。多关键词轮搜 + `username` 去重 = 快速铺同赛道账号池（每请求 sleep 1.5s）。

**B. 批量拿粉丝数 —— profile 页 OG meta（实测最稳）**
```bash
curl -s -m 15 --proxy http://127.0.0.1:10809 -A "<移动UA>" -H "Cookie: $COOK" \
  "https://www.instagram.com/USERNAME/" | grep -oE 'og:description" content="[^"]+"'
# → "34K Followers, 142 Following, 16 Posts - See Instagram photos and videos from NAME (@username)"
```
正则 `([\d.,]+[KM]?)\s*Followers` 提数；用 `xargs -P 8` 并行一次刷 40+ 个。

**⚠️ 三个死路（别浪费时间，2026-10 实测）**
| 端点 | 结果 |
|---|---|
| `www.instagram.com/api/v1/users/web_profile_info/?username=` | **429 限流**（且常返回 404 HTML 页） |
| `i.instagram.com/api/v1/users/{pk}/info/` | **403**（app UA 也不行） |
| profile 页内嵌 JSON（`"biography":"…"`） | **取不到**（IG 已前端渲染，页面里没有 per-profile 数据） |
→ **完整 bio / 外链目前只能靠浏览器渲染，或让用户提供**；`og:description` 只给 粉丝/关注/帖子数 + 昵称，**无完整 bio**。

**账号关联风险**：本机 cookie 是监控用号；**产品号（yikenwan / bagking668 等）绝不能拿来搜/看竞品** → 会关联封号。

### 关键词找同行的实战经验（2026-10）
查「华语 AI知识付费」类同行时实测：中文关键词（`AI变现`/`AI副业`/`AI搞钱`）直出的是**东南亚华人盘（马来西亚/新加坡）**，且这批账号**几乎全是 0–84 粉的小号** → 说明华语 AI课靠 **FB广告+私域**，不靠 IG 自然流量（与英文盘 `faceless`/`ai side hustle` 有 3万+粉真号形成对比）。**"同行在 IG 上有没有量"本身就是判断该赛道获客方式的一条证据。**

### 第二步：检查账户是否存在

**方法一（快速检查）：**
如果 `og:title` 返回空或页面只有 `<title>Instagram</title>` 而无任何 OG 元数据，说明该 **账户不存在、已被删除或被禁用**。

```bash
curl -sL -w '%{http_code} %{url_effective}' -H 'User-Agent: Mozilla/5.0' \
  "https://www.instagram.com/USERNAME/" -o /dev/null
```
如果返回 HTTP 200 但页面完全空白（无任何 og 标签），可能账户不存在。

**方法二（更可靠的浏览器检查）：**
Instagram 对不存在的账户返回 HTTP 200 但加载一个 JS 渲染的错误页面。用浏览器导航后，检查页面标题和路由：

```python
from hermes_tools import browser_navigate

# 导航到页面
browser_navigate(url=f"https://www.instagram.com/{username}/")

# 如果页面标题包含 "Instagram photos and videos" 且无具体用户名 = 账户不存在
# 或者浏览器渲染页面后查看 document.body.innerText 只显示 Instagram 导航/语言选择/版权信息 = 404
# 注意：浏览器导航后 snapshot 显示 "Empty page" 是正常的（JS渲染），需要看 console 输出判断
```

判断标准：
- 页面标题显示 `"Instagram"` 而非 `"@username • Instagram photos and videos"` → 可能不存在
- browser_console 获取的 `document.body.innerText` 只包含"About Blog Jobs Help API Privacy Terms"等 → 不存在
- 从浏览器获取的页面源码中包含 `"name":"httpErrorPage"` 且 `"page_type":"PROFILE"` → 确认不存在

### 第三步：获取完整 Bio 和帖子分类（浏览器+JS）

Instagram 页面完全由 JavaScript 动态渲染，必须使用浏览器工具：

```python
from hermes_tools import browser_navigate, browser_console

# 导航到页面
browser_navigate(url=f"https://www.instagram.com/{username}/")

# 用 console 提取完整页面文本
result = browser_console(expression='document.body.innerText.substring(0, 8000)')
# 返回结果包含: Bio文本、帖子数、关注数、粉丝数、Highlight分类、关联账户推荐
```

从页面文本中可以提取：
- **Bio 简介** — 品牌定位、价格暗示、引导链接
- **分类 Tab** — IG LIVE, DESIGNS, CAMPAIGNS, CRAFTSMANSHIP 等（反映内容策略）
- **关联账户推荐** — 揭示目标受众和竞争对手圈层
- **网址链接** — 如有外部链接会显示

### 第四步：网站交叉分析

从 Bio 中提取网站 URL（或通过 Google 搜索定位网站）。

如果是 Shopify 网站（常见于品牌），提取 JSON-LD 结构化数据：

```bash
# 提取 JSON-LD 数据（含 sameAs 社交媒体链接列表）
curl -sL -H 'User-Agent: Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) ...' \
  "https://example.com" \
  | grep -oP '<script[^>]*type="application/ld\+json"[^>]*>.*?</script>'
```

从 JSON-LD 中可获取：
- `sameAs` 字段 — 完整的社交媒体矩阵（Instagram, Facebook, YouTube, Pinterest, TikTok）
- 品牌名称和 Logo

**电商平台识别**（从网站结构推断）：
- Shopify: `/collections/`, `/products/`, `/cart`, `/policies/`
- WooCommerce: `/shop/`, `/product/`, `?add-to-cart=`
- 定制平台（非Shopify）: `/bespoke`, `/custom`, `/consultation`

### 第五步：推断账户所在地

三种方法交叉验证：

1. **CDN 区域**（从头像URL中的 `scontent-XXX` 提取）
2. **网站 language/currency 选择器**（`thevintagebar.com` 带有 en/uk/dk/de/se/fr/es/it 等语言 + EUR/SEK/DKK/GBP 货币）
3. **Bio 中的物理地址**（如 "Spiegelgasse 13, Zürich, Switzerland"）
4. **whois 域名注册信息**

### 第六步：FB 广告投放判断

Facebook Ad Library 完全动态渲染，尝试以下方法：

```bash
# 参数化URL尝试（将 country 设为相关国家代码）
# https://www.facebook.com/ads/library/?active_status=all&ad_type=all&country=ALL&media_type=all&search_type=page&query=USERNAME
```

但 Ad Library 需要登录/JS 执行搜索，大部分情况下无法直接抓取结果。

**间接判断广告投放**：
- 如果有 Shopify 网站 + 完整商品页面 + 购物车 → 高概率有转化广告
- 如果主要是品牌曝光/定制咨询 → 低概率有大量广告
- 检查网站是否有 Facebook Pixel 或 CAPI 代码
- 检查是否在 IG Profile 有 "Shop" tab (表明有 Instagram Shopping)

### 第七步：视频风格和内容策略分析

**不可跳过！** 这是最核心的分析环节。视频风格决定了该竞品的受众定位和内容策略方向。

从以下线索推断视频风格：

1. **IG Profile 分类 Tab**：
   - CRAFTSMANSHIP → 工艺制作过程展示
   - CAMPAIGNS → 正式的产品广告大片
   - TUTORIALS → 教学/教程内容
   - DESIGNS → 设计草图/渲染图
   - STORIES Q&A → 互动问答内容
   - MICROBAGS → 特定产品线展示
   - IG LIVE → 直播内容

2. **YouTube 频道深度分析（如有）**：
   YouTube 是获取视频风格信息的最佳来源，因为其结构化数据完全可抓取。

   ```python
   from hermes_tools import browser_navigate
   
   # 导航到 YouTube 频道
   browser_navigate(url="https://www.youtube.com/channel/CHANNEL_ID")
   
   # 从页面提取：
   # - 频道描述（从 heading + description 区域）
   # - 视频标题列表
   # - Shorts 播放量（反映什么内容最受欢迎）
   ```

   从 YouTube 内容可以提取的关键情报：
   - **内容矩阵**：长教程 vs Shorts引流 vs 品牌故事
   - **播放量最高的内容主题**（如 peternitz 的 Hermes 拆包视频达 1M 播放，是普通教程的100倍）
   - **视频时长**（3-8分钟长视频 + 30-60秒 Shorts）
   - **内容频率**（最近视频的上传时间间隔）
   - **频道描述**直接揭示定位（"Online tutorials specialising in high-end luxury leather craft"）

   > 重要：YouTube Shorts 的播放量是判断"什么内容最吸粉"的核心指标。如果一个品牌的教学视频只有1K播放，但爱马仕相关 Shorts 有1M播放，说明这类内容才是他们的流量杠杆。

3. **网站品牌描述** — 从 meta description 提取品牌定位和语言风格

### 第八步：受众画像推断

从以下数据综合推断：

1. **关联账户列表** — Instagram 的 "Related accounts" 揭示了目标受众圈层
   - 皮具工匠/定制品牌账户 → 受众包含手工爱好者、定制客户
   - 二手奢侈品电商 → 受众包含 bargain hunter、收藏家
   - 时尚品牌 → 受众为普通时尚消费者

2. **网站支持的货币/语言** → 目标市场地理分布

3. **产品价格带** → 从网站商品页推断消费力

## 附：按关键词批量"找同行"（2026-10 实测，比浏览器翻快得多）

当任务是"通过 IG 找某赛道的同行账号"（而非分析指定账号）时，直接打 IG 内部 topsearch API：

```bash
CSRF=$(python3 -c "import json;print(json.load(open('instagram_cookies.json'))['csrftoken'])")
UA="Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
curl -s -m 20 --proxy http://127.0.0.1:10809 -A "$UA" \
  -H "Cookie: csrftoken=$CSRF; sessionid=$SESSION; ds_user_id=$DS" \
  -H "X-CSRFToken: $CSRF" -H "X-IG-App-ID: 936619743392459" \
  "https://www.instagram.com/web/search/topsearch/?context=blended&query=<关键词>&count=20"
```
返回 `users[].user`（username / full_name / pk，**不含粉丝数**）。多关键词 × 去重 = 候选池。
**关键词要用赛道的"变现词"**（`AI变现`/`AI副业`/`ai side hustle`/`ai automation`）；单用 `AI` 会混入大量明星噪声。

**粉丝数 → OG meta（唯一稳定可用）**：
```bash
curl -s -m 12 --proxy http://127.0.0.1:10809 -A "$UA" -H "Cookie: $COOK" "https://www.instagram.com/<username>/" \
 | grep -oE 'og:description" content="[^"]+"'
# → "34K Followers, 142 Following, 16 Posts - See Instagram photos and videos from XXX (@xxx)"
```
**批量拉取必须并行**（串行 45 个账号会超 60s 被 kill）：`xargs -a accs.txt -P 8 -I{} ./fetch_og.sh {}`

### 踩过的坑（别重复试）
| 端点 | 结果 |
|---|---|
| `www.instagram.com/api/v1/users/web_profile_info/?username=` | ❌ 404 / **429** 限流 |
| `i.instagram.com/api/v1/users/{pk}/info/` | ❌ 403 |
| `www.instagram.com/api/v1/users/{pk}/info/` | ❌ 空 |
| profile 页 HTML 正则 `"biography":` | ❌ **匹配到别处 JSON**，多账号返回同一值（实测全返回 "H-Lab"）→ 不可信 |

→ **bio/外链拿不到就退到 OG meta 拿粉丝数排序；真要 bio 就开浏览器渲染。**

### 判读：粉丝数会骗人（本身即情报）
实测 `AI变现/AI副业` 中文关键词 → 账号**全是 0–84 粉僵尸号**；英文盘同赛道有 3万+ 粉真号。
**某赛道在 IG 上"全是小号" = 该赛道靠 FB投放+私域、不靠 IG 内容**，不是"没竞品"。反过来，IG 上有量的赛道才是"内容+投放"双轮。

## 常见陷阱与注意事项

1. **Instagram 反爬限制**：不登录无法获取帖子具体内容和评论。Bio 也需要浏览器+JS才能获取完整文本（wget 只能拿到 og:description）。即使使用浏览器，Instagram 也经常返回空页面（anti-bot），此时需要转而从 YouTube/网站等其他渠道补充信息
3. **Reels 播放量获取**（2026年5月更新）：详见 `instagram-reel-views-extractor` 技能
2. **Ad Library 限制**：只显示社会议题/选举/政治广告的完整数据。商业广告只有在投放时才在资料库出现，且需要 JS 渲染
3. **TikTok 限制**：即使账户存在，无登录访问只返回通用页面 `<title>TikTok - Make Your Day</title>`
4. **CDN 区域 ≠ 精确位置**：只反映用户最近连接的 CDN 节点，不是精确地址。仅作为第一线索
5. **关联账户是动态的**：每次加载可能不同，且受你当前 IP/位置影响

## 输出格式

每个分析结果应包含：
- 粉丝数、关注数、帖子数
- 账户状态（正常/不存在/关闭）
- 推断所在地（及其依据）
- Bio 简介
- 网站链接及平台类型
- 社交媒体矩阵
- 视频风格描述
- 受众画像
- FB广告投放可能性判断

## 第九步（可选）：内容策略建议合成

当客户端是你的业务竞品/参考对象时，在完成以上分析后，合成对客户自身的内容策略建议：

1. **流量杠杆识别**：从YouTube Shorts/Reels中找出什么内容播放量异常高（如peternitz的Hermes拆包视频达1M播放），分析为什么
2. **可借鉴的元素**：
   - 内容形式（教程、幕后、鉴定、对比）
   - 话题策略（爱马仕相关、争议话题、问答）
   - 发布频率和节奏
3. **差异化机会**：竞品没做但你的目标受众会感兴趣的内容方向
4. **避免的坑**：如niwaleathers账户被关闭，提醒多平台布局
5. **行动建议**：具体可执行的内容方向，按优先级排序

> 输出时，先展示三个账户的平行对比（表格形式），然后逐条给出建议。建议要具体、可执行，避免"做好内容"这类空洞建议。
