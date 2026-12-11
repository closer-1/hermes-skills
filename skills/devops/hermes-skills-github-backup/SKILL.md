---
name: hermes-skills-github-backup
description: 把 Hermes 的 skills/scripts 增量备份到 GitHub 私有仓库（closer-1/hermes-skills）。覆盖 GitHub 认证、代理穿透、按 .bundled_manifest 区分自研/bundled skill、diff 增量同步、临时凭据清理。适合阿里云无公网IPv4直连的服务器环境。
---

# Hermes Skills/scripts GitHub 备份同步

## 触发条件
- 用户说「GitHub 备份」「把 skill 更新推到 GitHub」「备份更新一下」，且对象是 `~/.hermes/skills` + `~/.hermes/scripts`
- 备份目标仓库：**closer-1/hermes-skills**（私有）。⚠️注意用户可能记错，说成 `hermes-skills-backup`，实际仓库名是 `hermes-skills`——先用 token 查 `GET /user/repos` 确定真名，别照用户口头说的猜。

## 关键环境事实（实测发现，勿再踩）
1. **服务器直连 GitHub 被墙**（curl 报 "Empty reply from server"）。git/https 必须走 Xray 代理 `127.0.0.1:10809`。设置环境变量 `https_proxy=http://127.0.0.1:10809`+`http_proxy` 再跑 git/curl 才通。
2. **Hermes 会对敏感值脱敏**：`read_file`/`grep`/`search_files` 输出里 token 显示成 `***`，读不到真值。要拿真实 token，用 Python `open(path,'rb').read()` 逐行读原始字节，或 `awk 'NR==行号' file | od -c` 查看。token 存于 `/root/.hermes/.env`，行 `GITHUB_TOKEN=ghp_...`（40字符，前缀 `ghp_`）。
3. **.env 里的旧 GITHUB_TOKEN 可能已过期失效**（调 GitHub API 返回 `401 Bad credentials`）。失效就得向用户要新 PAT（classic，勾 `repo` scope）。
4. **备份是「选择性」的**，不是把整个 `~/.hermes/skills` 全倒进仓库。**2026-12-11 实测：本地 179 个 skill，其中 79 个 bundled、66 个跳过，真自研约 100 个**。别再看旧文档里"109个/35个"这类过期数字，每次都重新扫一遍。

## 判断哪些 skill 该备份（重要）
本地 `~/.hermes/skills/` 含大量 **Hermes bundled（框架内置）** skill（apple/, mlops/, creative/, gaming/, smart-home/, red-teaming/, plan, writing-plans 等），这些会随 hermes 更新重装、不该手动备份。

用 `/root/.hermes/skills/.bundled_manifest` 区分（格式 `skill名:md5`，每行一个）。判断该备份的自研新 skill：
- 路径在仓库里**不存在**，且 **SKILL.md frontmatter 的 `name:`** 不在 `.bundled_manifest` 里 → 是真自研新增，备份。
- bundled 里的（claude-code、github-auth 等）即使本地新出现**跳过**。

### ⚠️ 关键：必须用 SKILL.md 的 `name:` 过滤，**不能用目录名**（2026-10-05 实测踩坑）

manifest 里的名字 **≠** skill 目录名，多处对不上，用目录名过滤会把 bundled skill 当"自研新增"全量倒进仓库：

| skill 目录 | manifest 里的真名 |
|---|---|
| `mlops/models/audiocraft` | `audiocraft-audio-generation` |
| `mlops/inference/gguf` | `gguf-quantization` |
| `mlops/inference/vllm` | `serving-llms-vllm` |
| `mlops/cloud/modal` | `modal-serverless-gpu` |
| `mlops/models/segment-anything` | `segment-anything-model` |
| `mlops/models/stable-diffusion` | `stable-diffusion-image-generation` |
| `mlops/training/peft` | `peft-fine-tuning` |
| `mlops/training/trl-fine-tuning` | `fine-tuning-with-trl` |
| `mlops/evaluation/lm-evaluation-harness` | `evaluating-llms-harness` |

