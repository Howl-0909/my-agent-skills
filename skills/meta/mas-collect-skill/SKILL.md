---
name: mas-collect-skill
description: mas-collect-skill：把本机或其他项目里已经沉淀的 skill 归档进 my-agent-skills 仓库，判定 local / upstream、对密钥和内网信息脱敏、复制到 skills/ 或生成 UPSTREAM.md、同步 README 索引。用户说 mas-collect-skill、归档 skill、收藏这个 skill、把 skill 存进仓库、collect skill、发布 skill 到 GitHub、在多台设备复用这个 skill、脱敏后提交时使用；即使用户没提 skill 名或仓库名，只要意图是把已有的 skill 收进当前仓库，也用这个 skill。
metadata:
  domain: meta
  requires: [python3, pyyaml, git]
  targets: [claude-code, codex, opencode, commandcode, workbuddy]
  version: 0.1.0
---

# Collect Skill

把散落在本机 agent 目录里的 skill 收进当前仓库，让另一台设备 `git pull` 后能直接安装。

仓库的分工来自 `AGENTS.md`：自己维护的完整 skill 放 `skills/<domain>/<name>/`；有独立上游的只在 `upstream/<domain>/<name>/UPSTREAM.md` 放指针，不复制源码。归档时容易把密钥、内网地址、真实项目名一起带进公开仓库，所以本 skill 默认 dry-run、先脱敏、再让用户复核。

## 边界

- 不擅自 `push`。写完、验证完，报告变更，等用户确认。
- 不把 `.env`、私钥、凭据文件复制进仓库；它们被脚本跳过，值改由 `.env.example` 声明。
- 自动脱敏只覆盖高置信度模式。真实项目名、客户名、任务号、业务数据无法可靠自动识别，必须人工看一眼。
- 不确定 local 还是 upstream 时，问用户，不要猜。

## 工具

```sh
python3 skills/meta/mas-collect-skill/scripts/collect_skill.py --help
```

三个子命令：

| 命令 | 作用 |
|---|---|
| `scan` | 扫描本机已安装 agent 的 skill 目录 |
| `inspect <name-or-path>` | 只读预览：分类、文件、脱敏命中、跳过项 |
| `collect <name-or-path> --domain <domain>` | 生成归档；默认 dry-run，加 `--apply` 写入 |

脚本自动从 `config/agents.yaml` 读取 agent 目录，不依赖硬编码路径。它从自身路径（解析 symlink）向上查找仓库根目录，所以在任意目录调用已安装副本也能工作；`--repo` 可显式指定仓库根目录。

## 流程

### 1. 找到要归档的 skill

如果用户给了路径，直接 `inspect <path>`。只给了名字：

```sh
python3 skills/meta/mas-collect-skill/scripts/collect_skill.py scan
```

`scan` 会列出名字、出现的 agent、真实路径、是否已归档。同一个 skill 在多个 agent 目录出现时，脚本会取真实路径（symlink 会解析到源头），不会重复归档。

### 2. 确定领域

按 skill 内容选择 `coding`、`documents`、`video`、`meta` 之一。用户已经指定领域时直接用，不要再问。跨领域或边界模糊时问用户，不要新建领域目录。

命名约定：`skills/` 与 `local-skills/` 中的个人 skill 一律使用 `mas-` 前缀。遇到不带前缀的 local skill，先问用户是否改名；改名时目录名和 `SKILL.md` 的 `name` 要一起改，再归档。脚本会在输出里提醒。

### 3. 先 inspect，再决定 local / upstream

```sh
python3 skills/meta/mas-collect-skill/scripts/collect_skill.py inspect <name>
```

脚本按以下线索判断上游：`skill-release.json`、`package.json` 的 `repository`、`.claude-plugin/plugin.json`、`SKILL.md` 的 `metadata.source`、`~/.agents/.skill-lock.json`。命中 GitHub 仓库时归为 upstream。

