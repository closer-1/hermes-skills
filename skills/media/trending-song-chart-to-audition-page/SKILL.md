---
name: trending-song-chart-to-audition-page
description: 把「热门歌曲榜单网页」（如 Snaplytics 的 IG Reels Trending Songs）抓成结构化数据，给每首歌配上可播放的 30 秒试听链接，输出一个手机上点 ▶ 就能听的 HTML 页面 + M3U 播放列表。用户说「这些 BGM 我都没听过 / 有没有网站让我听一下 / 帮我听下这些歌」时用。
---

# 热门歌榜 → 可试听页面

## 触发场景
- 用户发来一个 songs chart 网站（Snaplytics / TikTok 音乐榜 / 类似站点），说「这些 BGM 我都没听过」
- 用户要选投放素材的 BGM，需要先听后选
- 用户问「有没有网站可以让我听一下」

## 核心方案（一句话）
**iTunes Search API 拿 30 秒 previewUrl，全部塞进一个本地 HTML 的 `<audio>` 标签 —— 免登录、免版权、服务器直连可行、音频流走客户端不占带宽。**

## Step 1 — 抓榜单（以 Snaplytics 为例）

```bash
curl -s --noproxy "*" --max-time 20 "https://instagram-trending.snaplytics.io/" -o /tmp/snap.html
```

页面是**服务端渲染的静态 HTML**（约 585KB），不需要浏览器。历史榜按日期路径：`/2026-11-04/`。

解析时**按 anchor 切块**最稳（不要用整页 regex 匹配 title/artist）：

```python
import re, html as H
html = open('/tmp/snap.html', encoding='utf-8', errors='ignore').read()
parts = html.split('href="https://www.instagram.com/reels/audio/')
songs=[]
for p in parts[1:]:
    aid = re.match(r'(\d+)', p).group(1)
    txt = H.unescape(re.sub(r'<[^>]+>', '\n', p[:3000]))
    body = [l.strip() for l in txt.split('\n') if l.strip()][1:]  # [0] 是残余属性串，扔掉
    rank = int(body[0]); body = body[1:]
    explicit = False
    if body and body[0] == 'E':
        explicit = True; body = body[1:]
    title = body[0]
    artist = ''
    if len(body) > 1:
        if body[1] == 'E':                       # Explicit 标记在歌名之后
            explicit = True; artist = body[2] if len(body) > 2 else ''
        elif not body[1].startswith('·'):
            artist = body[1]
    artist = re.sub(r'\s*·\s*\d+d.*$', '', artist).strip()
    songs.append({'rank': rank, 'audio_id': aid, 'title': title,
                  'artist': artist, 'explicit': explicit})
```

## Step 2 — 配额试听链接（iTunes Search API）

```
https://itunes.apple.com/search?term=<urlencoded>&entity=song&limit=10&country=US
```

- **免费，无 key，无速率限制**，返回 `previewUrl`（30s，m4a）、`trackViewUrl`（Apple Music 页）
- 必须 `--noproxy "*"`：本机代理会让 curl 挂住 → 命令 BLOCKED
- 已实测可下载：`HTTP 200`，`content-type: audio/x-m4p`，~980KB

搜索词 = `去括号的标题 + 第一位艺人`。**匹配不准时按顺序升级：**

1. 去掉 `(feat. ...)` / `(From "X")` / ` - Remix` 等后缀再搜
2. 指定 `artist` 参数做结果过滤（`if artist.lower() in r['artistName'].lower()`）
3. 搜**纯艺人名** + limit=50，再在结果里按歌名关键字捞
4. 还是找不到 → 判定为「未上架」，走 Step 4 兜底

### ⚠️ 同名陷阱（必查）
API 会返回名字相近的**错误歌曲**且不报错。典型踩坑：
| 榜单歌 | 错配成 |
|---|---|
| Love Story - Indila | Love Story — Mariah Carey |
| Starboy | Starboy (Remix) — The Weeknd & ROSALÍA |
| F* I Love It — Monet192 | Why I Love You So Much — Monica |
| Golden Days | Golden Days — Nerin |
| Aarzu | Meri Aarzu Pe Shabaab Hai — Noor Jehan |

**校验方法**：歌名归一化（去空格小写取前 5-6 字符）后判断是否为 `itunes_name` 子串，双向不匹配就标 ⚠️ 并人工复核。生成页面时把这个校验结果直接渲染成警示角标，别静默吞掉。

## Step 3 — 生成本地可播页面

关键点：
- `<audio controls preload="none" src="{previewUrl}">` —— `preload="none"` 必加，50 个播放器同时预加载会卡死
- 移动端窄屏布局：rank 列固定宽 + flex:1 内容列
- 每个文件约 20KB，作为 MEDIA 附件发给用户即可（Telegram 会当文件下发，用户手机打开就是可点的页面）

同时导 M3U 播放列表（VLC / AIMP 可连播）：
```
#EXTM3U
#EXTINF:-1,1. Song - Artist
<previewUrl>
```

## Step 4 — 未上架歌曲兜底
短视频爆火但没正式发行的独立音频（如 `Aarzu`、`who am i?`、`Make It Dirty`、`Aura Farming` 原版）在 iTunes/Deezer 搜不到。Deezer 的 preview 接口在本机会返回空 body，**别浪费时间**。直接挂两个链接：
- `https://www.youtube.com/results?search_query=<title+artist>`
- `https://www.instagram.com/reels/audio/<audio_id>/`（榜单原始音频页）