**正确判据**：只认「含 `SKILL.md` 的目录」为 skill，读其 frontmatter `name:`，与 manifest 的**名字集合**比对：
```python
def fm_name(skdir):
    for line in open(os.path.join(skdir,'SKILL.md'),encoding='utf-8',errors='ignore'):
        if line.startswith('name:'): return line.split(':',1)[1].strip()
    return None
# bundled_set = manifest 里所有 `名字:md5` 的名字
is_bundled = (fm_name(skdir) or skdir.split('/')[-1]) in bundled_set
```
另外：**分类级 `DESCRIPTION.md`（apple/、creative/、mlops/ 等）不是 skill**，只按「含 SKILL.md」筛目录即可自动排除。

实测效果：用目录名过滤时放进去 9 个 bundled，改用 frontmatter name 后全部正确跳过（跳过数 57→66）。

**另**：仓库里可能**已经**存在早期误备份进去的 bundled skill（本次看到 `github/github-auth`、`research/arxiv`、`mlops/*` 等）。发现后**不要顺手更新它们**，也别删（除非用户要求）；只把该备份的自研 skill 同步好即可。

仓库原有分类结构（social-media/, facebook-advertising/, devops/, gateway/, research/, productivity/, software-development/, luxury-goods/, github/, data-science/, note-taking/）保留，新增 skill 归入对应已存在分类。

### 2026-12-11 那次同步的实测基线（下次对照）
- 上次备份停在 **2026-10-05**，隔了 2 个多月 → 一次冒出 **27 个新自研 + 13 个改动** = 40 个变更，commit `5115dcb`，仓库 732 KB。
- 结论：**备完就记一句日期**，间隔超过 1 个月就容易一次几十个变更。

## 用 execute_code 一把梭（2026-12-11 实测跑通的版本，优先复制这段）

⚠️ **`terminal` 里 `cd ~/.hermes/skills && git ...` 会 BLOCKED 超时**（目录太大 + 权限扫描），别在 terminal 里跑 git。全部逻辑放 `execute_code` 里用 `subprocess`，`env` 显式带上代理。

```python
import subprocess, os, shutil, hashlib
tok=[l.split('=',1)[1].strip() for l in open('/root/.hermes/.env',errors='ignore') if l.startswith('GITHUB_TOKEN=')][0]
env=dict(os.environ, https_proxy="http://127.0.0.1:10809", http_proxy="http://127.0.0.1:10809")
tmp="/root/.hermes/.backup_git_tmp2"
shutil.rmtree(tmp, ignore_errors=True)
subprocess.run(["git","clone",f"https://x-access-token:{tok}@github.com/closer-1/hermes-skills.git",tmp],
               capture_output=True,text=True,env=env,timeout=180)

def fm_name(d):
    for line in open(os.path.join(d,'SKILL.md'),encoding='utf-8',errors='ignore'):
        if line.startswith('name:'): return line.split(':',1)[1].strip().strip('"\'')
def tree_hash(d):
    h=hashlib.md5()
    for root,dirs,files in os.walk(d):
        dirs[:]=[x for x in dirs if x!='__pycache__']
        for f in sorted(files):
            if f.endswith('.pyc'): continue
            fp=os.path.join(root,f); h.update(os.path.relpath(fp,d).encode()); h.update(hashlib.md5(open(fp,'rb').read()).hexdigest().encode())
    return h.hexdigest()

# 扫本地 & 仓库，rel path 做 key；仓库找不到精确 rel 时按 basename 兜底（分类目录可能变）
# bundled 过滤：manifest 的**名字集合** vs frontmatter name
# 之后 real_new / changed 两批 → copy_clean()（ignore __pycache__/*.pyc/.DS_Store）
# git config user.name closer-1 / user.email closer-1@users.noreply.github.com
# git add -A skills → commit → push origin main
# 最后 git remote set-url origin https://github.com/closer-1/hermes-skills.git → rmtree(tmp)
```

### 增量法（更省事的思路）
拷文件前不必手工算 diff：**把本地全部「非 bundled 且含 SKILL.md」的目录直接 copytree 进 clone，然后 `git status --porcelain` 让 git 自己算 diff**。没变的文件 git 不会记，输出就是真实变更集。`git status` 里 `??` = 新增、` M` = 改动，天然分流。

