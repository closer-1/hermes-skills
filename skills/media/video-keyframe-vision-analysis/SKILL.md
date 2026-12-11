---
name: video-keyframe-vision-analysis
description: 用「抽帧 + 视觉识别」的方式间接"看"视频 —— 当用户发来或指向一段视频（短视频/广告素材/手机录屏/竞品视频）要你做解读、写文案、拆结构时用。覆盖 ffmpeg 缺失时的静态安装、关键帧抽取脚本、逐帧读图与 OCR 校准、音轨导出，以及「Telegram 传来的视频根本到不了 agent」这个硬约束的绕行方案。
tags: [video, ffmpeg, keyframes, vision, ocr, copywriting, ad-creative, short-video, telegram]
difficulty: beginner
---

# 视频抽帧视觉分析

## 何时用

- 用户发来/指向一段视频，问「这段讲什么」「帮我配文案」「这段和前两段定位一样吗」
- 要拆解竞品短视频、广告素材、手机录屏（面板操作演示等）
- 用户说「XX AI 能看我的视频，你能吗」→ 直接照本文做，能力等价甚至更细

### 🔴 铁律：上传落盘通知 + 「分析 / 出文案」= 就是在说这个文件

收到过上传入口的落盘通知（`落盘: /root/.hermes/uploads/xxx.mp4`，通知里带「回一句『分析』我立刻开始」）之后，
用户再发极短的一句「分析」「只用出文案就好」——**几乎一定是指这个视频**，不要拿去分析聊天里别的上下文。

**2026-09-30 真实翻车**：用户上传 5 支 mp4 后回「分析」，agent 跑去分析前面聊的人群调研数据，
用户直接质问「我不是上传了文件到网站上面吗 你失忆了？」

**判定动作（照做，别猜）**：
```bash
ls -la /root/.hermes/uploads/          # 先看有没有新文件
for f in /root/.hermes/uploads/*.mp4; do printf "%s : " "$f"; ffprobe -v error -show_entries format=duration -of csv=p=0 "$f"; done
```
⚠️ 上传常是**一批**而不是一支（本次一次 5 支）→ 先列全、逐个探时长，再开工。
用户说「只用出文案就好」= **跳过分析报告，直接给配文**，不是「别做抽帧/转写」。

## ⚠️ 两个硬约束，先讲清楚再动手

**1. 模型不吃视频流，只能「抽帧当图片看」**

输入只支持文字 + 图片。看视频的唯一办法：
`ffmpeg 抽帧 → 一堆 jpg → 用 vision 工具逐帧分析`（音轨另导出去转写）。

**2. Telegram 发来的视频/音频不会落到本机磁盘（实测 2026-09-27）**

用户发的**图片**能到（`~/.hermes/image_cache/img_*.jpg`），
但发来的 **mp4 一个都没到过** —— 缓存目录里只有 jpg，全盘 `find` 也找不到视频文件。

**先确认再承诺，别让用户白等**：

```bash
find ~/.hermes /tmp -maxdepth 4 \( -iname "*.mp4" -o -iname "*.mov" -o -iname "*.m4a" \) -mtime -1
ls -lat ~/.hermes/image_cache/ | head -5     # 只会有 .jpg
```

拿不到文件时，按优先级给用户方案（**① 是 2026-09-28 起的最优解，已实测跑通**）：

| 方案 | 说明 | 靠谱度 |
|:---|:---|:---|
| **① 让用户走自建上传入口** | 本机已部署带登录的公网上传页（拖拽+多选+进度条，手机可用），文件**直接落到 `/root/.hermes/uploads/`**，落盘还会自动推 TG 通知。链接+账号密码见 skill `file-upload-endpoint-via-reverse-tunnel` | ⭐⭐⭐⭐⭐ **首选**，一次传多个大文件没问题（实测 4 个 mp4 共 221MB 拖拽一次上传成功） |
| **② 给链接** | 传 Google Drive / 任何直链，我 `curl` 下来 | ⭐⭐⭐⭐ 没配上传入口时的兜底 |
| **③ 发截图** | 只要看画面/文字，发几张图我一样能读 | ⭐⭐⭐⭐ |
| **④ 试 Telegram「文件」方式** | 用附件（非视频播放器）发，发完我立刻查磁盘 | ⭐⭐ 实测没成功过 |

