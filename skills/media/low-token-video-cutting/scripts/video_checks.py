#!/usr/bin/env python3
"""0-token 视频验收工具箱 —— 像素统计 + ffprobe 硬判，不调用任何视觉模型。

单独用：
    python video_checks.py opaque  hooks/hook_1.png
    python video_checks.py burn    out/clip_1.mp4 1.0  SRC.mp4 1.0
    python video_checks.py bands   out/clip_sum.mp4 3.4 --purple
    python video_checks.py cuts    out/clip_sum.mp4
    python video_checks.py silence out/clip_sum.mp4
    python video_checks.py spec    out/clip_1.mp4

当库用：
    from video_checks import opaque_fraction, white_in_band, color_bands, scene_cuts, silence_points
"""
import subprocess
import sys
import collections
from PIL import Image

FF = "/usr/local/bin/ffmpeg"
FP = "/usr/local/bin/ffprobe"
TMP = "/tmp/vchecks"

# 判断"紫色/品牌色"的通用谓词（宽松，容忍 h264 4:2:0 色度偏移）
def is_purple(r, g, b):
    return b > 140 and b - g > 70 and r - g > 15 and b > r


def _grab(path, t, out=None):
    import os
    os.makedirs(TMP, exist_ok=True)
    out = out or f"{TMP}/grab.jpg"
    subprocess.run([FF, "-y", "-v", "error", "-ss", str(t), "-i", path,
                    "-frames:v", "1", out], check=True)
    return out


# ── A 资产层 ────────────────────────────────────────────────────
def opaque_fraction(png):
    """标题 PNG 的不透明像素占比。描边字 5~30%；>45% = 又变回实心色块了。"""
    im = Image.open(png).convert("RGBA")
    return sum(im.getchannel("A").histogram()[200:]) / (im.width * im.height)


# ── B 成片层 ────────────────────────────────────────────────────
def white_in_band(path, t, box):
    """某帧在指定矩形内的白像素数。box=(左,上,右,下)。"""
    im = Image.open(_grab(path, t)).convert("RGB").crop(box)
    px = im.load()
    n = 0
    for y in range(0, im.height, 2):
        for x in range(0, im.width, 2):
            r, g, b = px[x, y]
            if r > 228 and g > 228 and b > 228:
                n += 1
    return n


def burn_delta(clip, clip_t, src, src_t, box):
    """烧字检查：输出帧白像素 - 原片同刻白像素。应 > 150。"""
    return white_in_band(clip, clip_t, box) - white_in_band(src, src_t, box)


# ── 定位检查（替代"问视觉模型文字在哪"）─────────────────────────
def color_bands(path, t, pred=is_purple, min_count=120, step=4):
    """某颜色的 y 分带直方图 → [(y_band, count)]，按 y 排序。
    用来判断两块叠加元素有没有撞在一起。"""
    im = Image.open(_grab(path, t)).convert("RGB")
    px = im.load()
    ys = collections.Counter()
    for y in range(0, im.height, step):
        for x in range(0, im.width, step):
            if pred(*px[x, y]):
                ys[y // 100] += 1
    return sorted((k * 100, v) for k, v in ys.items() if v > min_count)


def dominant_color(path, t, box, pred=is_purple, step=2):
    """目标区域内符合条件的颜色众数 —— 用来实测原片品牌色真值。"""
    im = Image.open(_grab(path, t)).convert("RGB").crop(box)
    px = im.load()
    c = collections.Counter()
    for y in range(0, im.height, step):
        for x in range(0, im.width, step):
            r, g, b = px[x, y]
            if pred(r, g, b):
                c[(r // 8 * 8, g // 8 * 8, b // 8 * 8)] += 1
    return c.most_common(5)


# ── C 规格层 ────────────────────────────────────────────────────
def spec(path):
    import json
    j = json.loads(subprocess.run(
        [FP, "-v", "error", "-show_streams", "-show_format", "-of", "json", path],
        capture_output=True, text=True).stdout)
    v = next(s for s in j["streams"] if s["codec_type"] == "video")
    a = [s for s in j["streams"] if s["codec_type"] == "audio"]
    return dict(res=f"{v['width']}x{v['height']}", codec=v["codec_name"],
                audio=bool(a), dur=float(j["format"]["duration"]))


# ── D 内容层 ────────────────────────────────────────────────────
def scene_cuts(path, thresh=0.25):
    """场景切点数。
    ⚠️ showinfo 走 INFO 级日志，必须 -v info；配 -v error 会得到"0 次"的假结论。"""
    r = subprocess.run([FF, "-v", "info", "-i", path, "-vf",
                        f"select='gt(scene,{thresh})',showinfo", "-f", "null", "-"],
                       capture_output=True, text=True)
    return r.stderr.count("pts_time")


def silence_points(path, db=-32, dur=1.0):
    """音频停顿起始点列表。
    证明"音频是一整段连续的"：输出片的停顿点必须能跟原片对应时段的停顿位置对上
    （连续的会有规律地出现，切碎拼接的不会）。"""
    r = subprocess.run([FF, "-v", "info", "-i", path, "-af",
                        f"silencedetect=n={db}dB:d={dur}", "-f", "null", "-"],
                       capture_output=True, text=True)
    return [round(float(l.split("silence_start:")[1]), 2)
            for l in r.stderr.splitlines() if "silence_start:" in l]


# ── CLI ─────────────────────────────────────────────────────────
if __name__ == "__main__":
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == "opaque":
        f = opaque_fraction(args[0])
        print(f"{args[0]}  不透明 {f*100:.1f}%  {'OK' if f < 0.45 else '!! 像实心块'}")
    elif cmd == "bands":
        pred = is_purple if "--purple" in args else None
        a = [x for x in args if not x.startswith("--")]
        print(color_bands(a[0], float(a[1]), pred or is_purple))
    elif cmd == "dominant":
        print(dominant_color(args[0], float(args[1]),
                             tuple(int(x) for x in args[2].split(","))))
    elif cmd == "cuts":
        print("场景切点:", scene_cuts(args[0]))
    elif cmd == "silence":
        print("音频停顿点:", silence_points(args[0]))
    elif cmd == "spec":
        print(spec(args[0]))
    elif cmd == "burn":
        print("白像素增量:", burn_delta(args[0], float(args[1]), args[2], float(args[3]),
                                        (0, 200, 1080, 620)))
    else:
        print(__doc__)
