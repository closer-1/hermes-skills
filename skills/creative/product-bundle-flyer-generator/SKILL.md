---
name: product-bundle-flyer-generator
description: 用 PIL 生成「产品套装促销海报 / bundle flyer」(1080x1350 4:5) —— 当用户发来一张竞品/自家海报说"我要做这种类型的图"，并拥有白底产品图时使用。覆盖：参考图版式的像素级反推、本机 Python 图像环境搭建(pip 卡死的绕过方案)、配置驱动的海报生成器架构、以及一批实测踩过的排版坑。也可用于任何「白底产品图 → 营销物料」的批量出图需求。
---

# 产品套装促销海报生成器 (PIL)

## 触发场景
- 用户问「有没有批图/做图的 skill」→ 本机默认没有任何图像库，见第 0 节先搭环境
- 用户发来一张产品促销海报，说"我们要做的图片就是这种类型的"
- 用户有**白底产品图**，要做 Amazon / 社媒 / WhatsApp 的营销物料
- 要批量出图（一个模板 + 多个产品/价格）

## 已建资产（本机，2026-10-14）
- `/root/.hermes/scripts/flyer/gen_flyer.py`（JSON 配置驱动海报生成器）
- `/root/.hermes/scripts/flyer/cutout.py`（白底图去背）
- `/root/.hermes/scripts/flyer/_measure.py`（参考图版式测量）
- `/root/.hermes/scripts/flyer/assets/gennex_3kva_flyer.png`（完成的参考案例成品：尼日利亚 Gennex 太阳能 3KVA bundle，791×978 → 1080×1350）
- `/opt/miniconda3`（py3.11 + Pillow 12.3）、`/root/.hermes/fonts`（Poppins/Anton/Archivo/Barlow）

## 0. 环境搭建（本机在 Alibaba Cloud Linux 3 上，务必按此做）

**⚠️ 关键坑：本机 `pip` 会卡死。** 配的是阿里云镜像 + Xray 代理，pip 下载会挂住直到超时。
但 **curl 走代理很快**（146MB 的 miniconda 36 秒下完）。所以：**用 curl 下 wheel，再本地装**。

```bash
# 1) 装 miniconda（系统 python 是 3.6，Pillow 编译不过，别浪费时间）
cd /tmp && curl -sL -o mc.sh https://repo.anaconda.com/miniconda/Miniconda3-py311_24.9.2-0-Linux-x86_64.sh
bash mc.sh -b -p /opt/miniconda3
/opt/miniconda3/bin/python -c "import sys;print(sys.version)"   # 3.11.x

# 2) 装 Pillow —— 不要 pip install，会卡死
export PATH=/opt/miniconda3/bin:$PATH
cd /tmp/wheels
curl -sL -o pillow-12.3.0-cp311-cp311-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl \
  "https://mirrors.aliyun.com/pypi/packages/3b/2d/ede717bc1144f63886c21fd349bb95860b0d1a21149ff16f2bb362b612b6/pillow-12.3.0-cp311-cp311-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl"
pip install --no-index --no-deps pillow-12.3.0-cp311-cp311-manylinux_2_27_x86_64.manylinux_2_28_x86_64.whl
# ⚠️ 文件名必须是合法 wheel 名(pkg-ver-py-manylinux-arch.whl)，否则报 "not a valid wheel filename"
```
拿其它包的 wheel URL：`curl -s https://mirrors.aliyun.com/pypi/simple/<pkg>/ | grep -oE 'https://[^"]*cp311[^"]*\.whl' | tail -1`
（numpy/fontTools 这台机器上不好装 —— 不需要，纯 PIL 就能做完海报。）

