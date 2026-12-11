"""把 xlsx 某 sheet 渲染成 PNG 预览（服务器无 libreoffice 时的视觉验收手段）。

用法（两段式，因为 openpyxl 和 PIL 在不同解释器里）：

  1) /usr/bin/python3 dump_sheet.py  # 导出 sheet_dump.json
  2) /opt/miniconda3/bin/python render_preview.py  # 出 preview.png
  3) 用 vision_analyze 问：文字有没有压边框/被裁切？序号列对不对？有没有中文？

dump_sheet.py 的核心逻辑（直接内联即可，无需单独文件）:

    import openpyxl, json
    wb = openpyxl.load_workbook('目标.xlsx')
    ws = wb.active
    data = []
    for r in range(1, ws.max_row + 1):
        row = []
        for c in range(1, ws.max_column + 1):
            cell = ws.cell(r, c)
            row.append({'v': cell.value,
                        'bold': bool(cell.font.bold),
                        'size': cell.font.size or 9,
                        'fill': cell.fill.fgColor.rgb if cell.fill and cell.fill.fill_type else None,
                        'wrap': bool(cell.alignment.wrap_text),
                        'align': cell.alignment.horizontal})
        data.append(row)
    json.dump({'data': data,
               'merged': [str(m) for m in ws.merged_cells.ranges],
               'widths': {k: v.width for k, v in ws.column_dimensions.items()},
               'heights': {str(k): v.height for k, v in ws.row_dimensions.items() if v.height}},
              open('sheet_dump.json', 'w'))
"""
import json
import re
from PIL import Image, ImageDraw, ImageFont

DUMP = '/root/.hermes/work/sheet_dump.json'
OUT = '/root/.hermes/work/preview.png'
FONT = '/root/.hermes/fonts/Poppins-Regular.ttf'
FONTB = '/root/.hermes/fonts/Poppins-SemiBold.ttf'
SCALE = 1.7

d = json.load(open(DUMP))
data, merged, widths = d['data'], d['merged'], d['widths']
heights = d.get('heights', {})
NCOL = len(data[0])


def parse_range(s):
    """'A4:N6' -> (r1, c1, r2, c2)，全部 0-indexed"""
    def cs(ref):
        m = re.match(r'([A-Z]+)(\d+)', ref)
        col, row = m.group(1), int(m.group(2))
        n = 0
        for ch in col:
            n = n * 26 + (ord(ch) - 64)
        return n - 1, row - 1
    a, b = s.split(':')
    c1, r1 = cs(a)
    c2, r2 = cs(b)
    return r1, c1, r2, c2


colw = [int(widths.get(chr(65 + i), 11) * 7.2 * SCALE) for i in range(NCOL)]
rowh = []
for r in range(len(data)):
    h = heights.get(str(r + 1))
    if h is None:
        h = 26 if r < 3 else 60
    rowh.append(int(h * SCALE))

# 合并区映射：左上角 -> (r2,c2)；从属格 -> None（跳过不画内容）
M = {}
for s in merged:
    r1, c1, r2, c2 = parse_range(s)
    M[(r1, c1)] = (r2, c2)
    for r in range(r1, r2 + 1):
        for c in range(c1, c2 + 1):
            if (r, c) != (r1, c1):
                M[(r, c)] = None

W = sum(colw) + 2
H = sum(rowh) + 2
img = Image.new('RGB', (W, H), 'white')
dr = ImageDraw.Draw(img)


def xpos(c):
    return sum(colw[:c]) + 1


def ypos(r):
    return sum(rowh[:r]) + 1


def wrap_text(text, font, maxw):
    lines = []
    for para in str(text).split('\n'):
        cur = ''
        for w in para.split(' '):
            t = (cur + ' ' + w).strip()
            if dr.textlength(t, font=font) <= maxw or not cur:
                cur = t
            else:
                lines.append(cur)
                cur = w
        lines.append(cur)
    return lines


for r in range(len(data)):
    for c in range(NCOL):
        cell = data[r][c]
        key = (r, c)
        if key in M:
            if M[key] is None:
                continue
            r2, c2 = M[key]
        else:
            r2, c2 = r, c
        x1, x2 = xpos(c), xpos(c2) + colw[c2]
        y1, y2 = ypos(r), ypos(r2) + rowh[r2]

        fill = cell.get('fill')
        if fill and fill not in ('00000000', 'FFFFFFFF'):
            col = '#' + fill[2:] if len(fill) == 8 else '#FFFFFF'
            dr.rectangle([x1, y1, x2 - 1, y2 - 1], fill=col)
        dr.rectangle([x1, y1, x2 - 1, y2 - 1], outline='#808080', width=1)

        v = cell['v']
        if v is None:
            continue
        fs = int(max(9, (cell['size'] or 9) * SCALE * 1.05))
        f = ImageFont.truetype(FONTB if cell['bold'] else FONT, fs)
        lines = wrap_text(v, f, (x2 - x1) - 14)
        lh = fs * 1.4
        ty = y1 + ((y2 - y1) - len(lines) * lh) / 2 + 2
        al = cell.get('align') or 'center'
        for ln in lines:
            tw = dr.textlength(ln, font=f)
            tx = x1 + 7 if al == 'left' else x1 + ((x2 - x1) - tw) / 2
            dr.text((tx, ty), ln, font=f, fill='#1a1a1a')
            ty += lh

img.save(OUT)
print('saved', OUT, img.size)
