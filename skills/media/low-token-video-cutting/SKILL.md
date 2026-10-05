---
name: low-token-video-cutting
description: 用 ffmpeg 剪竖屏短视频（切条/烧字/拼接/配文案）时，把 token 消耗压到最低 —— 核心是「剪辑本身 0 token，验收才是烧钱的」，用像素统计+ffprobe 做确定性验收，只用 1 张九宫格代替 N 次看图。适用于：6 分钟长素材切成多条 Reels、给成片烧钩子标题、重剪返工。
---

# 低 token 短视频剪辑流水线

## 何时用
- 用户给一段长视频，要求切成多条短视频（Reels / Shorts / TikTok）
- 要给成片烧标题/字幕/CTA 卡
- 用户说"剪得不对/太抽象/重剪" —— 返工时最容易把 token 烧光

## 第 0 步：用户说「我剪好的 / 我发你的」→ 先翻上传目录，别问

**真实事故（2026-09-29）**：用户说「这个是我剪好的，你看看文案怎么配」，我按上下文猜成"是我发给他的那 7 条"，
还专门发消息让他确认 —— 结果他其实**早就上传了 4 个视频**，就躺在硬盘上：

```
/root/.hermes/uploads/20260929-022442__0925_2_.mp4     ← 68M，02:24
/root/.hermes/uploads/20260929-022501__0925_2_1_.mp4   ← 58M，02:25
/root/.hermes/uploads/20260929-022513__0925_2_2_.mp4
/root/.hermes/uploads/20260929-022525__0925_2_3_.mp4
```

❌ 浪费了一整轮对话。用户上传的文件**永远不会在聊天记录里出现**，只有目录里有。

**铁律**：只要用户提到「我发的 / 我传的 / 我剪的 / 这个视频」，**先跑**：

```
ls -lht /root/.hermes/uploads/ | head -20     # 按时间倒序，最新的在上面
```

配套物：
- `*.meta.json` —— 含 `orig`（原始文件名）、`bytes`、`when`、`ua`
- 同名重复上传会加 `_1_ _2_ _3_` 后缀（**原文件名相同 = 同一源片的不同导出**）

确认文件后再用 ffprobe 拿时长/分辨率，用 whisper 转写认内容 —— **全是 0 token**，
比问用户快得多，也不会因为猜错方向白干一轮。

## 核心认知（先记住这个）

| 环节 | 花 token 吗 |
|:---|:---|
| ffmpeg 切割 / 烧字 / 转码 / 拼接 | **0** |
| Whisper 转写 | **0**（但转出的文本进上下文要花） |
| **抽帧 + 视觉模型看图** | **💸 大头，占 90%+** |
| 读日志全文 / 读字幕全文 | 中等，用 grep/tail 切 |

**一句话：片子是免费剪的，我的"验货"是收费的。**

## 标准流程

### 1. 先做确定性验收脚本（0 token），别急着看图
写一个 `verify.py`，用像素统计 + ffprobe 硬判，覆盖四层：

```
A 资产层 —— 标题 PNG 的「不透明像素占比」
   描边字应 5~30%；>45% 说明又变回实心色块了
   实现: im.convert("RGBA").getchannel("A").histogram(); sum(hist[200:]) / (w*h)

B 成片层 —— 标题带内「白像素数」相对原片必须有明显增量
   输出帧白像素 - 原片同刻白像素 > 150 → 字确实烧上了
   实现: crop 标题带 → 逐点判 r>228 and g>228 and b>228

C 规格层 —— ffprobe 查 分辨率 / codec / 音轨有无 / 时长 / 体积

D 内容层 —— 用 ffmpeg showinfo 数场景切点、silencedetect 验音频连续性
```