⚠️ 交付上传链接时**必须同时给账号密码**（2026-09-28 起该入口加了登录鉴权），并提醒用户：
传完不用再专门说一声，落盘通知会自动到。

⚠️ **收回文件后别用通配符清理上传目录** —— `rm -f uploads/*` 会把用户传的东西一起删掉（真实事故，见 upload skill 的坑表）。

## 🔴 第一动作：用户说「分析」时，先查 `~/.hermes/uploads/`（2026-09-30 真实事故）

上传入口落盘会自动推一条 TG 通知。用户随后那句极简指令（「分析」「出文案」「只用出文案就好」）
**往往指的就是那个文件**，而不是你正在聊的话题。实测踩坑：用户传了 5 支视频并回「分析」，
我理解成"分析刚做完的市场调研"，对着无关话题输出了一大篇，被反问
「我不是上传了文件到网站上面吗 你失忆了？」。

**规则：只要回复里引用了上传通知，或你印象中最近有落盘，先做这一步再开口：**

```bash
ls -lat ~/.hermes/uploads/*.mp4 | head -20      # 按时间取最新一批
cat ~/.hermes/uploads/<文件>.mp4.meta.json      # orig 字段 = 用户原始文件名（1.mp4/2.mp4…）
```

- **按 mtime 分批**：同一天里 22:02–22:06 连续落盘的 = 用户一次拖进来的一组；
  `orig` 里的 `1.mp4…N.mp4` 就是系列顺序，**别用随机后缀名猜顺序**。
- 目录里会积累几周的历史上传，**别把旧文件当本批** —— 先 `ls -lat` 再动手。

## 批量多支视频（系列素材）——一次跑完，别一支一支来

用户给的是系列时按 skill 规矩要**一起做、出统一框架**。用一条后台脚本一次抽完所有音轨+帧：

```bash
V=/root/.hermes/uploads; D=/tmp/vkf; rm -rf $D; mkdir -p $D
for n in 1 2 3 4 5; do
  f=$(ls $V/<批次前缀>*__${n}.mp4 | head -1)      # 用 __N.mp4 后缀定顺序
  mkdir -p $D/$n
  ffmpeg -y -v error -i "$f" -vn -ac 1 -ar 16000 -c:a pcm_s16le $D/$n/audio.wav
  ffmpeg -y -v error -i "$f" -vf "fps=1/8,scale=480:-1" $D/$n/t_%03d.jpg
  ffmpeg -y -v error -i "$f" -vf "select='gt(scene,0.35)',scale=480:-1" -vsync 0 $D/$n/s_%03d.jpg
done
# 再 for n … 逐支调 faster-whisper，打 "=== TRANSCRIPT CLIP n ===" 分隔
```

### ⚡ 单趟解码优化（2026-10-11 实测：8 支共 758s 只花 ~5 分钟，别再跑两趟）

「定时帧」和「场景帧」如果各起一次 ffmpeg，**每趟都要完整解码一遍**，成本翻倍。
用 `filter_complex split=2` 一趟出**定时帧 + 场景帧 + 16k 单声道 wav**：

```bash
ffmpeg -y -v error -i "$f" \
  -filter_complex "[0:v]split=2[a][b];[a]fps=1/8,scale=480:-1[t];[b]select='gt(scene,0.35)',scale=480:-1[s]" \
  -map "[t]" $D/$n/t_%03d.jpg \
  -map "[s]" -vsync 0 $D/$n/s_%03d.jpg \
  -map 0:a -vn -ac 1 -ar 16000 -c:a pcm_s16le $D/$n/audio.wav
```

