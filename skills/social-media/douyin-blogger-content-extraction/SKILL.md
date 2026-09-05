---
name: douyin-blogger-content-extraction
description: 从抖音（douyin.com）提取博主视频列表、下载视频流并做中文语音转写，用于学习竞品/标杆博主的获客方法论。已实测走通全流程（含登录cookie、aweme接口、faster-whisper转写）。
tags: [douyin, chinese, transcription, content-extraction, competitor-analysis]
difficulty: intermediate
---

# 抖音博主内容提取工作流

## When to Use
- 需要从抖音某个博主的主页批量拉取视频标题/数据（点赞、评论、转发）
- 需要下载博主的视频并转写中文语音，用于学习其方法论
- 竞品/标杆博主内容分析（高客单获客、营销等方向）

## 核心约束（已在 Alibaba Cloud Linux 上实测）
- **需要用户的登录 cookie**（含 `sessionid` / `sid_tt` / `odin_tt` 等）。无登录态时作品列表接口返回空或"服务异常"。
- 默认系统 Python 是 **3.6.8**，但存在 **`/root/.local/bin/python3.11`**（uv 管理的独立解释器），可用于安装现代语音识别包。
- python3.11 是 uv 托管的 Python，`pip install` 必须加 **`--break-system-packages`**（否则报 "externally managed"）。
- 不要用 `subprocess.run(capture_output=...)`，该环境的 python3.11 会报 "unexpected keyword argument"。用 `stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60`，然后 `r.stdout.decode('utf-8', errors='ignore')`。

## Workflow Steps

### 1. 获取博主 sec_uid
博主主页 URL 形如 `https://www.douyin.com/user/<sec_uid>`，`MS4wLjABAAAA...` 那串就是 sec_uid。

### 2. 拉取视频列表（含标题+数据+视频地址）
用 `aweme/v1/web/aweme/post/` 接口（**新旧视频地址都从这个接口拿**）：

```bash
curl -s "https://www.douyin.com/aweme/v1/web/aweme/post/?device_platform=webapp&aid=6383&channel=channel_pc_web&sec_user_id=<SEC_UID>&max_cursor=<MAX_CURSOR>&count=18&publish_video_strategy_type=2" \
  -H "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36" \
  -H "Referer: https://www.douyin.com/user/<SEC_UID>" \
  -H "Cookie: <COOKIE>"
```

响应关键字段：
- `aweme_list[].aweme_id` — 视频ID，`video_url = https://www.douyin.com/video/<id>`
- `aweme_list[].desc` — 视频文案（标题）
- `aweme_list[].statistics.digg_count/comment_count/share_count` — 赞/评/转
- `aweme_list[].video.play_addr.url_list` — **带签名的视频下载地址**（直接可下）
- `has_more` / `max_cursor` — 翻页；用 max_cursor 循环直到 has_more=0，每次间隔 sleep 1.5s

### 3. 下载视频
```bash
curl -s -L -o video.mp4 -w "HTTP:%{http_code} SIZE:%{size_download}\n" "<VIDEO_URL>" \
  -H "User-Agent: Mozilla/5.0" -H "Referer: https://www.douyin.com/" -H "Cookie: <COOKIE>" --connect-timeout 20 -m 240
```
带签名地址直接返回 `video/mp4`，无需额外处理。可多条并行下载加速。

**批量下载偶发失败处理（实测）**：
- 偶发下路失败（HTTP非200或空文件），但手动/换Referer能成功 → 用**视频详情页 Referer** + **`--retry N`**：
  ```bash
  curl -s -L -o video.mp4 -w "%{http_code}" "<VIDEO_URL>" \
    -H "User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36" \
    -H "Referer: https://www.douyin.com/video/<AWEME_ID>" \
    -H "Cookie: <COOKIE>" --connect-timeout 20 -m 600 --retry 2
  # 失败用通用 Referer 再试；再失败删空文件。成功判据 HTTP==200 且 >100KB。
  ```
- **⚠️ `douyin.com/aweme/v1/play/?video_id=` 带 sign 地址会被限流截断（致命）**：
  - 表现为"partial file"：文件可能几 MB~几十 MB、HTTP 200、ffmpeg 能读到 Duration，但**实际数据流被截断**（提取音频只能得到前几秒，`[mov,mp4...] offset 0x...: partial file`）。
  - 症状：下载几十条时，部分视频（同一条遇到时多次失败）返回不完整文件，无法转写。
  - **解决方案：改用 CDN 直链 + 移动端 UA 下载**：
    ```bash
    # 从 play_addr.url_list 里取 v3-dy-o.zjcdn.com / v5-dy-ov-experiment.zjcdn.com 直链（索引0通常就是）
    curl -s -L -o video.mp4 -w "%{http_code}" "<CDN_DL_URL>" \
      -H "User-Agent: Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148" \
      -H "Referer: https://www.douyin.com/" -H "Cookie: <COOKIE>" --connect-timeout 20 -m 300 --retry 2
    ```
  - `play_addr.url_list` 一般为 3 个：`[0]`=v3-dy-o.zjcdn.com 直链、`[1]`=v5-dy-ov-experiment.zjcdn.com、`[2]`=douyin.com/aweme/v1/play？sign。**优先用直链（[0]/[1]）+ 移动端 UA**；sign 地址（[2]）作备选。