### 2. 抽帧用「九宫格」，不要逐张看
- 一张 1080×1920 的图 ≈ **2764 token**（经验公式 `w*h/750`）
- 9 张全尺寸帧 = 2.5 万 token；拼成 1 张 1080×1920 九宫格 = **2764 token**
- **省 9 倍**，信息量不减
- 要更省就把九宫格缩到 720×1280（≈1200 token），反正只看版式

```python
# 3x3 拼接，每格 360x640
sheet = Image.new("RGB", (1080, 1920), (20,20,24))
for i,(name,t) in enumerate(TILES):
    ffmpeg -ss t -i clip.mp4 -frames:v 1 -vf scale=360:640 tile.jpg
    sheet.paste(Image.open(tile).convert("RGB"), ((i%3)*360, (i//3)*640))
```

### 3. 定位检查也要用像素，不要问视觉模型
问视觉模型"文字位置在哪"得到的是一大段似是而非的废话。
直接用颜色筛选 + y 分带统计：

```python
# 找某个颜色的 y 分布，判断叠加元素有没有撞在一起
ys = collections.Counter()
for y in range(0, im.height, 4):
    for x in range(0, im.width, 4):
        r,g,b = px[x,y]
        if <颜色条件>: ys[y//100] += 1
```
用这个可以确定：原片自带字幕在哪个 y 带、我烧的字在哪个 y 带、两者有没有重叠。

## 关键坑（都踩过）

1. **N 层 overlay 串一条 filter_complex 会把机器 OOM 掉**
   1.8G 内存的机器上，`[0:v][1:v]overlay[a];[a][2:v]overlay[b];...` 连 7 层 → 进程被 Killed。
   ✅ 正解：**每段单独烧自己的卡，再 concat**（每次只有 1 层 overlay）。
   ✅ 顺手加 `-threads 2` 压 x264 的内存峰值。
   ⚠️ 报错信息是 `Killed`，不是 ffmpeg 自己的报错，容易被误判成别的问题。
   ⚠️ 用 `set -e` 的脚本会在这里整体中断，但**前面已完成的成片是好的**，从断点续跑即可。

2. **`-v error` 会吞掉 `showinfo` 的输出**
   `select='gt(scene,0.25)',showinfo` 是 INFO 级日志，配 `-v error` 会得到"切点 0 次"的假结论。
   ✅ 配 `-v info`，并且从 `stderr` 里数 `pts_time`。

3. **要跟原片视觉统一，紫/品牌色必须实测取值，不能凭印象填**
   凭印象填了 Tailwind 的 #6D28D9=(109,40,217)，实测原片是 (120,0,224)，差一档，看着就"不像一套"。
   ✅ 抽样：crop 目标区域 → 统计颜色众数（`(r//8*8, g//8*8, b//8*8)`）。

4. **用户说"剪得太抽象"时，先怀疑"音频被切碎"**
   把连续口播按镜头硬切 → 听觉上是断裂的句子在跳 = 观众一脸问号。
   ✅ 正解：**音频用一整段连续的**（VO 铺底），画面切 b-roll + 编号卡。
   ✅ 验证：`silencedetect` 的停顿点位置必须跟原片对应时段的停顿位置对得上。

5. **长素材先跑 silencedetect + faster-whisper，把切点定在静音气口上**
   不要在说话中间切。`sil.txt` 的 `silence_start/end` 就是候选切点。

6. Whisper 要**一条一条跑**并给足超时；批量跑会超时。

7. **🔴 别重写含密钥取值行的脚本 —— 直接 patch 原脚本**
   送片脚本里有这么一行（从 .env 抠 bot token）：
   ```
   TOKEN=$(grep -E '^TELEGRAM_BOT_TOKEN=' "$ENVF" | head -1 | cut -d= -f2- | tr -d '"'"'"' ')
   ```
   我把它用 write_file 重抄了一遍 → 那串嵌套引号被写坏 → `unexpected EOF while looking for matching '`。
   而且 **read_file 读出来时这段是被脱敏成 `***` 的**，我根本无法忠实复现。
   ✅ 正解：`patch` 原脚本，只改 `OUT=`/`LOG=`/文件列表这些**非密钥行**，密钥行一个字符都别碰。

