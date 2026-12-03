# 安装与 scope

## Scope

| scope | 含义 | 典型用途 |
|---|---|---|
| `user` | 当前用户的全局 skill 目录 | 常用 skill，所有项目可用 |
| `project` | 当前项目的 skill 目录 | 项目专属流程、团队约定 |
| `shared` | `~/.agents/skills` | 多 agent 共享一份，再由各工具链接 |

`project` scope 必须在目标项目根目录执行，安装到该项目下的 agent 目录。

## Agent 路径

| Agent | user | project | detect |
|---|---|---|---|
| Claude Code | `~/.claude/skills` | `.claude/skills` | `~/.claude` |
| Codex | `~/.codex/skills` | `.codex/skills` | `~/.codex` |
| OpenCode | `~/.config/opencode/skills`（备选 `~/.opencode/skills`） | `.opencode/skills` | `~/.config/opencode` |
| CommandCode | `~/.commandcode/skills` | `.commandcode/skills` | `~/.commandcode` |
| WorkBuddy | `~/.workbuddy/skills` | `.workbuddy/skills` | `~/.workbuddy` |
| 共享目录 | `~/.agents/skills` | `.agents/skills` | `~/.agents` |

这张表的数据源是 [`config/agents.yaml`](../config/agents.yaml)。项目级路径按各工具约定配置；首次安装时应先校验目标目录是否被工具识别，尤其是 CommandCode、WorkBuddy 这类更新较快的工具。

## 手动安装（`install-skill` 实现前）

### Local skill（symlink）

```sh
# 全局安装到 Claude Code
ln -sfn /path/to/my-agent-skills/skills/coding/<name> ~/.claude/skills/<name>

# 项目级安装
ln -sfn /path/to/my-agent-skills/skills/coding/<name> .claude/skills/<name>
```

其他 agent 把目标目录换成上表中的路径。

### Upstream skill

按 `upstream/<domain>/<name>/UPSTREAM.md` 的说明，优先从原始仓库获取：

```sh
# 示例：archify
git clone --depth 1 https://github.com/tt-a1i/archify.git ~/.cache/my-agent-skills/archify
ln -sfn ~/.cache/my-agent-skills/archify/archify ~/.claude/skills/archify
```

bundle 类上游（例如 mattpocock-skills）按单个 skill 目录安装，避免整包覆盖本地定制。

### copy 模式

某些 App 会缓存或索引 skill，symlink 不生效时改用复制：

```sh
cp -R /path/to/my-agent-skills/skills/coding/<name> ~/.claude/skills/<name>
```

复制后需要手动重新复制才能更新。

## 未来：`install-skill` CLI

```sh
install-skill --list
install-skill <skill> --agent <agent> --scope user|project|shared
install-skill <skill> --agent all --scope user
install-skill <skill> --update
install-skill <skill> --uninstall
install-skill <skill> --dry-run
```

行为约定：

1. 在 `skills/` 和 `upstream/` 中解析 skill。
2. 读取 `config/agents.yaml`，确认 agent、目标目录和安装方式。
3. 校验目标工具是否安装（`detect` 路径存在）。
4. local skill：从本仓库 symlink 或 copy。
5. upstream skill：优先从 `upstream.repo` 获取 `upstream.subpath`，按 `ref` 检出；核对 `license` 和版本；取不到上游时才回退到官方安装方式。
6. 安装前打印目标路径和将要执行的动作；`--dry-run` 只打印。
7. 不静默覆盖已有目录；冲突时要求显式 `--force`。
8. 记录安装状态（skill、agent、scope、来源、版本、时间），供 `--update` / `--uninstall` 使用。
9. `--uninstall` 只删除安装到 agent 目录的链接/副本，不删除仓库中的源。

## 更新

- **local skill**：`git pull` 后重新链接；symlink 模式无需重装，copy 模式需要重新复制。
- **upstream skill**：重新从上游拉取；如果目标目录有本地修改，先提示而不是直接覆盖。
- 更新前先看 `UPSTREAM.md` 的 `last_seen_version` / `checked_at`，再确认上游当前版本。

## 注意

- WorkBuddy 会缓存 skill 列表，安装后可能需要刷新或重启。
- OpenCode 本机同时存在 `~/.opencode/skills` 和 `~/.config/opencode/skills`；优先使用后者，前者作为备选。
- 本项目当前以 macOS 为主；Windows 的 symlink 权限问题不在本期范围。
