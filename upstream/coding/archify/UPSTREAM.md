---
name: archify
description: 把需求、Mermaid 或代码仓库证据转成可交互的架构/流程/时序/数据流/ERD/类图/树/时间线/瀑布图 HTML，并支持深浅色、动效与图片/SVG/WebM 导出；也可把一个回答做成一页式解释页。
kind: upstream
upstream:
  repo: https://github.com/tt-a1i/archify
  subpath: archify
  ref: main
  license: Apache-2.0
  last_seen_version: "3.3.4"
  checked_at: "2026-12-03"
install:
  preferred: official
  fallback: git
  official_hint: https://archify.si/
requirements: ["node>=18"]
targets: [claude-code, codex, opencode, commandcode, workbuddy]
---

# Archify（上游指针）

本仓库不保存 Archify 源码副本。安装时优先使用上游官方安装方式，或从原始仓库的 `archify/` 子目录获取。

## 上游信息

- 仓库：https://github.com/tt-a1i/archify
- Skill 子目录：`archify/`
- 许可证：Apache-2.0
- 归档时上游版本：3.3.4（本机曾安装 3.2.0）
- 官方站点：https://archify.si/
- 运行依赖：Node.js >= 18

## 安装

### 推荐：上游官方安装器

默认会同时安装 `archify` 和配套的 `archify-pr`：

```sh
npx -y skills@latest add https://archify.si \
  --skill archify --skill archify-pr \
  --agent claude-code --global --copy --yes
```

`--agent` 可换成 `codex`、`opencode`、`cursor`、`github-copilot`；去掉 `--global` 即项目级安装。

### 回退：从原始仓库取 skill 目录

```sh
git clone --depth 1 https://github.com/tt-a1i/archify.git ~/.cache/my-agent-skills/archify
ln -sfn ~/.cache/my-agent-skills/archify/archify ~/.claude/skills/archify
```

其他 agent 把 `~/.claude/skills` 换成 `config/agents.yaml` 中对应目录。git 方式不会自动带上 `archify-pr`，需要时单独安装。

## 更新

- 官方安装器：重新执行安装命令，或按上游 README 的 update 流程。
- git 方式：`git -C ~/.cache/my-agent-skills/archify pull`，symlink 会直接生效。
- 更新前查看上游 [CHANGELOG](https://github.com/tt-a1i/archify/blob/main/CHANGELOG.md) 和 releases。

## 注意

- 不要把上游源码复制进本仓库。
- 本文件的 `last_seen_version` 只是归档时的上游版本，不代表本机已安装版本。
- 上游许可证为 Apache-2.0；如未来复制代码进本仓库，需要保留 LICENSE / NOTICE。
