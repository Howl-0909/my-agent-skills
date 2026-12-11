---
name: mas-brief-to-prototype
description: 把 leader 用 Excel/Word 画的概要需求、概念稿转成可交互的单文件 HTML 页面原型，用于和 leader 多轮复核。先快速读原始文档与代码现状，默认在同一轮先出可点草稿、把未决点标在原型上，再围绕可见版本快速迭代；支持每轮版本快照、回退和源文件漂移检测；只产出原型和决策记录，不改业务代码。当用户提到概要需求、概念稿、需求文档转原型、Excel/Word 原型、leader 画的页面、做个原型给 leader 看、原型修改、原型回退、需求对齐时使用。
metadata:
  short-description: 概要需求/概念稿 → 代码现状对齐 → 可交互 HTML 原型
  domain: coding
  requires: [python3, openpyxl 或 xlrd, python-docx, 可打开本地 HTML 的浏览器]
  targets: [claude-code, codex, opencode, commandcode, workbuddy]
  version: 0.3.0
---

# 概要需求到可交互原型

## 这个 skill 解决什么

leader 的需求常常是一张 Excel 概念稿，加一些口头补充：页面按单元格位置画，右侧写几句交互规则，关键约束不一定落字。直接照着画，会把猜测当成需求；直接进开发，会把返工留到联调。这个 skill 的产物是**能点的原型 + 明确的决策记录**，让歧义在写代码前暴露给 leader 确认。

三条底线：

1. **原型是沟通稿，不是生产代码。** 所有产物只落在 `.specs/<slug>/`，不改业务代码、路由、依赖，也不把原型挂进真实应用。
2. **歧义不静默。** 能问的先问；文档没写、代码也没有的，以“假设”标在原型上，不静默编造。
3. **每一轮修改都留痕。** 原型版本、leader 反馈、采纳结论都能回溯，第二个 skill 才有可靠输入。

## 执行边界（硬性）

这个 skill 只在一个工作区里跑，不复制仓库、不隔离环境：

- **所有步骤在当前工作目录执行**：读需求、看代码、生成原型、改原型都由主会话直接完成。
- **禁止 worktree**：不要创建或进入 git worktree，不要调用 `EnterWorktree`/`ExitWorktree`，不要给 `Agent`/`Workflow` 传 `isolation: "worktree"`，不要执行 `git worktree add`。`.specs/` 已被 gitignore，产物不需要隔离。
- **默认不启动 subagent**：同一阶段最多 1 个 agent，产物落盘后直接复用；禁止并发启动多个做相同任务的 agent。确实需要大范围只读检索时，最多启动 1 个只读 agent（同样不加隔离），让它返回摘要和 `path:line`，由主会话写文件。
- **产物只有一个去处**：当前工作目录的 `.specs/<slug>/`，传给 agent 时用绝对路径。不要写到 `.claude/worktrees/`、`${TMPDIR}` 或其他仓库副本。从 brief → prototype → PRD 全程复用同一个 `.specs/<slug>/`，不按阶段或 subagent 新建目录。
- **开始和结束各检查一次**：

  ```bash
  python3 <skill-dir>/scripts/workspace.py check <slug>
  ```

  出现 `<cwd>/.claude/worktrees/agent-*` 或 `worktree-agent-*` 分支时先报给用户；确认是本次运行残留后，用 `workspace.py cleanup --salvage --yes` 回收 `.specs/` 产物并删除 worktree/分支。不要清理用户的其他 workspace。

真的需要隔离时（例如要在另一分支跑会改文件的实验），必须在该子任务结束时立即移除 worktree、删除临时分支，并在 `decisions.md` 写明原因；本 skill 的默认流程不需要这样做。

这个 skill 不负责视觉比稿。它还原 leader 已经提出的具体设想；如果用户其实想要“三个截然不同的方向选一个”，先说明区别，再决定是否在同一 HTML 里做 variants。

## 输入

- 一份或多份概要需求：`.xlsx/.xls`、`.docx`、`.md/.txt`，必要时 `.pdf`。
- 用户在对话里转述的 leader 口头意见。
- 当前项目的代码与设计系统，用来判断“已有什么、缺什么、长什么样”。

如果用户只给了文件路径，先确认三件事：这份需求对应哪个产品/模块、原型给谁看、是否需要覆盖全部 sheet。不要一上来就画。

## 工作区

