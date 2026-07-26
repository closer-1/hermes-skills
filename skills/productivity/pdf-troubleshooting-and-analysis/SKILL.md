---
name: pdf-troubleshooting-and-analysis
description: 系统化诊断和分析PDF文件的方法，特别适用于环境限制或图像PDF的情况。包含PDF类型识别、环境检查、备用提取方法和问题解决流程。
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [PDF, Troubleshooting, Documents, Analysis, OCR]
    related_skills: [ocr-and-documents]
---

# PDF故障排除与分析

当标准PDF提取方法失败时使用此技能，特别是：
- 环境缺少PDF处理工具
- PDF是图像/扫描格式
- 需要快速诊断PDF类型和内容
- 标准库安装失败

## 第1步：快速PDF诊断

### 基本文件检查
```bash
# 检查文件类型和大小
file downloaded_file
ls -lh downloaded_file

# 检查PDF签名和版本
head -c 1000 downloaded_file | strings | head -5
```

### Python快速分析脚本
```python
import re
import os

def analyze_pdf_basic(filename):
    """快速分析PDF文件基本信息"""
    with open(filename, 'rb') as f:
        data = f.read(5000)
        
        # 检查PDF签名
        if data[:4] != b'%PDF':
            return "Not a valid PDF file"
        
        # 查找版本号
        version_match = re.search(b'%PDF-(\\d+\\.\\d+)', data)
        version = version_match.group(1).decode() if version_match else "Unknown"
        
        # 检查文件大小
        size = os.path.getsize(filename)
        
        # 检查是否是图像PDF
        is_image = b'/Subtype\\s*/Image' in data or b'/XObject' in data
        
        # 查找页数
        page_count = len(re.findall(b'/Type\\s*/Page', data))
        
        return {
            "version": version,
            "size_mb": size / 1024 / 1024,
            "is_image_pdf": is_image,
            "page_objects": page_count
        }
```

## 第2步：环境检查

### 检查可用工具
```bash
# 检查PDF处理工具
which pdftotext || echo "pdftotext not available"
which qpdf || echo "qpdf not available"
python3 -c "import pymupdf; print('pymupdf available')" 2>/dev/null || echo "pymupdf not available"
```

### 包管理器检测
```bash
# 检测系统包管理器
if command -v apt-get &> /dev/null; then
    echo "System uses apt (Debian/Ubuntu)"
elif command -v yum &> /dev/null; then
    echo "System uses yum (RHEL/CentOS)"
elif command -v dnf &> /dev/null; then
    echo "System uses dnf (Fedora)"
elif command -v apk &> /dev/null; then
    echo "System uses apk (Alpine)"
else
    echo "Unknown package manager"
fi
```

## 第3步：备用提取方法

### 方法A：使用strings提取文本（快速但有限）
```bash
# 提取所有可读文本
strings downloaded_file | grep -E "[[:alpha:]]{4,}" | head -50

# 搜索特定关键词
strings downloaded_file | grep -i "keyword1\|keyword2\|中文" | head -20
```

### 方法B：下载并尝试基本分析
```bash
# 从Google Drive下载
curl -L "https://drive.google.com/uc?export=download&id=FILE_ID" -o downloaded_file

# 检查元数据
strings downloaded_file | grep -i "title\|subject\|author\|creator\|producer" | head -10
```

### 方法C：手动PDF结构分析
```python
import struct
import re

def extract_pdf_metadata(filename):
    """手动提取PDF元数据"""
    findings = []
    with open(filename, 'rb') as f:
        # 读取前100KB进行分析
        content = f.read(100000)
        
        # 查找文档信息字典
        info_patterns = [
            (b'/Title\\s*\\((.*?)\\)', 'Title'),
            (b'/Author\\s*\\((.*?)\\)', 'Author'),
            (b'/Subject\\s*\\((.*?)\\)', 'Subject'),
            (b'/Keywords\\s*\\((.*?)\\)', 'Keywords'),
            (b'/Creator\\s*\\((.*?)\\)', 'Creator'),
            (b'/Producer\\s*\\((.*?)\\)', 'Producer'),
        ]
        
        for pattern, name in info_patterns:
            matches = re.findall(pattern, content)
            if matches:
                try:
                    findings.append(f"{name}: {matches[-1].decode('latin-1')}")
                except:
                    pass
        
        # 检查图像标记
        if b'/Subtype\\s*/Image' in content:
            findings.append("Contains images")
        
        # 检查XObject（通常表示图像或表单）
        if b'/XObject' in content:
            findings.append("Contains XObjects (likely images)")
    
    return findings
```

## 第4步：问题分类与解决

### 情况1：图像/扫描PDF
**特征**：
- `/Subtype /Image` 或 `/XObject` 在文件中
- 文件较大但提取文本很少
- strings命令显示Adobe Photoshop等创建工具

**建议**：
1. 告知用户需要OCR处理
2. 建议使用在线OCR工具
3. 如果可能，安装OCR工具（tesseract）

### 情况2：环境缺少工具
**特征**：
- pdftotext、qpdf、pymupdf等工具不可用
- 包管理器安装失败或超时

**建议**：
1. 使用备用方法（strings、基本分析）
2. 提供文件基本信息给用户
3. 建议用户提供文件内容描述

### 情况3：加密或受保护PDF
**特征**：
- `/Encrypt` 在文件中
- 提取时出现权限错误

**建议**：
1. 告知用户PDF受保护
2. 请求用户提供密码或未加密版本

## 第5步：用户沟通模板

### 当无法提取文本时
```
我分析了这个PDF文件，发现它是一个图像PDF（由Adobe Photoshop创建），大小为X MB，包含Y页。

由于这是一个图像/扫描文档，需要OCR（光学字符识别）工具来提取文本。当前环境缺少必要的OCR工具。

建议：
1. 您可以使用在线OCR工具（如Google Drive的OCR功能）
2. 或者您可以告诉我这个文件的大致内容，我可以基于您的描述提供帮助
3. 如果您需要，我可以尝试安装OCR工具（这可能需要一些时间）

您希望我尝试哪种方法？
```

### 当环境有限时
```
我尝试了多种方法来分析这个PDF文件，但由于系统环境限制，无法安装必要的PDF处理工具。

我已经获取到的基本信息：
- PDF版本：X.X
- 文件大小：X MB
- 文件类型：图像PDF（包含扫描/图片内容）

由于技术限制，我无法进一步提取文本内容。您可以：
1. 提供文件内容的简要描述
2. 使用其他工具先提取文本再分享
3. 或者我可以尝试其他备用方法

您希望如何继续？
```

## 最佳实践

1. **始终先尝试最简单的方法**：strings命令快速检查
2. **逐步升级复杂度**：基本分析 → 工具检查 → 备用方法
3. **明确告知限制**：当遇到技术限制时，清晰说明原因
4. **提供可行建议**：给出用户可操作的选择
5. **保存分析结果**：即使无法完全处理，也提供已发现的信息

## 注意事项

- 大文件（>50MB）可能需要特殊处理
- 某些PDF可能包含恶意内容，谨慎处理未知来源文件
- 尊重版权和隐私，不处理受保护内容
- 当用户提供敏感信息时，确保安全处理