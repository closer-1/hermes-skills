---
name: xlsx-quotation-translate-and-restyle
description: 把中文报价单 / 产品规格表 XLSX 翻成英文版并重排版式（跨境外贸报给海外客户用）。用户说"搞份英文版给我"/"翻译这份报价表"/"转成英文报价单"时用。核心是：先 dump 原表真实行号与合并结构再写，绝不猜行号；输出用 openpyxl 从零重建（不要对已建好的表 delete_rows，合并区间不会跟着移）；校验零中文残留 + 自绘 PNG 预览做视觉验收（服务器上没有 libreoffice）。
---

# 中文报价单 → 英文版 XLSX（翻译 + 重排版）

## 触发场景

- 用户丢来一个中文报价单 / 产品规格表（`.xlsx`），说「搞份英文版给我」「翻成英文」「给客户看的版本」
- 典型内容：外贸设备报价（储能一体机、机械、灯具…）、产品规格 + 包装尺寸 + 重量 + 体积
- 用户是外贸/跨境操盘手，要的是**能直接发给海外客户的成品**，不是译文对照

## 两条路线，先选一条

| 路线 | 适用 | 做法 |
|---|---|---|
| **A. 从零重建**（本文档主体） | 原表结构乱、要重新排版、要加 Notes/序号 | 手工规划行号，重画版式 |
| **B. 保版式平移**（原表本身好看，只想换语言） | 客户已经在用的报价单、WPS 精细排版、合并多且不规则 | **逐行 walk 源表 → 跳过空行 → 按源行号重建合并区间 → 图片按原锚点插回** |

**B 路线的关键**（本次 7 个储能报价表实做验证，图片 70/70 零丢失）：
- 不猜行号、不搞产品组逻辑，`for r in range(1, sws.max_row+1)` 遍历，空行直接丢弃，维护 `rowmap[src_r] = new_r`
- 合并区间用 rowmap 映射：`nws.merge_cells(start_row=rowmap[m.min_row], ..., end_row=rowmap[m.max_row])`，跨到被删行的合并直接跳过
- 图片锚点同样走 rowmap 换行号；行高/列宽/字体/填充逐一从源格复制
- 好处：原表多离谱的结构（有的表 `max_col=637`）都能原样保下来，不用理解业务

## 铁律（踩过的坑）

0. **`max_col=637` 这类巨型列宽表别慌**，是原表有一列被拉到极宽，照抄 `column_dimensions` 即可，不影响读值。

1. **绝不猜行号。** 中文 Excel 的表头经常不在第 1 行（常见第 2 行，第 1 行做标题合并），数据从第 3/4 行才开始。**先 dump 前 6 行 + 合并区间**，看清结构再写代码。
2. **不要在已建好的表上 `delete_rows`。** openpyxl 删行时 `merged_cells.ranges` 不会跟着平移，一删就错位（本次因此产生「表头中文残留在数据行」「序号 4 出现两次」）。**正确做法：`openpyxl.Workbook()` 从零重建，按目标行号一次写对。**
3. **不要 push 合并单元格的从属格。** `ws['K2'] = None` 落在 `MergedCell` 上会抛 `AttributeError: 'MergedCell' object value is read-only`。只写合并区左上角。
4. **合并同类项必须在空白格上做。** 同一产品的「逆变器 / 内置电池 / 配件」三行里，只有第一行有产品名/型号/包装数据，其余是 None。若先填 `Qty=1` 再 merge，会把 1 留在第一格；顺序要清楚：先写值 → 再 merge → 再补样式。
5. **翻译要按字段名定位，不用整段替换。** 参数块是 `键：值` 多行文本，用 `startswith(键 + '：')` 逐行映射成 `English Key: value`，否则漏项。
6. **服务器没有 libreoffice/soffice**（Alibaba Cloud Linux 3）。想做视觉预览只能自绘 PNG（见下）。PIL 在 `/opt/miniconda3/bin/python`，openpyxl 在 `/usr/bin/python3` — **两个解释器分开用，靠 json 文件传递**。

