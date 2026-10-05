---
name: long-video-to-shorts-series
description: 把一条长视频（3-15 分钟）拆成可投放的短视频系列 —— 转写定内容地图、镜头检测找段落、静音检测校验切点、PIL 烧钩子标题、批量切片编码，并保证文件塞得进 Telegram/平台限额。当用户说「这个视频怎么分段发最好」「帮我把它切成几条」「长视频拆条」时用。配文与标签另见 ig-reels-caption-hashtag。
tags: [video, ffmpeg, whisper, rapidocr, shorts, reels, tiktok, content-repurposing, batch-encode]
difficulty: intermediate
---

# 长视频拆条成短视频系列

## 什么时候用

- 用户上传/指出一条**长视频**（3-15 分钟），问「怎么分段发最好」或「帮我切出来」
- 想把一条直播/长讲解/长测评，拆成 Instagram Reels / TikTok 的系列内容
- 用户明说「每条都要能单独看」或「帮我加钩子字幕」

**不要**用这个技能做：单条短视频的爆点拆解（用 `instagram-reel-viral-hook-teardown`）、单纯转写（用 `instagram-reel-transcription-workflow`）、写配文标签（用 `ig-reels-caption-hashtag`）。

## 核心心法

> **长视频的"段落边界"要同时来自三个信号，缺一个就会切错：**
> **① 转写文本**（讲什么）＋ **② 镜头切换**（画面在哪换）＋ **③ 静音气口**（嘴在哪停）
> 只有 ① 会切在句子中间；只有 ② 会把同一句话劈开；**③ 才是最终落刀的依据**。

## 七步流水线

### 1. 体检 + 语言确认（先做，别跳）

```bash
FF=$(command -v ffmpeg || echo /usr/local/bin/ffmpeg)
$FF -hide_banner -i "$SRC" 2>&1 | grep -E "Duration|Stream"
ffprobe -v error -show_entries format=duration,bit_rate -of csv=p=0 "$SRC"
```

**语言必须自动检测，不要直接 `language="en"`** —— 中文原声被强制按英文解码会出一堆看似通顺的垃圾。

```python
from faster_whisper import WhisperModel
m = WhisperModel("base", device="cpu", compute_type="int8", cpu_threads=2)
segs, info = m.transcribe("audio.wav", beam_size=1)          # 不传 language
print(info.language, f"{info.language_probability:.3f}")     # 实测拿到 en 0.982
```

### 2. 抽音轨 + 转写

```bash
$FF -y -v error -i "$SRC" -ar 16000 -ac 1 -c:a pcm_s16le audio.wav
```

```python
m = WhisperModel("base", device="cpu", compute_type="int8", cpu_threads=2)
segs, _ = m.transcribe("audio.wav", language="en", beam_size=5)   # 确认语言后再强制
```

**6 分钟音频在 2 核机上约 2-4 分钟。挂后台跑**，同时做第 3、4 步。

### 3. 镜头检测 —— **跑两个阈值**

```bash
# 硬切
$FF -hide_banner -i "$SRC" -filter:v "select='gt(scene,0.35)',showinfo" -f null - 2>&1 \
  | grep -oE "pts_time:[0-9.]+" | sed 's/pts_time://' | sort -n > scenes.txt
# 软切/字幕变化
$FF -hide_banner -i "$SRC" -filter:v "select='gt(scene,0.15)',showinfo" -f null - 2>&1 \
  | grep -oE "pts_time:[0-9.]+" | sed 's/pts_time://' | sort -n > scenes15.txt
```

- **只跑 0.35 会骗你**：实测一条 6 分钟"手部特写为主"的素材只测出 **1 个**硬切，看起来像一镜到底；降到 0.15 出 **143 个**，段落结构立刻显形
- **0.15 的密集簇 = 台词密集段**，稀疏处 = 空镜/过渡 → 密集簇才是"有信息量的段落"

### 4. 聚段（间隔 > 8 秒即分段）

```python
pts=[float(x) for x in open('scenes15.txt').read().split()]
groups=[]; cur=[pts[0]]
for p in pts[1:]:
    if p-cur[-1] > 8: groups.append((cur[0],cur[-1])); cur=[p]
    else: cur.append(p)
groups.append((cur[0],cur[-1]))
```
输出「起-止-时长」，和转写文本对照 → 得到**内容地图**。

### 5. OCR 抽帧取画面文字（和转写互补）

```bash
$FF -y -v error -i "$SRC" -vf "fps=1/10,scale=300:-1" fr/f_%03d.jpg
```

