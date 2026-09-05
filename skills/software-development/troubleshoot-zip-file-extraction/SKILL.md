---
name: troubleshoot-zip-file-extraction
title: Troubleshoot Zip File Extraction Issues
description: Systematic approach to diagnose and fix zip file extraction problems, especially with Chinese filenames, corrupted archives, and cross-platform compatibility
tags: [zip, extraction, troubleshooting, filesystem, chinese-filenames]
version: 1.0
created: 2026-04-21
---

# Troubleshoot Zip File Extraction Issues

Use this skill when encountering problems extracting zip files, especially:
- Files with Chinese or non-ASCII filenames
- Corrupted or incomplete zip archives
- Cross-platform compatibility issues (Windows → Linux)
- "End-of-central-directory signature not found" errors

## Quick Diagnosis Flow

1. **Check file integrity**:
   ```bash
   # Check if file is actually a zip
   file filename.zip
   
   # Test zip integrity
   unzip -t filename.zip
   
   # List contents (may fail if corrupted)
   unzip -l filename.zip
   ```

2. **Inspect file headers**:
   ```bash
   # Check first few bytes (should be "PK")
   hexdump -C filename.zip | head -5
   
   # Check file size
   ls -lh filename.zip
   ```

## Common Problems and Solutions

### Problem 1: Chinese Filename Encoding Issues
**Symptoms**: `unzip` fails with "cannot find zipfile directory" but `file` command shows it's a valid zip.

**Solutions**:
```bash
# Method 1: Use Python (handles encoding better)
python3 -c "import zipfile, sys; z = zipfile.ZipFile(sys.argv[1]); z.extractall('extracted')" filename.zip

# Method 2: Rename to ASCII first
mv "中文文件.zip" english_name.zip
unzip english_name.zip

# Method 3: Use 7-zip if available
7z x filename.zip
```

### Problem 2: Corrupted/Incomplete Zip
**Symptoms**: "End-of-central-directory signature not found"

**Solutions**:
```python
# Python script to attempt recovery
import zipfile
import os

def try_extract(zip_path, extract_dir):
    try:
        with zipfile.ZipFile(zip_path, 'r') as z:
            z.extractall(extract_dir)
            return True
    except zipfile.BadZipFile:
        print("File appears corrupted")
        # Try to read what we can
        with open(zip_path, 'rb') as f:
            data = f.read()
            # Look for PK headers manually
            pk_positions = [i for i in range(len(data)-3) if data[i:i+2] == b'PK']
            print(f"Found {len(pk_positions)} potential zip entries")
        return False
```

### Problem 3: Multi-part Archive
**Symptoms**: File is part of a split archive

**Check**:
```bash
# Look for other parts
ls -la *zip*
# Check if file mentions "part" in header
strings filename.zip | head -20
```

## Complete Diagnostic Script

Save this as `diagnose_zip.py`:

```python
#!/usr/bin/env python3
import zipfile
import os
import sys

def diagnose_zip(zip_path):
    print(f"Diagnosing: {zip_path}")
    print(f"File size: {os.path.getsize(zip_path)} bytes")
    
    # Check file type
    with open(zip_path, 'rb') as f:
        header = f.read(4)
        print(f"File header: {header.hex()} ({header})")
        is_zip = header == b'PK\x03\x04' or header == b'PK\x05\x06' or header == b'PK\x07\x08'
        print(f"Is zip file: {is_zip}")
    
    # Try standard zipfile
    try:
        with zipfile.ZipFile(zip_path, 'r') as z:
            files = z.namelist()
            print(f"Contains {len(files)} files")
            print("First 10 files:")
            for f in files[:10]:
                print(f"  - {f}")
            return True
    except zipfile.BadZipFile as e:
        print(f"BadZipFile error: {e}")
        return False
    except Exception as e:
        print(f"Other error: {type(e).__name__}: {e}")
        return False

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python3 diagnose_zip.py <zipfile>")
        sys.exit(1)
    
    diagnose_zip(sys.argv[1])
```

## Prevention Tips

1. **When creating zips on Windows for Linux**:
   ```bash
   # Use zip with encoding flag
   zip -r -X archive.zip files/  # -X: don't save extra attributes
   
   # Or use 7-zip
   7z a -tzip archive.zip files/
   ```

2. **Always verify after creation**:
   ```bash
   zip -T archive.zip
   unzip -t archive.zip
   ```

3. **For large files, consider alternatives**:
   - Use `tar.gz` instead of zip for Linux
   - Use split + checksum for very large transfers
   - Consider `rsync` for direct server-to-server

## User Communication

When users ask to extract files:
1. **First confirm file location and permissions**
2. **Check for common issues** (encoding, corruption)
3. **Provide clear status updates** during extraction
4. **Stop immediately if user says "stop"** - check for running processes:
   ```bash
   ps aux | grep -E "(unzip|python|7z)" | grep -v grep
   ```

## Related Skills

- `systematic-debugging` - general debugging approach
- `python-version-compatibility-troubleshooting` - Python environment issues