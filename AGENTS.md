# AGENTS.md

本文件约束所有在这个仓库里工作的 agent。Claude Code 通过 `CLAUDE.md` 的 `@AGENTS.md` 引入。

## 仓库定位

`my-agent-skills` 是个人 skill 集合：`skills/` 存本仓库完整维护的 skill，`upstream/` 存第三方 skill 的指针。不要在本仓库复制第三方源码。

## 硬性规则

1. **先判断类型**
   - 自研、需要在本仓库修改：`skills/<domain>/<name>/`。
   - 有独立上游仓库、只需安装：`upstream/<domain>/<name>/UPSTREAM.md`，不要复制源码。
   - 含内部信息、客户数据、真实项目名/任务号：不要放入公开仓库；放 `local-skills/`（已 gitignore）或单独的私有仓库。
2. **本地 skill 必须有 `SKILL.md`**，frontmatter 至少：

   ```yaml
   ---
   name: <kebab-case>
   description: <何时使用，含触发词>
   ---
   ```

   可选字段：`metadata.domain`、`metadata.requires`、`metadata.targets`。
3. **上游指针必须使用 `UPSTREAM.md`**，frontmatter 至少包含：

   ```yaml
   ---
   name: <skill 或 bundle 名>
   kind: upstream | upstream-bundle
   upstream:
     repo: <git url>
     subpath: <skill 在上游仓库中的目录>
     ref: <branch/tag/commit>
     license: <SPDX>
     last_seen_version: <version>
     checked_at: <YYYY-MM-DD>
   install:
     preferred: git | skills-cli | official
     fallback: <...>
   targets: [claude-code, codex, opencode, commandcode, workbuddy]
   ---
   ```
4. **不要提交敏感信息**：密钥、token、cookie、内网域名、真实项目/任务/客户名、个人账号。提交前至少人工检查 `git diff --cached`，并跑一次敏感词扫描。
5. **提交与推送**：默认完成修改后报告变更，等用户确认再提交/推送。例外：`mas-collect-skill` 的归档流程已获用户授权，复核通过后默认提交并推送；发现敏感信息或未确认的业务信息时不得提交。
6. **新增领域**：在 `skills/` 和 `upstream/` 下同时建同名目录，并放一个 `README.md` 说明收录范围。
7. **两个 meta skill 已实现**：`skills/meta/mas-collect-skill` 与 `skills/meta/mas-install-skill` 各自包含 `SKILL.md`、`README.md` 和 `scripts/`。修改行为时同步更新 `SKILL.md`、脚本帮助和 `docs/`，不要只改其中一处。
8. **索引同步**：新增、删除、改名 skill 后运行 `mas-collect-skill sync-readme`（`collect --apply` 会自动执行），按实际内容重建根 `README.md` 与领域 `README.md` 的 Skill 索引。
9. **命名前缀**：`skills/` 与 `local-skills/` 下自维护的个人 skill 统一使用 `mas-` 前缀，目录名与 `SKILL.md` 的 `name` 一致（例如 `mas-ship-work`）。未来新增的个人 skill 一律加这个前缀，便于在 agent 工具中识别和引用；`upstream/` 指针保持上游原名，不改前缀。

## 目录约定

- `skills/<domain>/<name>/`：完整 skill，含 `SKILL.md`、`references/`、`scripts/`、`assets/` 等。
- `upstream/<domain>/<name>/UPSTREAM.md`：只有指针，没有 `SKILL.md`。
- `config/agents.yaml`：agent 路径与 scope 的唯一来源；不要在脚本里硬编码 `~/.claude/skills` 等路径。
- `docs/`：仓库维护文档，不是 skill。

## 领域

- `coding`：开发、调试、测试、评审、发布、任务同步。
- `documents`：工作文档处理（Word/Excel/PDF/报告）。
- `video`：视频制作（脚本、剪辑、字幕、素材）。
- `meta`：管理 skill 的 skill。

## 验证清单

- [ ] 目录名 kebab-case
- [ ] 本地 skill 有合法 `SKILL.md`；上游目录只有 `UPSTREAM.md`
- [ ] 没有敏感信息
- [ ] `README.md` 索引已更新
- [ ] `git status` 中没有意外文件
