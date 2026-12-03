# 安装与 scope

## Scope

| scope | 含义 | 典型用途 |
|---|---|---|
| `user` | 当前用户的全局 skill 目录 | 常用 skill，所有项目可用 |
| `project` | 当前项目的 skill 目录 | 项目专属流程、团队约定 |
| `shared` | `~/.agents/skills` | 多 agent 共享一份，再由各工具链接 |

`project` scope 必须在目标项目根目录执行，或用 `--project-root` 指定项目根目录。

## Agent 路径

| Agent | user | project | detect |
|---|---|---|---|
| Claude Code | `~/.claude/skills` | `.claude/skills` | `~/.claude` |
| Codex | `~/.codex/skills` | `.codex/skills` | `~/.codex` |
| OpenCode | `~/.config/opencode/skills`（备选 `~/.opencode/skills`） | `.opencode/skills` | `~/.config/opencode` |
| CommandCode | `~/.commandcode/skills` | `.commandcode/skills` | `~/.commandcode` |
| WorkBuddy | `~/.workbuddy/skills` | `.workbuddy/skills` | `~/.workbuddy` |
| 共享目录 | `~/.agents/skills` | `.agents/skills` | `~/.agents` |

这张表的数据源是 [`config/agents.yaml`](../config/agents.yaml)。脚本只从这里读路径，不在代码里硬编码。首次安装到 CommandCode、WorkBuddy 这类更新较快的工具时，先确认目标目录确实被该工具识别。

## CLI

入口：`skills/meta/mas-install-skill/scripts/install_skill.py`。

```sh
python3 skills/meta/mas-install-skill/scripts/install_skill.py detect [--json]
python3 skills/meta/mas-install-skill/scripts/install_skill.py list [--json] [--pull]
python3 skills/meta/mas-install-skill/scripts/install_skill.py install [skill...] \
  --agent all|claude-code,codex --scope user|project|shared \
  [--method symlink|copy] [--project-root .] [--upstream-method official|git] \
  [--member NAME] [--ask-secrets] [--pull] [--dry-run] [--force]
python3 skills/meta/mas-install-skill/scripts/install_skill.py secrets <skill> \
  [--check|--json] [--file PATH] [--ask] [--member NAME]
python3 skills/meta/mas-install-skill/scripts/install_skill.py status [--json]
python3 skills/meta/mas-install-skill/scripts/install_skill.py uninstall <skill...> [--agent ...] [--yes]
python3 skills/meta/mas-install-skill/scripts/install_skill.py update [<skill...>]
```

行为约定：

1. `detect` 读取 `config/agents.yaml`，用 `detect` 路径判断 agent 是否已安装。
2. `install` 解析 `skills/`、`local-skills/`、`upstream/` 中的 skill；同名重复时报错。
3. 不传 skill 时只从仓库列出候选：TTY 下交互选择（编号/名称/领域/类型/all）；非 TTY 或 `--json` 返回 `needs_selection` 清单，不扫描用户目录。
4. 默认 `symlink`，目标指向仓库源（local）或上游缓存（upstream）。`--method copy` 用于会索引/缓存 skill 的 App。
5. 目标已存在时不覆盖；`--force` 先备份为 `<name>.bak-<时间>`。
6. 每次安装写入 `~/.config/my-agent-skills/installed.json`，`status` 用它判断软链是否漂移。
7. `uninstall` 只删安装目标，不删仓库源；非交互环境必须 `--yes`。
8. `update`：symlink 自动跟随仓库，只检查；copy 重新复制；upstream 重新拉取。
9. `--pull` 在 `list` / `install` 前执行 `git pull --ff-only`，用于跨机器同步；失败即停止，不覆盖本地改动。

## 密钥

skill 用 `.env.example` 声明需要的变量，只写键、不写值：

```sh
# skill 目录/.env.example
DEMO_TOKEN=
DB_PASSWORD=
```

安装前：

```sh
python3 skills/meta/mas-install-skill/scripts/install_skill.py secrets <skill> --check --json
```

缺失的键由用户在终端输入：

```sh
python3 skills/meta/mas-install-skill/scripts/install_skill.py secrets <skill> --ask
```

值写入 `~/.config/my-agent-skills/secrets/<skill>.env`（目录 0700、文件 0600），不进入仓库，也不写进 symlink 指向的 skill 目录。skill 运行时这样加载：

```sh
set -a
. "${MY_AGENT_SKILLS_SECRETS_DIR:-$HOME/.config/my-agent-skills/secrets}/<skill>.env"
set +a
```

可用 `MY_AGENT_SKILLS_SECRETS_DIR` 覆盖密钥目录，`MY_AGENT_SKILLS_STATE_DIR` 覆盖状态目录。

## 上游 skill

`upstream/<domain>/<name>/UPSTREAM.md` 描述上游仓库、子目录、ref 和许可证。

- `install.preferred: official`：脚本只打印官方安装方式，不自动执行 `npx`/安装器。用户同意后才用 `--upstream-method git`。
- git 方式：clone 到 `~/.cache/my-agent-skills/upstream/<name>`，按 `ref` checkout，再 symlink 子目录。
- bundle：用 `--member` 选成员，不整包覆盖。
- 不要把上游源码复制进本仓库。

## 更新

- **local skill**：`git pull` 后 symlink 自动生效；copy 模式重新执行 `install --method copy --force` 或 `update`。
- **upstream skill**：`update <skill>` 重新 fetch；目标目录有本地修改时先确认再覆盖。
- 更新前看 `UPSTREAM.md` 的 `last_seen_version` / `checked_at`，再确认上游当前版本。

## 跨机器与目录迁移

- A 机器归档并推送后，B 机器先 `git pull --ff-only`，或给 `list` / `install` 加 `--pull`。安装候选只读本地仓库，没 pull 就看不到新 skill。
- 每台机器独立维护 `~/.config/my-agent-skills/installed.json` 和密钥库，不要同步这两个位置。
- 仓库路径变化后，已有 symlink 会断。用新路径运行 `update` 重新链接；`status` 会显示 `missing` / `drift`。
- 项目级安装如果项目目录移动，用 `--project-root <新路径>` 重新安装。
- `mas-install-skill` 自身的 symlink 断了时，直接用新仓库里的脚本路径。

## 注意

- WorkBuddy 会缓存 skill 列表，安装后可能需要刷新或重启。
- Codex 插件与部分 App 的 skill 索引有缓存，必要时重启。
- OpenCode 本机同时存在 `~/.opencode/skills` 和 `~/.config/opencode/skills`；配置里优先后者。
- 本项目当前以 macOS 为主；Windows 的 symlink 权限问题不在本期范围。
