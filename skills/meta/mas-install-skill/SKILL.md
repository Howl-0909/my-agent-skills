---
name: mas-install-skill
description: mas-install-skill：在新设备或新项目里安装 my-agent-skills 仓库中的 skill，自动检测本机已装的 agent（Claude Code、Codex、OpenCode、CommandCode、WorkBuddy、共享目录），按用户选择安装到全局或项目目录，以软链方式生效，并在安装时提示配置 skill 需要的密钥。用户说 mas-install-skill、安装 skill、install skill、把仓库里的 skill 装到 claude code/codex、软链安装、全局安装或只装到当前项目、换电脑后恢复 skill、安装时配置 token/密钥时使用；用户没指明装哪个时，先列出仓库里的 skill 清单让用户选择，不要扫描本机目录。只要意图是从本仓库把 skill 装进某个 agent，就用这个 skill。
metadata:
  domain: meta
  requires: [python3, pyyaml, git]
  targets: [claude-code, codex, opencode, commandcode, workbuddy]
  version: 0.1.0
---

# Install Skill

把本仓库的 skill 装进用户机器上的 agent。仓库是唯一来源，agent 目录只是安装目标；symlink 让 `git pull` 后的更新立即生效，copy 用于会缓存或索引 skill 的 App。

## 边界

- 只安装到本机真实存在的 agent。`--agent all` 只覆盖检测到的工具；用户显式点名未安装的 agent 时才写入，并提示该工具可能还不识别。
- 密钥只写到 `~/.config/my-agent-skills/secrets/<skill>.env`（0600），绝不写进 skill 目录。skill 通常是 symlink，写进目录等于写进 Git 仓库。
- 默认不覆盖已有目标；`--force` 会先把原目录备份成 `.bak-<时间>`，用之前告诉用户。
- 不 `git push`，不修改仓库源文件。

## 工具

```sh
python3 skills/meta/mas-install-skill/scripts/install_skill.py --help
```

| 命令 | 作用 |
|---|---|
| `detect` | 读取 `config/agents.yaml`，报告本机已安装的 agent 与目录 |
| `list` | 列出仓库里可安装的 skill（local / upstream / bundle） |
| `install` | 安装一个或多个 skill |
| `secrets` | 查看、写入某个 skill 需要的密钥 |
| `status` | 查看已记录的安装是否健康 |
| `uninstall` | 移除安装（不删仓库源） |
| `update` | 重新取上游、重新复制 copy 模式的安装 |

脚本从 `config/agents.yaml` 读路径，从 `~/.config/my-agent-skills/installed.json` 读安装记录。

脚本会从自身路径向上查找 `config/agents.yaml`，并解析 symlink。因此在任意项目里也可以直接调用已安装的副本：

```sh
python3 ~/.claude/skills/mas-install-skill/scripts/install_skill.py detect
```

下面为了简洁写作 `python3 skills/meta/mas-install-skill/scripts/install_skill.py`，在仓库根目录执行即可；在其他目录换成上面的绝对路径。

## 流程

### 1. 了解本机

运行一次：

```sh
python3 skills/meta/mas-install-skill/scripts/install_skill.py detect --json
```

把检测到的 agent 告诉用户。`detect` 只检查 `config/agents.yaml` 里的 6 个 `detect` 路径是否存在，不会递归扫描用户目录。不要假设用户装了哪些工具，也不要凭记忆写死目录。

### 2. 确定要装什么

用户点名了就按名字装。

用户没说装哪个时，不要反复扫描或猜：

- 在终端里运行 `install`（不带 skill），脚本会列出带编号的清单并交互选择；支持编号、名称、领域（`coding` / `documents` / `video` / `meta`）、类型（`local` / `upstream`）或 `all`。
- 在 agent 里运行 `install --json`（不带 skill），返回 `needs_selection: true` 和 `skills` 列表。把列表原样展示给用户，让用户按编号/名称/领域选择，再用 `install <skill...>` 重新运行。
- 也可以运行一次 `list --json` 作为候选清单，但不要循环调用。

安装候选只来自本仓库的 `skills/`、`local-skills/` 和 `upstream/`。不要在 `~/.claude/skills`、`~/.codex/skills` 等目录里递归搜索；那些目录是安装目标，不是来源。

bundle（例如 `mattpocock-skills`）不能整包装，必须用 `--member` 指定成员，先看 `upstream/<domain>/<bundle>/UPSTREAM.md` 里的成员列表。

### 3. 问清安装范围

用户已经明确给出 agent、scope 或 method 时，跳过对应问题，不要重复确认。缺什么问什么。

用 `AskUserQuestion` 一次问清两件事：

1. **装到哪些 agent**：多选，默认勾选检测到的全部。
2. **scope**：`user`（当前用户全局，所有项目可用）还是 `project`（只装到当前项目）。需要多工具共享一份时选 `shared`（`~/.agents/skills`）。

选择 `project` 时必须确认当前工作目录就是目标项目根目录，或拿到 `--project-root`。不要把项目级 skill 误装到仓库目录以外的未知位置。

方法默认 `symlink`。只有用户说某个 App 不识别 skill、或该 App 会缓存/索引 skill 时才建议 `--method copy`，并说明 copy 不会自动跟随仓库更新。

### 4. 安装前先检查密钥

对每个要装的 skill（bundle 是每个 member）执行：

```sh
python3 skills/meta/mas-install-skill/scripts/install_skill.py secrets <skill> --check --json
```