slug 用简短英文 kebab-case；中文需求名可音译或意译，稳定即可。先检查是否已有同名工作区，有就进入“继续修改”分支，不要重开：

```text
.specs/<slug>/
  state.json          # 机器可读状态，两个 skill 的交接凭证
  brief.md            # 原始需求的结构化转写
  decisions.md        # 对齐决策、假设、未决问题、变更记录
  prototype/
    index.html        # 单文件交互原型（始终是最新一版）
    history/          # 每轮修改前的快照：v1.html、v2.html…
  shots/              # 可选：给 leader 的截图
```

在**当前工作目录**（项目根）创建，不要在其他目录或 worktree 副本里建。初始化用：

```bash
python3 <skill-dir>/scripts/workspace.py init <slug>
```

脚本会创建 `.specs/<slug>/prototype/history/`、`.specs/<slug>/shots/`，并确保 `.specs/` 写进项目 `.gitignore`（没有就追加）。这是本 skill 唯一会碰到的仓库文件，完成后明确告诉用户。不要把原型放进 `src/`、`app/` 或任何会被构建的目录，也不要写进 `.claude/worktrees/`。

`state.json` 的最小结构：

```json
{
  "slug": "example-onboarding",
  "title": "企业建档与任务分派",
  "source_files": [
    {
      "path": "/absolute/path/to/需求.xlsx",
      "sha256": "…",
      "size": 17390,
      "mtime": "2026-12-10T09:42:00+08:00"
    }
  ],
  "created_at": "2026-12-10T10:00:00+08:00",
  "updated_at": "2026-12-10T10:00:00+08:00",
  "status": "aligning",
  "prototype_version": 0,
  "prototype_hash": null,
  "codebase": { "root": "/path/to/repo", "stack": "React + Spring Boot" }
}
```

旧工作区里 `source_files` 可能还是字符串数组；读到旧格式时，按路径补算 sha256/mtime 并升级为对象，不要丢弃原记录。源文件通常在仓库外，按绝对路径读取；只有确实读不到时才把 `sha256` 标为 `unavailable` 并告诉用户。

`status` 只在事实发生时才改：`aligning`（读文档/对齐中）→ `prototyping`（首版生成中）→ `review`（leader 复核中）→ `aligned`（leader 明确确认）。**`aligned` 是 `mas-prototype-to-prd` 的入口条件**，不要为了让流程往下走而提前置位。

## 工作流

### 0. 进入工作区与新鲜度检查

每次开始（尤其是新会话继续改）先做这四件事，再决定是新建还是继续：

1. **确认执行位置**：`pwd` 应当是项目根，产物路径是 `<cwd>/.specs/<slug>/`。先跑一次 `python3 <skill-dir>/scripts/workspace.py check <slug>`；如果发现 `.claude/worktrees/agent-*` 或 `worktree-agent-*`，先报告，确认是本次残留后再清理，不要在这些副本里继续工作。
2. **找对工作区**：列 `.specs/*/state.json`，按用户说的需求名/标题匹配。只有一个候选就直接用；多个候选列出来让用户选；用户描述对不上任何标题，再新建。不要把“继续改上一版”误判成新需求。
3. **检查源文件有没有变**：对每个 `source_files` 重新算 sha256 和 mtime，和 `state.json` 里记录的值比较。变了就明确告诉用户：“源文件在 <时间> 被修改过，`brief.md` 可能已经过时”，并问是重新读取、只 diff 变化部分，还是继续用旧转写。不要静默继续，否则后面所有页面都可能建立在过期需求上。
4. **检查原型文件有没有被手工改动**：算 `prototype/index.html` 的 sha256，和 `prototype_hash` 比较。不一致且 `updated_at` 之后没有对应变更记录时，提醒用户“原型在 skill 之外被改过”，先确认再继续。

同一会话内只做一次新鲜度检查；后续轮次除非用户说源文件变了，不要重复算 sha256。

计算指纹用 Python，跨平台且不依赖 `shasum`/`sha256sum`：

```bash
python3 -c "import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" <file>
```

### 1. 读原始需求

调用附带脚本，不要只靠肉眼抓文字：

```bash
python3 <skill-dir>/scripts/read_brief.py <file> [<file> ...] \
  --out .specs/<slug>/brief.raw.txt
```

