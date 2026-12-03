# 新增 / 归集 skill

## 0. 先判断类型

| 情况 | 去向 |
|---|---|
| 自己写的，需要在本仓库持续迭代 | `skills/<domain>/<name>/` |
| 来自独立开源仓库，只需要安装 | `upstream/<domain>/<name>/UPSTREAM.md` |
| 含内部信息、客户数据、真实项目名 | `local-skills/`（已 gitignore）或私有仓库 |

## 1. 归集本机已有的 skill

本机常见 skill 目录：

```text
~/.claude/skills
~/.codex/skills
~/.config/opencode/skills
~/.opencode/skills
~/.commandcode/skills
~/.workbuddy/skills
~/.agents/skills
```

先找上游线索，再决定是 local 还是 upstream：

- `skill-release.json` 里的 `source.repository`
- `package.json` 里的 `repository` / `homepage`
- `SKILL.md` frontmatter 里的 `metadata.source` / `author`
- 插件缓存目录里的 `.claude-plugin/plugin.json`
- `~/.agents/.skill-lock.json` 里的 `sourceUrl` / `sourceType`
- 能否明确找到 GitHub 仓库、skill 子目录和 license

找到上游 → 走第 2 节；找不到 → 走第 3 节。

## 2. 添加 upstream 指针

```sh
mkdir -p upstream/<domain>/<name>
${EDITOR:-vi} upstream/<domain>/<name>/UPSTREAM.md
```

按 [`conventions.md`](conventions.md) 第 4 节填写 frontmatter。正文至少写：

- 上游仓库和 skill 子目录；
- 安装 / 更新方式；
- 许可证；
- 已知依赖或版本注意事项。

不要 `git clone` 源码进本仓库；不要在上游目录里放 `SKILL.md`。

最后更新 `README.md` 的 Skill 索引。

## 3. 添加 local skill

```sh
mkdir -p skills/<domain>/<name>
# 按需创建 references/ scripts/ assets/ evals/
```

复制或新写 `SKILL.md`，按 [`conventions.md`](conventions.md) 第 3 节填写 frontmatter。

然后做脱敏：

- 内网域名、IP、账号、密码、cookie → 占位符或本地 `.env`。
- 真实项目名、任务号、客户名、合同/案件信息 → 通用示例。
- 个人姓名、手机号、邮箱、登录账号 → 占位符（除非你明确同意公开）。
- 评测用例里的真实数据同样要改写；无法脱敏就不要放进公开仓库。

本机原 skill 不需要修改；归档的是复制后的公开版本。

## 4. 验证

```sh
# 目录结构
find skills upstream -maxdepth 4 -type f | sort

# 敏感词初筛（人工复核输出）
grep -rniE "(password|passwd|secret|token|cookie|api[_-]?key|/Users/|@[a-z0-9.-]+\.[a-z]{2,})" \
  --exclude-dir=.git --exclude-dir=node_modules .

# 变更范围
git status --short
git diff --cached
```

- local skill 必须有 `SKILL.md`，且 `name` 与目录名一致。
- upstream 目录必须只有 `UPSTREAM.md`。
- `README.md` 索引已更新。

## 5. 提交

```sh
git add <files>
git commit -m "feat: add <name> skill"
```

不要擅自 push；等用户确认后再推送。

## 未来：collect-skill

`skills/meta/collect-skill` 实现后，会自动化：

1. 扫描本机各 agent 的 skill 目录；
2. 判定 local / upstream；
3. 脱敏并复制到 `skills/`，或生成 `UPSTREAM.md`；
4. 更新 README 索引；
5. 输出变更预览，确认后写入。