```python
# 用 venv 的 python（rapidocr 只装在那里）
from rapidocr_onnxruntime import RapidOCR
e = RapidOCR()
for f in sorted(glob.glob("fr/f_*.jpg")):
    t = (int(f.split("_")[-1].split(".")[0]) - 1) * 10
    out, _ = e(f)
    print(f"{t:5d}s |", " / ".join(x[1] for x in out))
```

**为什么值得做**：karaoke 式关键词字幕会把**主题切换点**直接写出来（实测能读出「HOW CAN SOMETHING LIKE」「THE SKYVING」「SO THE THICKNESSES ARE」），比转写更快定位"这段在讲什么"。

### 6. ⭐ 静音检测 —— 切点的最终裁判

```bash
$FF -hide_banner -i audio.wav -af silencedetect=noise=-35dB:d=0.25 -f null - 2>&1 \
  | grep -E "silence_(start|end)" | sed 's/.*\] //' > sil.txt
```

把每个拟定切点去比对静音区间，**落在区间内才算过**：

```python
import re
pairs=[]; s=None
for l in open('sil.txt'):
    m=re.search(r'silence_(start|end): ([0-9.]+)', l)
    if not m: continue
    if m.group(1)=='start': s=float(m.group(2))
    elif s is not None: pairs.append((s,float(m.group(2)))); s=None
for c in CUTS:
    hit=[(a,b) for a,b in pairs if a<=c<=b]
    if hit: print(f"{c}s ✅ 在气口 {hit[0][0]}~{hit[0][1]} 内")
    else:
        near=min(pairs, key=lambda p: min(abs(c-p[0]),abs(c-p[1])))
        d=min(abs(c-near[0]),abs(c-near[1]))
        print(f"{c}s {'✅ 很近' if d<0.8 else '⚠️ 偏'} 最近气口 {near[0]}~{near[1]} 差{d:.2f}s")
```

实测一条 6 分钟素材的 7 个切点，6 个正在气口内、1 个差 0.21s（挪 0.3s 即完美）。**这一步做完，成品不会断字断句。**

### 7. 烧钩子标题

**⚠️ 本机 ffmpeg（johnvansickle 7.0.2-static）没有 `drawtext` 滤镜** —— 用 `overlay` 叠 PIL 渲染的透明 PNG：

```bash
$FF -hide_banner -filters | grep -qw drawtext && echo 有 || echo 无   # 先确认
```

字体用 **Bebas Neue Bold**（短视频全大写钩子的标准字形）：
`/root/website_analysis/public/static/template-a/fonts/BebasNeueBold.ttf`

生成脚本见本技能 `scripts/mk_hooks.py`。要点：
- 尺寸 1080×1920 透明底，文字块放 **y≈210**（避开 Reels 顶部账号栏），**别碰底部 450px**（那是配文/CTA 区）
- 自动缩字号直到塞进宽度；每行居中；`stroke_width=3` 加描边提对比
- **配色必须和原片自带字幕区分开**（见下方坑）

叠加：
```bash
$FF -y -v error -ss $SS -i "$SRC" -i "hooks/hook_$ID.png" \
  -filter_complex "[0:v][1:v]overlay=0:0:enable='lt(t,3)'" -t $DUR $V $A $M "$OUT/clip_$ID.mp4"
```
`enable='lt(t,3)'` = 只在前 3 秒显示。结尾 CTA 卡用 `enable='gt(t,14.5)'`。

### 8. 编码参数（**必须卡在 Telegram 50MB bot 上限内**）

```bash
V="-c:v libx264 -crf 24 -preset fast -maxrate 3M -bufsize 6M -pix_fmt yuv420p -profile:v high -level 4.1"
A="-c:a aac -b:a 128k -ar 44100"
M="-movflags +faststart"
```

实测产出（1080×1920/30fps）：**20s→7.4MB，45s→17MB，60s→22MB，87s→33MB** —— 全部安全发得动。
**2 核机速度：约 4 分钟 / 60 秒素材**，6 分钟素材全套约 20 分钟，**挂后台跑**。

**现成脚本**（本技能自带，改路径与时间码即可）：
- `scripts/mk_hooks.py` —— 批量生成钩子标题 PNG（自动缩字号 + 黑条紫点缀）
- `templates/build_clips.sh` —— 切正片 + 拼总纲 + 烧钩子/CTA + 编码 + 逐条核对时长