- **upstream**：只生成 `UPSTREAM.md`。确认脚本推断的 `repo`、`subpath`、`license` 正确；`license: unknown` 必须提交前补上。
- **local**：复制到 `skills/<domain>/<name>/`，同时脱敏。
- 自动判断错了就覆盖：`--mode local` 或 `--mode upstream`。强制 upstream 前先确认仓库地址，否则生成的指针会指向空。

### 4. 审查脱敏结果（关键）

`inspect` 和 dry-run 会列出命中类别。逐类确认：

| 类别 | 处理 |
|---|---|
| `secret-assignment`、`openai-style-key`、`github-token` 等 | 值替换为 `<REDACTED>`；确认替换后脚本仍能跑 |
| `home-path` | `/Users/<name>` 改成 `$HOME`；确认路径可移植 |
| `email`、`phone-number`、`personal-identifier` | 改成占位符，确认不是业务必需的标识 |
| `internal-url`、`internal-ip`、`internal-host` | 内网系统地址，确认替换后没有语义损失 |
| 跳过的 `.env` | 值不会进仓库，键会写进 `.env.example` |
| 跳过的密钥文件 | 需要用户决定：删除引用、改成占位符，或整个文件不进仓库 |
| 二进制文件 | 内容未扫描；确认里面没有打包的配置或凭据 |

脱敏后会生成或保留 `.env.example`，列出 `$DEMO_TOKEN` 这类被引用的环境变量。安装 skill 时 `mas-install-skill` 会据此提示配置。密钥由 `mas-install-skill` 写到仓库之外，不进本仓库。

如果命中里有无法判断的业务信息（项目名、客户名、任务号、合同信息），**停下来**，把命中位置给用户看，让用户决定改写方式。不要把“脚本替换过了”当成脱敏完成。

### 5. 写入

```sh
# 预览
python3 skills/meta/mas-collect-skill/scripts/collect_skill.py collect <name> --domain coding

# 确认后写入
python3 skills/meta/mas-collect-skill/scripts/collect_skill.py collect <name> --domain coding --apply
```

已存在同名 skill 时脚本拒绝覆盖；用户明确要更新才加 `--force`。`--apply` 之后脚本会更新根目录 `README.md` 和对应领域 `README.md`（存在时）的 Skill 索引；如果不需要改索引，加 `--no-index`。

### 6. 验证

```sh
git status --short
git diff -- skills/<domain>/<name> upstream/<domain>/<name>
grep -rniE "(password|passwd|secret|token|api[_-]?key|cookie|/Users/|@[a-z0-9.-]+\.[a-z]{2,})" \
  skills/<domain>/<name> upstream/<domain>/<name>
```

确认：

- [ ] `skills/<domain>/<name>/SKILL.md` 存在，`name` 与目录名一致
- [ ] `upstream/<domain>/<name>/` 里只有 `UPSTREAM.md`
- [ ] 没有 `.env`、私钥、真实内网地址、真实项目/客户/任务名
- [ ] `.env.example` 只有键，没有值
- [ ] 根 `README.md` 与领域 `README.md` 索引已更新
- [ ] `git status` 没有意外文件

### 7. 提交

按用户要求提交。信息用 Conventional Commits，例如 `feat(coding): archive <name> skill`。`git push` 前必须再确认一次，除非用户已明确说“提交并推送”。

## 命令示例

```sh
# 扫描本机
python3 skills/meta/mas-collect-skill/scripts/collect_skill.py scan

# 归档一个名为 mas-zentao-sync 的本地 skill 到 coding 领域
python3 skills/meta/mas-collect-skill/scripts/collect_skill.py collect mas-zentao-sync --domain coding

# 确认后写入，并强制更新已有归档
python3 skills/meta/mas-collect-skill/scripts/collect_skill.py collect mas-zentao-sync --domain coding --apply --force

# 直接按路径归档
python3 skills/meta/mas-collect-skill/scripts/collect_skill.py collect ~/work/mas-my-skill --domain coding
```

## 报告

完成后简短说明：归档到哪个路径、local 还是 upstream、脱敏命中了几类、跳过了哪些文件、README 是否更新、还有哪些需要用户人工确认。未完成的项明确写出。
