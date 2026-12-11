---
name: mas-prototype-to-prd
description: 把已经与 leader 对齐的原型、决策记录和原始概要需求，整理成一份精简、可直接执行的 PRD/Spec，并在 GitLab/GitHub 建一条干净的 spec issue，供新会话直接用 implement 实现。最终交付只保留实现契约，不附带 brief 转写、决策日志、评审轮次等中间过程。当用户说生成 PRD、写需求文档、把原型落成需求、准备开发交接、建 spec issue、从原型进入开发时使用。
metadata:
  short-description: 对齐后的原型/决策 → 精简 PRD → 干净 spec issue
  domain: coding
  requires: [git, glab 或 gh]
  targets: [claude-code, codex, opencode, commandcode, workbuddy]
  version: 0.3.0
---

# 原型定稿到可执行 PRD/Spec

## 这个 skill 解决什么

原型回答“长什么样、怎么点”，最终 spec issue 回答“实现按什么做、怎么验收”。新会话只会读这条 issue，可能直接用 `implement` / `implement-spec`，所以 issue 里**每一行都要么约束实现，要么用于验收**。

这个 skill 把 `.specs/<slug>/` 里的原型、决策和原始需求，连同必要的代码约束，压成一份精简 PRD，并落成一条干净的 spec issue。过程材料留在本地，不进入最终交付。

四条原则：

1. **最终交付是执行契约，不是过程档案。** brief 转写、D/A/Q 全量决策、评审轮次、leader 反馈、代码探索笔记、完整追溯矩阵都留在本地。
2. **只写能执行、能验收的内容。** 每个行为有触发条件、结果和边界；每条验收标准能被第三方复现。
3. **不掩盖未决问题，也不重复已解决的事。** 未决问题只留会改变实现的，每个写“先按什么做”；已确认的决策直接写进行为规格。
4. **PRD 不能悄悄改变已确认原型的行为。** 任何行为差量先列出来让用户确认，再写进第 10 节；不要埋在第 11 节或决策日志里。

## 执行边界（硬性）

- **在当前工作目录执行**：不创建、不进入 git worktree，不执行 `git worktree add`，不调用 `EnterWorktree`/`ExitWorktree`，不给 `Agent`/`Workflow` 传 `isolation: "worktree"`。PRD、issue、changes 都是本地文本，不需要隔离。
- **复用同一个工作区**：只读写当前项目的 `.specs/<slug>/`，从原型阶段沿用；不新建 slug 目录、不复制到 `.claude/worktrees/` 或临时目录。用户只给了原型文件时，才按“最小上下文”在同一个 `.specs/<slug>/` 下补齐。
- **默认不启动 subagent**：汇总事实、提取约束、写 PRD、写 issue 都由主会话完成；需要只读检索时最多 1 个只读 agent，无隔离，返回 `path:line`，由主会话落盘。同一阶段最多 1 个 agent，不并发重复劳动。
- **开始和结束各检查一次**：

  ```bash
  git worktree list
  git branch --list 'worktree-agent-*'
  ```

  出现本次运行产生的 `.claude/worktrees/agent-*` 或临时分支时，先报告；确认是本次残留后清理 worktree 和分支，不要动用户其他 workspace。

确实需要隔离的子任务（例如在另一分支试跑实现验证）必须在该子任务结束时移除 worktree、删除临时分支，并在 `decisions.md` 写明原因；本 skill 默认不需要。

## 交付物分层

```text
.specs/<slug>/
  brief.md            # 本地：需求转写，过程材料
  decisions.md        # 本地：D/A/Q 全量记录、评审轮次，过程材料
  prototype/          # 本地：原型与 history
  changes.md          # 本地：原型 → Spec 的行为差异与确认状态
  prd.md              # 最终：精简 PRD/Spec（≤40KB，硬上限 48KB）
  issue.md            # 最终：干净的 issue 正文（= 2 行来源 + PRD 全文）
  issue-preview.md    # 本地：建单前给用户看的待确认摘要，不发布
  trace.md            # 可选：本地全量追溯矩阵，不发布
```

- `prd.md` 和 `issue.md` 是**最终交付**，必须能独立阅读，不含本地过程引用。
- `issue.md` 不是草稿：它必须可以直接 `--description-file` 提交。待确认摘要写进 `issue-preview.md` 或聊天，不写进 `issue.md`。
- `trace.md` 只在用户需要完整追溯时生成；它的内容不进入 issue。