## 步骤

### 1. 读原表真实结构

```bash
/usr/bin/python3 -c "
import openpyxl
wb = openpyxl.load_workbook('原文件.xlsx', data_only=True)
print('sheets', wb.sheetnames)
s = wb.active
for r in range(1, 6):
    print(r, [s.cell(r,c).value for c in range(1, 12)])
print('merged', s.merged_cells.ranges)
print('images', len(getattr(s,'_images',[])))
print('widths', {k:v.width for k,v in s.column_dimensions.items()})
"
```

要确认的五件事：
- **表头真实行号**（第 1 行是标题还是表头？）
- 数据块分组（每产品占几行：常见 3 行 = 逆变器/电池/配件）
- 「产品图片」列里有没有真图 —— **不看 `_images`，直接 `unzip -o 文件.xlsx && ls xl/media/`**（见「产品图片列」一节）
- 原表**有没有价格列**（很多中文报价表其实没价格，别自己编）
- 有几个型号（原表常有扩展型号不标序号的隐藏行）

### 2. 建翻译映射表

两类字段：

```python
INV = {'功率':'Rated Power','电池输入电压':'Battery Input Voltage',
       '逆变输出电压':'AC Output Voltage','光伏最大输入功率':'Max. PV Input Power',
       '光伏输入电压范围':'PV Input Voltage Range','MPPT最大充电电流':'Max. MPPT Charge Current'}
BAT = {'电压':'Voltage','容量':'Capacity','放电电流':'Discharge Current',
       '电池类别':'Battery Type','机箱尺寸':'Enclosure Size'}
COMP = {'逆变器参数':'Inverter','内置电池参数':'Built-in Battery','配件':'Accessories'}
```

逐行块翻译器：

```python
def tr_block(txt, mapping):
    out = []
    for line in str(txt).split('\n'):
        line = line.strip()
        if not line: continue
        for k, v in mapping.items():
            if line.startswith(k + '：') or line.startswith(k + ':'):
                line = v + ': ' + line[len(k)+1:].strip()
                break
        line = line.replace('（',' (').replace('）',')')   # 全角括号必须换，否则客户那边字体缺字
        out.append(line)
    return '\n'.join(out)
```

## 产品名合成器（独立函数，别塞进通用词表）

产品名（`阿瑞斯一体机5度电+5KW逆变器`、`雅典娜储能电池\n壁挂5度电\n（25.6V/200AH）\n\n300A BMS`）结构太多变，**必须写成独立 `tr_product(s)` 并让它在 `translate_cell` 里最优先命中**，否则会被通用词典拆成半中半英。

```python
MODEL_WORDS = [   # 长前缀放前面，逐个 startswith
    ('阿波罗储能一体机A系列', 'Apollo All-in-One A Series'),
    ('阿瑞斯一体机', 'Ares All-in-One'),
    ('雅典娜储能电池', 'Athena Battery'),
    ('机架式储能电池', 'Rack-Mounted Battery'),
    ('塔罗斯移动电源', 'Talos Portable Power Station'),
    ('铅改锂电池', 'LiFePO4 Battery'),
]
# 变体词抽出来做前后缀：壁挂/高性价比款/经济款/硬件版/软件版 + 可并机/含WiFi模块/内置WiFi模块
# 容量 token 逐个正则捕获：度电→kWh、KW→kW(inverter)、Wh→battery、V+Ah、裸 Ah、裸 V
```