8. **改配色要连"成品色"一起验，不能只验 PNG 源色**
   PNG 里填 `(120,0,224)`，解出来主色是 `(104,0,216)` —— h264 4:2:0 色度下采样 + JPEG 量化会漂移。
   容差 ~6% 属正常；**别当成 bug 去反复重编码**。验色只要"跟原片同色系"即可。

## 拿用户的成片去配文案时（0 token 路线）
转写 → 对齐内容 → 写文案，全程不用看图：

1. `ffprobe` 拿时长（判"切了几条"）
2. `ffmpeg -vn -ac 1 -ar 16000` 抽音频 → faster-whisper 转写（**本地，0 token**）
3. 按转写文本判断每条覆盖了哪几个知识点 → 直接写文案
4. ⚠️ 只在这一件事上必须看图：**片子里有没有烧标题**。用一张 2×2/3×3 九宫格（1 次调用）问：
   「每格最上方有没有大片标题文字？有没有自带字幕条/水印？」
   —— 因为**没烧标题 = 钩子必须全部由配文第一行承担**，这直接决定文案怎么写。

7. **确定性检查报"不通过"时，先怀疑检查本身，别急着重剪**
   本次教训：场景切点检查报 0 次（期望 6 次），差点把整条总纲重做一遍。
   真实原因是 `-v error` 吞了日志，**成片完全没问题**。
   ✅ 规则：任何一层验收失败 → 先用另一种独立手段复验（这里直接数帧差 / 换 loglevel）。
   只有两种手段都指向"确实坏了"，才动手重剪。重剪一次 = 十几分钟机时 + 一堆来回，代价远大于复验一次。

## 视觉调用：能不用就不用，用就把话说死

### 铁律：先像素定位，再决定要不要看图
确认"某个元素在哪 / 有没有 / 撞不撞"这类**空间问题**，100% 用像素统计解决，**问都不要问视觉模型**。
实测：开门就问视觉模型"这一帧叠加了什么文字、在哪、有没有遮挡"，连问 4 次，每次都吐 1500~2500 字
似是而非的作文（"可能是…""需要说明的是…"），烧掉 8~10k token，而且**给不出可用的 y 坐标**。
同一批问题用 `collections.Counter` 数颜色分带，几秒钟拿到确定答案：原片紫色字幕在 y 800~1000，
我烧的标签在 y 1250 —— 直接得出"没撞"的结论，0 token。

### 提问必须把话说死
这个工具默认会先输出一长段"完整图像描述"，再用"简短回答"两个字压不住。
**必须显式写"只回答 N 句话，不要长文"，并逐条编号提问。**

| 提问方式 | 输出长度 |
|:---|:---|
| "描述这一帧：叠加了什么文字？位置、大小、颜色？" | ~2000 字废话 |
| "3x3九宫格。只回答4句话，不要长文：1)…？2)…？3)…？4)…？" | **4 行** |

效果差 ~10 倍，而且第二种答案格式稳定、可直接判读。

## 交付给用户（大文件走 Telegram）—— 这一段也踩过坑

### 别依赖 `MEDIA:` / PTB 发视频
本机到 Telegram 上行只有 **0.2–0.4 MB/s**，PTB 默认读写超时 **20s** → 只能传 ~4MB。
更大的文件会 `telegram.error.TimedOut`，被 gateway 的 `except` 吞掉 → **静默降级成一条纯文本路径**，
用户看到的是 `🎬 Video: /root/...` 而不是视频（第一版就是这么翻车的）。
`.env` 里把 `HERMES_TELEGRAM_HTTP_READ/WRITE_TIMEOUT` 调到 600 能救，但要重启 gateway。