## 输入与门槛

必需：

```text
.specs/<slug>/
  state.json
  brief.md
  decisions.md
  prototype/index.html
```

- `state.json.status` 不是 `aligned`：列出未决问题和假设，问用户是继续等 leader 确认，还是按“条件 PRD”推进。条件 PRD 允许生成，但状态标“条件定稿”，第 11 节不能为空。
- 用户只给了一个原型文件、没有工作区：先补齐最小上下文（原始需求、决策）。可以直接读原型和用户口述，但在第 13 节标出来源；不要假装有过完整对齐。
- 所有输出写回同一个 `.specs/<slug>/`：不要为 PRD 阶段另建目录，也不要复制到 worktree；`prd.md`、`issue.md`、`changes.md` 与原型阶段的文件并列。
- 已有 issue 或已有 spec：先搜索并读一下，避免重复建单。
- 用户想用 `to-spec` 发布：本 skill 只产出 `prd.md`，停在建单前；**不要两边都建 issue**。`to-spec` 的输入是当前会话，不是这份 PRD；如果要接，让用户在同一个会话里手动调用。

## 工作流

### 0. 输入新鲜度

先确认这份 PRD 不是基于过期材料：

1. **确认执行位置**：`pwd` 应为项目根，所有输入输出都在 `<cwd>/.specs/<slug>/`。跑一次 `git worktree list` 和 `git branch --list 'worktree-agent-*'`；发现本次产生的 worktree/分支先按执行边界清理，不要在任何副本里写 PRD。
2. 对 `state.json.source_files` 重新算 sha256/mtime，和记录值比较。
3. 对 `prototype/index.html` 重新算 sha256，和 `prototype_hash` 比较。
4. 任一不一致：明确告诉用户“PRD 将基于修改过的源文件/原型”，问是先重新生成 `brief.md`/原型，还是记录差异后继续。不要静默继续。

计算指纹：

```bash
python3 -c "import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" <file>
```

如果 `state.json` 是旧格式（`source_files` 为字符串数组），按这些路径补算并升级，不要丢记录。源文件通常不在仓库里，按绝对路径读取；只有确实不可访问时，才在第 13 节写“未计算（文件不可访问）”，并明确告诉用户，不要静默跳过。

### 1. 汇总事实（只用于本地）

读 `state.json`、`brief.md`、`decisions.md`、`prototype/index.html`。在本地建立追溯关系，不必写进 PRD：

| 原始需求（sheet/页面/原句） | 决策 | 原型页 | 状态 |
|---|---|---|---|

找出四类信息：

- **已定稿**：有决策或用户明确确认的行为 → 写进第 3–9 节；
- **假设**：`A-xxx` → 要么转成行为规格，要么留在第 11 节；
- **未决**：`Q-xxx` → 只留会改变实现的，进第 11 节；
- **错位**：原型有但文档没写的交互；文档有但原型没体现的内容 → 不要静默处理，问用户或进第 11 节。

完整的追溯矩阵写到本地 `trace.md`（可选），不要放进 `prd.md`。

### 2. 提取实现约束

PRD 要能指导开发，但不能变成代码现状分析。只提取**会改变实现**的约束，3–8 条，写进第 3.3 节和第 12 节：

- 现有路由/页面/组件里必须复用或不能复用的；
- 现有 API/实体/字段/权限模型里冲突或缺失的；
- 外部服务（第三方工商信息查询服务、短信、OCR 等）有没有对应能力；
- 数据迁移、兼容、开关、灰度；
- 现有枚举/评分/契约会受影响的地方。

重点检查这些容易漏的点：

- 首次登录/引导门禁现在怎么判断（localStorage 还是服务端）；
- 最新 Flyway 迁移版本；
- 现有枚举/字段与需求选项的冲突；
- 现有 DTO/接口缺哪些字段；
- 现有角色模型能不能表达需求里的角色；
- 数据权限是否会让“分派给别人”后对方看不到。

用 `rg` 搜文案、页面名、接口路径；引用优先 `path#symbol`，非必要不写行号。完整探索笔记留在 `decisions.md`，不要贴进最终 PRD。找不到就写“需要新增”，不要编造接口。

### 3. 写精简 PRD

保存到 `.specs/<slug>/prd.md`，严格使用 `references/prd-template.md` 的结构。写作时守住：

