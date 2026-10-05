---
name: Instagram Reel Transcription Workflow
description: Complete workflow for downloading Instagram Reels, transcribing speech to text, and translating for content repurposing
tags: [instagram, transcription, translation, content-creation]
difficulty: intermediate
---

# Instagram Reel Transcription Workflow

## When to Use
- User provides an Instagram Reel link and wants the spoken content transcribed
- Need to extract English speech from Instagram videos for translation or repurposing
- Creating scripts based on existing Instagram content
- User specifically wants "原文" (original text) and Chinese translation for direct filming

## Prerequisites
- Instagram Reel link (public or accessible)
- Basic understanding of command-line tools

## Known Environment Constraints (Alibaba Cloud Linux 3)
This workflow was tested on Alibaba Cloud Linux 3 with:
- **Python 3.6.8** (many modern Whisper packages require Python 3.8+)
- **gcc 10.2.1** but **NO g++/c++ compiler** (cannot compile whisper.cpp)
- **dnf/yum mirror timeouts** on Alibaba Cloud (cannot install gcc-c++, cmake, ffmpeg via package manager)
- **Node.js v22.22.2** available as fallback
- **No OpenAI API key** configured (cannot use Whisper API directly)

## Fallback Strategy When Tools Are Missing

### If ffmpeg is missing:
```bash
# Download static ffmpeg binary (no compilation needed)
curl -sL "https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-amd64-static.tar.xz" -o /tmp/ffmpeg.tar.xz
tar xf /tmp/ffmpeg.tar.xz -C /tmp
FFMPEG=/tmp/ffmpeg-*-static/ffmpeg
```

### If no speech-to-text library is available (Python 3.6):
Use Python's `speech_recognition` library with Google's free speech-to-text API:
```bash
pip3 install SpeechRecognition
```
This works with Python 3.6 and requires no API key. However:
- Rate-limited to ~3-4 requests per minute per IP
- Each request limited to ~15-20 seconds of audio
- Returns empty/unknown value when rate-limited or for heavily accented speech

### If rate-limited, increase audio volume and retry:
```bash
$FFMPEG -y -i chunk.wav -filter:a "volume=3.0" -ar 16000 -ac 1 chunk_loud.wav
```

### Audio slicing strategy:
```bash
# Slice into 15-second WAV segments (Google API limit ~15-20s)
$FFMPEG -i audio.mp3 -f segment -segment_time 15 -acodec pcm_s16le -ar 16000 -ac 1 chunks/chunk_%03d.wav
```

## Workflow Steps

### 1. Video Download Methods

#### Method A: Online Tools (Easiest)
```bash
# Use online Instagram downloaders:
# 1. https://snapinsta.app/
# 2. https://instasave.xyz/
# 3. https://igram.io/
```
Steps:
1. Visit any of the above websites
2. Paste Instagram Reel URL
3. Download video file (usually MP4 format)

#### Method B: Browser Extensions
1. Install "Video DownloadHelper" or "Instagram Video Downloader" browser extension
2. Navigate to Instagram Reel
3. Use extension to download video

#### Method C: Command Line (if available)
```bash
# Install yt-dlp first
pip install yt-dlp

# Download Instagram video
yt-dlp "https://www.instagram.com/reel/VIDEO_ID/"
```

#### Method D: instaloader ⭐ (MOST RELIABLE on this server — 2026-08 verified)
Manual HTML scraping (`/api/v1/media/{shortcode}/info/`, web page `og:video`/`video_url`/`contentUrl`) **fails**: Instagram returns empty shells (no video data in HTML). `instaloader` works through the Xray proxy and downloads the full mp4 (with audio track).

