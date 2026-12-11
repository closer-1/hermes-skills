---
name: product-image-text-extraction
description: 从一张产品图/样机上读出小字（口数、型号、口味、警示语、屏幕数字），当 vision 工具反复读错或自相矛盾时用的「OCR 逐级升级」流程。核心：不要信单次 vision 结果，用裁剪放大 → 本地/在线 OCR → 像素级判读三层交叉验证。
tags: [ocr, image, vision, product, vape, sku, rapidocr, ocr-space, pillow, troubleshooting]
---

# 产品图小字提取 / 型号定位（OCR 逐级升级）

## 触发条件

- 用户发来产品图（尤其电子烟/消费品样机），要你读出**机身上的口数/型号/口味/警示语/屏幕数字**
- `vision_analyze` 对同一张图**多次回答不一致**（本次实战：同一处口数被读成 3500 / 35000 / 35 / 350）
- 图上的数字被**其它字样叠住**（如 "3500" 被 "PUFFS" 药丸框压住），或字体是描边/艺术字

## 步骤 0：先数清有几张图（最容易漏的一步）

用户说「这**2**款 / 这几张」时，系统可能只把**部分**图透传进对话。

```bash
ls -lat /root/.hermes/image_cache/ | head -20
```

本次实测：用户说「这2款」，但上下文只带进来 1 张 —— 缓存目录里其实**同秒写入了 2 张**。
**只看到 1 张就必须先列目录找齐**，否则直接漏一半任务。

## 步骤 1：先跑一遍整体 vision，但把它当「线索」不当「结论」

```
vision_analyze(image_url=<原图>, question="逐字抄录图中所有文字：品牌/型号/口数/口味/警示语")
```

**可信度判据**：同一个问题**换问法问 2–3 次**，
- 三次答案一致 → 可采用
- 数字不一致 → **立刻进入步骤 2，别继续追问 vision**（越问越会顺着你的措辞跑，leading question 会让它 flip-flop）

## 步骤 2：裁剪兴趣区 + LANCZOS 放大再喂 vision

用 venv 解释器（沙箱 python 没有 PIL）：

```python
from PIL import Image, ImageOps
im = Image.open(path)
im.crop((x0, y0, x1, y1)).resize(((x1-x0)*6, (y1-y0)*6), Image.LANCZOS).save("/tmp/crop.png")
ImageOps.autocontrast(im.convert("L")).save("/tmp/crop_bw.png")   # 高对比版
```

- **坐标必须按原图尺寸算**（先 `im.size`）。crop 坐标猜偏会导致模型答非所问（本次踩过）。
- 同时做一版**反色 / 二值化**，`vision_analyze` 对反色版有时读得更准。
- 用**极窄+极高倍**（6–8x）裁到只剩目标数字，问题收紧成「只读这个数字，逐字符读出」。

## 步骤 3：本地 + 在线 OCR（两个引擎交叉）

**本地 rapidocr**（venv 装，CPU 即可）：

```bash
/root/.hermes/hermes-agent/venv/bin/pip install -q rapidocr-onnxruntime
```

```python
from rapidocr_onnxruntime import RapidOCR
ocr = RapidOCR()
res, _ = ocr("/tmp/crop.png")
for box, txt, conf in res: print(f"{txt!r} conf={conf:.2f}")
# 也打印 box 的 x/y 范围 → 用来定位文字在图上的位置
```

**在线 ocr.space**（备用引擎，能给出不同结果）：

```bash
curl -s -m 60 --proxy http://127.0.0.1:10809 -X POST "https://api.ocr.space/parse/image" \
  -F "apikey=helloworld" -F "language=eng" -F "scale=true" -F "OCREngine=2" \
  -F "file=@/tmp/crop.png"
```

- 免注册 key `helloworld` **会被限流**（`E551 ... throttled`）→ `sleep 8` 后重试 2–3 次即可过。
- 读 `ParsedResults[0].ParsedText`。

## 步骤 4：像素级判读（OCR 也失败时——最后手段）

当数字被字样叠住、OCR 只稳定读出前 1–2 位时，用**结构推断**：

```python
from PIL import Image
import numpy as np
a = np.array(Image.open(path).convert("L"))
sub = a[y0:y1, x0:x1]                       # 文本行
mask = sub > 190                            # 白字
cols = mask.sum(axis=0)
print("".join("#" if v>3 else "." if v>0 else " " for v in cols))
```

- **列白像素 profile → 数字形簇（glyph cluster）**：每个数字 ≈ 一段 `#` run。
  本次量到 单字宽 ~31px、字距 ~5px → 由「干净簇数」推断总位数。
- **连通域「洞」计数**：数字 `0` 是空心（1 个洞），`3/5/1` 没有洞 → 数洞≈数 0。
  实现：对 `~mask` 做 flood-fill 连通域标记，统计**不接触边界**的小区域。
  ⚠️ JPEG 模糊会把洞糊死，阈值 140–240 各试一遍。
- 局限要诚实：叠加字样会遮住尾位 → 4 位 vs 5 位结论**只能给区间**，
  这时**把两种可能都报给用户**并说清为什么不能确定，不要硬猜。

## 坑（本次实测）

- **`scipy` 不在 execute_code 沙箱里**（`ModuleNotFoundError: No module named 'scipy'`）→ 自己写 flood-fill/连通域，或改用 venv 解释器 `execute_code` 之外的 terminal 跑。
- vision 模型**会顺着提问走**：你把「3500 还是 35000」写进问题，它两次能给你两个答案。**问「剩下的数字有哪些位数」比问「是A还是B」更可靠**（后者仍有偏，但比 leading 好）。
- 「口数被 PUFFS 药丸框压住」是这类样机的**常见设计**（"35"+[00+PUFFS]融合）→ 结构分析里那截 71px 左右的宽 run 就是药丸框，别把它当数字。
- 本机 curl 一律 `--proxy http://127.0.0.1:10809`（无公网直连）。

## 相关技能

- `video-keyframe-vision-analysis` — 视频侧同思路（抽帧再喂 vision）
- `instagram-content-extraction-workflow` / `jp-vape-price-cost-margin-teardown` — 下游用途
- `search-engine-bypass-methodology` — 拿到型号名后去搜价格