- **页面规格**覆盖：默认、空、加载、错误、无权限、超长文本、重复提交。
- **数据与接口**写清字段来源、校验、幂等、失败处理、权限。
- **验收标准**可观察、可判定、带验证方式；不写“体验更好”。
- **范围边界**具体到页面、角色、渠道、历史数据。
- **未决问题**只留会改变实现的，每个写“先按什么做”。
- **代码落点**只保留 3–8 个关键入口，放在第 12 节；正文不要到处引用 `path:line`。
- 中文写业务，标识符、路径、字段名保留英文原文。

目标体积 **≤ 40KB，硬上限 48KB**。超了先删过程内容、重复描述和代码现状长文，不要删验收标准和边界。PRD 是契约，不是汇报材料。

### 4. 原型 → Spec 差异闸门

这一步是防止“leader 看过 A，实现成 B”。在写第 10 节前，逐条对比：

- `decisions.md` 里已确认的 D-xxx；
- 原型上可见的 A-xxx 行为（尤其是按钮何时可用、必填项、默认值、跳转、角色）；
- 你准备写进 PRD 的行为。

找出所有**用户可见行为**的变化类型：

- 收紧：原型允许、PRD 不允许（例如原型允许分派 1 个任务就确认，PRD 要求 3 个）；
- 放宽：原型阻断、PRD 允许；
- 新增/删除：原型没有的页面/字段/步骤，或 PRD 去掉的；
- 默认值/文案/权限变化。

把结果写到 `.specs/<slug>/changes.md`：

```markdown
# 原型 → Spec 行为差异

| ID | 原型行为 | Spec 行为 | 原因 | 需确认 | 状态 |
|---|---|---|---|---|---|
| CHG-001 | 至少分派 1 个任务即可确认 | 三项任务全部分派后才可确认 | 避免“漏分派” | leader | 待确认 |
```

然后**逐条问用户**：这是 leader 已确认的，还是需要回去问？只有用户明确确认的，才写进 PRD 第 10 节，`changes.md` 状态改为“已确认”。确认来源写“leader 确认”“用户确认”或具体日期，不要写 `D-xxx`。需要 leader 确认的，写进第 11 节“未决问题”，`changes.md` 状态改为“已转入未决”，并写清“先按原型/推荐行为做”。不要长期停在“待确认”。

如果没有任何行为变化，`changes.md` 写“无”，PRD 第 10 节也写“无”。

不要把原型修改历史、评审轮次、leader 反馈原文贴进第 10 节；那里只放行为差量。

### 5. 自检

```bash
python3 <skill-dir>/scripts/check_prd.py .specs/<slug>/prd.md --root . --final
```

`--final` 会额外检查：过程性内容（变更记录、评审轮次、leader 反馈、决策日志、追溯矩阵、待确认摘要、`.specs/` 本地路径、`D-xxx`/`A-xxx` 决策编号）、体积（建议 ≤40KB，硬上限 48KB）、第 10 节是否存在、第 11 节格式、关键落点数量。

按输出修正；检查通过不等于内容正确，仍需人工过一遍：

- [ ] 每条验收标准都有验证方式，且第三方能复现
- [ ] 每条未决都有“先按什么做”
- [ ] 不做的边界写清楚了
- [ ] 页面规格覆盖了空/错/权限/边界
- [ ] 行为变化都经过确认，第 10 节没有未确认项
- [ ] 没有 brief 转写、D/A/Q 全量表、评审轮次、追溯矩阵
- [ ] 没有 `.specs/`、绝对路径、截图清单
- [ ] 关键落点 ≤ 8 条，且真实存在
- [ ] 没有密钥、客户真实数据、个人联系方式

### 6. 生成干净 issue 正文与待确认摘要

- `issue.md`：开头只放 2 行来源信息，然后直接是 PRD 全文。不要“开发交接单”“待确认摘要”这类草稿段。
- `issue-preview.md`：给用户看的建单前摘要——标题、目标仓库、范围、页面数、验收标准数、未决问题数、第 10 节差异数、建议标签。这个文件不发布。
- 两者不要混：`issue.md` 是发布物，`issue-preview.md` 是过程物。

`issue.md` 建议结构：

```markdown
> 实现 spec：以本 issue 为准。原型为沟通稿，不作为实现依据。
> 来源：<需求文件名> / 原型 v<N> / 生成日期 YYYY-MM-DD

<PRD 全文，从“# PRD — ...”开始>
```