⚠️ **四个硬坑（都实际踩过）**：
1. **占位符顺序**：先把 `逆变器`→`INVX`、`电池`→`BATX` 再跑 token 正则，否则 `5KW逆变器` 里的"逆变器"先被别的规则换掉，token 匹配不到，输出 `5kW inverter inverter`。
2. **`(`${num}kW)(\d)` 粘连**：`12KW10度电` 必须先专门匹配成 `12kW / 10kWh`，再走通用容量规则。
3. **`+` 反复叠加**：token 的 repl 返回 `' + '` 后，尾部会剩 `" + "` 或 `"( + )"`，组装完必须收尾清洗：
   ```python
   line = re.sub(r'\s*\+\s*(?=\+|$)', ' ', line)
   line = re.sub(r'\(\s*\+\s*', '(', line);  line = re.sub(r'\s*\+\s*\)', ')', line)
   line = line.strip('+ ()').strip()
   ```
4. **括号里的 AC 电压会被吞**：`(5.5KW逆变器AC220V)` 要在清洗阶段整体吃掉（`re.sub(...AC(\d+)V\)` → 删），只保留 `EU-standard inverter`，否则残留 `(AC`。

区域版本词：`欧标/欧版/美标/美版` → `EU standard / EU version / US standard / US version`；`逆变器欧标220V` 这类组合要先整体换再换单字。

规格描述类（光伏配置）要处理这些碎词：
`片620W太阳能板`→`x 620W panels`、`单路N串`→`single string of N`、`2并5串`→`2 parallel strings of 5`、`2路N串`→`2 strings of N`、`或`→`or`、`安装`→删（英文里是废话）。
**顺序有讲究**：先换 `2并5串`/`2路N串` 这类长串，再换 `单路N串`，最后换 `X片…`，否则长串被短串吃掉。

### 3. 从零重建工作簿

```python
wb = openpyxl.Workbook(); ws = wb.active
# 标题行（1行）→ 表头（2~3行，双层）→ 数据（每组 N 行）→ Notes
```

双层表头写法（分组列）：
```python
for c, t in single.items():                 # 不分组列
    ws.merge_cells(start_row=2, start_column=c, end_row=3, end_column=c)
    ws.cell(row=2, column=c, value=t)
ws.merge_cells('G2:I2'); ws['G2'] = 'Packing Size (cm)'   # 父表头
ws['G3'], ws['H3'], ws['I3'] = 'L', 'W', 'H'              # 子表头
```
⚠️ 合并单元格**只能写左上角**，`ws['K2']=None` 会报 read-only。

数据组：先写值 → 再对组级列 `merge_cells(row, row+n-1)` → 最后统一刷 border/font/fill。

### 4. 序号补全（体验加分项）

原表常出现「扩展型号」没有序号（如 8.5kWh、17kWh 那两行留空），客户看着像漏了。补成 `2.1`、`4.1`：

```python
seq = src.cell(row=sr, column=1).value
if seq is None:
    seq = str(last_seq) + '.1'
else:
    seq = str(seq); last_seq = src.cell(row=sr, column=1).value
```

### 5. Notes 区（必须有）

原表没有也要补，这是外贸报价单的标配：
```
Notes:
1. All models are All-in-One units: inverter + LiFePO4 battery integrated in one cabinet.
2. Solar panels are NOT included in the unit price; the ... column shows the recommended matching quantity.
3. Packing size / weight / volume are per 1 set packed in one wooden case.
4. Specification subject to change without prior notice for product improvement.
```

### 6. 校验（两层，缺一不可）

**层一：零中文残留 + 结构自检**
```python
bad = [(c.coordinate, c.value) for row in ws.iter_rows() for c in row
       if isinstance(c.value, str) and re.search(r'[\u4e00-\u9fff]', c.value)]
print('chinese leftovers:', bad)     # 必须 == []
```
⚠️ 这个检查会抓到**英文里夹的中文连接词**（`单 string of 5 或 single...`），比肉眼看可靠得多。本次就是靠它发现 `或` 没翻译、`安装` 没删。

**层二：视觉验收（自绘 PNG）**
服务器无 libreoffice，用两段式：
1. `/usr/bin/python3` 把 sheet 导出成 json（值 + bold + fill + align + merged + widths + row heights）
2. `/opt/miniconda3/bin/python`（有 PIL）读 json 按合并区间画图，输出 PNG
3. `vision_analyze` 问三个具体问题：**文字有没有压边框/被裁切？序号列对不对？有没有中文？**

自绘渲染器关键点（否则预览比实际难看很多）：
- 列宽 `width * 7.2 * SCALE`，行高读 `ws.row_dimensions[r].height * SCALE`
- 字号 `max(9, font_size * SCALE * 1.05)`，行距 `fs * 1.4`
- 合并区只画左上角格子的内容，但边框要画整个矩形区域
- 字体用 `/root/.hermes/fonts/Poppins-Regular.ttf` / `Poppins-SemiBold.ttf`
- `dr.textlength()` 做 word wrap，`align=='left'` 左对齐否则居中

**完整可用脚本见 `scripts/render_preview.py`**（含 dump 逻辑说明，直接复制改路径就能跑）。

## 产品图片列（最容易漏的一环）

⚠️ **`ws._images` 返回 0 不代表原表没图。** WPS/Excel 的「嵌入单元格」图片存在 `xl/media/`，openpyxl 完全不识别 —— 上一版就是因为信了 `len(ws._images)==0` 而把图全漏了，被用户质问「图片去哪了」。

### A. 先无条件解包查图

```bash
mkdir -p /tmp/xl && cd /tmp/xl && rm -rf * && unzip -o "原文件.xlsx" > /dev/null
ls -la xl/media/ 2>/dev/null          # 有没有图看这里，不看 _images
```

拿锚点位置（注意默认命名空间可能没有 `xdr:` 前缀，正则写成不带前缀的形式更稳）：

```bash
/opt/miniconda3/bin/python -c "
import re
d = open('xl/drawings/drawing1.xml').read()
for b in re.findall(r'<oneCellAnchor>.*?</oneCellAnchor>|<twoCellAnchor.*?</twoCellAnchor>', d, re.S):
    rid = re.search(r'r:embed=\"(rId\d+)\"', b).group(1)
    row = re.search(r'<row>(\d+)</row>', b)
    print(rid, 'row(0-based)', row.group(1) if row else '?')
print(open('xl/drawings/_rels/drawing1.xml.rels').read())
"
```
`rIdN` ↔ `imageN.png` 一般同序（以 rels 文件为准）。

### B. 插回新表：必须显式给 ext，否则 Excel 里图不显示

```python
from openpyxl.drawing.image import Image as XLImage
from openpyxl.drawing.spreadsheet_drawing import OneCellAnchor, AnchorMarker
from openpyxl.drawing.xdr import XDRPositiveSize2D

img = XLImage('/tmp/xl/xl/media/image1.png')
img.width, img.height = w_px, h_px          # 缩放后的像素尺寸
img.anchor = OneCellAnchor(
    _from=AnchorMarker(col=1, colOff=off_x*9525, row=row-1, rowOff=off_y*9525),
    ext=XDRPositiveSize2D(int(w_px*9525), int(h_px*9525)),   # ← 少了这个 ext 就是 0 尺寸
)
ws.add_image(img)
```
**只传字符串锚点 `ws.add_image(img,'B4')` 不会带 ext**，图片等于 0×0，打开看不见。必须自己构造 `OneCellAnchor` + `XDRPositiveSize2D`。

### C. 缩放规则

- 按产品组高度等比缩放：`scale = min(max_w / img.width, max_h / img.height)`，`max_w≈80px`、`max_h = 组高 - 10`
- 水平居中：`off_x = (col_b_px - w_px) // 2`；锚到**每组第一行**
- 多型号共用同一张原图是正常的（原表就这么存），照搬复用，不要自己造图
- 图列宽 10 左右就够（80px 图 + 留白），设太宽会显得空洞

### D. 验收

```python
for im in ws._images:
    a = im.anchor
    print(a._from.row+1, a._from.col+1, round(a.ext.width/9525), 'x', round(a.ext.height/9525))
# ext 出现 0 或 0x0 → 没生效，回去检查 XDRPositiveSize2D
```
渲染预览时也读 `emu_w/emu_h`，若为 0 就是同一处 bug（自己画的预览会画出细横线而不是图）。

### E. 环境依赖

`XLImage` 需要 **openpyxl 和 Pillow 在同一个解释器**。本机 `/usr/bin/python3` 是 3.6（有 openpyxl 无 PIL），`/opt/miniconda3/bin/python` 有 PIL —— 给 conda 那份装了 openpyxl：

```bash
# pip 直连卡死时走代理，下 wheel 再本地装（文件名必须保持完整 PEP425 格式，否则报 not a valid wheel filename）
export https_proxy=http://127.0.0.1:10809 http_proxy=http://127.0.0.1:10809
curl -sL -o openpyxl-3.1.5-py2.py3-none-any.whl "<pypi wheel url>"
curl -sL -o et_xmlfile-2.0.0-py3-none-any.whl "<pypi wheel url>"   # openpyxl 的唯一依赖
/opt/miniconda3/bin/pip install --no-deps openpyxl-3.1.5-py2.py3-none-any.whl et_xmlfile-2.0.0-py3-none-any.whl
```
装完之后 **xlsx 读写和 PNG 渲染都统一用 `/opt/miniconda3/bin/python`**，不再需要两段式 json 传递。

### 7. 交付时主动提的三件事

1. **价格列**：「原表没有价格列，要不要加 Unit Price (USD) 空列 / EXW·FOB 报价区？」
2. **产品图**：「产品图片列是空的，有图发我塞进去」
3. **PDF 版**：「要不要导一份 PDF？（本机没有 libreoffice，需装或另想办法）」

## 版式默认值（本次验收通过的一套）

| 项 | 值 |
|---|---|
| 字体 | Arial 9（标题 15 加粗白字，深蓝底 `1F3864`） |
| 表头 | 9 加粗，浅蓝底 `D9E1F2`，居中换行 |
| 隔行 | 奇数产品组淡灰底 `F2F2F2` |
| 列宽 | 规格列 54、产品名 28、型号 19、组件 15、包装/重量/体积各 8~11、配置列 33 |
| 行高 | 组首行 78、其余 92（规格 6 行文本够放） |
| 其他 | `freeze_panes='A4'`、`showGridLines=False`、A4 横向、`fitToWidth=1`、`fitToHeight=0` |

## 后续一步：把英文 xlsx 搬进 Google Sheet（用户接着说「搞到 googlesheet 里面去」）

实测（7 个储能报价表）：**图片是做不进单元格的**，不要在 `=IMAGE()` 上浪费时间。

- 本机出口 IP 被 Google 判为非桌面环境，`=IMAGE("https://...")` **一律返回 `#REF!`**，用户在自己电脑上打开也清不掉（错误已经烘焙进单元格）
- 试过 imgur / catbox / litterbox / tmpfiles 四个图床，全部 `#REF!` → 不是图床问题，是 Sheets 拒绝公式
- **可行方案**：Photo 列写成超链接 `View 1` / `View 2`（`=HYPERLINK(url,"View 1")` 或单元格 hyperlink 属性），点开新标签看图；价格/规格/合并/列宽/行高/冻结表头全部正常复刻
- 想真图：① 让用户把 Sheet 导出 xlsx 自己插图；② 或给 Service Account 打开 Google Drive API，直接上传**原生 Google Sheet**（`application/vnd.google-apps.spreadsheet` + 转换），图片是浮层真图
- 图床注意：litterbox/catbox 是**临时站（72h 过期）**，imgur 匿名上传（公开 Client-ID）才长期；uguuguu/uguu.se 是负载均衡临时域名，写完立刻失效，别用
- 多 tab 写入用 gspread `batch_update` 时**一条失败整批回滚** → 改逐条提交 + 跳过失败项，最后回读验证每个 tab 的行列数

## 常见坑速查

| 现象 | 原因 | 修法 |
|---|---|---|
| 表头中文出现在数据行 | 猜错表头行号 | 先 dump 前 6 行确认 |
| 序号 4 出现两次 | `list.index(tuple)` 在重复 tuple 上返回首个索引（zebra 判定用了 index） | 用 `enumerate` 的 `gi` |
| 合并区报 read-only | 往 MergedCell 写值 | 只写左上角 |
| 删行后整体错位 | `delete_rows` 不同步 merged ranges | 从零重建，别删 |
| `5KWInverter` 粘连 | 中文词条删掉后没补空格 | `re.sub(r'\s*\+\s*',' + ',t)` |
| 规范列残留「或」「安装」 | 逐个 replace 漏了 | 靠中文残留自检扫出来 |
| `ModuleNotFoundError: PIL` | 系统 python 没装，conda 有 | 渲染走 `/opt/miniconda3/bin/python`，xlsx 读写走 `/usr/bin/python3` |
| `soffice: command not found` | 服务器没装 libreoffice | 自绘 PNG 预览，或提示用户另行导出 |
| `ws._images` 为 0 但原表明明有图 | 图是「嵌入单元格」存在 `xl/media/`，openpyxl 不识 | 解包 unzip 看 `xl/media/`，见「产品图片列」一节 |
| 新表里图片不显示 / 预览画出细横线 | `add_image` 只传字符串锚点，`ext` 为 0 | 手工构造 `OneCellAnchor(ext=XDRPositiveSize2D(...))` |
| `not a valid wheel filename` | wheel 被重命名过 | 保持 `pkg-ver-py2.py3-none-any.whl` 原样 |
| 图片漏了交付被用户质问 | 设了空的 Photo 列却没填图，也没主动说明 | 交付前必查 `xl/media/`；提图时明确说「原表无图」或「已嵌入 N 张」 |
| 输出 `5kW inverter inverter` / `1005Wh battery battery` | 占位符被提前替换，token 正则二次命中 | 统一占位符（INVX/BATX）后再跑正则 |
| 产品名半中半英 | 产品名走了通用词典 | 独立 `tr_product()` 且在 `translate_cell` 里最优先 |
| 标题残留 `机架式 Series储能电池` | `系列` 前有数字判断把它带偏 | `系列` 无数字时走「纯系列名」分支，整体替换 MODEL_WORDS 再补 ` Series` |
| 长多行规格栏整段没翻（`1、输出功率：…`） | 顿号编号行没进词表 | 加 `1、`→`1. ` 预处理 + `输出功率/电压/最大充电电流…` 长尾词条 |

## 批量场景（一次 5~10 个报价表）

用户常一次性丢一整个产品线（本次 7 个：逆变器/一体机/机架电池/铅改锂/便携电源…）。做法：

1. 先写 `build.py <src> <out>` 单文件转换器，再用脚本批量跑，**每个文件打印「图片已放置/总数」**
2. 质量闸门只有一条：`CN = re.compile(r'[\u4e00-\u9fff]')` 扫全表，**必须为 0**。逐文件打印 `!!CN 坐标 值` 方便定位
3. 迭代方式：写 `try.py` 只打印「翻译后仍含中文的 value」共 N 条 → 补词条 → 重跑，直到 N=0。**不要靠肉眼看 dump**
4. 交付前把 dump 结果按 sheet 分组过一遍，专看**粘连连词**（`A Series5kWh`、`inverter(`、残留 `、`），这类不含中文的错扫不出来
5. **价格一律保留原币种原值**，交付时主动问一句「要不要加 USD 汇率列/改 FOB」——用户是外贸操盘手，会自己换算