**字体**（用 jsdelivr，比 github raw 稳）：
```bash
mkdir -p /root/.hermes/fonts && cd /root/.hermes/fonts
for n in Black ExtraBold Bold SemiBold Medium Regular; do
  curl -sL -o Poppins-$n.ttf "https://cdn.jsdelivr.net/gh/google/fonts@main/ofl/poppins/Poppins-$n.ttf"; done
curl -sL -o ArchivoBlack-Regular.ttf "https://cdn.jsdelivr.net/gh/google/fonts@main/ofl/archivoblack/ArchivoBlack-Regular.ttf"
curl -sL -o Anton-Regular.ttf "https://cdn.jsdelivr.net/gh/google/fonts@main/ofl/anton/Anton-Regular.ttf"
```
字体目录：`/root/.hermes/fonts`

## 1. 参考图版式反推（不要靠肉眼猜）

**先转 raw RGB，再用纯 python 做剖面分析**（无 numpy 也能做）：
```bash
ffmpeg -v error -y -i ref.jpg -f rawvideo -pix_fmt rgb24 /tmp/ref.raw
```
```python
d=open("/tmp/ref.raw","rb").read(); W,H=791,978
def px(x,y):
    i=(y*W+x)*3; return d[i],d[i+1],d[i+2]
```

依次做四件事：
1. **粗色图**：`ffmpeg -vf "scale=24:30"` 出 24x30 网格，一眼看出区块分布
2. **配色直方图**：全图统计量化到 16 级的众数 → 拿到主色 HEX（背景/品牌红/深酒红/蓝/灰）
3. **行/列 ink profile**：按行统计"非背景"像素数，切出垂直分带（标题/横幅/列表/价格/底栏）
4. **区域 bbox**：写谓词函数找各元素的精确包围盒，`orig坐标 × (1080/原宽)` 得到画布坐标

**判据要点（实测踩过的）：**
- 别用肉眼判断对齐方式 —— 本项目标题实测是**右对齐**（两行右边界都在 x=823），不是居中
- 别假设"背景是纯色" —— 实测发现右下有一整块**白色圆角卡片**承托文字区（用 `min(rgb)>=246` 的 32x40 网格图测出来）
- 底栏图标形状要单独放大确认：前两项=圆形图标+黑字在**外**，第三项(地址)=**红色药丸形+白字在里**
- 价格原价可能有删除线，放大确认

## 2. 生成器架构

**位置（已建好，可直接改配置复用）：**
- `/root/.hermes/scripts/flyer/gen_flyer.py` — 海报生成器（JSON 配置驱动）
- `/root/.hermes/scripts/flyer/cutout.py` — 白底图自动去背 → 透明 PNG
- `/root/.hermes/scripts/flyer/_measure.py` — 参考图版式测量脚本
- `/root/.hermes/fonts/` — 字体

```bash
/opt/miniconda3/bin/python /root/.hermes/scripts/flyer/cutout.py 白底图.jpg out.png --bg 255
/opt/miniconda3/bin/python /root/.hermes/scripts/flyer/gen_flyer.py cfg.json flyer.png
```

**配置结构（JSON）：** brand / title1 / title2 / title_w / accent / accent_w / sub / banner /
items[] / canpower_label / canpower[] / price_label / price / price_w / old_price / old_w /
contact[[kind,label],...] / product(PNG路径) / product_box

**核心技巧：`fit(font_name, text, target_w)`** —— 二分搜索字号，使渲染宽度≈目标宽度。
**所有字号都从实测宽度反推，不要硬编码字号。**

## 3. 排版坑清单（都实测踩过）

| 坑 | 现象 | 解法 |
|---|---|---|
| 标题两行字号不一致 | 分别 fit 各自目标宽度 → 短词字号被放大，两行不协调 | **先算最长那行的字号，两行共用** |
| 产品图盖住文字 | 产品图**在文字之后**合成 → 图层压在文字上 | 限制 `product_box` 右边界 < 文字列左边；或先合成产品再画文字 |
| 底栏溢出画面 | 三项文本长度不一，等距摆放 → 右边那项出界 | **按内容宽度自动分配 + 字号自动缩减到不溢出** |
| ₦ (U+20A6) 缺失 | Poppins 无此字形，渲染成豆腐块 | 手绘：渲染 "N" + 两条横线（按 ascender 的 0.33/0.63 位置） |
| 长文案溢出 | 电器清单一行太长冲出画布 | 拆成多行（对齐原图换行位置）；生成后**用代码校验**左右边界 |
| 红横幅单行却很高 | 实测红框 h≈110，字只有 30 | 按实测 box 画框，字按框内宽度 `fit` 居中 |