写完后立即检查 issue 正文：

```bash
python3 <skill-dir>/scripts/check_prd.py .specs/<slug>/issue.md --root . --final --issue
```

它会额外确认开头是干净的两行来源说明、没有“待确认摘要”、体积没有超限。通过后再进入用户确认和建单。

### 7. 与用户确认交付

展示 `issue-preview.md` 的摘要，并明确问：“是否现在创建这条 spec issue？”创建是对外可见动作，用户说“可以/创建”才执行；只是评价“不错”不算确认。

确认项：

- 标题、目标仓库、模块
- 本期范围（3–5 条）与不做
- 页面数、验收标准数、未决问题数
- 第 10 节的行为差异是否都已确认
- 建议标签（默认 `enhancement`；如果用户准备让 `implement` 直接接，且没有未决问题，可建议 `ready-for-agent`）
- 是否有父 issue

### 8. 创建 spec issue

按 `references/issue-handoff.md` 执行：

- 确认 tracker（`glab`/`gh`）、登录状态、真实标签、标题风格；
- 用 `issue.md` 作为 `--description-file`，不要再拼“待确认摘要”；
- 默认只加 `enhancement`，不加优先级/状态标签，不指派；
- 创建后把编号、URL、创建时间写回 `state.json` 的 `issue` 块；
- 报告结果和下一步。

下一步话术要围绕“新会话只读 issue”：

> 新会话执行 `glab issue view <N>` 即可拿到全部实现上下文。如果要用 `implement`，建议先 `to-tickets` 拆成 tracer-bullet tickets；不需要再跑 `to-spec`，避免重复建单。

### 9. 交付前自检

- [ ] `prd.md` 与 `issue.md` 都通过 `check_prd.py --final`
- [ ] `issue.md` 没有待确认摘要、变更记录、评审轮次、追溯矩阵、`.specs/` 路径
- [ ] `issue.md` 体积 ≤ 40KB（硬上限 48KB）；超了已删过程内容
- [ ] 第 10 节只包含已确认的行为差异；无差异写“无”
- [ ] 未决问题只留会改变实现的，且每条有“先按什么做”
- [ ] 关键落点 ≤ 8 条，路径/符号真实存在
- [ ] 标签都存在于仓库
- [ ] `state.json` 已回填 issue 信息
- [ ] 所有产物都在当前工作目录的 `.specs/<slug>/`，没有 worktree 副本或另建目录
- [ ] 没有本次产生的 `.claude/worktrees/agent-*`，`worktree-agent-*` 分支为空
- [ ] 没有创建多余 issue；拆分是另一个动作

## 和 matt `to-spec` / `implement` 的关系

- 本 skill 已经是“从原型到 spec issue”的发布者。用户计划用 `implement` 时，直接读这条 issue，不需要再跑 `to-spec`。
- 如果用户坚持用 `to-spec` 的模板和 `ready-for-agent` 语义：本 skill 只产出 `prd.md`，停在建单前，由用户在同一会话里手动调用 `to-spec`；**不要两边都建 issue**。
- 需要拆任务时，用 `to-tickets <issue 编号或 URL>`，它接受现有 spec issue 作为输入；不要在本 skill 里偷偷拆。

## 什么时候不要用

- 需求还停留在讨论、未与 leader 对齐 → 先回 `mas-brief-to-prototype` 或继续澄清。
- 只是给现有 issue 补一句描述 → 直接用 `glab issue note` / `gh issue comment`。
- 需要拆成多条可独立验收的任务 → 本 skill 产出父 spec issue 后，用 `to-tickets` 或 `mas-idea-to-issues` 拆单。
- 用户要的是技术设计/ADR 而非产品需求 → 写 ADR，不要套 PRD。

## 工具与兼容

- **Claude Code**：用 `AskUserQuestion` 集中确认；`TodoWrite` 跟踪阶段。
- **Codex / 其他 CLI**：用带编号选项的普通消息提问，流程不变。
- **不使用 worktree 隔离**：主会话直接读写 `.specs/<slug>/`；需要检索时代码库最多 1 个只读 subagent，产物由主会话落盘。
- 临时中间文件可放 `${TMPDIR:-/tmp}`；最终产物只能放当前工作目录的 `.specs/<slug>/`，不要写到 worktree 或仓库副本。