脚本输出每个 sheet 的坐标清单、网格视图、合并单元格、行列尺寸、隐藏行列、单元格批注和样式线索（填充、加粗、边框），以及 docx 的段落和表格。开头还会打印源文件的 size、mtime 和 sha256，直接抄进 `state.json`。Excel 概念稿的**位置本身就是布局**：B 列是表单区、G 列是右侧说明、第 32 行是底部按钮，这些关系比文字更重要。`read_brief.py` 读不到的图形、文本框、图片，要请用户提供截图或 PDF 导出，不要猜内容。

然后写 `brief.md`，做结构化转写而不是复制原文。至少包含：

- 来源文件、sheet/段落清单、每个 sheet 的用途；
- 页面/步骤清单，按 leader 的 Page 顺序；
- 每页的区域与元素：标题区、表单字段、选项、按钮、列表、底部操作、右侧说明；
- 说明表格里的规则、角色、状态、异常、默认值；
- 文档明确写出的文案，保留原话；
- 读不到或看不懂的元素，单列“待补材料”。

区分两类 sheet：**概念稿**（稀疏、按位置排版、有 Page/页面名）和**说明表**（表头 + 多行规则）。前者是页面，后者是约束；不要把说明表当成页面画。混合 sheet 要拆开看。

更细的读法见 `references/brief-reading.md`。

### 2. 读代码现状

目标不是理解整个项目，而是回答四个问题：

1. 这些页面/流程现在存在吗？在哪个路由、页面、组件？→ 复用、改造，还是新建。
2. 现有视觉语言是什么？→ design tokens、布局密度、组件库、字体、圆角、阴影。
3. 数据从哪来？→ 现有 API、实体、字段、权限模型。
4. 有没有和需求冲突的既有实现或约束？→ 冲突点必须进对齐问题，不能默默按文档画。

先读仓库的 `AGENTS.md`、`CLAUDE.md`、`docs/design-system.md`、路由配置和目标页面；用 `rg` 搜中文文案、页面名、模块名。引用代码时带 `path:line`，写进 `decisions.md`。四个问题答完就停，不要为了“全面”把仓库读一遍。

### 3. 快速对齐：最多一轮提问，先出版本

**默认走快路径**，目标是尽快给 leader 一个能点、能指认的版本，而不是在聊天里把需求问全。

1. **一屏复述**（3–6 行）：我理解的目标与主流程、页面清单（每页对应哪个 sheet）、代码里已有什么/缺什么。让用户能一眼纠正。
2. **只问阻塞问题**：用 `AskUserQuestion` 问**一轮，最多 4 个**，只问会改变页面结构/范围的问题：覆盖哪些 sheet、页面顺序、桌面还是移动、跳转关系、权限入口。能从文档或代码回答的不要问；视觉偏好、实现细节不问。每个问题给 2–4 个方向，第一个是你推荐的，并说明对原型的影响。
3. **不等确认，直接出 v1**：提问后仍在同一轮生成可点草稿。其余歧义全部记为 `A-xxx`，用 `data-note` 标在原型上，让 leader 看着页面回答。不要问“可以开始生成原型了吗？”——默认答案就是“先生成，再对着页面确认”。
4. **只有这三种情况先停下来问**：源文件读不出/没有材料；页面范围完全无法判断；桌面/移动端会根本改变布局，且文档与代码都没有线索。
5. 用户明确说“先别画，把问题问全”时，才切到严谨模式：多轮提问、每轮最多 4 个，问完再生成。切模式前说一句，避免用户以为卡住了。

用户答不上来时（“leader 没细说”），不要卡住：记录为假设 `A-xxx`，按最合理的方案画，并在原型上标出来。这正是原型要暴露的东西。

提问的取舍和写法见 `references/alignment.md`。

首版的对齐记录和 `brief.md` 一起落盘，不必等问答结束；后续每轮问答后追加更新 `decisions.md`：

```markdown
## 决策
| ID | 决策 | 来源 | 状态 |
|---|---|---|---|
| D-001 | 建档分三步，员工规模必填 | 用户口述 | ✅ |

## 假设
| ID | 假设 | 依据 | 原型标记 |
|---|---|---|---|
| A-001 | “其他”行业弹出输入框后仍可多选 | 文档“点击弹出填写框” | 页1 |

## 未决问题
| ID | 问题 | 影响 | 状态 |
|---|---|---|---|
| Q-001 | 跳过建档后是否还能进入任务分派 | 流程分支 | 待 leader 确认 |

## 变更记录
| 轮次 | 日期 | leader 反馈 | 改动 | 影响页面 |
|---|---|---|---|---|
```

