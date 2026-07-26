#!/usr/bin/env python3
"""
爱马仕包包价格查询脚本 - 增强版
支持更多查询条件和信息解析
"""

import csv
import sys
import requests
import argparse
import json
from typing import List, Dict, Optional, Any
import io

# 价格表格链接
PRICE_SHEET_URL = "https://docs.google.com/spreadsheets/d/1McVsajquSrE6JzavdxQGwb04UrMB33iFYdJU54k9QDw/export?format=csv"

def fetch_price_data_enhanced() -> List[Dict]:
    """从Google Sheets获取价格数据 - 增强版，解析更多列"""
    try:
        response = requests.get(PRICE_SHEET_URL, allow_redirects=True, timeout=10)
        response.raise_for_status()
        
        # 解析CSV数据
        content = response.content.decode('utf-8')
        
        # 使用csv模块解析
        reader = csv.reader(io.StringIO(content))
        
        # 获取标题行
        headers = next(reader)
        
        # 处理数据
        data = []
        for row_num, row in enumerate(reader, 2):
            if not row or not row[0]:  # 跳过空行
                continue
                
            # 基础信息
            item = {
                '品类': row[0] if len(row) > 0 else '',
                'Style': row[1] if len(row) > 1 else '',
                'Leather': row[2] if len(row) > 2 else '',
                'Price$': row[3] if len(row) > 3 else '',
                '行号': str(row_num)
            }
            
            # 解析额外信息（第5列及以后）
            extra_info = []
            for i in range(4, len(row)):
                if row[i] and row[i].strip():
                    extra_info.append(row[i].strip())
            
            if extra_info:
                item['额外信息'] = extra_info
                
                # 尝试识别常见信息
                for info in extra_info:
                    info_lower = info.lower()
                    
                    # 皮革类型
                    if any(leather in info_lower for leather in ['epsom', 'togo', 'swift', 'box', 'barenia', 'clemence', 'lizard', 'crocodile', 'ostrich', 'himalaya']):
                        if '识别皮革' not in item:
                            item['识别皮革'] = info
                    
                    # 颜色
                    if any(color in info_lower for color in ['grey', 'gray', '灰', '黑', '白', '棕', '红', '蓝', '绿', '金', '银', '粉', '黄', '橙', '紫']):
                        if '识别颜色' not in item:
                            item['识别颜色'] = info
                    
                    # 五金
                    if any(hardware in info_lower for hardware in ['gold', 'silver', 'palladium', '金', '银', '玫瑰金', 'goldware', 'silverware']):
                        if '识别五金' not in item:
                            item['识别五金'] = info
            
            data.append(item)
            
        return data
    except requests.exceptions.RequestException as e:
        print(f"网络错误: {e}", file=sys.stderr)
        return []
    except Exception as e:
        print(f"解析数据失败: {e}", file=sys.stderr)
        return []