## 完整流程
1. **要 token**:读 .env 现成 GITHUB_TOKEN（若有效直接用），否则让用户去 https://github.com/settings/tokens 生成 classic PAT 勾 `repo` 发过来。
2. **验证 token + 找仓库**（用 execute_code 里跑 subprocess curl，别在输出里 print 完整 token）:
   ```python
   # GET /user 确认 login+id 有效; GET /user/repos?per_page=100&affiliation=owner 找真仓库名
   ```
3. **Clone 到临时目录**（token 嵌 URL 用 x-access-token 形式），走代理：
   ```bash
   env https_proxy=http://127.0.0.1:10809 http_proxy=http://127.0.0.1:10809 \
     git clone https://x-access-token:${TOKEN}@github.com/closer-1/hermes-skills.git /root/.hermes/.backup_git_tmp
   ```
4. **diff 对比**:见上文「用 execute_code 一把梭」章节——推荐**直接 copytree 全部自研目录进 clone，用 `git status --porcelain` 让 git 算 diff**，比手工 md5 更省事更准。手工哈希法只在需要「先看变更范围再决定要不要拷」时用。
5. **同步**:`shutil.copytree(src, dst, ignore=shutil.ignore_patterns('__pycache__','*.pyc','.DS_Store'))`，目标已存在就先 `rmtree` 再拷（`dirs_exist_ok=True` 不会删掉仓库里本地已删的旧文件）。对 `scripts/` 只覆盖仓库已有的同名脚本文件，**别把一堆 debug/临时脚本/截图/login_debug.png 全倒进去**。
6. **commit+push**（走代理）:
   ```
   git -C clone add -A skills scripts
   git -C clone commit -m "chore: sync skills+scripts backup (YYYY-MM-DD)"
   git -C clone push origin main
   ```
   先 `git config user.name/email`（用 closer-1）。注意：**不要 `git add -A .` 整个仓库**，只 add `skills`（`scripts` 只在确实有脚本变更时加），防止把临时文件带进去。
7. **清理凭据**:临时 clone 的 remote URL 里嵌了 token，先 `git remote set-url origin https://github.com/closer-1/hermes-skills.git` 擦掉，再 `shutil.rmtree` 删整个临时目录。确认无残留。
8. 提交后若拿到的是**新 token**，问用户是否存入 `/root/.hermes/.env`（替换旧的 `GITHUB_TOKEN=`），或用户自行保管。


## ⚠️ 公开仓库前的强制脱敏清单（2026-12-11 转 public 时实测）

仓库一旦设成 **public**，等于把全部 skill 文本放上公网。**推之前必须扫一遍，逐条处置**：

### 必删/必换的四类
| 类型 | 例子 | 处置 |
|---|---|---|
| **真实公网 IP** | 生产机 IP、下载机 IP、机场节点 IP、源站 IP | 换成 `<生产机IP>` / `<节点IP>` 占位符，真值只留在本地 memory 或用户表格 |
| **TG chat_id** | 用户/协作者的 10 位数字 | 脚本改成 `os.environ.get("TELEGRAM_CHAT_ID","")`，真值放 `/root/.hermes/.env` |
| **生产域名 + 后台路径** | 投放站域名、面板域名、后台 URL | 换 `<站点域名>` / `<后台域名>`；路径本身也是攻击面 |
| **Token / 密码 / 私钥** | `ghp_` / `github_pat_` / `sk-` / `AKIA` / `BEGIN PRIVATE KEY` | 一律不能出现，出现就**立即作废重签** |

### 扫描命令（execute_code 里跑，别用 terminal grep，大目录会 BLOCKED）
```python
IP=re.compile(r'\b(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})\b')
PRIV=re.compile(r'^(0\.|10\.|127\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|255\.|169\.254\.)')
# 白名单放行：1.2.3.4 / 8.8.8.8 / 0.0.0.0 / 各大厂官方 DNS（149.154.167.220=TG、31.13.x=Meta、100.100.2.136=阿里云DNS）
# 这些是「公开的公共服务地址」，不是用户资产，不用脱敏
```
- **`126.0.0.0` / `131.0.0.0` / `120.0.0.0` 是 UA 字符串里 `Chrome/126.0.0.0` 被正则切出来的假 IP**，不算命中，别误改。
- TG chat_id 会被 `\d{8,12}` 正则和**数字版 gid（如 `1153089569`）**混淆。判据：**是否出现在 `TARGET_CHAT_ID` / `allowed=` / "发给用户" 这类语境**，gid 出现在 `gid=` / URL 里就不用管。
- 改法优先「**改代码从 env 读**」而不是删句子——保留可读性，同时不留真值。

