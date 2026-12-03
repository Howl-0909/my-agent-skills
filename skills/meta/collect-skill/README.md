# collect-skill（计划中）

目标：把本机各 agent 目录里的个人 skill 归集到本仓库。

计划行为：

1. 扫描 `~/.claude/skills`、`~/.codex/skills`、`~/.config/opencode/skills`、`~/.commandcode/skills`、`~/.workbuddy/skills`、`~/.agents/skills`。
2. 判定 local / upstream：
   - 有上游仓库、license、版本 → 生成 `upstream/<domain>/<name>/UPSTREAM.md`；
   - 否则复制到 `skills/<domain>/<name>/`。
3. 脱敏：内网域名、账号、真实项目名/任务号、个人身份信息替换为占位符或本地配置。
4. 更新 `README.md` 索引。
5. 默认 `--dry-run`，确认后写入。

状态：未实现。实现前本目录只有 `README.md`，不要创建 `SKILL.md`。
