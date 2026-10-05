#!/usr/bin/env python3
"""
生成钩子字幕 PNG（透明底，叠在视频前 N 秒）—— 浅色字幕视频的通用版

设计要点（踩过坑）：
  - 近黑标题条 + 左侧紫色点缀条。**不要用高饱和色块**：如果原片自带紫色/黄色
    高亮的 karaoke 字幕，同色会形成两个视觉焦点互相抢。
  - 文字块放 y≈210，避开 Reels 顶部账号栏；底部 ~450px 留给配文/CTA，不要占用。
  - 自动缩字号直到每行都塞进宽度。
  - 用 Bebas Neue Bold（短视频全大写钩子的标准字形）。

用法：改 HOOKS 里的文案 → 跑 → 产出 hooks/hook_<key>.png
叠加：ffmpeg -ss $SS -i src.mp4 -i hooks/hook_1.png \
        -filter_complex "[0:v][1:v]overlay=0:0:enable='lt(t,3)'" ...
"""
import os
from PIL import Image, ImageDraw, ImageFont

# 字体：找不到就换 /usr/share/fonts/dejavu/DejaVuSans-Bold.ttf
FONT = "/root/website_analysis/public/static/template-a/fonts/BebasNeueBold.ttf"
FALLBACK = "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"

W, H = 1080, 1920                 # 竖版安全尺寸
OUT = "hooks"
TOP_Y = 210                       # 顶部安全边距
MAX_FONT, MIN_FONT = 118, 54

PURPLE = (109, 40, 217, 235)      # 点缀色 #6D28D9
BAR = (8, 8, 14, 238)             # 近黑标题条
WHITE = (255, 255, 255, 255)
STROKE = (20, 10, 40, 255)

# key -> 文案行（建议 <=3 行；全大写；钩子要能独立成句）
HOOKS = {
    "1": ["A “HANDMADE” BAG", "WITH A PLASTIC TUBE", "INSIDE THE HANDLE"],
    "2": ["THE HANDLE IS OFF", "BY ONE POSTAGE STAMP"],
    "3": ["FLIP YOUR BAG OVER.", "THIS CORNER DECIDES IT."],
    "4": ["IF THE LEATHER FEELS", "LIKE PLASTIC, IT IS."],
    "5": ["HAND-STITCHED = SLANTED.", "MACHINE = STRAIGHT."],
    "6": ["THEIRS IS 4mm.", "OURS IS 3.2mm."],
    "sum": ["6 THINGS TO CHECK", "BEFORE YOU BUY", "A BIRKIN"],
    "end": ["WANT THE FULL", "CHECKLIST?", "COMMENT “CHECK”"],
}


def load_font(size):
    for p in (FONT, FALLBACK):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    raise SystemExit("找不到任何可用字体，检查 FONT / FALLBACK 路径")


def fit_font(lines, max_w, start=MAX_FONT, floor=MIN_FONT):
    """自动缩字号，直到最宽的一行能塞进 max_w"""
    size = start
    while size >= floor:
        f = load_font(size)
        widest = max(f.getbbox(l)[2] - f.getbbox(l)[0] for l in lines)
        if widest <= max_w:
            return f, size
        size -= 4
    return load_font(floor), floor


def build(key, lines):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    margin = 70
    font, size = fit_font(lines, W - margin * 2 - 90)
    pad_x, pad_y = 46, 40
    gap = int(size * 0.14)

    metrics = []
    for l in lines:
        b = font.getbbox(l)
        metrics.append((b[2] - b[0], b[3] - b[1], b[1]))
    text_w = max(m[0] for m in metrics)
    line_h = max(m[1] for m in metrics)
    box_w = min(W - margin * 2, text_w + pad_x * 2)
    box_h = line_h * len(lines) + gap * (len(lines) - 1) + pad_y * 2

    x0 = (W - box_w) // 2
    y0 = TOP_Y
    d.rounded_rectangle([x0, y0, x0 + box_w, y0 + box_h], radius=22, fill=BAR)
    # 左侧细紫点缀条：呼应品牌色，但不跟原片字幕抢焦点
    d.rounded_rectangle([x0, y0, x0 + 12, y0 + box_h], radius=6, fill=PURPLE)

    cy = y0 + pad_y
    for l, (tw, th, top) in zip(lines, metrics):
        lx = x0 + (box_w - tw) // 2 - font.getbbox(l)[0]
        ly = cy - top
        d.text((lx, ly), l, font=font, fill=WHITE,
               stroke_width=3, stroke_fill=STROKE)
        cy += line_h + gap

    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, f"hook_{key}.png")
    img.save(p)
    print(f"{p}  字号{size}  块 {box_w}x{box_h} @y{y0}")


if __name__ == "__main__":
    for k, v in HOOKS.items():
        build(k, v)
