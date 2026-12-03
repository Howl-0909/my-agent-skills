# 仓库约定

## 1. 两类 skill

| 类型 | 位置 | 内容 | 安装来源 |
|---|---|---|---|
| local | `skills/<domain>/<name>/` | 完整内容，含 `SKILL.md` | 本仓库 |
| upstream | `upstream/<domain>/<name>/UPSTREAM.md` | 只有一个指针 md | 原始仓库 |

判定顺序：

1. 有独立 git 仓库、官方安装方式或明确的上游版本号 → **upstream**。
2. 自己编写、需要在本仓库持续迭代 → **local**。
3. 含内部信息、客户数据、真实项目名/任务号 → **不进入公开仓库**，放 `local-skills/`（已 gitignore）或单独的私有仓库。

不要把 upstream skill 的源码复制进 `skills/`，也不要在 `upstream/` 目录里放 `SKILL.md`。这样 agent 扫描 `SKILL.md` 时不会把指针目录误认为可安装 skill。

## 2. 目录与命名

```text
skills/<domain>/<name>/
├── SKILL.md              # 必需
├── .env.example          # 可选：声明需要的环境变量，只写键不写值
├── references/           # 可选：详细参考资料
├── scripts/              # 可选：可执行脚本
├── assets/               # 可选：模板、图片等
└── evals/                # 可选：评测用例（公开前必须脱敏）

upstream/<domain>/<name>/
└── UPSTREAM.md           # 必需，且只有这个文件
```

- 目录名使用 kebab-case，并与 `SKILL.md` 的 `name` 一致。
- 自维护的个人 skill 统一使用 `mas-` 前缀（`skills/` 与 `local-skills/` 都适用），例如 `mas-ship-work`、`mas-collect-skill`。新增个人 skill 必须带此前缀，便于在 agent 工具中识别；`upstream/` 保持上游原名，不改前缀。
- 领域目录：`coding`、`documents`、`video`、`meta`。
- 不属于任何现有领域时，先和用户确认，再新增领域目录。

## 3. `SKILL.md` 规范

```markdown
---
name: example-skill
description: 一句话说明何时使用，包含用户可能说出的触发词。
metadata:
  domain: coding
  requires: [python3, openpyxl]
  targets: [claude-code, codex, opencode, commandcode, workbuddy]
---

# 标题

操作说明、硬性规则、脚本入口、验证方式。
```

- `name`：kebab-case，与目录名一致；个人 skill 必须带 `mas-` 前缀。
- `description`：写清触发场景和关键词，避免“通用助手”这类无法判断的描述。
- `metadata.requires`：运行依赖，供安装时做 preflight。
- `metadata.targets`：已确认兼容的 agent；省略表示全部适用。
- 正文优先写“怎么做”和“不要做什么”，不要把大段参考资料塞进来，放到 `references/`。

### 3.1 密钥声明

skill 需要 token、密码等配置时，在 skill 目录放 `.env.example`：只写键和注释，不写真实值。

```sh
# .env.example
ZENTAO_TOKEN=
ZENTAO_BASE_URL=
```

- `.env.example` 要提交；`.env` 已被 `.gitignore` 忽略。
- 运行时从仓库外的密钥库加载：
  `set -a; . "${MY_AGENT_SKILLS_SECRETS_DIR:-$HOME/.config/my-agent-skills/secrets}/<skill>.env"; set +a`
- `mas-install-skill secrets <skill> --check` 据此提示缺失的键；值写到 `~/.config/my-agent-skills/secrets/`，不进入仓库。
- 不要把真实值写进 `SKILL.md`、脚本默认值或 `UPSTREAM.md`。

## 4. `UPSTREAM.md` 规范

```markdown
---
name: archify
kind: upstream
upstream:
  repo: https://github.com/tt-a1i/archify
  subpath: archify
  ref: main
  license: Apache-2.0
  last_seen_version: 3.3.4
  checked_at: 2026-12-03
install:
  preferred: git
  fallback: official
requirements: [node>=18]
targets: [claude-code, codex, opencode, commandcode, workbuddy]
---

# 上游说明

- 为什么只放指针
- 上游结构（skill 在仓库的哪个目录）
- 安装与更新方式
- 许可证与注意事项
```

字段说明：

- `kind`：`upstream`（单个 skill）或 `upstream-bundle`（一组 skill）。
- `subpath`：单个 skill 时指向该 skill 目录；bundle 时指向 skill 集合根目录。
- `ref`：默认 `main`；需要可复现时固定 tag 或 commit。
- `last_seen_version`：归档时看到的上游版本，不保证等于本机已安装版本。
- `install.preferred`：`git`、`skills-cli` 或 `official`。
- `requirements`：安装/运行依赖，例如 `node>=18`、`python3`。
- `targets`：已确认可用的 agent。

## 5. Bundle

- 使用 `kind: upstream-bundle`，`upstream.subpath` 指向 bundle 根目录。
- 在正文列出分类和包含的 skill，供 `mas-install-skill` 做整包或单个安装。
- 不要把 bundle 拆成多个指针，除非其中某个 skill 需要独立的版本、许可证或安装方式。

## 6. 公开仓库安全

禁止提交：

- 密钥、token、cookie、密码、私钥。
- 内网域名、IP、VPN 地址、内部系统路径。
- 真实项目名、任务号、客户名、合同/案件信息。
- 个人手机号、邮箱、登录账号、真实姓名（除非你明确同意公开）。

处理方式：

- 用 `<your-host>`、`<your-account>`、`<project-id>` 等占位符。
- 把环境相关配置移到用户本地的 `.env` / `.zentao.env`，并在 `SKILL.md` 里说明如何配置。
- 评测用例（`evals/`）里的真实项目名、任务号、任务描述必须改写为通用示例；无法脱敏就不要放进公开仓库。
- `.env`、`.zentao.env`、`local-skills/` 已在 `.gitignore` 中。

## 7. 版本与更新

- 本地 skill 用 git 历史管理版本；需要时在 `metadata.version` 记录语义版本。
- 上游 skill 只记录 `last_seen_version` 和 `checked_at`，不复制上游 changelog。
- 更新上游指针时，先确认上游结构/许可证是否变化，再更新版本和安装说明。
- 不要把本机已装版本写死成 `last_seen_version`；两者可能不同。

## 8. 验证清单

- [ ] 目录名 kebab-case，`name` 与目录名一致；个人 skill 带 `mas-` 前缀，upstream 保持上游原名
- [ ] local skill 有合法 `SKILL.md`；upstream 目录只有 `UPSTREAM.md`
- [ ] `.env.example` 只有键，没有值
- [ ] 没有敏感信息
- [ ] `UPSTREAM.md` 字段完整
- [ ] `README.md` 索引已更新
- [ ] `git status` 中没有意外文件