⚠️ **HEVC 源上这条会翻车**：实测 8 支里 **2 支 HEVC 全部报
`[vost#1:0/mjpeg] Could not open encoder before EOF / error code: -22` 且 `s_*.jpg` 为 0**，
6 支 h264 全部正常。判据 —— 拿到 `s=0` 时先 `ffprobe` 看 codec：

| 源编码 | 单趟 split | 处理 |
|:---|:---|:---|
| h264 | ✅ 正常出定时帧+场景帧 | 直接用这条，快一倍 |
| hevc | ❌ 场景帧 mjpeg encoder -22，输出 0 张 | **定时帧照常有**；场景帧要么单独再跑一趟，要么直接放弃（固定机位口播片场景帧本来就没用，见坑表） |

**2 核机器上的实测耗时与坑（5 支 × 96s 1080p HEVC 10bit）：**

| 现象 | 原因 | 做法 |
|:---|:---|:---|
| 抽帧阶段约 **15 分钟** | HEVC 10bit 解码极慢，2 核吃满 | 挂 `background=true` + `notify_on_complete`；别前台死等 |
| 后台脚本 `process log` **一直 0 行**，直到进程结束才吐全部 | 后台 stdout 被缓冲 | 进度改用**数文件**：`for n in …; do ls /tmp/vkf/$n/*.jpg \| wc -l; done` |
| 某支只有 `t_*.jpg`、没有 `s_*.jpg` | 场景帧排在定时帧之后 | 两类都在才算这支抽完 |
| 🔴 转写跑的同时并发跑 OCR，**OCR 输出全空** | 2 核被 whisper 占满，rapidocr 抢不到 CPU | **OCR 与 whisper 串行**，等转写完再 OCR；别并发 |
| OCR 出的全是字幕碎片（`TWO CALI A5`、`MOVEITBACK`） | 这些是自动字幕条，不是文案本体 | 内容以 **ASR 转写**为准，OCR 只做关键词交叉校准 |
| 一批 4 支连续口播（60+61+68+96=285s，1080p HEVC） | 抽帧约 **6 分钟**、whisper base 转写约 **2 分钟**、OCR 37 帧约 **1.5 分钟**（2 核串行） | 全程约 10 分钟；先给用户预期再开工 |

> 事后诊断 OCR 空输出时，单独对 1 帧跑一次就能确认链路正常（是 CPU 争用、不是模型坏了）。


## 环境准备：装 ffmpeg（Alibaba Cloud Linux 3 实测）

**仓库里没有 ffmpeg**（`dnf info ffmpeg` 查不到），Python 侧 `cv2` / `imageio-ffmpeg` / `pyav` 也**全都没有**。
别绕，直接上静态版（无依赖，解压即用，约 30MB）：

```bash
cd /tmp
curl -sL --max-time 300 -o ffmpeg.tar.xz \
  https://johnvansickle.com/ffmpeg/releases/ffmpeg-release-amd64-static.tar.xz
tar -xf ffmpeg.tar.xz
cp ffmpeg-*-static/{ffmpeg,ffprobe} /usr/local/bin/ && chmod +x /usr/local/bin/ffmpeg /usr/local/bin/ffprobe
ffmpeg -version | head -1     # ffmpeg version 7.0.2-static
```

（该直链**直连和走代理都 200**；装完 ~35MB，磁盘占用可忽略。）

## 抽帧：用现成脚本

```bash
~/.hermes/scripts/video_keyframes.sh <视频文件|直链URL> [间隔秒数=20]
```

> 脚本随本 skill 附带一份副本：`scripts/video_keyframes.sh`（换机器时直接取用）。

### 多支视频批处理（系列素材，2026-09-30 实测）

用户一次传 4~5 支同系列时，**别一支一支来** —— 写一个脚本把「抽音轨 → 抽帧 → whisper 转写」串成**一条链**，
`background=true + notify_on_complete` 挂后台一次跑完，期间去做别的。骨架：

