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
4. **备份是「选择性」的**，不是把整个 `~/.hermes/skills`（109个）全倒进仓库（仓库只应有约35+自研 skill）。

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

### ⚠️ 关键坑（2026-10 实测）：manifest 名 ≠ skill 目录名！

很多 bundled skill 的 **frontmatter `name:` 与目录名不同**，manifest 的键用的是 frontmatter name。**只按目录名过滤会漏掉一大批 bundled，把它们误当自研备份进仓库**：

| 目录名 | manifest/frontmatter 名 |
|---|---|
| `mlops/models/audiocraft` | `audiocraft-audio-generation` |
| `mlops/cloud/modal` | `modal-serverless-gpu` |
| `mlops/inference/gguf` | `gguf-quantization` |
| `mlops/inference/vllm` | `serving-llms-vllm` |
| `mlops/evaluation/lm-evaluation-harness` | `evaluating-llms-harness` |
| `mlops/models/segment-anything` | `segment-anything-model` |
| `mlops/models/stable-diffusion` | `stable-diffusion-image-generation` |
| `mlops/training/peft` | `peft-fine-tuning` |
| `mlops/training/trl-fine-tuning` | `fine-tuning-with-trl` |

**正确做法**：对每个含 `SKILL.md` 的目录，读其 frontmatter `name:` 字段，拿它跟 manifest 的名字集合比对（manifest 的键 = frontmatter name）。这样 bundled 命中率才准。实测一次：目录名过滤放进去 9 个 bundled，改用 frontmatter name 后全部正确跳过（跳过数 57→66）。

**另**：仓库里可能**已经**存在早期误备份进去的 bundled skill（本次看到 `github/github-auth`、`research/arxiv`、`mlops/*` 等）。发现后**不要顺手更新它们**，也别删（除非用户要求）；只把该备份的自研 skill 同步好即可。

仓库原有分类结构（social-media/, facebook-advertising/, devops/, gateway/, research/, productivity/, software-development/, luxury-goods/, github/, data-science/, note-taking/）保留，新增 skill 归入对应已存在分类。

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
4. **diff 对比**:对 `repo/skills` + `scripts` 与本地走 `os.walk`+md5 哈希，找出「两边都有但改了」→ 更新；「仓库有本地没了」→不管(不删)；「本地有仓库无」→结合 manifest 过滤出真自研。
5. **同步**:对 changed 的 skill 目录用 `shutil.copytree(src, dst, dirs_exist_ok=True)` 整目录覆盖（含 references/scripts/templates 子文件）。对新增自研目录同样 copytree。对 `scripts/` 只覆盖仓库已有的同名脚本文件，**别把一堆 debug/临时脚本/截图/login_debug.png/__pycache__ 全倒进去**。
6. **commit+push**（走代理）:
   ```
   git -C clone add -A skills scripts
   git -C clone commit -m "chore: sync skills+scripts backup (YYYY-MM-DD)"
   git -C clone push origin main
   ```
   先 `git config user.name/email`（用 closer-1）。
7. **清理凭据**:临时 clone 的 remote URL 里嵌了 token，先 `git remote set-url origin https://github.com/closer-1/hermes-skills.git` 擦掉，再 `shutil.rmtree` 删整个临时目录。确认无残留。
8. 提交后若拿到的是**新 token**，问用户是否存入 `/root/.hermes/.env`（替换旧的 `GITHUB_TOKEN=`），或用户自行保管。

## 陷阱
- 千万别 echo/cat 完整 token 到 stdout（系统脱敏+泄露风险）；只在 Python 内部传用。
- 用户口头报的仓库名可能不准，务必 API 查实。
- clone 前如果临时目录已存在要先 `shutil.rmtree` 清掉，否则 clone 报已存在。
- push 失败多因代理没带上或 token 失效，分别排查。
- `.bundled_manifest` 在 `~/.hermes/skills/` 根下，分类（category 子目录）名和仓库里顶层分类基本一致。
- ⚠️ **manifest 名 ≠ 目录名** → 判 bundled 必须用 SKILL.md 的 `name:`（见上文表格），用目录名会漏。
- ⚠️ **`github_pat_` 细粒度 token 常"能登录但读不到仓库"**：`GET /user` 返回正常 login，但 `GET /user/repos` 是空数组、`GET /repos/...` 是 404 —— 因为细粒度 token 必须生成时**手动勾选仓库 + 权限（Contents: Read and write）**。遇到这种优先让用户换 **classic token 勾 `repo`**（最省事），别在细粒度 token 上纠缠。
- 判 change/new 时的目录树哈希要**跳过 `__pycache__` 与 `*.pyc`**，否则会因字节码差异误报一堆"改动"。
