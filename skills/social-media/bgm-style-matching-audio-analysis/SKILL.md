---
name: bgm-style-matching-audio-analysis
description: 判断一首 BGM 是什么风格，并在一份榜单/歌单里找出「同风格」的其它歌。用户说"这首是什么风格"、"还有哪几首也是这种风格的"、"帮我按这种调性挑几首"时用。核心=不靠流派标签(会骗人)，用 ffmpeg 分频段能量 + 6kHz 瞬态密度做客观指纹，再配频谱图视觉抽检。
---

# BGM 风格识别 & 同风格批量筛选（纯 ffmpeg，零重依赖）

## 触发条件
- 用户指着某首歌问「这是属于什么风格的」
- 用户说「那这个里面还有哪几首也是这种风style的」
- 需要按"调性/氛围"而不是"流派标签"给素材挑 BGM

## 核心结论（先记住这条）
**iTunes / Apple Music 的 `primaryGenreName` 只有一级粗分类，同一个曲子里 `Hip-Hop/Rap`、`Dance`、`Electronic`、`Alternative`、`Pop` 可能完全是同一种听感。**
实测同一份榜单里 sub-bass 占比 66% 的 dark trap 被标成 `Hip-Hop/Rap`，而只有 12% sub 的抒情歌也被标成 `Hip-Hop/Rap`。
→ **流派标签只能做初筛，最终判定必须靠音频实测。**

## ⚠️ 第一原则：别装 librosa
本机 pip（阿里云镜像）下载 numpy/scipy/numba/llvmlite 极慢（实测 400s 还没装完 llvmlite 59MB）。
`librosa` / `beat_track` / `spectral_centroid` 这条路**在本机基本走不通，不要浪费 5 分钟去等**。
ffmpeg 的 `volumedetect` + `showspectrumpic` 足够回答所有风格问题，而且秒出。

## 步骤

### 1. 拿歌的元数据（30 秒）
```bash
curl -s "https://itunes.apple.com/search?term=<艺人+歌名>&entity=song&limit=5&country=us"
```
取 `primaryGenreName` / `releaseDate` / `trackTimeMillis` / `previewUrl`。
顺带看一眼有没有 **`(Slowed)` 版本** —— 高客单/奢侈品调性经常 slowed 版比原版更对味。

### 2. 下载 30 秒试听并转 wav
```bash
curl -s --max-time 40 -o x.m4a "<previewUrl>"
ffmpeg -y -loglevel error -i x.m4a -ar 22050 -ac 1 x.wav
```

### 3. 分频段能量指纹（关键指标）
四个频段各自过 `volumedetect`，取 `mean_volume`，转线性功率 `10^(dB/10)`，再算百分比：
| 频段 | 滤镜链 | 代表什么 |
|---|---|---|
| sub 20-80Hz | `lowpass=f=80,lowpass=f=80` | **808/暗色 trap 的命门** |
| bass 80-250Hz | `highpass=f=80,lowpass=f=250` | 低音厚度（非 sub） |
| mid 250-2k | `highpass=f=250,lowpass=f=2000` | 人声/主旋律体 |
| high 2k+ | `highpass=f=2000,highpass=f=2000` | 明亮度 |

**注意：ffmpeg 单级 lowpass 衰减不够陡，必须串联两次（`lowpass=f=80,lowpass=f=80`），否则 sub 占比会虚高。**

实测基准（一本榜单里）：
```
Aura Farming(dark trap基准)  sub 73%  bass 18%  mid 7%   high 2%
Old Vibes (hip-hop/trap)     sub 66%  bass 24%  mid 7%   high 2%   <- 最接近
Vida Loca (dance/808)        sub 47%  bass 35%  mid 15%  high 4%
Just Keep Moving (pop)       sub 13%  bass 54%  mid 31%  high 2%   <- 完全不同
who am i? (R&B人声)          sub 0.4% bass 49%  mid 47%  high 4%   <- 完全相反
```
**判据：sub 占比 ≥45% 且 mid ≤20% → 暗色电子/trap 系；sub <20% → 不是这一类，别硬凑。**

### 4. 高频瞬态密度（踩镲密度 / 节奏赶不赶）
```bash
ffmpeg -hide_banner -i x.m4a -t 20 -af "highpass=f=6000,silencedetect=n=-36dB:d=0.02" -f null - 2>&1 | grep -c silence_end
```
→ 20 秒内 6kHz 以上瞬态次数。约 <40 = 慢/氛围，40-80 = 中，>80 = 密集踩镲/快节奏。

**⚠️ 坑：静音阈值要按曲子 RMS 调**。先 `highpass=f=6000,volumedetect` 看 `mean_volume`，阈值设在 mean 之上 6-8dB。
实测：阈值 -40dB 时基准曲报 0 次（全被当静音），改 -36dB 后曲线才拉出来。阈值定错会得到"这首没有任何高频"的假结论。

### 5. 频谱图视觉抽检（可选，用于定调性词）
```bash
ffmpeg -y -loglevel error -i x.m4a -t 25 -lavfi "showspectrumpic=s=700x350:legend=1:scale=log:fscale=log" -frames:v 1 spec.png
```
然后用 vision 问：sub 强度 / 鼓点规律性 / 2kHz 以上亮不亮 / 稀疏还是墙壁 / 器乐还是人声主导 / 长 808 还是短 kick。
- **必须 `fscale=log`**（线性频率下低频区被压成一条，看不出 808）
- vision 对频谱图的读法基本靠底部亮带 + 垂直条纹，问得越具体越准
- 视觉结论只做交叉验证，**最终排序用步骤 3/4 的数字**

### 6. 输出：排序表 + 用途映射
给用户一张表按相似度降序：`歌名 | 艺人 | sub% | bass% | 高频密度 | 判断(✅接近/🟡类比/❌不同)`。
再补一段「用途 → 用哪首」：
| 用途 | 选 |
|---|---|
| 慢动作、奢侈品高级感 | sub 深 + 高频密度低 |
| 快剪卡点、钩子 | sub 深 + 高频密度高 |
| 口播讲解 | **不用 dark trap**，低频压人声 |

## 坑清单
- ⚠️ 流派标签会骗人，别拿 `Hip-Hop/Rap` 当风格结论交差
- ⚠️ 别等 pip 装 librosa，直接上 ffmpeg
- ⚠️ lowpass 要串联两次才够陡
- ⚠️ silencedetect 阈值要按曲子 RMS 调，否则得到假 0
- ⚠️ 频谱图一定 `fscale=log`
- ⚠️ 独立音乐人的曲子不要承诺"可商用投放"，Meta 广告音乐库授权是另一回事，要单独提醒
