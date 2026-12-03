---
name: mattpocock-skills
description: Matt Pocock 的工程 skill 套件，覆盖需求打磨、TDD、bug 诊断、代码评审、领域建模、PR、研究、handoff 等。
kind: upstream-bundle
upstream:
  repo: https://github.com/mattpocock/skills
  subpath: skills
  ref: main
  license: MIT
  last_seen_version: "1.3.1"
  checked_at: "2026-12-03"
install:
  preferred: official
  fallback: git
  official_hint: https://github.com/mattpocock/skills
requirements: []
targets: [claude-code, codex, opencode, commandcode, workbuddy]
---

# Matt Pocock Skills（上游指针）

本仓库不保存源码副本。这是一个 bundle，归档时版本 1.3.1，插件清单包含 27 个 skill，位于上游 `skills/{engineering,productivity,misc,...}/<name>/SKILL.md`。

## 上游信息

- 仓库：https://github.com/mattpocock/skills
- Bundle 根目录：`skills/`
- 许可证：MIT
- 归档时版本：1.3.1（本机通过 Claude Code 插件缓存使用）
- 官方页面：https://skills.sh/mattpocock/skills

## 包含的 skill（按分类）

- `engineering/`：ask-matt、diagnosing-bugs、grill-with-docs、triage、improve-codebase-architecture、setup-matt-pocock-skills、tdd、to-spec、to-tickets、wayfinder、implement、implement-spec、prototype、research、domain-modeling、codebase-design、code-review、pr、retro、wizard
- `productivity/`：grill-me、grilling、handoff、teach、to-questionnaire、wait-what、writing-for-agents

以 `plugin.json` 和上游目录为准；升级后可能增减。

## 安装

### Claude Code

```sh
claude plugin install mattpocock-skills@claude-plugins-official
```

插件默认自动更新。

### Codex

```sh
codex plugin marketplace add mattpocock/skills
codex plugin add mattpocock-skills@mattpocock
```

### 其他 agent / 只想装单个 skill

```sh
npx skills@latest add mattpocock/skills -a opencode
```

安装时选择需要的 skill；建议包含 `setup-matt-pocock-skills`，并在每个仓库运行一次 `/setup-matt-pocock-skills`。

### 回退：git

从上游 `skills/<category>/<name>/` 取单个 skill 目录，放到目标 agent 的 skill 目录。不要整目录覆盖，避免冲掉本地定制。

## 注意

- 这是 bundle，不是单个 skill；安装工具需要支持按分类 / 名称选择。
- 升级按 skill 为单位；整包覆盖前先确认本地是否有定制。
- 上游许可证为 MIT。