```bash
# Install (works with python3.11 venv)
/root/.local/bin/python3.11 -m pip install instaloader --break-system-packages

# Proxy + script (proxy is REQUIRED on Alibaba Cloud)
cd <workdir>
cat > dl.py << 'EOF'
import instaloader, os, time
os.environ['http_proxy'] = 'http://127.0.0.1:10809'
os.environ['https_proxy'] = 'http://127.0.0.1:10809'
L = instaloader.Instaloader(
    dirname_pattern='./', filename_pattern='{shortcode}',
    download_videos=True, download_video_thumbnails=False,
    download_geotags=False, download_comments=False,
    save_metadata=False, post_metadata_txt_pattern='',
    max_connection_attempts=3, request_timeout=60,
)
for sc in ["SHORTCODE1", "SHORTCODE2"]:
    post = instaloader.Post.from_shortcode(L.context, sc)
    print(post.owner_username, (post.caption or '')[:80], flush=True)  # caption has title
    L.download_post(post, target='.')
    time.sleep(2)
EOF
/root/.local/bin/python3.11 -u dl.py
```

Key facts (verified 2026-08):
- **Do NOT use `requests` to scrape reel pages** for video URLs — returns HTML shell with zero video data. instaloader handles auth/render internally.
- Cookie login not even required for public reels — instaloader downloaded public reels without loading a session.
- Output mp4 is ~11-20MB for 70-100s reels, includes audio track.
- `post.owner_username` + `post.caption` = owner + title, useful for quick triage before full transcribe.
- Then extract audio + transcribe (see next sections).

#### ⚠️ 429 陷阱：取 owner_profile 会把 mp4 下载一起卡死（2026-09 实测，必读）

**症状**：脚本里 `Post.from_shortcode()` 拿到 metadata（`video_play_count`/`likes`/`caption` 全部正常打印）后，紧接着访问 `p.owner_profile`（想拿 followers）→ 触发
```
JSON Query to api/v1/users/web_profile_info/  →  HTTP 429 Too Many Requests
The request will be retried in 666 seconds, at 06:25.
```
instaloader 进入 **自动重试循环**（内含 `time.sleep(666)`）。因为它排在 `L.download_post()` **之前**，**视频永远不会被下载**，而且外层 `timeout` 也没用——进程只是安静地睡着。实测第一次跑 60s 超时、第二次跑到 ~5min 才 man 看出是"在等待重试"。

**根因**：`owner_profile` 打的是 `api/v1/users/web_profile_info/`，这正是本 skill 已知的 **最易 429 的端点**（见 `instagram-reel-monitoring-2026` 的端点对比表：❌ 429）。而 `Post.from_shortcode()` 和 `download_post()` 走的是另一条路径，本身没问题。

**修复（两条同时做）**：
1. **拆成两个脚本**：`meta.py`（只取 post 字段，不碰 owner_profile）+ `dl_only.py`（只下载）。任何一个被限流，另一个照样出活。
2. **下载脚本里彻底不出现 `owner_profile`**：
```python
p = instaloader.Post.from_shortcode(L.context, "SHORTCODE")
print("owner:", p.owner_username, "plays:", p.video_play_count)   # 这些字段 Post 自带，无需 owner_profile
L.download_post(p, target='.')
```
   `owner_username` 在 `Post` 对象上直接有，**拿 followers 才需要 owner_profile**——而粉丝数对单条视频的爆点分析并非必需，直接放弃它。

**判断技巧**：instaloader 卡住不动、日志停在 "The request will be retried in NNN seconds" 时，**别加大 timeout，那是白等**（默认 666s）。直接 kill 掉重写脚本，绕开触发限流的那个调用。

**如果确实需要粉丝数/同账号其他帖子基线**：等 429 冷却（日志会给出具体时刻）再单独跑一个 profile 脚本，**且与视频下载分开**。或者用 `instagram-reel-monitoring-2026` 里的 `feed/user/{username}/username/` 端点（移动UA+cookie），那条路不触发 web_profile_info 限流。

### 2. Audio Extraction

