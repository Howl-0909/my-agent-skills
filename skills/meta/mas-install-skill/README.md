# mas-install-skill

把本仓库的 skill 安装到本机 agent：自动检测已安装的工具，按用户选择安装到全局或项目目录，默认软链。

- 完整流程与安全边界：[`SKILL.md`](SKILL.md)
- 实现：[`scripts/install_skill.py`](scripts/install_skill.py)

## 快速使用

```sh
# 看本机装了哪些 agent
python3 skills/meta/mas-install-skill/scripts/install_skill.py detect

# 看仓库里有哪些 skill
python3 skills/meta/mas-install-skill/scripts/install_skill.py list

# 不指定 skill：列出清单并交互选择
python3 skills/meta/mas-install-skill/scripts/install_skill.py install

# 装到所有检测到的 agent
python3 skills/meta/mas-install-skill/scripts/install_skill.py install mas-ship-work --agent all --scope user

# 跨机器：先 git pull --ff-only，再安装
python3 skills/meta/mas-install-skill/scripts/install_skill.py install mas-idea-to-issues \
  --pull --agent all --scope user

# 只装到当前项目
python3 skills/meta/mas-install-skill/scripts/install_skill.py install mas-ship-work \
  --agent claude-code,codex --scope project --project-root .
```

## 行为

- 路径唯一来源是 `config/agents.yaml`，不硬编码 agent 目录。
- 不指定 skill 时只从仓库列候选，不扫描用户目录；TTY 下交互选择，非 TTY / `--json` 返回 `needs_selection` 清单。
- scope：`user` 全局、`project` 当前项目、`shared` 共享目录 `~/.agents/skills`。
- 默认 `symlink`，`git pull` 后自动生效；会缓存 skill 的 App 可用 `--method copy`。
- 已存在目标不覆盖；`--force` 会先备份为 `.bak-<时间>`。
- 上游 skill：`install.preferred: official` 时只打印官方安装方式；用户同意才用 `--upstream-method git`。
- bundle 用 `--member` 指定成员，不整包覆盖。
- 密钥来自 skill 的 `.env.example`，存到 `~/.config/my-agent-skills/secrets/<skill>.env`（0600），不进入仓库。
- 安装记录在 `~/.config/my-agent-skills/installed.json`，支持 `status`、`update`、`uninstall`。
- 跨机器用 `--pull` 先同步仓库；仓库路径变化后用 `update` 按记录重新链接。
