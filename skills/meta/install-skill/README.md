# install-skill（计划中）

目标：把仓库内的 skill 安装到目标 agent，并选择作用范围。

计划行为：

1. 从 `skills/` 或 `upstream/` 解析 skill。
2. 读取 `config/agents.yaml`，确定 agent 的 user / project 目录和安装方式。
3. 支持 scope：`user`（全局）、`project`（当前项目）、`shared`（`~/.agents/skills`）。
4. local skill：symlink 或 copy。
5. upstream skill：优先从 `UPSTREAM.md` 记录的上游仓库 / 官方安装方式获取，核对版本和 license；不复制过期副本。
6. 支持 `--list`、`--dry-run`、`--update`、`--uninstall`、`--force`。
7. 记录安装状态，避免静默覆盖。

状态：未实现。实现前本目录只有 `README.md`，不要创建 `SKILL.md`。