#### ⚠️ 账号级数据（粉丝数/历史视频播放量）拿不到 —— 2026-09 实测
只要涉及 **Profile 对象**（粉丝数、历史帖子列表），instaloader 全线受阻：
- `Profile.from_username()` → 走 `api/v1/users/web_profile_info/` → **429 Too Many Requests**，冷却窗口 **≥10 分钟**（报错里会写 "will be retried in 666 seconds, at HH:MM"，按给的时间重试才有效，中途重试仍 429）。**绝不要并行跑多个 instaloader 实例**，会加重限流。
- `Profile.from_id(context, user_id)` → `LoginRequiredException`（无 cookie 时直接跳到登录页）
- **换出口 IP 也无效 —— 这不是 IP 限流，是端点被关**（2026-09 逐一实测）：换 st1 直连 → **401**；换用户自有节点的 SOCKS5 出口（st3 `socks5h://user:pass@142.111.135.20:19080`）→ 仍 **429**。等 10 分钟冷却后重试 → 仍 **429**。结论：`web_profile_info` 对未登录请求一律 429，**等多久都没用**。
- `i.instagram.com/api/v1/feed/user/{id}/` → 401 `{"require_login":true}`
- 镜像站 `imginn.com` → 403；`picuki.com` → 连不上
- 抓 `https://www.instagram.com/reel/{sc}/` HTML（走代理，HTTP 200 / 637KB）→ **纯 JS 空壳**，grep 不到 `shortcode`/`username`/`play_count` 任何字段
- 直连（不挂代理）→ `HTTP=000`，连接被墙

**别在这些死路上反复试**。需要账号基线（粉丝数/历史播放量）只有两条路：① 让用户自己看 App 报数（最快，0 成本）；② 用已登录 cookie（有账号关联风险）。

**结论：单条 Reel 的数据（`Post.from_shortcode`：播放量/赞/评论/caption/作者）无 cookie 可拿，但"这个号其他视频多少播放量"这种基线数据，未登录拿不到。**
需要基线时，要么让用户自己看 App 报数（最快），要么用已登录 cookie（有账号关联风险，见 `instagram-cookie-injection-workflow`）。

**`video_play_count` 拿到的是播放量**，配合 `likes`/`comments` 可算互动率 —— 拆解"是否真爆"时必须先有基线，别单看绝对值下结论。

### 2b. Audio Extraction

```bash
# Extract audio from video using ffmpeg
ffmpeg -i downloaded_video.mp4 -q:a 0 -map a audio.wav

# If ffmpeg not available, use alternative:
ffmpeg -i downloaded_video.mp4 -vn -acodec pcm_s16le -ar 44100 -ac 2 audio.wav
```

### 3. Speech-to-Text Transcription

#### Option 1a: Using faster-whisper (PREFERRED on this server, 2026-08 verified)
The `base` model (int8) gives accurate Chinese/English output on CPU. Requires python3.11 (delivered via `/root/.local/bin/python3.11`).

```bash
# Install once
/root/.local/bin/python3.11 -m pip install faster-whisper --break-system-packages

# Download static ffmpeg (system has none) if needed
# /tmp/ffmpeg-7.0.2-amd64-static/ffmpeg available on this server

# Extract 16kHz mono wav (required for whisper)
FF=/tmp/ffmpeg-7.0.2-amd64-static/ffmpeg
$FF -y -v error -i SHORTCODE.mp4 -ar 16000 -ac 1 -c:a pcm_s16le audio_SHORTCODE.wav

# Transcribe one at a time (server RAM ~664MB → cannot parallelize; base=int8 ~560MB/instance)
cat > transcribe.py << 'EOF'
import sys
from faster_whisper import WhisperModel
model = WhisperModel("base", device="cpu", compute_type="int8", cpu_threads=4)
sc = sys.argv[1]
segments, info = model.transcribe(f"audio_{sc}.wav", language="en", beam_size=5)
text = " ".join(s.text.strip() for s in segments)
print(f"[{sc}]\n{text}")
open(f"transcript_{sc}.txt", "w").write(text)
EOF
# ⚠️ Run EACH video with a 280s timeout in its own terminal call — loop over multiple videos
# in one shell command can hit the 60s default timeout mid-way.
/root/.local/bin/python3.11 transcribe.py SHORTCODE
```

Key facts:
- **Sequential only** (RAM constraint) — one video per terminal call, `timeout 280`.
- `language="en"` for English reels; use `"zh"` for Chinese. Beam_size=5 improves accuracy.
- Homophone/ASR errors happen (esp. Chinese/English mixed) — correct using context when writing notes.
- The same whisper base model was used to transcribe 33 Douyin videos (see `high-ticket-ip-lead-gen-douyin` skill).

#### Option 1: Using Whisper (OpenAI)
```bash
# Install whisper
pip install openai-whisper

# Transcribe audio
whisper audio.wav --language en --output_format txt --model base
```