## 4. 验证（重要：不要依赖 vision 工具判断排版）

本机 `vision_analyze` 输出冗长且爱臆测（会"脑补"出不存在的裁切/重叠），**不能作为判据**。
改用**程序化校验**：
```python
w = font.getlength(text)
l, r = (anchor_x - w, anchor_x) if align=="r" else (anchor_x, anchor_x + w)
assert l >= 0 and r <= W, f"OVERFLOW {l} {r}"
```
把所有文本块的 L/R 打印出来逐个核对；再把成品切块裁剪送 vision **只看局部**（问题要极短）。

## 4.5 Amazon 产品图规范批处理（与本 skill 常一起被问到）

用户问「做亚马逊产品图 + 有白底图」时，**先分清是哪一类**，四种做法完全不同，别默认就是海报：

| 类型 | 做法 | 依赖 |
|---|---|---|
| ①场景图 | 白底抠图 → 叠生活场景底图 | cutout.py + 场景底图 |
| ②卖点图/信息图 | 白底图 + 文字标注/箭头/尺寸标尺 | 本 skill 生成器即可 |
| ③**主图规范批处理** | 裁切居中、纯白底、统一 2000×2000 | 纯 PIL，最稳，可跑几百张 |
| ④多图合成 | 颜色对照 / 套装 / 尺寸对比拼图 | PIL |

**③的 Amazon 硬性规则（主图 MAIN）——批处理时必须守：**
- 背景**纯白 #FFFFFF**（不是 `#E4E4E4` 那种浅灰；像素值必须正好 255,255,255）
- 产品占画面 **≥85%**（居中裁切到主体 bbox 后按比例留白，别贴着边缘）
- 长边 **≥1000px**，**建议 2000×2000**（可放大到最长边 2000 保留细节）
- 主图**禁止**任何文字/水印/logo/边框/道具（辅图才允许）
- 格式 JPEG/PNG，sRGB

**批处理骨架（纯 PIL，无需 numpy）：**
```python
# 1) 找主体 bbox：以角点像素为背景基准色，逐像素判定非背景
bg = px(0,0)  # 基准色
def is_fg(p, tol): return max(abs(p[i]-bg[i]) for i in range(3)) > tol
# 2) 裁到 bbox → 3) 缩放到占 CANVAS*0.85 的方形内 → 4) 居中贴到白色画布
# 5) save(..., quality=95) ；PNG 去背版另存 RGBA
```
一定要**遍历整个目录**批量跑，并打印每张的 bbox/缩放比/是否触碰到画布边缘（触边=没留够白边）。

## 5. SOP
1. 搭环境（第 0 节，pip 必须绕过）
2. `ffmpeg` 转 raw → 跑第 1 节的四项分析 → 得到区块表(1080x1350 坐标)
3. 用 `cutout.py` 处理用户的白底图（`--bg 255`）
4. 填 JSON 配置 → `gen_flyer.py` 出图
5. 程序化校验文本边界 → 局部裁剪送 vision 复核
6. 交付：原图/成品 **左右并排对比图**（用户最好判断）

## 6. 交付习惯（该用户）
- 先给「图里有什么」的信息表 + 「版式拆解」表（短句/表格/无废话）
- 附**并排对比图** + 成品图，用 `MEDIA:/abs/path` 发出
- 结尾明确问「这是新盘吗 / 要不要套到你自己产品上」——别自己假设业务归属
