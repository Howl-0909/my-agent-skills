---
name: mas-ship-work
description: 开发收尾：把当前分支提交、验证、推送，创建 GitLab MR 或 GitHub PR，CI 通过后合并，并按项目规范处理关联 issue。用户说 mas-ship-work、ship、收尾、交付这次开发、提交并发 MR/PR、合并这个分支时使用；目标是把现有分支走到合并就用，不必说出 skill 名。只做收尾，不负责从主干切新分支。
metadata:
  domain: coding
  requires: [git, gh 或 glab]
  targets: [claude-code, codex, opencode, commandcode, workbuddy]
  version: 0.2.0
---

# Ship Work

把已经开发完的当前分支送到终点。调用即授权完成到合并，不要逐项确认分支名、提交信息、PR 文案。

## 边界

- 只收尾已有分支。当前在 `main` / `master` 或 detached HEAD 时停下。
- 不写业务代码，除非验证或 CI 失败需要修。
- 只在认证失败、审批/权限阻塞、平台故障、issue 无法判断时问用户。

## 先读规范

读根目录 `AGENTS.md`、`CLAUDE.md`（有嵌套读最近的），记下：主干分支、合并策略（默认 squash、删源分支）、验证命令、bug issue 标记规范。

平台看 remote host：含 `github` 用 `gh`，含 `gitlab` 用 `glab`。remote 被镜像/网关重写、看不出 host 时，读 `git config shipwork.platform`；仍不确定就看哪个 CLI 已认证。未登录就停，不要让用户贴 token。

## 流程

1. **找 issue**：用户指定 > MR/PR 已有引用 > 提交信息 > 分支名编号。判断不了就列出来问。判断是否 bug：用户说明 > 平台 issue type > label/标题含 `bug` / `defect` / `缺陷`；拿不准就问。
2. **提交**：有未提交改动就提交。信息用 Conventional Commits，项目规范优先。发现 `.env`、密钥、客户数据或明显无关的文件时停下，让用户决定。提交信息不写 `Closes` / `Fixes` / `Resolves`，用 `Refs #N`。
3. **验证**：先跑改动相关检查，再跑完整 lint / typecheck / test / build。失败修根因后重跑；不跳过、不 `--no-verify`、不删断言。
4. **同步推送**：`git fetch`；落后主干就 `git merge origin/<base>`，解决冲突后重新验证。`git push -u origin <branch>`，绝不 force push。
5. **建 MR/PR**：已有就复用。用项目模板；没有模板就写变更摘要 + 验证结果 + issue 引用。
   - 普通 issue：`Closes #N`
   - bug issue：`Related to #N`，**绝不能用关闭关键词**
6. **等 CI 并合并**：不要用无超时的 `--watch`；轮询检查，失败读日志、修复、重推。通过后按项目策略合并（默认 squash、删源分支）。GitLab 立即合并要加 `--auto-merge=false`。以平台返回 `state=MERGED` 为准，不能只看命令退出码。
7. **处理 issue**：
   - 普通 issue：确认已关闭；没关就评论附链接后关闭。
   - bug issue：只认 `AGENTS.md` / `CLAUDE.md` 明文规范。有规范就按规范加 label、评论、保持 open；没有明文规范就评论附链接并关闭。仓库里存在 `待验证` 等 label 不算规范。
   - 只用已存在的 label，不新建。
   - 如果 bug issue 已被关闭关键词自动关闭，立即重新打开，移除关键词后按策略重做。
8. **收尾**：切回主干 `git pull --ff-only`，删本地分支；远端残留就 `git push origin --delete <branch>`。

## 不要做

force push、`reset --hard`、`--no-verify`、跳过检查、删测试；给 bug issue 写关闭关键词；创建不存在的 label。

## 报告

简短列出：分支与合并状态、MR/PR 链接、检查结果、每个 issue 的处理与最终状态、本地是否同步。未完成的事项明确写出。
