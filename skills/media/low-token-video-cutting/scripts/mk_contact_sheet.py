#!/usr/bin/env python3
"""把 N 帧拼成一张九宫格 —— 1 次视觉调用顶 9 次，省 9 倍 token。

用法：
    python mk_contact_sheet.py out.jpg 1080 1920 360 640 \
        clip_1.mp4:1.0 clip_1.mp4:4.0 clip_sum.mp4:1.0 \
        clip_sum.mp4:3.4 clip_sum.mp4:12.6 clip_sum.mp4:15.5 \
        clip_4.mp4:1.0 clip_6.mp4:3.0 clip_sum.mp4:8.0

    # 要更省 token 就缩小画布： 720 1280 => 每格 240x426，≈1200 token
    # token 粗估 = 画布 宽*高/750

选帧原则：覆盖「有字的」和「没字的」两种状态，以及每个叠卡时段的代表帧。
"""
import os
import subprocess
import sys
from PIL import Image

FF = "/usr/local/bin/ffmpeg"


def build(out, canvas_w, canvas_h, tw, th, tiles):
    cols = 3
    rows = (len(tiles) + cols - 1) // cols
    sheet = Image.new("RGB", (canvas_w, canvas_h), (20, 20, 24))
    tmp = "/tmp/sheet_tile.jpg"
    for i, spec in enumerate(tiles):
        name, t = spec.rsplit(":", 1)
        subprocess.run([FF, "-y", "-v", "error", "-ss", t, "-i", name,
                        "-frames:v", "1", "-vf", f"scale={tw}:{th}", tmp], check=True)
        sheet.paste(Image.open(tmp).convert("RGB"),
                    ((i % cols) * tw, (i // cols) * th))
    sheet.save(out, quality=88)
    print(f"{out}  {os.path.getsize(out)//1024}KB  画布 {canvas_w}x{canvas_h}  "
          f"≈{canvas_w*canvas_h//750} token")
    for i, spec in enumerate(tiles):
        print(f"  格{i} ({i//cols},{i%cols}): {spec}")


if __name__ == "__main__":
    a = sys.argv[1:]
    build(a[0], int(a[1]), int(a[2]), int(a[3]), int(a[4]), a[5:])