返回里的 `missing` 就是需要用户填的键。如果非空：

- 告诉用户缺哪些键、这些键是什么用途（读 skill 的 `.env.example` 注释或 `SKILL.md`）。
- **不要**让用户把密钥直接发在对话里。请用户在终端自行运行下面这条命令，输入不回显、不进入会话记录：

  ```sh
  ! python3 <repo>/skills/meta/mas-install-skill/scripts/install_skill.py secrets <skill> --ask
  ```

  用户也可以自己写一个临时 env 文件，再把路径给你，用 `secrets <skill> --file <path>` 写入；不要打印文件内容。
- 写完重新跑 `--check` 确认。用户拒绝提供时继续安装，但要在报告里列出缺失的键，说明 skill 运行时可能失败。
- 直接命令行安装时，也可以给 `install` 加 `--ask-secrets`，在 TTY 里逐个提示缺失的键。

为什么不在安装后处理：装完再补密钥，用户容易忘记；而且缺失密钥时 skill 往往直接报错，难以定位。安装前问一次，成本最低。

### 5. 预览再执行

```sh
# 预览：只打印目标路径和动作
python3 skills/meta/mas-install-skill/scripts/install_skill.py install <skill...> \
  --agent claude-code,codex --scope user --dry-run

# 执行
python3 skills/meta/mas-install-skill/scripts/install_skill.py install <skill...> \
  --agent claude-code,codex --scope user
```

看到 `conflict` 时不要直接加 `--force`：先确认目标里是什么，是不是用户手改过的副本。确认可以替换后再加，并告知备份位置。

### 6. 上游 skill

`UPSTREAM.md` 的 `install.preferred` 是 `official` 时，脚本不会自动执行官方安装器，只输出手动命令（退出码 3）。把命令给用户，问是否：

- 按官方方式安装（推荐，版本和依赖由上游管理）；
- 或允许 git 方式从上游仓库取：加 `--upstream-method git`（会 clone 到 `~/.cache/my-agent-skills/upstream/<name>`，再 symlink）。

不要绕过用户直接 clone。

### 7. 验证

```sh
python3 skills/meta/mas-install-skill/scripts/install_skill.py status
```

确认目标存在、symlink 指向仓库源、目标 `SKILL.md` 可读。项目级安装时确认路径在目标项目下，而不是仓库目录下。

最后提醒用户：部分 App（WorkBuddy、Codex 的插件/缓存）需要刷新或重启才能识别新 skill。

## 跨机器与目录迁移

- A 机器归档并推送后，B 机器先更新仓库再安装：`git -C <repo> pull --ff-only`，或给 `list` / `install` 加 `--pull`。安装候选只来自本地仓库，没 pull 就看不到新 skill。
- 两台机器各自维护 `~/.config/my-agent-skills/installed.json` 和密钥库，不要同步这两个位置。
- 仓库路径变化（换机器、移动 clone 目录）后，已安装的 symlink 会断。用新路径运行：

  ```sh
  python3 <new-repo>/skills/meta/mas-install-skill/scripts/install_skill.py update
  ```

  `update` 会按安装记录重新链接 local skill，并重新拉取 upstream；`status` 会显示 `missing` / `drift`。
- 项目级安装如果项目目录移动，用 `--project-root <new-path>` 重新安装。
- 如果 `mas-install-skill` 自身的 symlink 也断了，直接使用新仓库里的脚本路径，不要依赖旧链接。

## 命令示例

```sh
# 装到所有检测到的 agent，全局生效
python3 skills/meta/mas-install-skill/scripts/install_skill.py install mas-ship-work --agent all --scope user

# 一次装多个，只装到当前项目
python3 skills/meta/mas-install-skill/scripts/install_skill.py install mas-ship-work mas-collect-skill \
  --agent claude-code,codex --scope project --project-root .

# 共享目录
python3 skills/meta/mas-install-skill/scripts/install_skill.py install mas-ship-work --scope shared

# bundle 成员
python3 skills/meta/mas-install-skill/scripts/install_skill.py install mattpocock-skills \
  --member tdd --member code-review --agent codex --scope user --upstream-method git

# 检查密钥
python3 skills/meta/mas-install-skill/scripts/install_skill.py secrets mas-zentao-sync --check

# 跨机器：先拉仓库再安装
python3 skills/meta/mas-install-skill/scripts/install_skill.py install mas-idea-to-issues \
  --pull --agent all --scope user

# 仓库路径变化后，按安装记录重新链接
python3 skills/meta/mas-install-skill/scripts/install_skill.py update

# 卸载
python3 skills/meta/mas-install-skill/scripts/install_skill.py uninstall mas-ship-work --agent codex --yes
```

## 不要做

- 不在用户目录递归扫描 skill；候选只来自本仓库，`detect` 只做路径存在性检查。
- 不把密钥写进 skill 目录、仓库、`.env.example` 或提交信息。
- 不静默覆盖已有目录；不用 `--force` 前不说明备份。
- 不安装到用户没选中的 agent。
- 不在非交互环境猜 scope；`--scope` 必须有明确来源。
- 不擅自执行上游官方安装器的 `npx` 命令；先把命令交给用户。

## 报告

简短列出：装了哪些 skill、每个 skill 的目标 agent / scope / 路径、symlink 还是 copy、缺失的密钥键、上游是否走了手动安装、是否需要重启 agent。
