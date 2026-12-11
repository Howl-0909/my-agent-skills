# my-agent-skills

个人维护的 agent skill 集合，以 coding 为主，逐步扩展到工作文档处理与视频制作。目标是一套仓库同时适配本机的 Claude Code、Codex、OpenCode、CommandCode、WorkBuddy 等工具。

## 设计原则

1. **自研完整归档，第三方只放指针**：本仓库维护的 skill 放在 `skills/`；有独立上游仓库的第三方 skill 只在 `upstream/` 放一个 `UPSTREAM.md`，安装时优先从原始仓库获取，避免副本漂移。
2. **领域优先**：先按 `coding` / `documents` / `video` 分领域，再按 skill 名分目录；`meta` 放管理 skill 自身的工具。
3. **多 agent 数据驱动**：每个 agent 的全局/项目级 skill 目录与安装方式统一记录在 `config/agents.yaml`，未来由 `mas-install-skill` 读取。
4. **公开仓库不携带内部信息**：不提交密钥、内网地址、真实项目名/任务号、客户数据和个人身份信息。含内部信息的 skill 放在本地 `local-skills/`（已 gitignore）或单独的私有仓库。

## 目录结构

```text
.
├── README.md
├── AGENTS.md
├── CLAUDE.md
├── LICENSE
├── config/
│   └── agents.yaml
├── docs/
│   ├── conventions.md
│   ├── adding-a-skill.md
│   └── installing.md
├── skills/                       # 完整归档
│   ├── coding/
│   ├── documents/
│   ├── video/
│   └── meta/
│       ├── mas-collect-skill/
│       └── mas-install-skill/
└── upstream/                     # 第三方指针，不存源码
    ├── coding/
    │   ├── archify/
    │   └── mattpocock-skills/
    ├── documents/
    └── video/
```

## Skill 索引

