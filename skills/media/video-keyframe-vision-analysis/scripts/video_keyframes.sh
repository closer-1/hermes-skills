#!/bin/bash
# =============================================================
#  视频关键帧抽取 —— 供逐帧视觉分析
#  用法: video_keyframes.sh <视频文件路径 或 直链URL> [间隔秒数=20]
#  产出: /tmp/vkf_<名字>/ 下的 jpg 帧 + 一份带时间轴的清单
# =============================================================
set -uo pipefail

SRC="${1:?用法: $0 <视频文件|URL> [间隔秒数]}"
STEP="${2:-20}"
NAME=$(basename "${SRC%%\?*}" | sed 's/\.[^.]*$//' | tr -cd '[:alnum:]_-')
OUT="/tmp/vkf_${NAME:-video}"
mkdir -p "$OUT"

FFMPEG=$(command -v ffmpeg || echo /usr/local/bin/ffmpeg)
FFPROBE=$(command -v ffprobe || echo /usr/local/bin/ffprobe)
[ -x "$FFMPEG" ] || { echo "❌ 没装 ffmpeg"; exit 1; }

# 1) 取到本地
LOCAL="$SRC"
if [[ "$SRC" =~ ^https?:// ]]; then
  LOCAL="$OUT/source.${SRC##*.}"
  LOCAL="$OUT/source.mp4"
  echo "下载: $SRC"
  curl -sL --max-time 600 -o "$LOCAL" "$SRC" || { echo "❌ 下载失败"; exit 1; }
fi
[ -f "$LOCAL" ] || { echo "❌ 文件不存在: $LOCAL"; exit 1; }
SIZE=$(du -h "$LOCAL" | cut -f1)

# 2) 元信息
echo "=== 视频信息 ==="
$FFPROBE -v error -show_entries format=duration,bit_rate,size \
  -show_entries stream=codec_type,codec_name,width,height,r_frame_rate \
  -of default=nw=1 "$LOCAL" 2>&1 | sed 's/^/  /'
DUR=$($FFPROBE -v error -show_entries format=duration -of csv=p=0 "$LOCAL" 2>/dev/null | cut -d. -f1)
echo "  文件大小: $SIZE   时长: ${DUR}s   抽帧间隔: ${STEP}s"

# 3) 定时抽帧
$FFMPEG -y -i "$LOCAL" -vf "fps=1/${STEP}" -q:v 2 "$OUT/t_%03d.jpg" >/dev/null 2>&1
echo
echo "=== 定时抽帧（每 ${STEP}s 一张）==="
i=0
for f in $(ls "$OUT"/t_*.jpg 2>/dev/null | sort); do
  i=$((i+1))
  # ⚠️ fps=1/N 的首帧在第 N/2 秒（不是 0s）—— 实测 2026-10-02 用「叠字出现时间 vs OCR 命中帧」反推确认
  echo "  [$(printf '%02d' $(( (i-1)*STEP + STEP/2 )))s] $f"
done
[ "$i" = "0" ] && echo "  (没抽到帧)"

# 4) 场景切换帧（补充抓"画面变化"的瞬间）
$FFMPEG -y -i "$LOCAL" -vf "select='gt(scene,0.35)',showinfo" -vsync vfr -q:v 2 "$OUT/s_%03d.jpg" >/dev/null 2>&1
SC=$(ls "$OUT"/s_*.jpg 2>/dev/null | wc -l)
echo
echo "=== 场景切换帧: ${SC} 张 ==="
for f in $(ls "$OUT"/s_*.jpg 2>/dev/null | sort | head -15); do
  ts=$($FFPROBE -v error -select_streams v -show_entries frame=pkt_pts_time -of csv=p=0 "$f" 2>/dev/null | head -1)
  echo "  $f"
done

# 5) 音轨单独导出（需要时可送去转写）
if $FFPROBE -v error -select_streams a -show_entries stream=codec_name -of csv=p=0 "$LOCAL" 2>/dev/null | grep -q .; then
  $FFMPEG -y -i "$LOCAL" -vn -acodec copy "$OUT/audio.m4a" >/dev/null 2>&1 && echo -e "\n音轨已导出: $OUT/audio.m4a"
else
  echo -e "\n(该视频无音轨)"
fi

echo
echo "=====RESULT====="
echo "OUTDIR=$OUT"
echo "FRAMES=$(ls "$OUT"/*.jpg 2>/dev/null | wc -l)"
