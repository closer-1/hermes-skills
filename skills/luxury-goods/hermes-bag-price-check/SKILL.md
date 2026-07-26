---
name: hermes-bag-price-check
description: 查询爱马仕包包价格信息 - 从Google Sheets获取实时价格数据
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [hermes, bag, price, luxury, google-sheets]
    homepage: https://github.com/NousResearch/hermes-agent
    related_skills: [hermes-bag-expertise-learning]
---

# 爱马仕包包价格查询

从Google Sheets表格实时查询爱马仕包包价格信息。支持按型号、皮革类型搜索。

## 功能特点

1. **实时价格查询** - 从Google Sheets获取最新价格
2. **多条件搜索** - 支持按型号、皮革类型组合搜索
3. **中英文支持** - 支持中文和英文型号搜索
4. **简单易用** - 一行命令即可查询

## 使用方法

### 基本查询
```bash
# 查询Birkin 25所有款式
hermes-bag-price-check --model "birkin25"

# 查询Kelly 25 Togo皮革
hermes-bag-price-check --model "kelly25" --leather "togo"

# 使用中文查询
hermes-bag-price-check --model "凯利25"
hermes-bag-price-check --model "铂金25" --leather "togo"
```

### 增强版查询
```bash
# 使用增强版脚本查询（支持颜色、五金等条件）
python scripts/query_bag_price_enhanced.py --model "BK25" --leather "togo" --color "grey" --hardware "gold"

# 列出所有包含特定信息的包包
python scripts/query_bag_price_enhanced.py --list --filter "box"

# 详细模式查看解析的额外信息
python scripts/query_bag_price_enhanced.py --model "BK25" --verbose
```

## 脚本文件

本skill包含以下脚本：
- `scripts/query_bag_price.py` - 基础查询脚本
- `scripts/query_bag_price_enhanced.py` - 增强版查询脚本（支持颜色、五金等更多条件）

## 数据源

价格数据来自Google Sheets公开表格：
- 表格ID: `1McVsajquSrE6JzavdxQGwb04UrMB33iFYdJU54k9QDw`
- 公开访问链接: https://docs.google.com/spreadsheets/d/1McVsajquSrE6JzavdxQGwb04UrMB33iFYdJU54k9QDw/export?format=csv

## 表格结构

表格包含以下列：
1. `品类` - 中文型号名称
2. `Style` - 英文型号名称  
3. `Leather` - 皮革类型
4. `Price$` - 价格（美元）

## 示例输出

```
搜索: 型号='BK25', 皮革类型='togo'
找到 1 个匹配结果:
================================================================================

1. 型号: BK25
   英文名: Birkin-25
   皮革类型: EP-TOGO
   价格: $1280
================================================================================
```

## 更新数据

如需更新价格数据，请修改Google Sheets表格，本skill会自动获取最新数据。

## Web UI Integration

For users who prefer a web interface, a Flask-based web UI is available:

### Start Web UI
```bash
# Create web UI directory structure
mkdir -p webui/{templates,static}

# Create the web UI script
cat > webui/app.py << 'EOF'
from flask import Flask, render_template, request, jsonify
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + '/..')
from scripts.query_bag_price_enhanced import fetch_price_data_enhanced, search_bag_enhanced

app = Flask(__name__, 
           static_folder='static',
           template_folder='templates')

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/api/search')
def api_search():
    model = request.args.get('model', '').strip()
    leather = request.args.get('leather', '').strip()
    color = request.args.get('color', '').strip()
    hardware = request.args.get('hardware', '').strip()
    
    results = search_bag_enhanced(model=model if model else None,
                                 leather=leather if leather else None,
                                 color=color if color else None,
                                 hardware=hardware if hardware else None)
    
    return jsonify({
        'success': True,
        'count': len(results),
        'results': results
    })

@app.route('/api/all')
def api_all():
    data = fetch_price_data_enhanced()
    return jsonify({
        'success': True,
        'count': len(data),
        'data': data
    })

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=8080, debug=True)
EOF

# Install Flask if not already installed
pip install flask

# Run the web UI
cd webui && python app.py
```

### Access Web UI
Open browser to: `http://localhost:8080`

The web UI provides:
- Search interface with model, leather, color, hardware filters
- Real-time results display
- Card-based layout for easy viewing
- Responsive design for mobile devices