```bash
PY=/root/.hermes/hermes-agent/venv/bin/python
V=/root/.hermes/uploads; D=/tmp/vkf; rm -rf $D; mkdir -p $D
for n in 1 2 3 4 5; do
  f=$(ls $V/*__${n}.mp4 2>/dev/null | head -1)          # ⚠️ 文件名带上传时间戳前缀，别硬编码全名
  mkdir -p $D/$n
  ffmpeg -y -v error -i "$f" -vn -ac 1 -ar 16000 -c:a pcm_s16le $D/$n/audio.wav
  ffmpeg -y -v error -i "$f" -vf "fps=1/8,scale=480:-1" $D/$n/t_%03d.jpg
  ffmpeg -y -v error -i "$f" -vf "select='gt(scene,0.35)',scale=480:-1" -vsync 0 $D/$n/s_%03d.jpg
done
for n in 1 2 3 4 5; do   # 转写必须放在抽帧全部结束后 —— 否则和 ffmpeg 抢 CPU（见坑表）
  $PY -c "from faster_whisper import WhisperModel
m=WhisperModel('base',device='cpu',compute_type='int8',cpu_threads=2)
segs,_=m.transcribe('$D/$n/audio.wav',vad_filter=True,beam_size=5,language='en',condition_on_previous_text=False)
[print('[%5.1f-%5.1f] %s'%(s.start,s.end,s.text.strip())) for s in segs]"
done
echo ALLDONE
```

- **后台跑 + 盯进度用文件数**，别依赖日志：后台脚本的 stdout 会被缓冲，`process log` 长时间是 0 行；
  `ls /tmp/vkf/*/ | wc -l` 看帧文件数才准。
- 抽完再 OCR（`rapidocr`），**不要**抽帧期间穿插跑 OCR。

产出在 `/tmp/vkf_<名字>/`：

| 产出 | 用途 |
|:---|:---|
| `t_001.jpg...`（定时帧，每 N 秒） | 覆盖整条时间轴，不漏段落 |
| `s_001.jpg...`（**场景切换帧**，`select='gt(scene,0.35)'`） | 抓真实画面变化点，**关键动作/切换镜头不会漏**（只抽定时帧一定会漏） |
| `audio.m4a` | 需要语音转写时用（转写能力要另配） |
| 打印的时间轴清单 | 每帧对应的秒数，直接进报告 |

## ⭐ 方法优先级（2026-09-28 实测大改，别按直觉走）

**核心原则：文字归 OCR，语音归 ASR，视觉只负责"画面结构"。**
让大模型"看图读字"是这条链路上最不靠谱的一环 —— 它会把叠字读错、还会瞎编画面布局。

| 顺序 | 干什么 | 工具 | 为什么 |
|:--|:--|:--|:--|
| 1️⃣ | **音轨转写**（最高价值） | faster-whisper **base** | 口播/旁白就是**文案本体**。广告片叠字通常只是旁白的关键词版，先把旁白拿到手，整条片子的结构就清楚了 |
| 2️⃣ | **抽帧 + OCR** | rapidocr（pip） | 逐字提叠加文字，带时间点；**比让大模型读字准得多** |
| 3️⃣ | **关键帧视觉确认** | vision 工具，**单帧** | 只问"画面里有什么/构图/手在做什么"，**每片 1~2 帧就够** |
| 4️⃣ | ❌ **不要做拼图/contact sheet 让大模型读** | — | 实测失败：模型会把整张 4×4 拼图误读成"只有一格有内容、其余全白"，然后开始长篇自我怀疑（见坑表） |

### 工具安装（Alibaba Cloud Linux 3 / 2 核 1G 实测）

```bash
# ① OCR —— tesseract 装不上（EPEL 源 repomd 拉不下来），改用纯 pip 方案
~/.hermes/hermes-agent/venv/bin/pip install rapidocr-onnxruntime
# 用法: from rapidocr_onnxruntime import RapidOCR; eng=RapidOCR(); res,_=eng(path)
#       res = [[box, text, score], ...]   取 score>0.5

# ② 语音转写
~/.hermes/hermes-agent/venv/bin/pip install faster-whisper
# 模型选 base（tiny 错听严重，见坑表）；CPU int8 2 线程，4 支视频约几分钟
```