| Skill | 领域 | 类型 | 上游 / 来源 | 状态 |
|---|---|---|---|---|
| archify | coding | upstream | [tt-a1i/archify](https://github.com/tt-a1i/archify) | 从上游安装 |
| ego-browser | coding | upstream | [citrolabs/ego-lite](https://github.com/citrolabs/ego-lite) | 从上游安装 |
| mattpocock-skills | coding | upstream bundle | [mattpocock/skills](https://github.com/mattpocock/skills) | 从上游安装 |
| mas-brief-to-prototype | coding | local | 本仓库 | 可用 |
| mas-idea-to-issues | coding | local | 本仓库 | 可用 |
| mas-prototype-to-prd | coding | local | 本仓库 | 可用 |
| mas-ship-work | coding | local | 本仓库 | 可用 |
| mas-winc-run-setup | coding | local | 本仓库 | 可用 |
| mas-zentao-task-sync | coding | local | 本仓库 | 可用 |
| mas-collect-skill | meta | local | 本仓库 | 可用 |
| mas-install-skill | meta | local | 本仓库 | 可用 |

> 含内部信息的 skill 不进入公开仓库。需要和公开 skill 一起维护时，放在仓库根目录的 `local-skills/`（已 gitignore）或单独的私有仓库。

## 快速开始

### 端侧需求：原型 → PRD → 实现

1. **`mas-brief-to-prototype`**：把 leader 的 Excel/Word 概要需求转成可交互的单文件 HTML 原型。默认快速读完需求和代码现状后，在同一轮先出可点草稿，把未决点标在原型上，再围绕可见版本增量迭代；产物统一在当前项目 `.specs/<slug>/`，不创建 worktree，每轮修改前留快照，支持回退和源文件漂移检测。
2. **`mas-prototype-to-prd`**：leader 确认原型后，生成一份精简、可直接执行的 PRD 和一条干净的 spec issue。brief、决策日志、评审轮次、追溯矩阵留在本地；issue 只保留实现契约、验收标准和已确认的行为差异。
3. **新会话实现**：直接读 spec issue；需要拆票时用 `to-tickets`，不需要再跑 `to-spec`，避免重复建单。

### 浏览可用 skill

- 本地归档：`skills/<领域>/<skill>/SKILL.md`
- 第三方上游：`upstream/<领域>/<skill>/UPSTREAM.md`，其中记录了仓库、子目录、许可证和安装方式。

### 安装到某个 agent

在新设备 `git clone` 本仓库后，用 `mas-install-skill` 安装：

```sh
# 查看本机已安装的 agent 与仓库内可安装的 skill
python3 skills/meta/mas-install-skill/scripts/install_skill.py detect
python3 skills/meta/mas-install-skill/scripts/install_skill.py list

# 刚在另一台机器归档过，先拉取仓库再安装
python3 skills/meta/mas-install-skill/scripts/install_skill.py list --pull

# 安装一个或多个 skill（agent 可写 all，scope 选 user / project / shared）
python3 skills/meta/mas-install-skill/scripts/install_skill.py install mas-ship-work \
  --agent claude-code,codex --scope user
```

默认 symlink，`git pull` 后自动生效。需要密钥的 skill 会在安装前提示，密钥写到仓库之外。完整说明见 [`skills/meta/mas-install-skill/SKILL.md`](skills/meta/mas-install-skill/SKILL.md)。

### 归档本机 skill

```sh
python3 skills/meta/mas-collect-skill/scripts/collect_skill.py scan
python3 skills/meta/mas-collect-skill/scripts/collect_skill.py collect <name> --domain coding --apply

# 手动改动 skill 后，重建 README 索引
python3 skills/meta/mas-collect-skill/scripts/collect_skill.py sync-readme
```

默认 dry-run，写入前会先做脱敏并列出命中项；`--apply` 会重建根 / 领域 README 索引，并默认提交和推送。完整说明见 [`skills/meta/mas-collect-skill/SKILL.md`](skills/meta/mas-collect-skill/SKILL.md)。

各 agent 的目录和 scope 定义见 [`docs/installing.md`](docs/installing.md) 与 [`config/agents.yaml`](config/agents.yaml)。

### 新增 skill

见 [`docs/adding-a-skill.md`](docs/adding-a-skill.md) 与 [`docs/conventions.md`](docs/conventions.md)。

## 支持的 agent

| Agent | 全局（user） | 项目级（project） |
|---|---|---|
| Claude Code | `~/.claude/skills` | `.claude/skills` |
| Codex | `~/.codex/skills` | `.codex/skills` |
| OpenCode | `~/.config/opencode/skills` | `.opencode/skills` |
| CommandCode | `~/.commandcode/skills` | `.commandcode/skills` |
| WorkBuddy | `~/.workbuddy/skills` | `.workbuddy/skills` |
| 共享目录 | `~/.agents/skills` | `.agents/skills` |

> 项目级路径按各工具约定配置；首次安装时由 `mas-install-skill` 校验目标目录是否被该工具识别。OpenCode 本机同时存在 `~/.opencode/skills`，已在 `config/agents.yaml` 中作为备选路径记录。
> `~/.agents/skills` 是 `skills` CLI 的共享目录，不是 Codex 专属；Codex 自身的目录是 `~/.codex/skills`。

## 维护约定

- 自维护的个人 skill 统一使用 `mas-` 前缀，目录名与 `SKILL.md` 的 `name` 一致，例如 `mas-ship-work`；未来新增的个人 skill 一律带此前缀。`upstream/` 保持上游原名。
- 本地 skill 必须有 `SKILL.md`，frontmatter 至少包含 `name`、`description`。
- 上游 skill 的 `UPSTREAM.md` 必须记录 `repo`、`subpath`、`ref`、`license`、`last_seen_version`。
- 新增、删除、改名 skill 后用 `mas-collect-skill sync-readme` 重建本文件与领域 `README.md` 的 Skill 索引；`collect --apply` 会自动执行。
- 提交前扫描敏感信息；不要提交 `.env`、`.zentao.env`、真实项目文件和评测产物。

## License

[MIT](LICENSE)
