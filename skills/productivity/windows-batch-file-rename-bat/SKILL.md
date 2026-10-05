---
name: windows-batch-file-rename-bat
description: 给 Windows 用户生成「双击即用」的批量改名脚本（正则规则重命名文件，带预览/执行双模式）。用于产品图片/素材文件夹按规则改名，典型场景=型号连写（kelly-danse→kellydanse、birkin 25→birkin25）、中文文件名、怕手滑改错要先预览。
---

# Windows 双击批量改名（bat + ps1 两文件）

## 何时用
用户说「批量改文件名」「写个 bat 给我」「把这些文件改成 XXX 格式」——尤其电商/奢侈品图片文件夹，命名形如
`型号 颜色 五金 尺寸`，例如 `kelly-danse 冰川蓝 金扣 ec`。

## 核心设计（4 条铁律）
1. **bat 只当启动器，真正改名交给 PowerShell 的 `[regex]::Replace` + `Rename-Item`**。cmd 的 `ren` 对 Unicode 和正则都不好使。
2. **规则放在 bat 的变量里**，用户加词只改 bat 一行，不用碰 ps1。
3. **必须双模式**：`1=预览`（只打印 `旧 ==> 新`，不动文件）、`2=执行`。默认落预览。
4. **安全三查**：目标名已存在→跳过不覆盖；新旧名相同→跳过；只处理文件（不动文件夹，默认不进子目录）。

## ⚠️ 最关键的一条：规则第二个词用「显式枚举」，不要用 `[a-z]+`
- 错：`(?i)(kelly)[\s\-_]+([a-z0-9]+)` —— 会吞到不该吞的地方。
- 对：`(?i)(kelly)[\s\-_]+(danse|dance|ado|pochette)` —— 词表里没有的中文天然不匹配，**颜色/五金/`ec` 永远安全**。

## 交付物 1：rename_rules.ps1
```powershell
param(
  [int]$Mode = 1,
  [string]$Rules = ""
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

# 输出的标签/分隔符集中定义，后面统一拼接
$TAG_PREVIEW = "[预览]"
$TAG_SKIP    = "[跳过-已存在]"
$TAG_DONE    = "[已改]"
$TAG_DONE2   = "[已改] "
$SEP         = " ==> "
$TAG_SUMMARY = "待处理数 / 已处理数 / 跳过重名数 = "
$SLASH       = " / "
$TAIL        = "（预览模式，未改动任何文件；要执行请重跑并输入 2）"

function Emit([string]$s) {
  Write-Output $s
}

# 解析规则："正则=替换" 多条用 ; 分隔
$parsed = @()
foreach ($item in ($Rules -split ';')) {
  if ([string]::IsNullOrWhiteSpace($item)) { continue }
  $parts = $item -split '=', 2
  if ($parts.Count -eq 2) { $parsed += ,@($parts[0], $parts[1]) }
}
if ($parsed.Count -eq 0) {
  Emit "没有任何规则，退出。"
  exit 1
}

$changed = 0
$skipped = 0

foreach ($f in (Get-ChildItem -LiteralPath "." -File)) {
  $orig = $f.Name
  $new  = $orig

  foreach ($r in $parsed) {
    $new = [regex]::Replace($new, $r[0], $r[1])
  }

  if ($new -eq $orig) { continue }

  $dst = Join-Path $f.DirectoryName $new
  if (Test-Path -LiteralPath $dst) {
    Emit ($TAG_SKIP + $SEP + $orig)
    $skipped++
    continue
  }

  if ($Mode -eq 1) {
    Emit ($TAG_PREVIEW + $SEP + $orig + $SEP + $new)
  } else {
    Rename-Item -LiteralPath $f.FullName -NewName $new
    Emit ($TAG_DONE + $SEP + $orig + $SEP + $new)
  }
  $changed++
}

Emit $TAG_SUMMARY
Emit ($changed)
Emit ($SLASH)
Emit ($skipped)
if ($Mode -eq 1) { Emit $TAIL }
```

## 交付物 2：rename.bat
```bat
@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ================ 批量改名 ================
echo   1 = 预览（只看结果，不改名）
echo   2 = 正式改名
echo =========================================
set "MODE=1"
set /p MODE=请输入 1 或 2 后回车（直接回车=预览）: 
if "%MODE%"=="" set "MODE=1"

REM ===== 规则表：正则=替换，多条用 ; 分隔，PowerShell 用 $1 引用捕获组 =====
set "RULES=(?i)(kelly)[\s\-_]+(danse|dance|ado|pochette)=$1$2;(?i)(birkin)[\s\-_]+(\d{2})=$1$2;(?i)(constance)[\s\-_]+(\d{2})=$1$2"

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0rename_rules.ps1" -Mode %MODE% -Rules "%RULES%"

echo.
pause
```

## 用法说明（照抄给用户）
1. **两个文件放同一个文件夹**，把这个文件夹放进（或直接就是）要改名的目录
2. 双击 `rename.bat`
3. 先输 `1` 预览 → 确认无误会 → 再跑一次输 `2` 执行

## 实测预期
```
kelly-danse 冰川蓝 金扣 ec   ->  kellydanse 冰川蓝 金扣 ec
Kelly danse 奶昔白 金扣 ec   ->  Kellydanse 奶昔白 金扣 ec   (kelly 原大小写保留)
kelly 冰川蓝 金扣 ec         ->  不动（冰川蓝 不在词表里）
kellydanse 冰川蓝 金扣 ec    ->  不动（已改过，幂等）
```

## 坑
- **中文乱码**：`chcp 65001` 必加；两个文件都存成 UTF-8。仍乱码就给一版全英文提示的。
- **为什么拆成两个文件**：单文件把 PowerShell 塞进 `-Command` 要处理一堆转义和 `^` 续行，极易出错，也不好维护。**两文件方案零转义、可读**。
- **`%~dp0`** 指 bat 自己所在目录，所以 ps1 必须和 bat 同目录。
- **规则顺序**：长词优先，短词别放前面。
- **幂等**：规则要设计成改过的名字不再匹配，否则重跑会二次污染。
- **分隔符限制**：`;` 和 `=` 不能出现在正则里（上面的模板不含这俩，安全）。

## 纯 bat 备选（目标机禁用 PowerShell 时）
cmd 字面量替换，对大小写不敏感，天然覆盖 `Kelly danse`：
```bat
set "n=%n:kelly-danse=kellydanse%"
set "n=%n:kelly_danse=kellydanse%"
set "n=%n:kelly danse=kellydanse%"
set "n=%n:birkin 25=birkin25%"
```
缺点：每种连接符变体都得单独一行，词多了很臃肿。

## 验证
预览里核对三类样本：**该改的改了 / 已改过的不重复改 / 含中文的不动**。
