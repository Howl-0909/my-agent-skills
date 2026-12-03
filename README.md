# my-agent-skills

个人维护的 agent skill 集合，以 coding 为主，逐步扩展到工作文档处理与视频制作。目标是一套仓库同时适配本机的 Claude Code、Codex、OpenCode、CommandCode、WorkBuddy 等工具。

## 设计原则

1. **自研完整归档，第三方只放指针**：本仓库维护的 skill 放在 `skills/`；有独立上游仓库的第三方 skill 只在 `upstream/` 放一个 `UPSTREAM.md`，安装时优先从原始仓库获取，避免副本漂移。
2. **领域优先**：先按 `coding` / `documents` / `video` 分领域，再按 skill 名分目录；`meta` 放管理 skill 自身的工具。
3. **多 agent 数据驱动**：每个 agent 的全局/项目级 skill 目录与安装方式统一记录在 `config/agents.yaml`，未来由 `install-skill` 读取。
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
│       ├── collect-skill/
│       └── install-skill/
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
| mattpocock-skills | coding | upstream bundle | [mattpocock/skills](https://github.com/mattpocock/skills) | 从上游安装 |
| ship-work | coding | local | 本仓库 | 可用 |
| collect-skill | meta | local（计划） | 本仓库 | 未实现 |
| install-skill | meta | local（计划） | 本仓库 | 未实现 |

> 含内部信息的 skill 不进入公开仓库。需要和公开 skill 一起维护时，放在仓库根目录的 `local-skills/`（已 gitignore）或单独的私有仓库。

## 快速开始

### 浏览可用 skill

- 本地归档：`skills/<领域>/<skill>/SKILL.md`
- 第三方上游：`upstream/<领域>/<skill>/UPSTREAM.md`，其中记录了仓库、子目录、许可证和安装方式。

### 安装到某个 agent

`install-skill` 尚未实现。当前先按 `UPSTREAM.md` 里的说明手动安装；实现后统一用：

```sh
install-skill <skill> --agent <agent> --scope user|project|shared
```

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

> 项目级路径按各工具约定配置；首次安装时由 `install-skill` 校验目标目录是否被该工具识别。OpenCode 本机同时存在 `~/.opencode/skills`，已在 `config/agents.yaml` 中作为备选路径记录。

## 维护约定

- skill 目录名使用 kebab-case，例如 `code-review`、`zentao-task-sync`。
- 本地 skill 必须有 `SKILL.md`，frontmatter 至少包含 `name`、`description`。
- 上游 skill 的 `UPSTREAM.md` 必须记录 `repo`、`subpath`、`ref`、`license`、`last_seen_version`。
- 新增或删除 skill 后同步更新本文件的 Skill 索引。
- 提交前扫描敏感信息；不要提交 `.env`、`.zentao.env`、真实项目文件和评测产物。

## License

[MIT](LICENSE)