## 拆条设计规则（决定"怎么切"而不只是"能切"）

| 规则 | 说明 |
|:---|:---|
| **每条必须有自己的 0-3 秒钩子** | 原片头只有第 1 条能用。剩下每条都要**自己造钩子**，否则观众不知道为什么看下去 |
| **每条结尾加下一集的预告** | 把 N 条串成钩子链，顺序不能乱 |
| **只有最后一条带 CTA** | 前面的都只做"教东西"，最后一条收口 |
| **时长落在 20-90 秒** | 完播与信息量平衡最好；超过 90 秒拆开 |
| **额外的「总纲」条** | 每个检验点各取 2.5 秒拼成 15-20 秒清单 → **保存率最高**，给正片导流，建议第 2 天发 |
| **剪掉剪辑废话** | 像「反正你要剪的，对吧」「Continue」这类对话，单独成段毫无价值，直接剔 |

配套的配文 / 标签 / 发布节奏，走 `ig-reels-caption-hashtag`。

## 踩过的坑（全部实测）

| 坑 | 表现 | 解法 |
|:---|:---|:---|
| **⚠️ 钩子标题条和原片字幕撞色** | 原片自带**紫色高亮**的 karaoke 字幕，我第一版也用紫块 → **画面上出现两个视觉焦点，互相抢** | 钩子条改**近黑**（`#08080E`）+ 左侧一条细紫点缀条。层次变成「黑条=标题 / 紫块=字幕」。**必须把成品帧合成出来看一眼，不能只看 PNG 就发** |
| ffmpeg 无 `drawtext` | 报 `No such filter` | PIL 画透明 PNG + `overlay` 滤镜（本技能方案） |
| 强制 `language="en"` | 非英语原声会输出通顺的垃圾 | 先自动检测（`beam_size=1` 不传 language），确认后再强制 |
| 只跑 `scene>0.35` | 一条 6 分钟视频只测出 1 个切点，误判"一镜到底" | 双阈值，额外跑 0.15 |
| 10-bit HEVC 源 | 直接转 H.264 报像素格式错 | 源是 `yuv420p10le` → 输出必须 `-pix_fmt yuv420p` |
| 抽帧后让视觉模型读密集拼图 | 白边区域被大量误读，输出冗长且不可靠 | 文字走 **OCR**，视觉只做**个位数关键帧**的确认 |
| 切点靠估 | 会切在句子中间 | 静音检测校验（第 6 步），这是最容易被跳过又最影响成片的一步 |
| 编码完直接发 | 文件超 50MB 发不动 | `-maxrate 3M` 卡上限；先 `ls -lh` 核对再发 |
| 文件名里带 `$` / 特殊字符的 shell 脚本 | `set --` 在循环里改掉 `$@` 导致取错值 | 用数组 `SS_LIST=(...)` + `${SS_LIST[$i]}`，别在循环里 `set --` |

## 交付前必做

1. **合成关键帧看一眼**（钩子条是否完整未裁切、是否撞色、是否遮住主体）—— 用 `overlay` 出图 + 视觉确认，**不要凭想象**
2. **核对时长与规格**：`ffprobe -show_entries format=duration`，确认每条是预期长度
3. **出「字幕修正清单」**：转写里的品牌名/专业术语错拼（实测把 **Birkin** 全片转成 "Birken"、把 **skive** 转成 "skyve"）——**烧进画面的字幕改不掉，只能在配文里用正确拼写**，并把此项明确告知用户
4. **把待用户拍板的事单列**：品牌词、发哪个号、口播 CTA 与字幕 CTA 是否一致
5. 源文件与用户已有素材**不动**；成品单独目录

## 快速自检清单

- [ ] 语言检测过了，不是猜的
- [ ] 双阈值镜头检测都跑了
- [ ] OCR 提过画面文字
- [ ] **每个切点都过静音检测**
- [ ] 钩子条配色与原片字幕**已对比确认不撞**
- [ ] 成品帧已合成并目视确认
- [ ] 每个文件 < 50MB
- [ ] 每条有独立 0-3s 钩子、结尾有预告、只有末条带 CTA
- [ ] 字幕修正清单已列出并告知用户

## 相关技能

- `ig-reels-caption-hashtag` — 配文、标签、CTA 排布（拆条后必配）
- `instagram-reel-viral-hook-teardown` — 单条爆点归因
- `video-keyframe-vision-analysis` — 抽帧看视频的通用方法
- `instagram-reel-transcription-workflow` — 转写细节与 IG 取数