### 已脱敏（2026-12-11）
`bagsite-thinkphp-multitemplate-recon`（域名/IP/内网/hostname/后台域名）、`file-upload-endpoint-via-reverse-tunnel`（门面机 IP→`$PUBLIC_HOST`，notifier chat_id→env）、`xray-installation-alibaba-cloud`、`xray-node-pool-manager`（含订阅 URL 里的 key）、`adopting-existing-3xui-host`、`gateway-health-alert-cron`（chat_id→env）、`hermes-gateway-access-control-audit`、`hermes-gateway-health-diagnosis`、`instagram-reel-monitoring-2026`（6 个机场节点 IP）、`search-engine-bypass-methodology`、`cloudflare-protected-forum-access`、`airport-subscription-node-switcher`、`fb-ad-library-competitor-teardown`、`vless-reality-connection-diagnosis`、`jp-vape-ecig-ad-compliance-teardown`、`instagram-reel-transcription-workflow`。

### 二次复核（必做）
推上去之后用**匿名请求**验证真能公开访问，别只看 API 返回：
```python
subprocess.run(["curl","-s","-m","25","-o","/dev/null","-w","%{http_code}",
                "https://github.com/closer-1/hermes-skills","--noproxy","*"])
# 期望 200；然后 git grep 一遍仓库，确认 ghp_/私钥/真 IP 为 0 条
```

## 陷阱
- 千万别 echo/cat 完整 token 到 stdout（系统脱敏+泄露风险）；只在 Python 内部传用。
- 用户口头报的仓库名可能不准，务必 API 查实。
- clone 前如果临时目录已存在要先 `shutil.rmtree` 清掉，否则 clone 报已存在。
- push 失败多因代理没带上或 token 失效，分别排查。
- `.bundled_manifest` 在 `~/.hermes/skills/` 根下，分类（category 子目录）名和仓库里顶层分类基本一致。
- ⚠️ **manifest 名 ≠ 目录名** → 判 bundled 必须用 SKILL.md 的 `name:`（见上文表格），用目录名会漏。
- ⚠️ **`github_pat_` 细粒度 token 常"能登录但读不到仓库"**：`GET /user` 返回正常 login，但 `GET /user/repos` 是空数组、`GET /repos/...` 是 404 —— 因为细粒度 token 必须生成时**手动勾选仓库 + 权限（Contents: Read and write）**。遇到这种优先让用户换 **classic token 勾 `repo`**（最省事），别在细粒度 token 上纠缠。
- 判 change/new 时的目录树哈希要**跳过 `__pycache__` 与 `*.pyc`**，否则会因字节码差异误报一堆"改动"。
- ⚠️ **`terminal` 里跑 `cd ~/.hermes/skills && git ...` 会 BLOCKED 超时**（实测两次都是超时，不是权限问题）。git 操作一律走 `execute_code` + `subprocess`，并在 `env` 里显式带 `https_proxy/http_proxy`（`subprocess` 不会自动继承 shell 的 proxy 设置）。
- ⚠️ **别用「精确 rel path」判存在**：仓库里分类目录名可能和本地不一致，会误判成"新增"（实测 27 个里全是 rel path 对不上，按 basename 兜底才对）。用「basename 在仓库任意分类下出现过」做兜底匹配。
- 备份间隔久（本次隔了 2 个多月）会一次冒出 40 个变更，属正常。**先看 `git status --porcelain` 的条数确认范围，再 commit**，别盲目 `add -A`。
- 仓库是 **Private**，链接 `https://github.com/closer-1/hermes-skills` 别人打不开，用户问链接时直接给这个。