def search_bag_enhanced(model: Optional[str] = None, leather: Optional[str] = None, 
                       color: Optional[str] = None, hardware: Optional[str] = None,
                       min_price: Optional[float] = None, max_price: Optional[float] = None,
                       filter_text: Optional[str] = None) -> List[Dict]:
    """增强版搜索包包信息"""
    data = fetch_price_data_enhanced()
    
    if not data:
        return []
    
    results = []
    
    for item in data:
        # 检查型号匹配
        model_match = True
        if model:
            model_lower = model.lower()
            model_match = False
            
            # 检查品类列
            if '品类' in item and model_lower in item['品类'].lower():
                model_match = True
            # 检查Style列
            elif 'Style' in item and model_lower in item['Style'].lower():
                model_match = True
        
        if not model_match:
            continue
            
        # 检查皮革类型匹配
        leather_match = True
        if leather:
            leather_lower = leather.lower()
            leather_match = False
            
            # 检查主要皮革列
            if 'Leather' in item and leather_lower in item['Leather'].lower():
                leather_match = True
            # 检查识别皮革
            elif '识别皮革' in item and leather_lower in item['识别皮革'].lower():
                leather_match = True
            # 在额外信息中搜索
            elif '额外信息' in item:
                for info in item['额外信息']:
                    if leather_lower in info.lower():
                        leather_match = True
                        break
        
        if not leather_match:
            continue
            
        # 检查颜色匹配
        color_match = True
        if color:
            color_lower = color.lower()
            color_match = False
            
            # 检查识别颜色
            if '识别颜色' in item and color_lower in item['识别颜色'].lower():
                color_match = True
            # 在额外信息中搜索
            elif '额外信息' in item:
                for info in item['额外信息']:
                    if color_lower in info.lower():
                        color_match = True
                        break
        
        if not color_match:
            continue
            
        # 检查五金匹配
        hardware_match = True
        if hardware:
            hardware_lower = hardware.lower()
            hardware_match = False
            
            # 检查识别五金
            if '识别五金' in item and hardware_lower in item['识别五金'].lower():
                hardware_match = True
            # 在额外信息中搜索
            elif '额外信息' in item:
                for info in item['额外信息']:
                    if hardware_lower in info.lower():
                        hardware_match = True
                        break
        
        if not hardware_match:
            continue
            
        # 检查价格范围
        price_match = True
        if min_price is not None or max_price is not None:
            try:
                price_str = item.get('Price$', '0').replace('$', '').replace(',', '').strip()
                if price_str:
                    price = float(price_str)
                    
                    if min_price is not None and price < min_price:
                        price_match = False
                    if max_price is not None and price > max_price:
                        price_match = False
                else:
                    price_match = False
            except ValueError:
                price_match = False
        
        if not price_match:
            continue
            
        # 检查过滤文本
        filter_match = True
        if filter_text:
            filter_lower = filter_text.lower()
            filter_match = False
            
            # 在所有字段中搜索
            for key, value in item.items():
                if key != '行号' and filter_lower in str(value).lower():
                    filter_match = True
                    break
        
        if filter_match:
            results.append(item)
    
    return results

def print_results_enhanced(results: List[Dict], output_format: str = 'text'):
    """增强版打印搜索结果"""
    if not results:
        print("未找到匹配的包包信息")
        return
    
    if output_format == 'json':
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return
    
    # 文本格式输出
    print(f"找到 {len(results)} 个匹配结果:")
    print("=" * 100)
    
    for i, item in enumerate(results, 1):
        print(f"\n{i}. 型号: {item.get('品类', 'N/A')}")
        print(f"   英文名: {item.get('Style', 'N/A')}")
        print(f"   皮革类型: {item.get('Leather', 'N/A')}")
        print(f"   价格: ${item.get('Price$', 'N/A')}")
        
        # 显示额外信息
        if '识别皮革' in item:
            print(f"   识别皮革: {item['识别皮革']}")
        if '识别颜色' in item:
            print(f"   识别颜色: {item['识别颜色']}")
        if '识别五金' in item:
            print(f"   识别五金: {item['识别五金']}")
        if '额外信息' in item:
            print(f"   额外信息: {', '.join(item['额外信息'])}")
    
    print("=" * 100)

def main():
    """主函数"""
    parser = argparse.ArgumentParser(description='查询爱马仕包包价格信息 - 增强版')
    parser.add_argument('--model', '-m', help='包包型号（中英文均可）')
    parser.add_argument('--leather', '-l', help='皮革类型')
    parser.add_argument('--color', '-c', help='颜色')
    parser.add_argument('--hardware', '-hw', help='五金类型')
    parser.add_argument('--min-price', type=float, help='最低价格（美元）')
    parser.add_argument('--max-price', type=float, help='最高价格（美元）')
    parser.add_argument('--list', action='store_true', help='列出所有包包')
    parser.add_argument('--filter', help='过滤文本（在所有字段中搜索）')
    parser.add_argument('--format', choices=['text', 'json'], default='text', help='输出格式')
    parser.add_argument('--verbose', '-v', action='store_true', help='详细模式')
    
    args = parser.parse_args()
    
    if args.verbose:
        print("正在从Google Sheets获取价格数据...")
    
    if args.list:
        # 列出模式
        results = search_bag_enhanced(filter_text=args.filter, 
                                     min_price=args.min_price, 
                                     max_price=args.max_price)
    elif args.model:
        # 搜索模式
        results = search_bag_enhanced(model=args.model, 
                                     leather=args.leather,
                                     color=args.color,
                                     hardware=args.hardware,
                                     min_price=args.min_price,
                                     max_price=args.max_price,
                                     filter_text=args.filter)
    else:
        parser.print_help()
        return
    
    print_results_enhanced(results, args.format)

if __name__ == "__main__":
    main()