## Step 3.5 — 用户只要「这几首」时：直接下 mp3 发 TG

别生成页面，别打包 zip。**用户说「下载给我」「直接发 tg」= 只要 mp3 音频文件本身。**

```python
import json, subprocess
for s in picks:                       # picks = [{'title','artist','previewUrl'}, ...]
    safe = f"{s['title']}_{s['artist']}".replace('/', '_').replace(' ', '_')[:60]
    subprocess.run(['curl','-s','--noproxy','*','--max-time','60',
                    s['previewUrl'],'-o',f'/tmp/send/{safe}.m4a'])
    # Telegram 对 m4a 不保证内联播放 → 转 mp3
    subprocess.run(['ffmpeg','-y','-loglevel','error','-i',f'/tmp/send/{safe}.m4a',
                    '-codec:a','libmp3lame','-b:a','192k',f'/tmp/send/{safe}.mp3'])
```

然后回复里每行一个 `MEDIA:/tmp/send/xxx.mp3`，配一张「榜位 / 用途 / 一句话理由」的表。

### ⚠️ Drive 上传 = 死路，别再走
服务账号（SA）**没有存储配额**（`about.storageQuota.limit = 0`）。即使把用户云盘文件夹共享给 SA 也无用，上传必报：
> `Service Accounts do not have storage quota.`

这是 2021 年起的硬限制，**共享文件夹绕不过**；域级委托（impersonation）只在 Workspace 组织内可用，个人 Gmail 不行。
→ 用户要求「传到我的云盘」时，**直接说这条路不通**，改发 TG 或给他 zip 让他自己拖。不要带着用户建项目、开 Drive API、下 JSON 密钥——那一整套试过，白跑。

## 输出格式偏好
- 先给 MEDIA 附件，再给说明
- 表格列出「适合本业务调性的前 N 首」+ 每首一句理由（用户是投放投手，要的是能直接用的结论，不是曲评）
- 明确说清 45/50 可听、5 首为什么不能听

## 判断「这首是什么风格 / 还有哪几首也是这风格」

用户选中一首歌后经常追问风格归类。**光看 Spotify/Apple 的 genre 标签不够**（独立发行普遍只标个 "Electronic"），要结合实测：

1. iTunes Search API 已返回的 `primaryGenreName` + `releaseDate`（有 `- Slowed` 版本的是重要信号）
2. **无 librosa 时的轻量替代**：ffmpeg 直接算频段能量占比，比装库快得多

```bash
ffmpeg -i x.m4a -af "lowpass=f=100,volumedetect" -f null - 2>&1 | grep mean_volume   # sub-bass <100Hz
ffmpeg -i x.m4a -af "bandpass=f=200:width_type=h:w=300,volumedetect" -f null - 2>&1 | grep mean_volume  # bass
ffmpeg -i x.m4a -af "highpass=f=4000,volumedetect" -f null - 2>&1 | grep mean_volume   # 高频/踩镲
ffmpeg -i x.m4a -af "highpass=f=6000,lowpass=f=12000,silencedetect=n=-25dB:d=0.02" -f null - 2>&1 | grep -c silence_start  # 瞬态密度≈鼓点密度
```

判读：**sub 占比 >60% = 深沉暗色**（奢侈品/B格剪辑用）；**sub 低但 bass 高 = 中低频厚，听感普通 pop**；**瞬态密度高 = 踩镲密、适合快剪卡点**；**密度极低（<30）= 氛围款、鼓稀**。

3. 产出一张三列表：低频占比 / 高频密度 / 判断（✅ 接近 / 🟡 部分符合 / ❌ 不同），再给「快剪用哪首、慢镜头用哪首」的结论。用户是投手，要的是能直接上手的配对建议。

> 基准参考（2026-11，dark trap/暗色电子线）：
> Aura Farming (Mustafa Saboori) — sub 73%/密度6；Old Vibes (DROPLIKEAI) — sub 66%/密度124（快剪）;Vida Loca (Ramzuto) — sub 46%/密度75（慢镜头）。

## Pitfalls
- ❌ 往 Telegram 发 `.json` / `.crt` 会被拒：机器人白名单只有 `.docx .log .md .pdf .pptx .txt .xlsx .zip`（**必须小写**）。要用户把扩展名改成 `.txt` 再发，别让人反复试 `.crt`
- ❌ 以为「服务账号 + 共享文件夹」就能写用户 Drive → 见 Step 3.5，必失败
- ❌ 用整页 regex 抓 `"title":"..."`：Snaplytics 无 `__NEXT_DATA__`，字段是散在 HTML class 里的，必须按 anchor 切块
- ❌ 忘记 `--noproxy "*"` → curl 挂住超时
- ❌ `preload` 不设 none → 移动端打开极慢
- ❌ 静默接受 iTunes 的同名错配 → 用户听到完全不相干的歌，信任崩掉
- ⚠️ 榜单是全平台综合榜，印度/巴基斯坦曲目占比极高。用户做**英语市场（美英加澳）**时必须在推荐里手动筛掉，别照排名推荐
