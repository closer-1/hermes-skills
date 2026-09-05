---
name: python-version-compatibility-troubleshooting
description: Troubleshoot and resolve Python version compatibility issues in Hermes skills, particularly with type annotation syntax and module imports.
version: 1.0.0
author: Hermes Agent
license: MIT
metadata:
  hermes:
    tags: [python, compatibility, troubleshooting, version, type-annotations]
    homepage: https://github.com/NousResearch/hermes-agent
    related_skills: [google-workspace, systematic-debugging]
---

# Python Version Compatibility Troubleshooting

Guide for diagnosing and resolving Python version compatibility issues when using Hermes skills.

## Common Symptoms

1. **Type annotation syntax errors**:
   ```
   TypeError: unsupported operand type(s) for |: 'type' and 'NoneType'
   ```

2. **Module import failures**:
   ```
   ModuleNotFoundError: No module named 'hermes_constants'
   ```

3. **Syntax errors in modern Python features**:
   - Walrus operator (`:=`)
   - Match statements
   - Positional-only parameters (`/`)
   - F-strings with `=` specifier

## Diagnostic Steps

### Step 1: Check Python Version

```bash
python3 --version
python --version
```

### Step 2: Identify the Problematic File

When you see a type annotation error, trace it back to the specific file:

```bash
# Example for google-workspace skill
grep -r "|" /root/.hermes/hermes-agent/hermes_constants.py
```

### Step 3: Check Skill Requirements

Some skills have minimum Python version requirements. Check the skill documentation or source code for version requirements.

## Solutions

### Solution A: Upgrade Python (Recommended)

If possible, upgrade to Python 3.10+:

```bash
# For Ubuntu/Debian
sudo apt update
sudo apt install python3.11 python3.11-venv

# For CentOS/RHEL
sudo yum install python3.11

# For macOS with Homebrew
brew install python@3.11
```

### Solution B: Use Python 3.10+ Virtual Environment

Create a separate virtual environment with newer Python:

```bash
# Install Python 3.11 if not available
sudo apt install python3.11 python3.11-venv

# Create virtual environment
python3.11 -m venv ~/.hermes/python3.11-venv

# Activate it
source ~/.hermes/python3.11-venv/bin/activate

# Install required dependencies
pip install google-auth google-auth-oauthlib google-auth-httplib2 google-api-python-client
```

### Solution C: Patch the Source Code (Temporary Fix)

For critical issues with `|` type union syntax:

```python
# Before (Python 3.10+):
def get_optional_skills_dir(default: Path | None = None) -> Path:

# After (Python 3.6 compatible):
from typing import Optional
def get_optional_skills_dir(default: Optional[Path] = None) -> Path:
```

Apply patch:

```bash
# Create a patch file
cat > /tmp/python36_fix.patch << 'EOF'
*** Begin Patch
*** Update File: /root/.hermes/hermes-agent/hermes_constants.py
@@ context hint @@
 from pathlib import Path
+from typing import Optional, Union
 
-def get_optional_skills_dir(default: Path | None = None) -> Path:
+def get_optional_skills_dir(default: Optional[Path] = None) -> Path:
*** End Patch
EOF

# Apply the patch
cd /root/.hermes/hermes-agent
patch -p1 < /tmp/python36_fix.patch
```

### Solution D: Alternative Approaches

When a skill requires modern Python features but you're stuck with an older version:

1. **For Google Workspace/Sheets access**:
   - Export sheets as CSV and process locally
   - Use Google Sheets API with a compatible wrapper
   - Use `gws` CLI tool if available

2. **For file processing**:
   - Use built-in Hermes tools (`read_file`, `write_file`, `search_files`)
   - Avoid skills that require modern Python libraries

3. **For web scraping**:
   - Use `browser_*` tools instead of Python-based scrapers
   - Use `web_search` for simple queries

## Prevention

### For Skill Developers

1. **Specify minimum Python version** in skill metadata:
   ```yaml
   metadata:
     python_version: ">=3.10"
   ```

2. **Use backward-compatible type annotations**:
   ```python
   # Instead of:
   def func(x: int | str) -> bool:
   
   # Use:
   from typing import Union
   def func(x: Union[int, str]) -> bool:
   ```

3. **Test with multiple Python versions** before releasing skills.

### For Users

1. **Check Python version before using complex skills**:
   ```bash
   python3 --version
   ```

2. **Look for version requirements** in skill documentation.

3. **Report compatibility issues** to skill maintainers.

## Specific Skill Workarounds

### google-workspace Skill

**Problem**: Requires Python 3.10+ due to `hermes_constants` module.

**Workarounds**:

1. **Upgrade to Python 3.10+** (best solution)
2. **Use alternative Google Sheets access**:
   ```bash
   # Export as CSV and process
   curl -L "https://docs.google.com/spreadsheets/d/SHEET_ID/export?format=csv" -o sheet.csv
   cat sheet.csv
   ```

3. **Manual OAuth setup**:
   - Create OAuth credentials in Google Cloud Console
   - Use `requests` library directly with older Python
   - Manually handle token refresh

### Skills Using Modern Python Features

Check for these patterns in skill scripts:
- `match`/`case` statements (Python 3.10+)
- Structural pattern matching
- Parenthesized context managers
- Exception groups

## Verification

After applying fixes, verify compatibility:

```bash
# Test Python version
python3 --version

# Test module imports
python3 -c "import sys; sys.path.insert(0, '/root/.hermes/hermes-agent'); from hermes_constants import get_hermes_home; print('Import successful')"

# Test skill-specific functionality
python3 /root/.hermes/skills/productivity/google-workspace/scripts/setup.py --check
```

## Related Skills

- `systematic-debugging` - General debugging approach
- `google-workspace` - Affected by Python version issues
- `writing-plans` - For creating implementation plans with version constraints

## Notes

- Python 3.6 reached end-of-life in December 2021
- Python 3.7 reached end-of-life in June 2023  
- Python 3.8 reached end-of-life in October 2024
- Always aim for Python 3.10+ for Hermes skills development

If you encounter persistent compatibility issues, consider:
1. Upgrading your system Python
2. Using containerization (Docker) with newer Python
3. Requesting skill maintainers to add backward compatibility