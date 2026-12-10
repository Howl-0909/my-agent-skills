# spec issue 交付

## 先判断 tracker

以当前工作目录所在仓库为准：

```bash
git remote -v
```

- remote 指向 GitLab → 用 `glab`；指向 GitHub → 用 `gh`；两者都有时优先 `origin`，仍不确定就问用户。
- 检查登录：`glab auth status` / `gh auth status`。未登录就停，让用户先登录。
- 读仓库约定，不存在就跳过，不要套用其他仓库的规则：
  - `AGENTS.md` / `CLAUDE.md`
  - `docs/agents/issue-tracker.md`、`docs/agents/triage-labels.md`
  - `.gitlab/issue_templates/` / `.github/ISSUE_TEMPLATE/`
  - 最近的 issue 标题与标签（学习风格，不照搬内容）
- 用 `glab label list` / `gh label list` 取真实标签，只使用仓库里存在的标签。

## 两个文件，不要混

```text
.specs/<slug>/issue.md          # 最终发布物：干净正文，可直接 --description-file
.specs/<slug>/issue-preview.md  # 本地：标题、范围、待确认项，不发布
```

- `issue.md` 是**唯一**会进 issue 的内容。开头只有两行来源说明，然后直接是 PRD 全文。
- `issue-preview.md` 是建单前给用户看的摘要——标题、目标仓库、范围、页面数、验收标准数、未决问题数、行为差异数、建议标签。它不会发布，也不应该被拼进 `issue.md`。
- 不要在 `issue.md` 里写“待确认摘要”“开发交接单”“生成过程说明”。这些都会污染新会话的上下文。

## issue 必须自包含，但不带过程

`.specs/` 是本地工作区，通常被 gitignore，其他机器、其他会话、其他成员看不到。因此：

- **PRD 全文必须写进 issue 描述**，不能只放本地路径。
- **不要把本地过程文件塞进去**：`brief.md`、`decisions.md`、`changes.md`、`trace.md`、截图清单、评审轮次、leader 反馈、完整追溯矩阵都不进 issue。
- 目标体积 **≤ 40KB，硬上限 48KB**。超了先删过程内容、重复描述和代码现状长文，不要删验收标准和边界。
- 代码落点只保留 3–8 个最关键入口；优先 `path#symbol`，非必要不写行号。
- 原型截图除非编码了无法用文字表达的决定，否则不上传；新会话看不到 `.specs/`，截图链接也可能失效。

## 标题

跟随仓库既有风格。没有明显风格时，默认：

```text
enhancement(<模块>): <中文标题>
```

模块写产品/功能域，不写代码目录。标题用结果描述，不用“实现 XXX”这种过程描述。参考仓库里最近的 enhancement issue，不要自创前缀。

## 正文结构

```markdown
> 实现 spec：以本 issue 为准。原型为沟通稿，不作为实现依据。
> 来源：<需求文件名> / 原型 v<N> / 生成日期 YYYY-MM-DD

# PRD — <标题>

<PRD 全文，第 0–13 节>
```

不要额外的“开发交接单”段落。实现入口已经在 PRD 第 12 节；来源已经在开头两行。

## 标签与指派

- 默认只加 `enhancement`（或仓库里对应的类型标签）。
- **不要**自动加优先级、`bug`、`bug-fixed`、状态类标签。
- `ready-for-agent` 只在两个条件同时满足时才建议加：用户明确说准备让 `implement` / AFK agent 直接接；PRD 第 11 节没有未决问题。加之前问一句。
- 不指派执行人，除非用户明确给出账号。署名/分派由团队决定。
- 已有父 issue 时，在正文写 `Parent #N`；需要阻塞关系时写 `Blocked by #N`。GitLab 的 `Closes #N` 在非默认分支合并时不会自动关闭，链接仅作记录。

## 创建命令

GitLab：

```bash
glab issue create -R <group/repo> \
  --title "enhancement(<模块>): <标题>" \
  --description-file .specs/<slug>/issue.md \
  --label enhancement
```

GitHub：

```bash
gh issue create -R <owner/repo> \
  --title "enhancement(<模块>): <标题>" \
  --body-file .specs/<slug>/issue.md \
  --label enhancement
```

创建前必须让用户看到 `issue-preview.md` 的摘要，并得到明确确认。创建是对外可见动作。

## 创建后

1. 把 issue 编号、URL、创建时间、标签写回 `.specs/<slug>/state.json` 的 `issue` 字段。
2. `issue.md` 已经是发布正文，不需要再改；`issue-preview.md` 留在本地，供追溯。
3. 在聊天里给出结果：标题、编号、URL、标签、未决问题数量、行为差异数量。
4. 告诉用户下一步：
   - 新会话执行 `glab issue view <N>`（或 `gh issue view <N>`）即可拿到全部实现上下文。
   - 如果要用 `implement`，建议先 `to-tickets <N>` 拆 tracer-bullet tickets；不需要再跑 `to-spec`，避免重复建单。
   - 按仓库 `AGENTS.md` 建分支实现；实现完成后按团队流程收尾。

## 安全与隐私

- 不把密钥、token、客户真实数据、个人手机号/邮箱写进 issue。
- PRD 里的示例数据用脱敏值。
- 原型截图如果包含真实客户信息，先打码或换 mock 数据。
- GitLab/GitHub 的通知会 @ 到真实账号；不要在正文里写 `@name`，除非确实要通知对方。