抽音轨（whisper 要 16k 单声道 wav）：

```bash
ffmpeg -v error -i "$f" -vn -ac 1 -ar 16000 -c:a pcm_s16le /path/out.wav -y
```

转写脚本（**base + vad + 指定语言**，输出带时间点）：

```python
from faster_whisper import WhisperModel
m = WhisperModel("base", device="cpu", compute_type="int8", cpu_threads=2)
segs, info = m.transcribe(wav, vad_filter=True, beam_size=5, language="en",
                          condition_on_previous_text=False)
for s in segs: print("[%5.1fs] %s" % (s.start, s.text.strip()))
```

## 逐帧分析（按上面的优先级做）

**视觉环节只对少量帧做，且提示词必须"封顶输出"** —— 否则弱视觉模型会输出大段自言自语。
实测有效问法（单帧、3 条以内）：

> Answer in at most 3 short bullets, no preamble: (1) What is literally on screen (person / hands / bag / extreme close-up of material)? (2) Framing? (3) What are the hands doing/showing?

实测有效回答长这样（干净、可用）：*"extreme close-up, two hands, teal pebbled leather flap with white stitching, overlay 文本；right hand pulls back the suede side to reveal the skived edge"*。

而问"完整描述这张图 + 读所有文字"= **必翻车**（拿到的是模型的内心独白）。

**OCR 逐帧交叉校准仍然有效**：同一句叠字不同帧清晰度不同。
实测某 AI 在低清帧把 `1. ABOUT YOU BRAND` 读成 `ABOUT THE PROCESS AGAIN`。
**叠字以最清晰帧为准，并在报告里注明。**

## 输出模板（用户要「能直接用的文案」时）

```markdown
## 素材概览
| 文件 | 时长 | 规格 | 系列中的位置 |
（多支一起给总时长；标清哪支是第几段）

## 逐段时间轴（每段一张表，四列缺一不可）
| 时间 | 旁白（ASR 原文） | 屏幕叠字（OCR） | 画面（视觉确认过才写） |
|---|---|---|---|
| 18.6s | See, it bounces back immediately. | — | 中景+手势：右手张开指向浅蓝包 |

## 系列结构
各段主题 + **收尾如何预告下一段**（这条最能看出是不是一条线）

> **判定「整条切成 N 段」vs「N 支独立片」**：看 A 段**尾句**与 B 段**首句**是不是**原句逐字接续**
> （如 ①尾 "…the thickness that is skived leather" = ②首同句）。是 → 一整条长片切段，**系列结构按一条线写**，
> 别当成独立选题。实测 2026-10-02 的 4 支（1002 系列）就是这种：三段接缝全部逐字咬合。

## ⚠️ 待你确认的转写疑点（必须有！）
| 转写出来是 | 我判断 | 请你确认 |
| "TC leather from the AC factory in France" | 厂名没听准 | TC 皮指什么？哪家厂？ |
（品牌名/厂名/价格数字错一个，广告发出去就是事故）

## 建议文案
英文正文（可直接投）+ 中文说明为什么这么写
```

**多段视频要一起做**：用户给的是「三段式」这类系列时，一次拿全，出**统一框架**，
保证风格一致、递进站得住，而不是每段各自为战 —— 用户明确更认这个。

**报告交付方式**：同时给 ①TG 消息里的精简版（表格别太长，手机能读）②完整的 `.md` 文件（`MEDIA:<路径>` 发过去）。

## 报告纪律（用户明确纠正过）

- 只写**画面/文字实证**，不要套「信任建设」「转化钩子」这类结论词
- 「画面」列只写**真的看过的那几帧**；没逐帧看的写「未逐帧看（文字已 OCR）」，别替它编
- 建议文案要**基于真实旁白改写**，不要凭空生成脚本（用户明确要"调研驱动"）

