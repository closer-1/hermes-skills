---
name: ig-trending-bgm-audition-page
description: 把 Instagram Reels 热门音乐榜（Snaplytics 等）抓成「可点播试听」的榜单页。用户说"这些BGM我听不了/有没有网站能让我听一下/帮我找能听的BGM"时用。覆盖榜单抓取、iTunes Search API 配30秒试听、同名错配校正、未上架音频兜底、生成手机可点的HTML播放页 + m3u 播放列表。
---

# IG 热门 BGM → 可试听榜单页

## 触发条件
- 用户拿到一份热门 BGM 榜单（截图/链接/文字）但"听不了"
- 用户问"有没有网站能让我听一下"、"帮我把这些歌配上试听"
- 需要给投放素材挑 BGM，要能先听再选

## 核心判断（先说清楚，别让用户误用）
`instagram-trending.snaplytics.io` = IG Reels Top50 音乐日榜，**全平台综合榜，不分地区不分品类**。印度/巴基斯坦曲目占比极高（Arijit Singh、Bayaan、Javed Ali 等常年前排），说明受印度用户体量影响大。
→ 跑英语市场（美英加澳）时必须自己筛出欧美调性那批，不能照榜单排名直接用。

也有历史：`/2026-11-04/` 这样按日期访问，可翻 89 天。判断一首歌是"一波流"还是"长尾"看两个字段：**已在榜天数 + 历史最高名次**。
- 刚上榜几天就冲前几 → 新爆点
- 在榜 60+ 天还在前五 → 稳定流量池
- 排名高但在榜天数很长且已过峰值 → 快过气

## 步骤

### 1. 拿到榜单结构化数据
抓 `https://instagram-trending.snaplytics.io/`，输出每条：排名 / 歌名 / 艺人 / 是否E(Explicit) / 在榜天数 / 峰值排名 / 日环比。
每首歌的 IG 官方音频页也能拿：`https://www.instagram.com/reels/audio/<audio_id>/`。

### 2. iTunes Search API 配 30 秒试听（免登录、免密钥）
```
https://itunes.apple.com/search?term=<歌名+艺人>&entity=song&limit=5&country=us
```
返回的 `previewUrl` 就是 m4a 试听片段，直连可播（实测 HTTP 200、约 1MB）。
- 歌名带特殊字符先 urlencode（`*` `?` `'` 都要处理）
- 用 `country=us` 拿欧美版本

**⚠️ 必做的校正步骤**：纯歌名搜索会撞同名曲（实测 50 首里 7 首错配）。
处理顺序：
1. 先 `term=歌名` 搜，取第一首
2. 校验返回的 `trackName` / `artistName` 是否与榜单艺人一致
3. 不一致的用 `term=艺人名` 单独重搜，再按 artistName 精确匹配
4. 仍匹配不到的 → 判定为"未上架 iTunes 的短视频爆款音频"

### 3. 未上架音频兜底
短视频里爆火但没正式发行的音频（独立音乐人、片段、remix）在 iTunes 里根本不存在。不要硬凑错配。
给两个直达链接代替播放器：
- `https://www.youtube.com/results?search_query=<歌名+艺人+audio>`
- `https://www.instagram.com/reels/audio/<id>/`

### 4. 生成手机可点的 HTML 榜单页
单文件 HTML，`<audio controls preload="none">` 每首一个播放器，按排名排列。
- `preload="none"` 必须有 —— 50 首一起预加载会拖死手机
- 同时生成 `.m3u`（`#EXTM3U` + 每行 `#EXTINF:-1,<歌名> - <艺人>` + previewUrl），用户可导入 VLC/AIMP 连播
- 存到 `/root/.hermes/tmp/`，用 `MEDIA:` 前缀发给用户

### 5. 给选曲建议（按品类调性筛）
不要只丢榜单。按用户品类挑 5-8 首重点推荐并写理由。高客单/奢侈品/皮革包参考映射：
| 调性 | 适合镜头 |
|---|---|
| 慢 R&B / sexy 调 | 皮具特写、皮革质感 |
| 复古爵士 | 展厅、手工缝制 |
| 氛围系（Cigarettes After Sex 类） | 高客单品牌叙事 |
| 长期霸榜的主流流行 | 稳妥流量池 |

## 备选平台（用户想自己搜时给）
| 网站 | 特点 |
|---|---|
| music.apple.com | 免登录，搜歌名点 30 秒试听 |
| YouTube | 搜「歌名+artist+audio」，完整版 |
| Spotify 网页版 | 免账号可试听部分 30 秒，需外网 |

## 坑
- ⚠️ 别把"排名高"当"适合英语市场"，榜单被印度曲目主导
- ⚠️ 别用歌名裸搜就直接出结果，同名错配率约 14%
- ⚠️ 未上架音频别硬套一首同名曲，用户点开一听就穿帮
- ⚠️ HTML 里 `preload="none"`，否则手机卡死
- ⚠️ 本机 pip 卡死（阿里云镜像），走纯 requests/urllib 即可，不需要重依赖

## 下一步（用户听完问"这是什么风格/还有哪几首同风格"）
→ 切 skill **`bgm-style-matching-audio-analysis`**：用 ffmpeg 分频段能量 + 高频瞬态密度给每首做客观指纹，别用 iTunes 的 `primaryGenreName` 交差（同一份榜单里 66% sub 的 dark trap 和 12% sub 的抒情歌都标 `Hip-Hop/Rap`）。
