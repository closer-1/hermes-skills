#!/bin/bash
# 长视频 → N 条短视频 + 1 条总纲（钩子标题烧入 + 结尾 CTA 卡）
#
# 用法：改 SRC / 下面的 clip 行 / SS_LIST，然后 bash build_clips.sh
# 前置：hooks/hook_<id>.png 已用 scripts/mk_hooks.py 生成
#
# ⚠️ 两个坑：
#   1) 循环里不要用 `set --` 重排 $@（会破坏循环）—— 用数组
#   2) -maxrate 3M 是为了把每个文件压在 Telegram 50MB bot 上限内
set -e
cd "$(dirname "$0")"

FF=/usr/local/bin/ffmpeg
SRC=/root/.hermes/uploads/<源文件>.mp4
OUT=./out
mkdir -p "$OUT"

V="-c:v libx264 -crf 24 -preset fast -maxrate 3M -bufsize 6M -pix_fmt yuv420p -profile:v high -level 4.1"
A="-c:a aac -b:a 128k -ar 44100"
M="-movflags +faststart"

# ── 正片：编号 起(秒) 时长(秒) 钩子图停留(秒) ──────────────
# ⚠️ 起止秒数必须先用 silencedetect 校验落进气口（见 SKILL.md 第 6 步）
clip () {
  local id="$1" ss="$2" dur="$3" hold="$4"
  echo ">>> 第 $id 条  ss=$ss  dur=$dur"
  $FF -y -v error -ss "$ss" -i "$SRC" -i "hooks/hook_${id}.png" \
    -filter_complex "[0:v][1:v]overlay=0:0:enable='lt(t,${hold})'" \
    -t "$dur" $V $A $M "$OUT/clip_${id}.mp4"
  ls -lh "$OUT/clip_${id}.mp4" | awk '{print "    ", $9, $5}'
}

clip 1 0.0   20.0 3.0
clip 2 22.0  60.0 3.0
clip 3 82.0  62.3 3.0
clip 4 144.3 60.7 3.0
clip 5 205.0 45.0 3.0
clip 6 274.0 87.5 3.0

# ── 总纲：每个检验点各取 2.5 秒拼成 ~18 秒 ─────────────────
echo ">>> 总纲：抽镜头"
rm -f parts.txt
SS_LIST=(13.0 40.0 88.5 153.5 183.0 222.0 293.0)   # 数组，别用 set --
for i in "${!SS_LIST[@]}"; do
  $FF -y -v error -ss "${SS_LIST[$i]}" -i "$SRC" -t 2.5 $V $A "$OUT/p_$i.mp4"
  echo "file '$PWD/$OUT/p_$i.mp4'" >> parts.txt
done

echo ">>> 拼接 + 头部标题 + 尾部 CTA 卡"
TOTAL=$(echo "${#SS_LIST[@]} * 2.5" | bc)
END_AT=$(echo "$TOTAL - 3" | bc)
$FF -y -v error -f concat -safe 0 -i parts.txt -i hooks/hook_sum.png -i hooks/hook_end.png \
  -filter_complex "[0:v][1:v]overlay=0:0:enable='lt(t,4)'[t1];[t1][2:v]overlay=0:0:enable='gt(t,${END_AT})'" \
  $V $A $M "$OUT/clip_sum.mp4"
ls -lh "$OUT/clip_sum.mp4" | awk '{print "    ", $9, $5}'

rm -f "$OUT"/p_*.mp4 parts.txt
echo "=== 完成 ==="
ls -lh "$OUT"/clip_*.mp4 | awk '{print $9, $5}'
echo "=== 逐个核对时长与规格（发出前必做）==="
for f in "$OUT"/clip_*.mp4; do
  d=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$f")
  printf "%-40s %6.1fs %s\n" "$f" "$d" "$(du -h "$f" | cut -f1)"
done