v1 落盘后用一句话交付：能看哪几页、哪几处是假设、建议 leader 先确认什么。不要用“对齐完成”这种需要用户再点一次头的门；用户说“先出个大概”时也照常生成，但在交付时说明这是草稿。

### 4. 生成单文件原型

**首版节奏**：材料可读后直接产出 v1，不要先做完整代码考古，也不要一次把空/错/权限状态全做满。首版只需要：页面能切、主流程能点、假设可见、视觉不出戏；其余状态等 leader 反馈后按需补。

- **时间盒**：读需求 + 代码检索控制在 10 分钟内（`rg` 命中目标页面即可，5–10 个文件），首版目标 15 分钟内可看。
- **直接复制外壳**，不要从零手写页面骨架；外壳已提供 tab、批注、重置、弹窗、toast。
- **一次 Write 落盘**，不要在写文件过程中反复开浏览器微调；视觉细节留到后续版本。
- 同一会话里不要重复输出 `brief.raw.txt` 全文或重读已读过的文件，只引用结论。

把 `<skill-dir>/assets/prototype-shell.html` 复制到 `.specs/<slug>/prototype/index.html`，在它的结构上填内容。外壳已经提供页面 tab、批注抽屉、重置、弹窗、toast 和原型标识，保留这些结构能让每份原型的使用方式一致，leader 不用重新学。

硬性要求：

- **单文件、离线可用**：CSS/JS 内联，不引 CDN、外部字体或构建工具；双击即可打开。
- **页面与 brief 一一对应**：顶部 tab 或流程导航切换，URL hash 记住当前页；页面顺序跟随 leader 的 Page 顺序。
- **真实可点**：表单能输入、按钮有反馈、向导能前进后退、列表能展开、弹窗能开合。数据用 mock，不接真实后端。
- **状态可见**：已选、已上传、已分派、成功/失败等关键状态在页面上有明确呈现，而不是点完没反应。
- **视觉贴近真实产品**：从项目 design tokens 取值（颜色、圆角、间距、字号）；没有设计系统时用克制的企业级中性风格。不要把“原型”画成花哨的演示稿。
- **假设可见**：文档没写、靠假设补的位置加 `data-note="A-001"`，并在 `PROTOTYPE_NOTES` 里写清假设内容和原因。批注关闭时不影响观感，打开时 leader 能一眼看到哪些是猜的。
- **桌面优先**：默认按 1280–1440 宽度设计；如果需求明显是移动端，先问清楚再动手。
- **基本可用性**：可键盘操作、对比度可读、图标/图片有替代文本。

内容从 `brief.md` 来，不凭空加页面或字段。文档沉默的地方，按假设实现并标注。

写完后打开它（macOS `open`，Linux `xdg-open`），至少验证：页面切换、主流程走通、重置、批注开关。有浏览器工具时顺手看控制台有没有报错。不要没验证就说“可以看了”。

首版生成完成后，把 `state.json` 置为 `review`，`prototype_version` 设为 `1`，记录 `prototype_hash` 和 `updated_at`；不要停在 `prototyping`。

原型质量清单与常见问题见 `references/prototype-quality.md`。

### 5. 复核与多轮修改

leader 的反馈通常由用户转述。每一轮的固定动作：

1. **先留快照，再动文件。** 修改前把当前 `prototype/index.html` 复制到 `prototype/history/v<当前版本>.html`（已存在就跳过）。快照是“leader 说回到上一版”时唯一的退路，`.specs/` 不进 git，丢了就找不回来。
2. 读 `decisions.md` 和当前原型，先弄清“这次到底改什么”，不要凭一句反馈重画整页（同一会话已读过就只核对变更部分）。如果用户能给出 leader 的原话/截图，优先记录原话；只有转述时标注“用户转述”。
3. 如果反馈和已有决策冲突，明确指出冲突点，问哪条作准；旧决策标为 `superseded`，不要悄悄删掉。
4. 在原文件上做**定向修改**，优先用 `Edit` 改受影响的片段，不要整份 `Write` 重写；保留其余结构；`decisions.md` 追加一行变更记录（轮次、日期、反馈原话/转述、改动、影响页面、对应快照版本）。
5. `prototype_version` +1，更新 `prototype_hash`，`state.json` 置 `review`，更新 `updated_at`。
6. **只**重新打开验证被改动的页面/流程，告诉用户这次该给 leader 看哪几页、哪些点需要确认。不要每轮跑完整质检清单，完整清单留给交给 leader 前。