## 踩过的坑

| 坑 | 表现 | 解法 |
|:---|:---|:---|
| **拿拼图让大模型读** | 4×4 contact sheet 被读成"只有左上角一格有图，其余全白"，随后长篇自我怀疑、瞎猜 | **不做拼图**；文字走 OCR，视觉走单帧 |
| **用视觉模型判断「人是谁 / 是男是女」** | 2026-09-29 实测：同一位女主讲人被两次判读为"a man in glasses, black shirt, short dark hair"，且语气很肯定 | **身份/性别一律以用户为准，别写进报告**。视觉只回答「画面里有什么/构图/手在做什么」；人物身份、姓名、性别这类字段**直接问用户**。误判一次就等于向用户输出了错误事实 |
| **用视觉模型判「包型号 / 产品型号」** | 2026-10-12 实测：同一帧同一问题，4 次调用给出 Lindy / Bolide / Kelly / Birkin 四种答案（且有框选后仍自相矛盾）；模型还会把整段内心推理（"We need answer… let me inspect…"）原样吐出 | **型号=品牌名级事实，错一个就是投放事故**。判读不可靠就不要写进表——**留空 + 列为待确认项抛给用户**。配文改用中性锚点（`this bag` / `the handle` / `the leather`）。可作辅助线索的只有：ASR 里的型号口误（"an Indie bag" ≈ "a Lindy bag"）+ OCR 到的字幕词，但仍需用户拍板 |
| **多选题式提问能救回弱模型** | 自由描述必翻车，但「Which of these 4 styles matches — A/B/C/D? Letter:」这种**封死输出空间**的问法，回答会干净得多（实测同帧从千字独白变成 "C. It has two top handles and a zipper all around the top."） | 需要判断类结论时**一律改成多选/二选一**，别要开放描述 |
| **tesseract 装不上** | `dnf install tesseract` → `Failed to download metadata for repo 'epel-modular'`（mirror 全挂） | 用 **rapidocr-onnxruntime**（纯 pip，模型自带，装完离线可用） |
| **whisper tiny 错听品牌名/数字** | tiny: `$400,000`、`picketing bag`、`hummus bag`；base: `$400 or $500`、`Picotin`、`Hermès` | **默认用 base**；转写完**必须列一张"待用户确认"表**（品牌名/厂名/数字错一个大意就废） |
| **fps=`1/N` 与 drawtext** | `No such filter: 'drawtext'`（这个 ffmpeg 静态版**没编 libfreetype**） | 抽帧只用 `fps=1/N` / `scale` / `tile`；**别用 drawtext 加帧号**，顺序靠文件名 |
| `tile` 输入帧数 < 格数 | 输出大面积为白，看着像"图片坏了" | 要么补足帧数，要么干脆不做拼图 |
| 视频没到本机 | 全盘 `find` 无 mp4，缓存只有 jpg | 先查再承诺；走自建上传入口 |
| `ffmpeg: command not found` | 仓库、pip 都没有 | johnvansickle 静态版 |
| 只抽定时帧 | 关键动作被跳过 | 同时抽场景切换帧 |
| OCR 误读叠字 | 不同帧读法不一致 | 逐帧交叉校准 + 注明依据 |
| 帧存在 /tmp | 重启就没了 | 需要长期保留就搬到 `~/.hermes/data/` |
| 抽帧参数写错 | 抽不出帧 | `-vf "fps=1/N"` 是"每 N 秒一帧"；`-frames:v 1 -ss T` 是单帧定点 |
| **2 核机器上跑 base 转写** | 4 支共 241s 音频约几分钟 | 挂**后台**跑（`notify_on_complete`） |
| **抽帧与转写同时抢 CPU** | 2026-09-30 实测：后台还在抽帧/转写时去跑 rapidocr，clip4/5 输出为**空**（单帧重试却正常）= OCR 被 CPU 饿死 | **串行**：等抽帧+转写全 `ALLDONE` 再 OCR。别信旧版\"期间去做 OCR\"的建议 |
| **低估抽帧耗时** | 5 支 1080p HEVC **10bit** 各 ~96s，在 2 核机「抽帧+转写」共约 **22 分钟**（抽帧约 15 分钟） | 先在 TG 里给用户预期耗时再开工；定时帧用 `fps=1/8` 就够，别更密 |
| **定时帧时间轴算错** | `fps=1/N` 的首帧在 **第 N/2 秒**，不是 0s。实测用「叠字出现区间 vs OCR 命中帧」反推：t_002 命中 9.8-16.2s 的叠字 → 首帧=4s（N=8），公式 = **(k−0.5)×N** | 报告里的时间轴一律用 `(k-0.5)*N`；脚本 `video_keyframes.sh` 已改对 |
| **「3 bullets, no preamble」提示词不可靠** | 2026-10-02 实测 6 次单帧提问，**2 次**（clip2/clip4）模型把内心推理原样吐出来（大段 "We need answer… let me inspect…" 自我独白），只有 4 次干净 | 提示词仍照用，但**每帧都要人工挑可用内容**、别直接把输出贴进报告；同一帧换 `vision_analyze` 重试常能拿到干净结果。弱模型上这个失败率≈1/3，必须预留 |
| **场景帧 = 0 被当成抽帧失败** | 固定机位口播片（单镜头到底）`select='gt(scene,0.35)'` 就是抽不到切换点，s_*.jpg 为 0 | **是正常的**，不是 bug。判定抽帧完成看 `t_*.jpg` 有没有出全（时长/N），别要求 s_ 必须 > 0；画面结构以定时帧为准 |
| **rapidocr 输出词间无空格** | 叠字被拼成 `BUTTHEDETAILSAREN'T`、`FIRSTLET'SLOOKAT THE` | 报告里按语义断词还原（多半是烧字字幕），**别照抄**；疑义处用最清晰帧交叉校准 |