#### Option 2: Using Online Services
- https://speech-to-text-demo.ng.bluemix.net/
- https://otter.ai/
- https://sonix.ai/

#### Option 3: Manual Transcription
1. Use phone screen recording to capture audio
2. Use phone's built-in live caption feature
3. Manual typing while listening

### 4. Translation to Chinese

#### Recommended Tools:
1. **DeepL**: https://www.deepl.com/translator (highest quality)
2. **Google Translate**: https://translate.google.com/
3. **Youdao**: https://fanyi.youdao.com/

### 5. Script Generation for Filming

Based on transcribed content, create a filming script with:
1. **Opening**: Hook and introduction
2. **Main Content**: Key points from original video
3. **Visual Elements**: Shot suggestions and visual aids
4. **Closing**: Call-to-action and summary

## Technical Limitations Note
Important: In Hermes Agent environment, direct Instagram video downloading is often blocked due to:
1. Instagram's anti-scraping measures requiring login
2. Network restrictions in sandboxed environments
3. Lack of browser automation capabilities

When these limitations are encountered, provide the user with:
1. Clear explanation of technical constraints
2. Step-by-step instructions for manual execution
3. Alternative approaches (screen recording, manual transcription)
4. Based on available metadata, create best-effort script

### Issue 2: Video Not Downloadable
- Instagram may block downloads
- Solution: Use screen recording as fallback

### Issue 5: Instagram Cookie Expiration
- Browser session cookies expire after **~30-60 minutes** of inactivity (2025+ tightening shortened from 1-2h)
- Meta's multi-modal AI detection (2025+) flags rapid re-injection of stale cookies
- Solution: Re-inject fresh cookies from user's browser DevTools (Application > Cookies > instagram.com)
- Required cookies: `sessionid`, `ds_user_id`, `csrftoken`, `ig_did`

### Issue 6: Python 3.6 Incompatibility with Speech Libraries
- `openai-whisper`, `faster-whisper`, `vosk`, `pocketsphinx` all require Python 3.8+
- Solution: Use `SpeechRecognition` (supports Python 3.6) with Google free API
- For Node.js alternative: `whisper-node` requires whisper.cpp compilation (needs g++)
- If all local options fail: use HuggingFace inference API or upload to online transcription service

### Issue 3: Poor Audio Quality
- Background noise affects transcription
- Solution: Use noise reduction tools or manual correction

### Issue 4: Technical Limitations in Agent Environment
- Agent may not have network access or required tools
- Solution: Provide step-by-step instructions for user to execute locally

## Quality Checklist
- [ ] Verify transcription accuracy against original audio
- [ ] Check translation for cultural appropriateness
- [ ] Ensure script maintains original video's intent
- [ ] Add value through adaptation, not just translation
- [ ] Include visual/shot suggestions for filming

## Environment-Specific Pitfalls (Alibaba Cloud Linux 3)
1. **dnf/yum mirrors timeout frequently** — Use static binaries (curl prebuilt ffmpeg, cmake from GitHub releases)
2. **No g++ compiler** — Cannot compile C++ projects. Avoid tools that need compilation (whisper.cpp, whisper-node)
3. **Python 3.6** — Cannot install packages that dropped 3.6 support. Check package requirements before attempting
4. **Google Speech API rate limits** — ~3 requests/minute. Add `time.sleep(5-8)` between calls. If rate-limited, wait 30-60s. Volume boosting (`volume=3.0`) helps with some failed segments
5. **Longer audio chunks fail** — Google API works best with 10-20 second audio. Split longer audio before sending
6. **HuggingFace free inference API changed endpoints** — Use `api-inference.huggingface.co/models/<model-id>` format, requires API token for larger models

## Output Format
Provide user with:
1. **Original English Transcription** (verbatim)
2. **Chinese Translation** (accurate and natural)
3. **Filming Script** (structured for direct use)
4. **Production Notes** (shooting tips and adaptations)

## Related Skills
- `instagram-reel-extraction` (metadata only)
- `youtube-content` (similar workflow for YouTube)
- `songwriting-and-ai-music` (audio content creation)