- **下载完整性强校验（不能只看 HTTP 200 + 文件大小）**：
  - 用 ffmpeg 读 Duration 确认文件真正完整，且输出中**不含 "partial file" 报错**。
  - `ffmpeg -i video.mp4` 能读到 `Duration: HH:MM:SS`（HH/MM/SS 三段都有）才算完整。
  - bitrate 过低（如 17 kb/s）且提取音频只得到几秒 = partial file，判定为失败需重下。
  - 建议下载函数尝试多个地址（直链优先），逐个校验；全失败才报错。

### 4. 提取音频
静态 ffmpeg（下载自 johnvansickle.com，免编译）：
```bash
FR=/tmp/ffmpeg-*-static/ffmpeg
$FR -y -i video.mp4 -vn -acodec pcm_s16le -ar 16000 -ac 1 audio.wav
```

### 5. 中文语音转写（faster-whisper）
用 python3.11（非系统默认3.6）：
```bash
/root/.local/bin/python3.11 -m pip install --break-system-packages faster-whisper
```
转写脚本：
```python
from faster_whisper import WhisperModel
model = WhisperModel('base', device='cpu', compute_type='int8')
segments, info = model.transcribe(wav_path, language='zh', beam_size=5)
for seg in segments:
    print(f"[{seg.start:.0f}-{seg.end:.0f}] {seg.text}")
```
- `base` 模型 CPU 可跑，但中文同音字错误较多（"王老吉"→"王老级"、"种草"→"重草"、"红牛"→"红油"）。框架和逻辑可读，适合提炼方法论。
- **⚠️ 长视频转写期间输出文件会长时间保持 0 字节**：faster-whisper 是**整个音频处理完成后才一次性写入全部文本**（不是流式分段写）。看到 0 字节/py 进程高 CPU 是**正常的**，别误判为卡死，耐心等完成（422 秒视频约 5-8 分钟）。

## 批量处理 30+ 条视频（断点续传）
- **断点续传判据**：`transcripts/<id>.txt` 存在且 **>50 字节** 才视为完成就跳过；0 字节文件视为未完成，重启后重新转写。
- 后台跑用 `nohup` 或 `background=true`，加 `python3.11 -u`（无缓冲）+ `tee -a batch_log.txt` 实时落盘日志，方便轮询进度。
- 日志轮询：`tail -n batch_log.txt` + `ps aux | grep tr_`（看是否有转写进程在跑、CPU 是否活跃）。
- 转写每一条间 `time.sleep(2)` 缓和，避免被限流。
- 每处理完一条校验产物再进下一条；下载校验 >100KB，音频 >500KB，transcript >50 字节，任一不达标重试。

## ⚠️ 转写不完整检测（重要）
- 即使视频完整下载+转写成功，**部分视频的转写内容可能异常短**（如 68 字节、只有开头几行就结束）。
- 原因：视频本身可能是直播/采访片段、开口被截断，或转写时模型只处理了开头。
- **处理**：识别"内容超短"的转写（相对视频时长/字节数明显偏短，或最后一行停在句子中间），在整理的笔记里**明确标注"此条转写不完整，细节待补"**，不要强行从残缺内容编造完整方法论。
- 可对照 `desc`（标题）判断视频主题，基于已知框架给方向性启发，但明确声明具体细节缺失。

## 批量整理方法论笔记
- 下载+转写只是前半程；真正的**产出是逐条整理成结构化方法论笔记**（对标用户项目落地）。
- 整理要点：每条笔记含【核心洞察/分步骤方法/金句/对标用户项目落地的具体建议】，用表格/分点呈现。
- 转写有同音字错误（王老吉/王老级、红牛/红油、种草/重草、爆款/包款、沉没成本/沉默成本），整理时**需按语义修正**，并结合业务背景翻译成可落地动作。

## 常见坑（实测）
1. **旧接口失效**：`https://www.iesdouyin.com/web/api/v2/aweme/iteminfo/?item_ids=...` 返回 `{"status_code":11110,"status_msg":"encrypt_data_miss"}`。**不要再用了**。视频地址从 `aweme/post` 的 `play_addr.url_list` 拿。
2. **execute_code 沙箱 JSON 解析问题**：terminal 输出有 50KB 上限，大的 JSON 会被截断导致 json.loads 报 "Invalid control character" / "unexpected end of data"。**改用写脚本文件 + subprocess + 从 stdout 直接读**，不要经 terminal 返回字符串中转。
3. **不安全场景**：下载/转写可能触发安全扫描，需要用户审批 curl 命令。
4. **cookie 安全**：用户提供的 cookie 含登录态敏感信息，提醒用户用完后退出重登。只用它做学习/分析，不碰用户自己的产品号。

## 安全/伦理提醒
- 博主内容学习涉及版权，只用于个人方法论提炼，不转发、不商用。
- 用户如提供了自己的抖音号 cookie，注意"产品号不要访问竞品页面"的账号关联风险原则（同 IG）。

## Related Skills
- `instagram-reel-transcription-workflow` — 同思路但是 IG 的；抖音 API 路径完全不同
- `douyin` 暂无其他技能