每轮都交付同一个 `prototype/index.html`（刷新即可看到最新版），历史只放在 `prototype/history/`；不要生成 `index-v4-final.html` 之类的平级副本。

**每轮预算**（超了就是在做无关的事）：

- 1 次快照复制；
- 1–3 处定向编辑；
- 1 次浏览器验证改动页面；
- 1 行变更记录 + `state.json` 四个字段更新。

修改轮次不启动 subagent、不新建 `.specs` 目录、不重跑 `read_brief.py`（除非源文件真的变了）、不重做对齐提问、不重复读取同一会话里已经读过的文件。

不要每轮从零重写；增量修改让 leader 能看出变化，也方便追溯。只有结构整体推翻时才重写，并在变更记录里说明原因。

**回退到某一版**：用户说“回到 v2”时，把 `prototype/history/v2.html` 复制回 `prototype/index.html`，不要删除任何 history 文件；把这次操作记为新一轮（例如 v5 回退到 v2 的内容），在变更记录里写清“回退到 v2”，并更新 hash。不要把版本号倒回去，否则后面的快照会互相覆盖。

**源文件在复核期间被修改**：如果 `source_files` 的 hash/mtime 变了，先停下来，重新跑 `read_brief.py` 生成新的 `brief.raw.txt`，对比新旧 `brief.md` 的页面、字段和规则差异，列出“源文件新增/修改/删除了什么”。问用户这些变化要不要反映到本轮原型；确认后再改，并在变更记录里单独加一行“源文件更新”。不要假装没发生。

当用户明确说“leader 确认了/就按这个做”，把状态置为 `aligned`，在 `decisions.md` 写一段“定稿摘要”：页面清单、关键规则、仍存在的已知风险，并记录确认来源（例如“leader 在群里确认，2026-12-10 15:00”）。然后提示用户进入 `mas-prototype-to-prd`。

### 6. 交付前自检

- [ ] `brief.md` 覆盖所有 sheet/段落，概念稿与说明表已区分
- [ ] 每个原型页面都能对应回某个 sheet/页面，没有凭空新增
- [ ] 所有假设都有 `A-xxx` 标记，且批注层能读到
- [ ] 单文件离线可打开，没有 CDN/构建依赖
- [ ] 主流程可点击走通；切页、重置、批注开关可用
- [ ] 视觉使用项目 tokens，没有引入与产品冲突的风格
- [ ] `prototype/history/` 里有每一轮修改前的快照，版本号与 `state.json` 一致
- [ ] `state.json` 的 `source_files` 有 sha256/mtime，`prototype_hash` 与当前文件一致
- [ ] 仓库里除 `.specs/` 和 `.gitignore` 外没有改动
- [ ] 产物全部在当前工作目录的 `.specs/<slug>/`，没有 `.claude/worktrees/` 下的副本
- [ ] `git worktree list` 只有主工作区和用户既有 workspace，没有本次创建的 `.claude/worktrees/agent-*`
- [ ] `git branch --list 'worktree-agent-*'` 为空（没有临时分支残留）
- [ ] `.specs/` 已被忽略，`git status --short` 不出现 `.specs/` 或 `.claude/worktrees/` 相关条目
- [ ] `state.json` 与 `decisions.md` 已更新，状态与实际一致

## 什么时候不要用

- 已经进入实现阶段，只是改一个小样式 → 直接改代码。
- 需求已有完整 PRD 和设计稿，只需开发 → 不需要原型。
- 用户要的是多方案视觉探索 → 先说明这与“还原 leader 的具体设想”不同，再决定是否做 variants。
- 只是记录一个想法或 bug → 用 issue 流程，不要为了走流程造原型。

## 工具与兼容

- **Claude Code**：用 `AskUserQuestion` 提问、`TodoWrite` 跟踪阶段；有浏览器工具时用它验证原型。
- **Codex / 其他 CLI**：用带编号选项的普通消息提问，流程不变。
- **不使用 worktree 隔离**：主会话直接写 `.specs/<slug>/`；subagent 只用于只读检索，成果由主会话落盘。
- 解析依赖缺失时，脚本会提示 `python3 -m pip install --user openpyxl xlrd python-docx`；不要擅自往项目里装依赖。
- 临时中间文件可放 `${TMPDIR:-/tmp}`；工作产物只能放当前工作目录的 `.specs/<slug>/`，不要写到 worktree 或仓库副本。