### 正解：curl 直连 Bot API（实测比 PTB 快一倍，409KB/s vs 215KB/s）

```bash
TOKEN=$(grep -E '^TELEGRAM_BOT_TOKEN=' /root/.hermes/.env | head -1 | cut -d= -f2- | tr -d '"'"'"' ')
curl -s --max-time 900 -x http://127.0.0.1:10809 \
  -F "chat_id=$CHAT" -F "supports_streaming=true" \
  -F "caption=$cap" -F "video=@$path;type=video/mp4" \
  "https://api.telegram.org/bot${TOKEN}/sendVideo"
```
- **必须带 `-x http://127.0.0.1:10809`**，直连不通
- 逐条校验响应里的 `"ok":true`，失败重试 3 次（`--max-time 900`），每次写日志
- 可复用脚本：`/root/.hermes/new6/send_clips.sh`（配 `FILES=( "clip_1.mp4|说明文案" ... )`）

### 实测耗时（可按此预估）
| 体积 | 耗时 |
|:---|:---|
| 6–7MB | ~20s |
| 21–24MB | ~57–61s |
| 32MB | ~83s |
| 7 条共 130MB | 约 5 分 40 秒 |

后台跑 + `notify_on_complete`，别在前台干等。**把「改动最大的 1–2 条排在最前面」**，用户能立刻看到重点。

### 🔴 坑：密钥行被遮蔽 → 不要重写这个脚本
`read_file` 读回脚本时，`TOKEN=$(grep ...)` 整行会被**打码成 `***`**。
照着打码后的内容手抄一遍 → 引号错乱（`unexpected EOF while looking for matching '`），脚本直接语法错误。
✅ 正解：**只 patch 非密钥行**（改 `OUT=` 目录、改 `FILES` 数组、改 `LOG`），密钥行原样保留。
同理，任何含 token/密码的脚本都按"改局部、不重写"处理。

## 加 BGM（口播视频的「铺底」做法）

有口播的视频，BGM 不能卡点抢戏，要当**铺底 + 侧链闪避**：

```bash
ffmpeg -i 原片 -ss <起播点> -i bgm.mp3 -filter_complex "
 [0:a]asplit=2[vo1][vo2];
 [1:a]atrim=0:<视频长>,asetpts=N/SR/TB,volume=-19dB,
      afade=t=in:st=0:d=0.6,afade=t=out:st=<长-1.3>:d=1.2[bg];
 [bg][vo2]sidechaincompress=threshold=0.035:ratio=9:attack=15:release=450:makeup=1:level_sc=1.6[bgd];
 [vo1][bgd]amix=inputs=2:duration=first:normalize=0,
 loudnorm=I=-14:TP=-1.5:LRA=11[a]" \
 -map 0:v -map "[a]" -c:v copy -c:a aac -b:a 192k -movflags +faststart out.mp4
```

要点：
- `asplit=2` —— 口播一路进混音、一路当侧链触发信号
- **`loudnorm=I=-14`** —— IG/TikTok 的平台标准响度，必须做，否则你的片子在 feed 里比别人轻
- `-c:v copy` —— 视频不重编，只动音频，几秒出片
- **起播点要避开前奏**：解 PCM 逐 0.5s 算 RMS，找第一个超过中位数-2dB 的位置（前奏往往安静）
- 完整脚本：`/root/.hermes/bgm/add_bgm.py`

### ⚠️ 验收口径陷阱（踩过）

不要拿**未归一化的原片** mean 去比**已归一化的成片** mean —— 那个 +13dB 全是 loudnorm 的增益，跟"口播有没有被 BGM 吃掉"无关，会得出"全部 OK"的假结论。
✅ 正确做法：另做一条 `只有口播 + 同参数 loudnorm` 的参照，逐窗口比 `成片 - 口播only`。
健康值 **+1~+4 dB**，且**口播停顿的窗口抬升最大**（说明闪避+填空在正常工作）。若各窗口均匀 +6dB 以上 = BGM 太响。