## 验证（做完全套自检）

### 用「自造视频」把链路跑通再向用户承诺（推荐）

用户问「你能不能看视频」时，别口头保证 —— **造一个你已知答案的视频，把链路打通**。
⚠️ **别用 `drawtext` 造图**（这个 ffmpeg 静态版没编 freetype，会 `No such filter`）。
改用"现成带已知文字的图 → 合成视频"：

```bash
# 1) 先用浏览器工具截图一个含已知文字的页面（data: URL 或任意页面），得到 /path/known.jpg
# 2) 把这张图变成 3 秒视频（ground truth 自己掌握）
ffmpeg -y -loop 1 -i /path/known.jpg -t 3 -pix_fmt yuv420p -vf scale=720:-2 /tmp/probe.mp4
# 3) 抽一帧
ffmpeg -y -ss 1 -i /tmp/probe.mp4 -frames:v 1 /tmp/probe.jpg
# 4) 两条路都验：vision 工具能读回 + rapidocr 能逐字读回 → 抽帧/读字链路全通
```

（2026-09-28 实测：这一招还能**定位瓶颈在哪一环** —— 链路能通、只差文件传输，
就去做上传入口，而不是继续跟用户解释限制。）

读出预期的文字（可换成中文/复杂排版测试 OCR 上限）= **能力可验证**，此时再谈「我能做，缺的只是文件怎么到我手上」才有说服力。
（2026-09-28 实测：还要用这一招定位「瓶颈到底在哪一环」—— 链路能通、只差文件传输，就去做上传入口，而不是继续解释限制。）

### 常规自检

```bash
ffprobe -v error -show_entries format=duration -of csv=p=0 <视频>   # 能读时长 = 文件正常
ffmpeg -y -ss 1 -i <视频> -frames:v 1 /tmp/chk.jpg                  # 能出图 = 抽帧正常
# 再把 /tmp/chk.jpg 丢给 vision 工具，能读出画面文字 = 整条链路通
```

