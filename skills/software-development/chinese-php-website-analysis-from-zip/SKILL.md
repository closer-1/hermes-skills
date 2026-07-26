---
name: chinese-php-website-analysis-from-zip
title: Chinese PHP Website Analysis from Zip Archives
description: Complete workflow for extracting, analyzing, and assessing Chinese PHP websites from zip files, with special handling for Chinese filenames and ThinkPHP framework detection.
tags: [php, thinkphp, zip, analysis, chinese, security]
---

# Chinese PHP Website Analysis from Zip Archives

## When to Use
- When given a zip file containing a Chinese PHP website
- When zip extraction fails due to Chinese filename encoding issues
- When analyzing ThinkPHP or similar PHP frameworks
- When performing security assessment of PHP applications

## Prerequisites
- Basic Linux environment with Python 3
- `unzip` command available
- Read access to the zip file

## Step-by-Step Workflow

### 1. Initial File Inspection
```bash
# Check file size and type
ls -lh "文件名.zip"
file "文件名.zip"

# Try standard unzip first
unzip -l "文件名.zip" 2>&1 | head -20
```

### 2. Handle Chinese Filename Issues
If `unzip` fails with "End-of-central-directory signature not found" but `file` shows it's a valid zip:

```python
import zipfile
import os

zip_path = "文件名.zip"
extract_dir = "./extracted_website"

# Use Python's zipfile module (handles Chinese encoding better)
with zipfile.ZipFile(zip_path, 'r') as zf:
    files = zf.namelist()
    print(f"Contains {len(files)} files")
    
    # Extract with proper encoding
    zf.extractall(extract_dir)
```

### 3. Analyze Directory Structure
```python
import os

def analyze_structure(root_dir, max_depth=3):
    """Print directory tree with Chinese filename support"""
    for root, dirs, files in os.walk(root_dir):
        level = root.replace(root_dir, '').count(os.sep)
        if level <= max_depth:
            indent = ' ' * 2 * level
            print(f"{indent}{os.path.basename(root)}/")
            subindent = ' ' * 2 * (level + 1)
            for file in files[:10]:
                print(f"{subindent}{file}")
```

### 4. Identify PHP Framework
**Key files to check:**
- `composer.json` - Look for `topthink/framework` (ThinkPHP)
- `think` directory - ThinkPHP core
- `app/` directory structure
- `config/` directory with framework configs

```bash
# Check for ThinkPHP
grep -r "topthink/framework" extracted_website/ 2>/dev/null
grep -r "thinkphp" extracted_website/ -i 2>/dev/null

# Check PHP version requirement
grep -A5 -B5 '"php"' extracted_website/composer.json 2>/dev/null
```

### 5. Analyze Business Logic
**ThinkPHP-specific patterns:**
- Controllers: `app/*/controller/`
- Models: `app/*/model/`
- Views: `app/*/view/` or `public/static/`
- Routes: `route/` or `app/*/route/`

```python
# Analyze controller methods
import re

def analyze_controllers(controllers_dir):
    for controller_file in os.listdir(controllers_dir):
        if controller_file.endswith('.php'):
            with open(os.path.join(controllers_dir, controller_file), 'r', encoding='utf-8') as f:
                content = f.read()
                class_match = re.search(r'class\s+(\w+)', content)
                methods = re.findall(r'public\s+function\s+(\w+)\(', content)
                print(f"{controller_file}: {class_match.group(1) if class_match else 'Unknown'}")
                print(f"  Methods: {', '.join(methods[:5])}")
```

### 6. Security Assessment Checklist
**Critical files to review:**
1. `config/database.php` - Database credentials
2. `.env` or `.env.example` - Environment variables
3. `app/*/controller/*.php` - Business logic security
4. `public/upload/` - File upload handling
5. `config/app.php` - Application settings

**Common security issues in Chinese PHP apps:**
- Hardcoded database credentials
- Lack of input validation
- File upload without type checking
- Missing CSRF protection
- SQL injection vulnerabilities

### 7. Generate Analysis Report
Create a structured report covering:
- Technology stack
- Directory structure
- Business functions
- Security findings
- Deployment requirements

## Pitfalls and Solutions

### Pitfall 1: Zip appears corrupted but isn't
**Symptom**: `unzip -l` fails but `file` shows valid zip
**Solution**: Use Python's `zipfile` module instead of command-line `unzip`

### Pitfall 2: Chinese filename display issues
**Symptom**: Filenames show as garbled characters
**Solution**: Ensure terminal and Python use UTF-8 encoding
```python
import sys
sys.setdefaultencoding('utf-8')  # If Python 2
# Python 3 handles UTF-8 by default
```

### Pitfall 3: ThinkPHP version confusion
**Symptom**: Can't determine ThinkPHP version
**Solution**: Check multiple indicators:
1. `composer.json` for `topthink/framework` version
2. Directory structure differences between TP5 and TP6
3. Namespace usage in code

### Pitfall 4: Missing database files
**Symptom**: No `.sql` or database dump files
**Solution**: 
- Check for database config in `config/database.php`
- Look for migration files
- Search for SQL statements in code

## Verification Steps
1. ✅ All files extracted without errors
2. ✅ Directory structure makes sense for PHP app
3. ✅ Framework correctly identified
4. ✅ Key configuration files found and readable
5. ✅ Security-sensitive files located and reviewed

## Related Skills
- `troubleshoot-zip-file-extraction` - General zip file issues
- `simple-flask-webui-for-data-query` - Web UI creation for similar analysis tools
- `systematic-debugging` - General debugging approach

## Notes
- Chinese PHP applications often use specific naming conventions
- ThinkPHP is very popular in Chinese web development
- Always check for hardcoded credentials in configuration files
- Consider creating a web interface for non-technical users to view analysis results