## 免版税音源（服务器 IP 实测）

| 站 | 结果 |
|:---|:---|
| **incompetech.com**（Kevin MacLeod） | ✅ **通**，直链 `https://incompetech.com/music/royalty-free/mp3-royaltyfree/<曲名>.mp3`（空格用 `%20`）。**CC-BY 4.0，商用必须署名** |
| archive.org | ✅ 通（`advancedsearch.php` 可搜） |
| mixkit / pixabay / freesound | ❌ 403/401（需 key 或封 datacenter IP） |
| freepd / bensound | ❌ 404/301 |

挑曲看两个量：**鼓点密度**（silencedetect 数瞬态）和**响度**。工厂/产品展示类选 ~70 拍/分、-12dB 左右的企业感曲子。

## 送片硬上限：Telegram Bot API 50MB

> 超过 50MB 报 `{"description":"Request Entity Too Large"}`，**重试无用**，必须压。

```bash
# 压到 50MB 以内（1080x1920、74s 的目标参数，实测 34MB）
ffmpeg -i in.mp4 -c:v libx264 -crf 23 -preset fast -maxrate 4M -bufsize 8M \
  -pix_fmt yuv420p -profile:v high -level 4.1 -threads 2 \
  -c:a copy -movflags +faststart out_sm.mp4
```
- **`-c:a copy`** 保留音轨不重编（BGM 的响度处理成果不能丢）
- 送片前先 `ls -lh` 看体积，别等失败
- 本机 1080x1920 74s 重编耗时约 **5 分钟**（2 核），要留足时间

## 交付前必做
- 只留 **1 次** 视觉调用（九宫格），且问题写成"简短回答 N 点"，否则模型会输出上千字废话
   ⚠️ 开放式问法（"描述这一帧…"）实测每次都吐 1000+ 字废话分析，一次就烧 1k+ token —— 这是整条流程里最贵的失误

## 现成脚本（别重写，直接抄）

本 skill 自带两个跑通过的脚本，复制到工作目录即可：

| 文件 | 作用 |
|:---|:---|
| `scripts/video_checks.py` | 0-token 验收工具箱：`opaque` / `burn` / `bands` / `dominant` / `cuts` / `silence` / `spec`，既能当 CLI 也能当库 import |
| `scripts/mk_contact_sheet.py` | 拼九宫格，自动打印每格对应的时间戳和 token 估算 |

```bash
cp ~/.hermes/skills/media/low-token-video-cutting/scripts/*.py .
python video_checks.py cuts out/clip_sum.mp4      # 先跑确定性验收
python mk_contact_sheet.py sheet.jpg 1080 1920 360 640 out/clip_1.mp4:1.0 ...
```

## 音效（SFX）：服务器上拿不到现成素材，自己合成

2026-09-29 实测：mixkit / pixabay / freesound 的 CDN 从本机（走 Xray 代理）**全部被挡**
（分别 403 / 403 / 401），freesound 还额外要 API key。**别指望下载音效素材。**

✅ 用 ffmpeg `lavfi` 合成，4 个就够短视频用：

| 音效 | 合成方式 | 用途 |
|:---|:---|:---|
| whoosh | `anoisesrc=d=0.50:c=pink:a=0.75` + `highpass=f=400,lowpass=f=3800` + 快起慢落 afade | 转场 / 切点 |
| pop | `sine=f=1050:d=0.16` + 指数 afade out | 文字出现 / 强调 |
| impact | `sine=f=95:d=0.65` 指数衰减 + 45ms 白噪声瞬态 `amix` 混入 | 开场钩子 |
| riser | `anoisesrc=d=1.30:c=pink` + `volume='(t/1.30)*(t/1.30)':eval=frame` | 悬念上升 |

实测电平（可直接用，不炸）：whoosh 峰值 **-7.4dB** / pop **-14.2** / impact **-6.1** / riser **-3.4**。

脚本已存：`/root/.hermes/sfx/make_sfx.py`（生成 4 个）+ `/root/.hermes/sfx/add_sfx.py`（贴到视频上）。

### ⚠️ 贴音效千万别用一条 filter_complex 串 N 路 amix

跟 overlay 同一个坑：多路串起来会吃光内存。**正确做法 = 用 Python 标准库先把"音效床"混出来**：

```python
# wave + array：建一条和视频等长的静音 bed，按时间戳把音效叠进去
buf = array.array("f", [0.0]) * int(seconds * 44100)
for name, t, gain_db in events:               # 每个事件：音效名 / 时间 / 增益
    s = read_mono("/root/.hermes/sfx/%s.wav" % name)
    g = 10 ** (gain_db / 20.0)
    off = int(t * 44100)
    for i, v in enumerate(s):
        buf[off + i] += v / 32768.0 * g
```
然后只需**两路**合并：

```
[1:a]volume=-4dB[sfx];[0:a][sfx]amix=inputs=2:duration=first:normalize=0[a]
```

**`normalize=0` 必须加** —— 否则 ffmpeg 的 `amix` 会把整体音量自动拉低（听起来像突然变小）。
混完把音效床临时文件删掉，别堆在输出目录里。

推荐投放位置：**impact 放 0 秒**（开场）→ **whoosh 放每个画面切点**（切点用 `select='gt(scene,...)',showinfo` 找）→ **pop 放关键词/文字出现处**。

## 复刻参考片：先拆它的剪辑结构，再谈剪

用户丢来一条"我要剪成这种"的片子时，**先量化结构，别急着动剪**。以下全是 0 token 的确定性分析：

1. **镜头切点 + 每镜时长**
   `ffmpeg -v info -i x.mp4 -vf "select='gt(scene,0.25)',showinfo" -f null -` → 数 `pts_time`
   相邻切点相减 = 每镜时长。
   🔑 **判据**：若前几刀**等距**（实测 0.83 / 0.84 / 0.86 / 0.80 / 0.97s）→ 说明是**卡 BGM 拍子**剪的，
   复刻时必须照着那个网格切，不能随手切。
   常见的节奏套路 = **前段等距卡点 → 中段压缩到 0.5~0.6s 密集 → 尾部放到 1.7~2.9s 收口**。
2. **有没有口播**：`-af silencedetect=n=-32dB:d=0.5`
   **完全没有静音段 = 纯 BGM、无口播**（BGM 是连续的，不会出现静音）
3. **音轨响度**：`-af volumedetect` 看 `mean_volume`。短视频 BGM 一般压到 **-15dB** 上下
4. **画面内容**：抽「每镜中点 1 帧」拼九宫格，**1 次**视觉调用看完（不要逐帧看）
5. **结尾有没有烧 CTA 卡**：看最后一格

把结论写成「镜头表（时长 / 内容）」再判断复刻成本。
**通常结论是：功劳在拍摄，不在剪辑** —— 此时要主动向用户要素材，并说清要什么样的：
> 多角度、每段 1~3 秒、固定机位、纯动作无口播、竖屏

## 命名与目录约定
```
<工作目录>/
  mk_hooks.py      # PIL 生成透明底标题 PNG
  build.sh         # ffmpeg 切割+烧字+拼接
  verify.py        # 0 token 验收（= video_checks.py 的编排层）
  mk_sheet.py      # 九宫格（= mk_contact_sheet.py）
  hooks/           # 标题 PNG
  out/             # 成片
```

## 交付话术
汇报时**把 token 账如实摊开**：哪一步省了、哪一步超了、超在哪。
这类用户问"耗不耗 token"是想知道成本结构，不是要一句"不耗"。
分区讲清「剪辑 0 token / 验收才是成本」+ 给出量化对比，比模糊表述有用得多。
